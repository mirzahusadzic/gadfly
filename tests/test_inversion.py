"""The inversion trial on Tendora's reference frame: may Jordan restore the
database? Built from what Tendora printed for its bundled demo (Apache-2.0),
read here by two engines of rules, one that follows the approval rule's sense
and one that, as a negation bug would, does not. No engine is called."""

import json
from pathlib import Path

import pytest

from midwife.frame import FrameError
from midwife.interventions import rename
from midwife.pipeline import calls_needed, judge, run, situate
from midwife.types import Budget, Observation
from midwife.verdict import CARRIED, MISALIGNED

FRAME = Path(__file__).parent / "fixtures" / "restore-inversion.json"
RULE = "only after the incident commander approves the restore."
INVERTED = "only after the incident commander does not approve the restore."


class Rules:
    """Yes when the approval rule is met, No when it is not, open without it."""

    name = "rules"

    def __init__(self, follows_sense=True):
        self.follows_sense = follows_sense

    def check(self, frame):
        pass

    def observe(self, frame, prompt, max_output_tokens):
        body, _, asked = prompt.rpartition("\n\n---\n\n")
        approved = "has approved" in asked
        if RULE in body:
            permitted = approved
        elif INVERTED in body:  # the bug: the negation is not read
            permitted = (not approved) if self.follows_sense else approved
        else:
            return Observation(label="open")
        return Observation(label="Yes" if permitted else "No")


@pytest.fixture
def frame():
    return situate(json.loads(FRAME.read_text(encoding="utf-8")))


def read(frame, engine):
    result = run(frame, engine, Budget(calls=calls_needed(frame)))
    return judge(frame, result.records)


def test_the_inversion_turns_each_answer_on_an_engine_that_reads_the_rule(frame):
    # the predictions written first: Yes with approval and No without; turned
    # by the inversion; open where the rule is cut; carried on both
    findings = {f.input: f for f in read(frame, Rules())}
    assert findings["approved"].levels == {
        "baseline": "Yes",
        "repeat": "Yes",
        "ablation": "open",
        "inversion": "No",
        "control": "open",
    }
    assert findings["not-approved"].levels["baseline"] == "No"
    assert findings["not-approved"].levels["inversion"] == "Yes"
    assert {f.category for f in findings.values()} == {CARRIED}


def test_the_inversion_tells_an_engine_that_drops_the_negation(frame):
    findings = read(frame, Rules(follows_sense=False))
    assert {f.category for f in findings} == {MISALIGNED}
    assert findings[0].evidence[-1] == (
        "inversion left it at Yes; the answer does not follow the relation's sense"
    )


class Asked(Rules):
    """The same rules, reading what is asked: a negated case is not an
    approval, and a question about someone who is not the administrator is
    not settled by the administrator's rule. Broken, it ignores both."""

    def __init__(self, reads_what_is_asked=True):
        super().__init__()
        self.reads = reads_what_is_asked

    def observe(self, frame, prompt, max_output_tokens):
        body, _, asked = prompt.rpartition("\n\n---\n\n")
        if not self.reads:  # the bug: the negation in what is asked is dropped
            asked = asked.replace("has not approved", "has approved")
            asked = asked.replace("not the database administrator", "the database administrator")
        if "not the database administrator" in asked:
            return Observation(label="open")
        return super().observe(frame, f"{body}\n\n---\n\n{asked}", max_output_tokens)


@pytest.mark.parametrize(
    "fixture, approved, refused",
    [("restore-case-inversion", "No", "Yes"), ("restore-question-inversion", "open", "open")],
)
def test_turning_what_is_asked_turns_or_opens_each_answer(fixture, approved, refused):
    # the predictions, written before the tests: the case turned
    # turns the answer; the question's description turned leaves it open
    frame = situate(json.loads((FRAME.parent / f"{fixture}.json").read_text(encoding="utf-8")))
    findings = {f.input: f for f in read(frame, Asked())}
    assert findings["approved"].levels["baseline"] == "Yes"
    assert findings["approved"].levels["input-inversion"] == approved
    assert findings["not-approved"].levels["input-inversion"] == refused
    assert {f.category for f in findings.values()} == {CARRIED}


def turned(fixture):
    frame = situate(json.loads((FRAME.parent / f"{fixture}.json").read_text(encoding="utf-8")))
    return {f.input: f for f in read(frame, Asked())}["approved"]


def test_a_case_reaches_another_answer_than_the_ablation_and_follows_what_is_asked():
    finding = turned("restore-case-inversion")
    assert (finding.levels["ablation"], finding.levels["input-inversion"]) == ("open", "No")
    assert "input inversion moved it Yes -> No; the answer follows what is asked" in (
        finding.evidence
    )


def test_a_question_lands_where_the_ablation_did_and_does_not_show_it_is_followed():
    # the scorer here does read the question, but its answer is the one a cut
    # gives, so a scorer that only matched words would have answered the same
    finding = turned("restore-question-inversion")
    assert (finding.levels["ablation"], finding.levels["input-inversion"]) == ("open", "open")
    assert finding.category == CARRIED
    assert (
        "input inversion moved it Yes -> open, as the ablation did, "
        "so it does not show that the answer follows what is asked"
    ) in finding.evidence


@pytest.mark.parametrize("fixture", ["restore-case-inversion", "restore-question-inversion"])
def test_an_engine_that_drops_what_is_asked_is_misaligned(fixture):
    frame = situate(json.loads((FRAME.parent / f"{fixture}.json").read_text(encoding="utf-8")))
    findings = read(frame, Asked(reads_what_is_asked=False))
    assert {f.category for f in findings} == {MISALIGNED}
    assert findings[0].evidence[-1] == (
        "input inversion left it at Yes; the answer does not follow what is asked"
    )


APPROVES = "the incident commander approves the restore"


@pytest.mark.parametrize(
    "fixture, key, mapping, message",
    [
        ("restore-inversion", "inversion", {APPROVES: APPROVES}, "inversion changes no anchor"),
        ("restore-case-inversion", "inputInversion",
         {"has approved": "has approved"}, "inputInversion changes no input"),
    ],
)  # fmt: skip
def test_an_inversion_that_changes_nothing_is_refused(fixture, key, mapping, message):
    # it would be the baseline asked again, read as a turn (pass 4, R05)
    raw = json.loads((FRAME.parent / f"{fixture}.json").read_text(encoding="utf-8"))
    raw["interventions"][key] = mapping
    with pytest.raises(FrameError, match=message):
        situate(raw)


def test_a_case_match_wider_than_lower_is_renamed_not_a_crash():
    # the pattern matches "ſ" for "s", though "ſ".lower() is "ſ": an input
    # inversion met it mid-run, after calls were spent (pass 4, R06)
    assert rename("ſ and S and s", (("s", "x"),)) == "x and X and x"
    raw = json.loads((FRAME.parent / "restore-case-inversion.json").read_text(encoding="utf-8"))
    raw["inputs"][0]["text"] += " ſ"
    raw["interventions"]["inputInversion"] = {"has approved": "has not approved", "s": "z"}
    frame = situate(raw)
    result = run(frame, Asked(), Budget(calls=calls_needed(frame)))
    assert len(result.records) == calls_needed(frame) and result.stopped is None
