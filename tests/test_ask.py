"""Asking the reader: one fixed question to the frame's own model for each
input whose baseline missed its expected labels, the answers kept apart from
every verdict. No call reaches a model here: a fake maker answers."""

import copy
import json
import warnings

import pytest

from midwife.ask import ASKED, INSTRUCTION, UNAGREED, ask
from midwife.batteries import crossing
from midwife.batteries.crossing import Made
from midwife.cli import main
from midwife.errors import (
    BatteryError,
    FrameError,
    OpeningWarning,
    RecordsError,
    StoppedWarning,
    StopRun,
    UsageError,
)
from midwife.frame import digest, parse
from midwife.interventions import plan, prompt
from midwife.pipeline import calls_needed, run
from midwife.types import Budget, Observation
from midwife.withhold import line_sha256, read_withhold
from tests.fixtures.refund import RuleReader


class Reader(RuleReader):
    """The rule reader, under the name the frame's unified battery gives its records."""

    name = "unified"


class Split(Reader):
    """Answers each prompt's calls in turn grant, decline, unclear: no level agrees."""

    def __init__(self):
        self.asked = {}

    def observe(self, frame, text, max_output_tokens):
        n = self.asked[text] = self.asked.get(text, -1) + 1
        return Observation(label=("grant", "decline", "unclear")[n % 3])


class Maker:
    """Answers every question with one sentence, spending what it is told to."""

    name = "fake"

    def __init__(self, made=None, spends=10):
        self.calls, self.checked, self.made, self.spends = [], [], made, spends

    def check(self, line):
        self.checked.append(line)

    def make(self, line, text, max_output_tokens):
        self.calls.append((line, text, max_output_tokens))
        if self.made is not None:
            return self.made
        return Made(
            "The words 'requires a receipt' decide it.",
            raw="{}",
            usage={"output_tokens": self.spends},
            served="fake model",
        )


def framed(raw, expected=None, **battery):
    raw = copy.deepcopy(raw)
    raw["battery"] = {**raw["battery"], **battery}
    if expected is not None:
        raw["expected"] = expected
    return parse(raw)


def records_of(frame, reader=None):
    made = run(frame, reader or Reader(), Budget(calls=calls_needed(frame))).records
    return [record.as_dict() for record in made]


def asked(frame, records, maker=None, budget=None, **kw):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", Warning)
        return ask(
            frame, records, budget or Budget(calls=5, output_tokens_per_call=200), maker=maker, **kw
        )


def test_a_miss_is_asked_once_under_the_frames_own_rules_and_line(raw):
    frame = framed(raw, {"x1": ["grant"]})
    records = records_of(frame)
    maker = Maker()
    seen = []
    result = ask(
        frame,
        records,
        Budget(calls=1, output_tokens_per_call=200),
        maker=maker,
        on_answer=seen.append,
    )
    assert [a.input for a in result.answers] == ["x1"] and seen == result.answers
    ((line, text, cap),) = maker.calls
    assert cap == 200
    assert line["model"] == frame.battery["model"] and line["kind"] == "unified"
    assert line["instruction"] == INSTRUCTION.format(rules=frame.instruction)
    assert maker.checked == [line]
    baseline = next(t for t in plan(frame) if t.id == "baseline")
    question = ASKED.format(label="decline")
    assert text == f"{prompt(frame, baseline, frame.inputs[0])}\n\n---\n\n{question}"
    answer = result.answers[0]
    assert (answer.label, answer.expected, answer.question) == ("decline", ["grant"], question)
    assert answer.prompt == digest(text) and answer.frame == frame.hash
    assert answer.answer.startswith("The words") and answer.opening is None
    assert (answer.served, answer.usage) == ("fake model", {"output_tokens": 10})
    assert result.usage == {"output_tokens": 10} and result.planned == 1 and result.stopped is None
    assert answer.as_dict()["input"] == "x1"


def test_records_given_as_records_are_read_as_their_dicts(raw):
    frame = framed(raw, {"x1": ["grant"]})
    made = run(frame, Reader(), Budget(calls=calls_needed(frame))).records
    assert [a.input for a in asked(frame, made, Maker()).answers] == ["x1"]


def test_a_baseline_whose_calls_did_not_agree_is_asked_without_a_label(raw):
    frame = framed(raw, {"x1": ["grant"]})
    records = records_of(frame, Split())
    maker = Maker()
    answer = asked(frame, records, maker).answers[0]
    assert answer.label is None and answer.question == UNAGREED
    assert maker.calls[0][1].endswith(UNAGREED)


def test_inputs_read_as_expected_ask_nothing(raw):
    frame = framed(raw, {"x1": ["decline"]})
    maker = Maker()
    result = asked(frame, records_of(frame), maker)
    assert (result.answers, result.expected, result.planned) == ([], ["x1"], 0)
    assert maker.calls == []


def test_a_frame_with_no_expected_answer_is_refused(raw):
    frame = framed(raw)
    with pytest.raises(UsageError, match="names no expected answer"):
        asked(frame, records_of(frame), Maker())


def test_records_another_frame_made_are_refused(raw):
    frame, other = framed(raw, {"x1": ["grant"]}), framed(raw, {"x1": ["unclear"]})
    with pytest.raises(RecordsError, match="another frame"):
        asked(frame, records_of(other), Maker())


def test_a_budget_short_of_every_question_is_refused_before_any_call(raw):
    raw = copy.deepcopy(raw)
    raw["inputs"].append({"id": "x2", "text": "A customer with a receipt asks on day 3."})
    frame = framed(raw, {"x1": ["grant"], "x2": ["grant"]})
    maker = Maker()
    with pytest.raises(UsageError, match="asking needs 2 calls and the budget allows 1"):
        asked(frame, records_of(frame), maker, Budget(calls=1))
    assert maker.calls == []


def test_another_battery_kind_needs_a_maker(raw):
    frame = framed(raw, {"x1": ["grant"]})
    records = records_of(frame)
    other = parse({**frame.raw, "battery": {"kind": "rule-reader"}})
    relabelled = [{**r, "frame": other.hash, "battery": "rule-reader"} for r in records]
    with pytest.raises(BatteryError, match="battery kind 'rule-reader' cannot be asked"):
        asked(other, relabelled)
    assert asked(other, relabelled, Maker()).answers  # with a maker given, it is asked


def test_a_unified_frame_is_asked_through_the_routers_maker(raw, monkeypatch):
    made = []

    class Router(Maker):
        def __init__(self):
            super().__init__()
            made.append(self)

    monkeypatch.setattr(crossing, "UnifiedMaker", Router)
    frame = framed(raw, {"x1": ["grant"]})
    assert asked(frame, records_of(frame)).answers[0].answer.startswith("The words")
    assert len(made) == 1 and made[0].calls


def test_a_maker_without_check_is_asked_as_it_is(raw):
    class Bare:
        def make(self, line, text, cap):
            return Made("an answer", usage={"output_tokens": 1})

    frame = framed(raw, {"x1": ["grant"]})
    assert asked(frame, records_of(frame), Bare()).answers[0].answer == "an answer"


@pytest.mark.parametrize(
    "made, opening",
    [
        (None, "the maker failed (RuntimeError)"),
        (Made(None, opening="the call ended failed"), "the call ended failed"),
        (object(), "the maker returned neither an answer nor an opening"),
    ],
)
def test_a_maker_that_fails_is_an_opening_and_a_warning(raw, made, opening):
    class Failing(Maker):
        def make(self, line, text, cap):
            if made is None:
                raise RuntimeError("down")
            return made

    frame = framed(raw, {"x1": ["grant"]})
    with pytest.warns(OpeningWarning, match="1 of 1 questions came back as openings"):
        result = ask(frame, records_of(frame), Budget(calls=1), maker=Failing())
    answer = result.answers[0]
    assert answer.answer is None and answer.opening == opening


def test_what_a_maker_reports_badly_is_dropped_not_kept(raw):
    class Odd:
        text, opening, raw, served, usage = "an answer", None, 7, 8, {"output_tokens": True}

    frame = framed(raw, {"x1": ["grant"]})
    answer = asked(frame, records_of(frame), Maker(made=Odd())).answers[0]
    assert (answer.raw, answer.served, answer.usage) == ("", "", {})


def test_a_maker_that_stops_the_run_stops_the_asking(raw):
    class Stopping(Maker):
        def make(self, line, text, cap):
            raise StopRun("the router is gone")

    frame = framed(raw, {"x1": ["grant"]})
    with pytest.raises(StopRun):
        ask(frame, records_of(frame), Budget(calls=1), maker=Stopping())


def two_misses(raw):
    raw = copy.deepcopy(raw)
    raw["inputs"].append({"id": "x2", "text": "A customer without a receipt asks on day 9."})
    return framed(raw, {"x1": ["grant"], "x2": ["grant"]})


def test_a_maker_that_spends_past_its_cap_stops_after_its_call(raw):
    frame = two_misses(raw)
    with pytest.warns(StoppedWarning, match="asking stopped after 1 of 2 questions"):
        result = ask(
            frame,
            records_of(frame),
            Budget(calls=2, output_tokens_per_call=5),
            maker=Maker(spends=9),
        )
    assert len(result.answers) == 1
    assert result.stopped == "the maker reported 9 output tokens for a call capped at 5"


def test_a_token_budget_starts_no_question_it_cannot_cover(raw):
    frame = two_misses(raw)
    budget = Budget(calls=2, output_tokens_per_call=10, tokens=15)
    with pytest.warns(StoppedWarning):
        result = ask(frame, records_of(frame), budget, maker=Maker(spends=10))
    assert (
        len(result.answers) == 1
        and result.stopped == "the token budget cannot cover another answer"
    )


def test_a_maker_that_reports_no_usage_is_charged_its_cap(raw):
    class Silent(Maker):
        def make(self, line, text, cap):
            return Made("an answer")

    frame = two_misses(raw)
    budget = Budget(calls=2, output_tokens_per_call=10, tokens=15)
    with pytest.warns(StoppedWarning):
        assert len(ask(frame, records_of(frame), budget, maker=Silent()).answers) == 1


def test_withheld_text_is_refused_before_any_call(raw):
    frame = framed(raw, {"x1": ["grant"]})
    lines = [line_sha256("A refund requires a receipt.")]
    held = read_withhold(json.dumps({"training": {"lines": lines}}))
    maker = Maker()
    with pytest.raises(FrameError, match="would send withheld text"):
        asked(frame, records_of(frame), maker, withhold=held)
    assert maker.calls == []

    class Private(Maker):
        def trains(self, line):
            return False

    assert asked(frame, records_of(frame), Private(), withhold=held).answers  # nothing trains


# the command line


@pytest.fixture
def unified(raw, monkeypatch, tmp_path):
    monkeypatch.setattr(crossing, "UnifiedMaker", Maker)
    frame = framed(raw, {"x1": ["grant"]})
    path = tmp_path / "frame.json"
    path.write_text(json.dumps(frame.raw), encoding="utf-8")
    records = tmp_path / "records.jsonl"
    records.write_text("".join(json.dumps(r) + "\n" for r in records_of(frame)), encoding="utf-8")
    return path, records, tmp_path


def test_the_command_writes_each_answer_and_says_what_it_asked(unified, capsys):
    frame, records, tmp = unified
    out = tmp / "answers.jsonl"
    assert main(["ask", str(frame), str(records), "--out", str(out), "--calls", "auto"]) == 0
    said = capsys.readouterr().out.splitlines()
    assert said[0].startswith("asked 1 of 1 inputs that missed their expected answer")
    assert said[1] == "x1 read decline, expected grant"
    assert said[2].startswith("  ")
    (kept,) = [json.loads(line) for line in out.read_text(encoding="utf-8").splitlines()]
    assert kept["input"] == "x1" and kept["answer"].startswith("The words")


def test_the_command_prints_its_result_as_json(unified, capsys):
    frame, records, tmp = unified
    out = tmp / "answers.jsonl"
    assert main(["ask", str(frame), str(records), "--out", str(out), "--calls", "1", "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert (payload["planned"], payload["asked"], payload["exit"]) == (1, 1, 0)
    assert payload["usage"] == {"output_tokens": 10} and payload["warnings"] == []
    assert payload["answers"][0]["question"] == ASKED.format(label="decline")


def test_the_command_streams_answers_and_says_the_rest_on_stderr(unified, capsys):
    frame, records, _ = unified
    assert main(["ask", str(frame), str(records), "--out", "-", "--calls", "auto"]) == 0
    captured = capsys.readouterr()
    assert json.loads(captured.out)["input"] == "x1"
    assert "into standard output" in captured.err


def test_the_command_refuses_json_and_streamed_answers_together(unified, capsys):
    frame, records, _ = unified
    assert main(["ask", str(frame), str(records), "--out", "-", "--calls", "1", "--json"]) == 2
    assert "both print to standard output" in capsys.readouterr().err


def test_the_command_never_writes_over_answers(unified, capsys):
    frame, records, tmp = unified
    out = tmp / "answers.jsonl"
    out.write_text("kept\n", encoding="utf-8")
    assert main(["ask", str(frame), str(records), "--out", str(out), "--calls", "1"]) == 7
    assert "answers are never written over" in capsys.readouterr().err
    assert out.read_text(encoding="utf-8") == "kept\n"


def test_nothing_to_ask_still_makes_the_file_empty(raw, monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(crossing, "UnifiedMaker", Maker)
    frame = framed(raw, {"x1": ["decline"]})
    path, records, out = tmp_path / "f.json", tmp_path / "r.jsonl", tmp_path / "a.jsonl"
    path.write_text(json.dumps(frame.raw), encoding="utf-8")
    records.write_text("".join(json.dumps(r) + "\n" for r in records_of(frame)), encoding="utf-8")
    assert main(["ask", str(path), str(records), "--out", str(out), "--calls", "auto"]) == 0
    said = capsys.readouterr().out
    assert "asked 0 of 0 inputs" in said and "read as expected and not asked: 1 inputs" in said
    assert out.read_text(encoding="utf-8") == ""


def test_every_question_an_opening_exits_1_with_what_to_do(unified, monkeypatch, capsys):
    class Down(Maker):
        def make(self, line, text, cap):
            return Made(None, opening="the call ended failed")

    monkeypatch.setattr(crossing, "UnifiedMaker", Down)
    frame, records, tmp = unified
    out = tmp / "answers.jsonl"
    assert main(["ask", str(frame), str(records), "--out", str(out), "--calls", "1"]) == 1
    captured = capsys.readouterr()
    assert "  no answer, the call ended failed" in captured.out
    assert "OpeningWarning: 1 of 1 questions came back as openings" in captured.err
    assert "ask again into a new file once it answers" in captured.err


def test_a_stopped_asking_exits_3_with_what_to_do(unified, monkeypatch, capsys):
    class Spender(Maker):
        def __init__(self):
            super().__init__(spends=99)

    monkeypatch.setattr(crossing, "UnifiedMaker", Spender)
    frame, records, tmp = unified
    out = tmp / "answers.jsonl"
    args = [
        "ask",
        str(frame),
        str(records),
        "--out",
        str(out),
        "--calls",
        "1",
        "--output-tokens",
        "5",
    ]
    assert main([*args, "--json"]) == 3
    payload = json.loads(capsys.readouterr().out)
    (warning,) = payload["warnings"]
    assert warning["type"] == "StoppedWarning" and warning["exit"] == 3
    assert "a budget that covers every miss" in warning["notes"][0]


def test_an_opening_beside_answers_is_said_but_exits_0(raw, monkeypatch, tmp_path, capsys):
    class Half(Maker):
        def make(self, line, text, cap):
            self.calls.append(text)
            if len(self.calls) == 1:
                return Made(None, opening="the call ended failed")
            return Made("an answer", usage={"output_tokens": 1})

    monkeypatch.setattr(crossing, "UnifiedMaker", Half)
    frame = two_misses(raw)
    path, records, out = tmp_path / "f.json", tmp_path / "r.jsonl", tmp_path / "a.jsonl"
    path.write_text(json.dumps(frame.raw), encoding="utf-8")
    records.write_text("".join(json.dumps(r) + "\n" for r in records_of(frame)), encoding="utf-8")
    assert main(["ask", str(path), str(records), "--out", str(out), "--calls", "auto"]) == 0
    assert "OpeningWarning: 1 of 2 questions came back as openings" in capsys.readouterr().err
