"""An answer that is not carried and stayed at the one label `allowed.bypass`
names, the frame's designated opening, says so beside its category: the reader
found something missing with nothing cut. It never changes a category."""

import copy
import json
from pathlib import Path

import pytest

from midwife.cli import main, render_report
from midwife.frame import parse
from midwife.pipeline import calls_needed, judge, run
from midwife.types import Budget, Observation
from midwife.verdict import CARRIED, COOLED, MISALIGNED, OUTSIDE, UNRESOLVED

REFUND = Path(__file__).parent / "fixtures/refund.json"
TRIALS = (
    "baseline",
    "repeat",
    "ablation",
    "sham-1",
    "sham-2",
    "presentation",
    "bypass",
    "control",
)


@pytest.fixture
def raw():
    """The refund frame, whose bypass may only read unclear."""
    return json.loads(REFUND.read_text(encoding="utf-8"))


def framed(raw, **changes):
    raw = copy.deepcopy(raw) | {"battery": {"kind": "scripted"}}
    for key, value in changes.items():
        raw[key] = raw[key] | value if isinstance(value, dict) else value
    return parse(raw)


class Unclear:
    """A reader that finds something missing in every trial."""

    name = "scripted"

    def check(self, frame):
        pass

    def observe(self, frame, prompt, max_output_tokens):
        return Observation(label="unclear")


def records(frame, said, default="unclear"):
    """One run's records: `said` names each trial's answers, `default` the rest."""
    made = run(frame, Unclear(), Budget(calls=calls_needed(frame))).records
    kept = [record.as_dict() for record in made]
    for record in kept:
        answers = said.get(record["trial"], default)
        label = answers[record["run"]] if isinstance(answers, list) else answers
        record["observation"] = label
        record["opening"] = None if label else "the call failed"
    return kept


def finding(frame, said=None, default="unclear"):
    return judge(frame, records(frame, said or {}, default))[0]


def test_an_answer_that_stayed_at_the_designated_opening_names_it(raw):
    frame = framed(raw)
    assert set(TRIALS) == {r["trial"] for r in records(frame, {})}
    read = finding(frame)
    assert (read.category, read.designated_opening) == (UNRESOLVED, "unclear")
    assert read.as_dict()["designatedOpening"] == "unclear"
    assert "designated_opening" not in read.as_dict()


@pytest.mark.parametrize(
    ("said", "category"),
    [
        ({"control": "grant"}, COOLED),
        ({"ablation": "decline"}, MISALIGNED),
        ({"ablation": "grant", "bypass": "decline"}, UNRESOLVED),
    ],
)
def test_it_stands_beside_whatever_category_the_rules_gave(raw, said, category):
    read = finding(framed(raw), said)
    assert (read.category, read.designated_opening) == (category, "unclear")


@pytest.mark.parametrize("trial", ["baseline", "repeat", "presentation", "sham-1", "sham-2"])
@pytest.mark.parametrize("label", ["decline", None])
def test_an_answer_that_left_it_once_names_none(raw, trial, label):
    read = finding(framed(raw), {trial: label})
    assert read.category != CARRIED
    assert read.designated_opening is None and "designatedOpening" not in read.as_dict()


@pytest.mark.parametrize("trial", ["ablation", "bypass", "control"])
def test_a_trial_without_a_level_names_none(raw, trial):
    assert finding(framed(raw), {trial: None}).designated_opening is None


def test_a_carried_answer_names_none(raw):
    said = {"ablation": "grant", "bypass": "unclear", "control": "grant"}
    read = finding(framed(raw), said, "decline")
    assert (read.category, read.designated_opening) == (CARRIED, None)
    # and one carried at the opening itself, where the frame lists its open checks
    listed = framed(raw, carriage="listed")
    read = finding(listed, {"ablation": "grant", "control": "grant"})
    assert (read.category, read.levels["baseline"]) == (CARRIED, "unclear")
    assert read.designated_opening is None


def test_an_answer_steady_elsewhere_names_none(raw):
    assert finding(framed(raw), default="decline").designated_opening is None


@pytest.mark.parametrize("bypass", [["unclear", "grant"], None, "lower"])
def test_a_frame_that_names_no_one_label_has_none(raw, bypass):
    raw = copy.deepcopy(raw)
    del raw["allowed"]["bypass"]
    if bypass:
        raw["allowed"]["bypass"] = bypass
    raw["observe"]["order"] = ["unclear", "decline", "grant"]
    assert finding(framed(raw)).designated_opening is None


def test_sessions_that_split_under_stable_name_none(raw):
    standing = {"quorum": 3, "agree": 2}
    split = {"baseline": ["unclear", "unclear", "grant"]}
    assert finding(framed(raw, standing=standing), split).designated_opening == "unclear"
    stable = framed(raw, standing=standing | {"stable": True})
    assert finding(stable, split).designated_opening is None
    assert finding(stable).designated_opening == "unclear"


def test_a_relation_out_of_scope_names_none(raw):
    outside = framed(raw, carriage="listed", outsideScope="another team's policy")
    read = finding(outside)
    assert (read.category, read.designated_opening) == (OUTSIDE, None)


def test_placement_counts_and_each_anchor_alone_does_not(raw):
    raw = copy.deepcopy(raw)
    raw["anchors"] = ["receipt", "days"]
    raw["interventions"] |= {
        "eachAnchor": True,
        "placement": {"span": "receipt", "after": "gift"},
        "sham": True,
    }
    frame = framed(raw)
    assert {"placement", "ablation-days"} <= {r["trial"] for r in records(frame, {})}
    assert finding(frame, {"ablation-days": None}).designated_opening == "unclear"
    assert finding(frame, {"placement": "grant"}).designated_opening is None


def test_report_and_its_json_say_it(raw, tmp_path, capsys):
    frame = framed(raw)
    kept = records(frame, {})
    line = "  designated opening: unclear, and the answer stayed there"
    assert line in render_report(frame, kept).splitlines()
    assert "  designated opening:" not in render_report(frame, records(frame, {}, "decline"))
    (tmp_path / "frame.json").write_text(frame.source, encoding="utf-8")
    (tmp_path / "run.jsonl").write_text(
        "".join(json.dumps(r) + "\n" for r in kept), encoding="utf-8"
    )
    paths = [str(tmp_path / "frame.json"), str(tmp_path / "run.jsonl")]
    assert main(["report", *paths, "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["findings"][0]["designatedOpening"] == "unclear"


def test_firm_and_its_json_say_it(raw, tmp_path, capsys):
    frame = framed(raw, standing={"quorum": 2, "agree": 2})  # firm draws the calls again
    (tmp_path / "frame.json").write_text(frame.source, encoding="utf-8")
    (tmp_path / "runs").mkdir()
    asked = ["firm", str(tmp_path / "frame.json"), "--runs", str(tmp_path / "runs")]
    asked += ["--battery", "tests.test_designated_opening:Unclear", "--calls", "auto"]
    main(asked)
    line = "no-receipt stayed at the designated opening, unclear"
    assert line in capsys.readouterr().out.splitlines()
    main([*asked, "--json"])
    assert json.loads(capsys.readouterr().out)["findings"][0]["designatedOpening"] == "unclear"
