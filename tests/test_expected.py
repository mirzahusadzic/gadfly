"""A frame may name the label each input's baseline should read: a prediction
the frame's hash names, read beside the category and never changing it.
`report`, `firm` and `portfolio` say whether each baseline read its label."""

import copy
import json
from pathlib import Path

import pytest

from midwife.cli import main, render_report
from midwife.errors import FrameError, RecordsError
from midwife.frame import parse
from midwife.pipeline import calls_needed, judge, run
from midwife.portfolio import entry_from, summarize
from midwife.types import Budget, Observation
from midwife.verdict import overall
from tests.fixtures.refund import RuleReader
from tests.test_schema import VALIDATOR

ROOT = Path(__file__).parent.parent
REFUND = ROOT / "tests/fixtures/refund.json"


class Split:
    """Answers each prompt's calls in turn grant, decline, unclear, so no
    trial's quorum agrees and no level settles."""

    name = "rule-reader"

    def __init__(self):
        self.asked = {}

    def check(self, frame):
        pass

    def observe(self, frame, prompt, max_output_tokens):
        n = self.asked[prompt] = self.asked.get(prompt, -1) + 1
        return Observation(label=("grant", "decline", "unclear")[n % 3])


def framed(raw, expected=None):
    raw = copy.deepcopy(raw)
    raw["battery"] = {"kind": "rule-reader"}
    if expected is not None:
        raw["expected"] = expected
    return parse(raw)


def read(frame, battery=None):
    records = run(frame, battery or RuleReader(), Budget(calls=calls_needed(frame))).records
    return [record.as_dict() for record in records]


def test_an_expected_label_is_read_beside_the_category_and_changes_nothing_else(raw):
    plain, expecting = framed(raw), framed(raw, {"x1": ["decline"]})
    assert expecting.hash != plain.hash  # the frame's hash names the prediction
    assert expecting.expected == {"x1": ["decline"]} and plain.expected == {}
    before, after = judge(plain, read(plain))[0], judge(expecting, read(expecting))[0]
    assert (after.category, after.levels, after.evidence, after.obligations) == (
        before.category,
        before.levels,
        before.evidence,
        before.obligations,
    )
    assert after.expected == {"labels": ["decline"], "met": True}
    assert "expected" not in before.as_dict()  # a frame without one reads as it did
    assert after.as_dict()["expected"] == {"labels": ["decline"], "met": True}
    assert overall([after]).expected == {"x1": True}
    assert "expected" not in overall([before]).as_dict()


def test_the_report_says_whether_each_baseline_read_its_expected_label(raw):
    met = framed(raw, {"x1": ["decline"]})
    said = render_report(met, read(met)).splitlines()
    assert "  read as expected: 1 of 1 inputs" in said
    assert said[said.index("x1: carried") + 1] == "  expected: decline, and the baseline read it"
    missed = framed(raw, {"x1": ["grant"]})
    records = read(missed)
    assert judge(missed, records)[0].expected == {"labels": ["grant"], "met": False}
    said = render_report(missed, records).splitlines()
    assert "  read as expected: 0 of 1 inputs" in said
    assert "  expected: grant, but the baseline read decline" in said
    unsettled = framed(raw, {"x1": ["decline"]})
    records = read(unsettled, Split())
    finding = judge(unsettled, records)[0]
    assert finding.levels["baseline"] is None and finding.expected["met"] is False
    assert (
        "  expected: decline, but the baseline settled on no label"
        in render_report(unsettled, records).splitlines()
    )


@pytest.mark.parametrize(
    ("expected", "said"),
    [
        ({}, "expected names one input or more, each with the labels its baseline may read"),
        ([], "expected names one input or more, each with the labels its baseline may read"),
        (
            "decline",
            "expected names one input or more, each with the labels its baseline may read",
        ),
        ({"x9": ["decline"]}, "expected names input 'x9', which the frame does not have"),
        (
            {"x1": ["refund"]},
            "expected gives input 'x1' the label 'refund', which is not one of the frame's labels",
        ),
        ({"x1": "decline"}, "expected gives input 'x1' no list of labels"),
        ({"x1": []}, "expected gives input 'x1' no list of labels"),
        ({"x1": ["decline", "decline"]}, "expected names a label twice for input 'x1'"),
        (None, "key 'expected' is null"),
    ],
)
def test_an_expected_label_the_frame_cannot_read_is_refused(raw, expected, said):
    raw["expected"] = expected
    with pytest.raises(FrameError) as refused:
        parse(raw)
    assert str(refused.value) == said
    if expected in ({}, [], "decline", None) or expected == {"x1": []}:
        assert not VALIDATOR.is_valid(raw)


def test_the_schema_takes_an_expected_label_by_input(raw):
    raw["expected"] = {"x1": ["decline"]}
    assert VALIDATOR.is_valid(raw)
    raw["expected"] = {}
    assert not VALIDATOR.is_valid(raw)


def reported(tmp_path, capsys, name, expected):
    raw = json.loads(REFUND.read_text(encoding="utf-8"))
    raw["expected"] = expected
    frame = tmp_path / f"{name}.json"
    frame.write_text(json.dumps(raw), encoding="utf-8")
    out = tmp_path / f"{name}.jsonl"
    battery = ["--battery", "tests.fixtures.refund:RuleReader"]
    assert main(["run", str(frame), *battery, "--calls", "auto", "--out", str(out)]) == 0
    capsys.readouterr()
    assert main(["report", str(frame), str(out), "--json"]) == 0
    document = json.loads(capsys.readouterr().out)
    document["frame"] = name
    report = tmp_path / f"{name}.report.json"
    report.write_text(json.dumps(document), encoding="utf-8")
    return document, report


def test_report_json_and_portfolio_say_which_frames_read_as_expected(tmp_path, capsys, monkeypatch):
    monkeypatch.chdir(ROOT)  # the battery is imported from here
    met, a = reported(tmp_path, capsys, "a", {"no-receipt": ["decline"]})
    missed, b = reported(tmp_path, capsys, "b", {"no-receipt": ["grant"]})
    assert met["findings"][0]["expected"] == {"labels": ["decline"], "met": True}
    assert missed["overall"]["expected"] == {"no-receipt": False}
    assert main(["portfolio", str(a), str(b), "--json"]) == 0
    summary = json.loads(capsys.readouterr().out)
    assert summary["expected"] == {"met": ["a"], "missed": {"b": ["no-receipt"]}}
    assert main(["portfolio", str(a), str(b)]) == 0
    said = capsys.readouterr().out.splitlines()
    assert said[said.index("read as expected: 1 of 2 frames") + 1] == "  not in b (no-receipt)"


def test_a_portfolio_without_expected_labels_says_nothing_of_them():
    plain = {"overall": {"category": "carried", "inputs": {"x1": "carried"}}}
    assert "expected" not in summarize([entry_from(plain)])
    wrong = {"overall": {"category": "carried", "inputs": {}, "expected": {"x1": "yes"}}}
    with pytest.raises(RecordsError):
        entry_from(wrong)


def test_firm_says_whether_the_baseline_read_its_expected_label(tmp_path, capsys, monkeypatch):
    monkeypatch.chdir(ROOT)
    raw = json.loads(REFUND.read_text(encoding="utf-8"))
    raw["standing"] = {"quorum": 3, "agree": 2}
    raw["expected"] = {"no-receipt": ["grant"]}
    frame = tmp_path / "refund.json"
    frame.write_text(json.dumps(raw), encoding="utf-8")
    (tmp_path / "runs").mkdir()
    argv = ["firm", str(frame), "--battery", "tests.fixtures.refund:RuleReader"]
    assert main([*argv, "--runs", str(tmp_path / "runs"), "--calls", "100"]) == 0
    said = capsys.readouterr().out.splitlines()
    assert said[-1] == "no-receipt expected grant, but the baseline read decline"


def test_a_set_of_labels_is_met_by_any_one_of_them(raw):
    frame = framed(raw, {"x1": ["grant", "decline"]})
    records = read(frame)
    assert judge(frame, records)[0].expected == {"labels": ["grant", "decline"], "met": True}
    said = render_report(frame, records).splitlines()
    assert "  expected: grant or decline, and the baseline read it" in said
