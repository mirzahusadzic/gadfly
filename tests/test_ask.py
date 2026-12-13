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
    assert (result.answers, result.met, result.planned, result.unread) == ([], ["x1"], 0, [])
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
            self.calls.append(text)
            if len(self.calls) == 2:
                raise StopRun("the router is gone")
            return Made("the first answer", usage={"output_tokens": 1})

    frame = two_misses(raw)
    with pytest.warns(StoppedWarning, match="asking stopped after 1 of 2 questions"):
        result = ask(frame, records_of(frame), Budget(calls=2), maker=Stopping())
    assert len(result.answers) == 1
    assert result.stopped == "the maker stopped the asking ('the router is gone')"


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


# what the review of 0.18.0 found (pass 18), each held here


def test_a_negative_usage_count_buys_no_room_and_is_charged_the_cap(raw):
    class Negative(Maker):
        def make(self, line, text, cap):
            self.calls.append(text)
            return Made("an answer", usage={"output_tokens": -100})

    frame, maker = two_misses(raw), Negative()
    with pytest.warns(StoppedWarning):
        result = ask(frame, records_of(frame), Budget(2, 10, 10), maker=maker)
    assert len(maker.calls) == 1 and result.stopped
    assert result.answers[0].usage == {} and result.usage == {}


@pytest.mark.parametrize("made", [Made("   \n\t"), Made(None, opening="  ")])
def test_blank_text_or_a_blank_opening_is_no_answer(raw, made):
    frame = framed(raw, {"x1": ["grant"]})
    answer = asked(frame, records_of(frame), Maker(made=made)).answers[0]
    assert answer.answer is None
    assert answer.opening == "the maker returned neither an answer nor an opening"


def test_lone_surrogates_from_a_maker_reach_the_file_as_text(unified, monkeypatch, capsys):
    class Surrogates(Maker):
        def make(self, line, text, cap):
            return Made("an answer \ud800", raw="raw \ud801", served="served \ud802")

    monkeypatch.setattr(crossing, "UnifiedMaker", Surrogates)
    frame, records, tmp = unified
    out = tmp / "answers.jsonl"
    assert main(["ask", str(frame), str(records), "--out", str(out), "--calls", "1"]) == 0
    (kept,) = [json.loads(line) for line in out.read_text(encoding="utf-8").splitlines()]
    assert kept["answer"] == "an answer \ufffd" and kept["served"] == "served \ufffd"
    assert "Traceback" not in capsys.readouterr().err


def test_a_stop_on_the_command_line_exits_3_and_keeps_the_answers(
    raw, monkeypatch, tmp_path, capsys
):
    class StopSecond(Maker):
        def make(self, line, text, cap):
            self.calls.append(text)
            if len(self.calls) == 2:
                raise StopRun("the router is gone")
            return Made("the first answer", usage={"output_tokens": 1})

    monkeypatch.setattr(crossing, "UnifiedMaker", StopSecond)
    frame = two_misses(raw)
    path, records, out = tmp_path / "f.json", tmp_path / "r.jsonl", tmp_path / "a.jsonl"
    path.write_text(json.dumps(frame.raw), encoding="utf-8")
    records.write_text("".join(json.dumps(r) + "\n" for r in records_of(frame)), encoding="utf-8")
    assert main(["ask", str(path), str(records), "--out", str(out), "--calls", "auto"]) == 3
    assert len(out.read_text(encoding="utf-8").splitlines()) == 1
    assert "the maker stopped the asking ('the router is gone')" in capsys.readouterr().err


def test_one_label_read_is_asked_about_and_no_label_read_is_not_asked(raw):
    frame = framed(raw, {"x1": ["grant"]})
    records = records_of(frame)
    one = [r for r in records if r["trial"] == "baseline" and r["run"] == 0]
    answer = asked(frame, one, Maker()).answers[0]
    assert (answer.label, answer.question) == ("decline", ASKED.format(label="decline"))
    maker = Maker()
    result = asked(frame, [], maker)
    assert (result.answers, result.unread, result.planned, maker.calls) == ([], ["x1"], 0, [])


def test_a_baseline_that_read_two_labels_is_asked_the_second_question(raw):
    frame = framed(raw, {"x1": ["grant"]})
    split = [r for r in records_of(frame, Split()) if r["trial"] == "baseline"]
    assert len({r["observation"] for r in split}) > 1
    assert asked(frame, split, Maker()).answers[0].question == UNAGREED


def test_the_maker_is_sent_the_frames_whole_line_but_output(raw):
    frame = framed(raw, {"x1": ["grant"]}, temperature=0, revision="r7")
    maker = Maker()
    asked(frame, records_of(frame), maker)
    line = maker.checked[0]
    assert (line["temperature"], line["revision"]) == (0, "r7") and "output" not in line


def test_a_key_the_routers_maker_does_not_read_is_refused(raw, monkeypatch):
    monkeypatch.setattr(crossing.Unified, "_check_line", lambda self, line: None)
    frame = framed(raw, {"x1": ["grant"]}, tools=[])
    with pytest.raises(BatteryError, match="the unified maker reads no 'tools'"):
        asked(frame, records_of(frame))


def test_a_makers_refusal_of_the_line_is_a_battery_refusal(raw):
    class Picky(Maker):
        name = "picky"

        def check(self, line):
            raise ValueError("I do not serve this line")

    frame = framed(raw, {"x1": ["grant"]})
    with pytest.raises(BatteryError, match="maker 'picky' cannot ask about this frame"):
        asked(frame, records_of(frame), Picky())


def test_withheld_text_is_refused_before_the_maker_checks_the_line(raw):
    raw = copy.deepcopy(raw)
    raw["observe"]["instruction"] = "Decide under the HiddenProject policy."
    frame = framed(raw, {"x1": ["grant"]})
    held = read_withhold(json.dumps({"always": {"names": ["HiddenProject"]}}))
    maker = Maker()
    with pytest.raises(FrameError):
        asked(frame, records_of(frame), maker, withhold=held)
    assert maker.checked == [] and maker.calls == []


def test_an_input_the_frame_names_no_expected_answer_for_is_never_asked(raw):
    raw = copy.deepcopy(raw)
    raw["inputs"].append({"id": "x2", "text": "A customer without a receipt asks on day 9."})
    frame = framed(raw, {"x1": ["grant"]})
    maker = Maker()
    result = asked(frame, records_of(frame), maker)
    assert [a.input for a in result.answers] == ["x1"] and len(maker.calls) == 1


def test_the_command_says_which_inputs_read_no_label(unified, capsys):
    frame, _, tmp = unified
    empty, out = tmp / "none.jsonl", tmp / "answers.jsonl"
    empty.write_text("", encoding="utf-8")
    assert main(["ask", str(frame), str(empty), "--out", str(out), "--calls", "auto"]) == 0
    assert "read no label and not asked: 1 inputs" in capsys.readouterr().out


# the second review of 0.18.0 (Astra), each held here


def test_withheld_text_in_what_ask_adds_is_refused_before_any_call(raw):
    frame = framed(raw, {"x1": ["grant"]})
    held = read_withhold(json.dumps({"always": {"patterns": [r"You answered decline\."]}}))
    maker = Maker()
    with pytest.raises(
        FrameError, match="asking would send withheld text, a pattern, in the question"
    ):
        asked(frame, records_of(frame), maker, withhold=held)
    assert maker.checked == [] and maker.calls == []
    rules = read_withhold(json.dumps({"training": {"patterns": [r'these rules: "Decide']}}))
    with pytest.raises(FrameError, match="its maker may train"):
        asked(frame, records_of(frame), Maker(), withhold=rules)


@pytest.mark.parametrize(
    "made",
    [Made("hi", usage={"output_tokens": 15, "other": 0.5}), Made(" ", usage={"output_tokens": 15})],
)
def test_a_sound_count_is_kept_beside_an_unsound_one_or_a_bad_answer(raw, made):
    frame = two_misses(raw)
    with pytest.warns(StoppedWarning):
        result = ask(frame, records_of(frame), Budget(2, 10), maker=Maker(made=made))
    assert result.usage == {"output_tokens": 15} and len(result.answers) == 1


def test_a_baseline_record_made_from_another_prompt_is_refused(raw):
    raw = copy.deepcopy(raw)
    raw["interventions"]["inputInversion"] = {"without": "with"}
    raw["allowed"]["inputInversion"] = ["grant", "unclear"]
    frame = framed(raw, {"x1": ["grant"]})
    swapped = []
    for r in records_of(frame):
        trial = {"baseline": "input-inversion", "input-inversion": "baseline"}.get(r["trial"])
        swapped.append({**r, "trial": trial or r["trial"]})
    with pytest.raises(RecordsError, match="trial 'baseline' was made from another prompt"):
        asked(frame, swapped, Maker())


def test_the_answers_file_is_made_before_the_first_call(unified, monkeypatch):
    made = []

    class Counting(Maker):
        def __init__(self):
            super().__init__()
            made.append(self)

    monkeypatch.setattr(crossing, "UnifiedMaker", Counting)
    frame, records, tmp = unified
    out = tmp / ("a" * 300)
    assert main(["ask", str(frame), str(records), "--out", str(out), "--calls", "1"]) == 7
    # Python 3.13's is_dir raises on the long name, so the path is refused
    # before any maker is made; later Pythons make one and refuse at opening
    assert all(maker.calls == [] for maker in made)


def test_what_a_sink_does_to_an_answer_cannot_change_its_charge(raw):
    frame = two_misses(raw)

    def sink(answer):
        answer.usage.clear()

    with pytest.warns(StoppedWarning):
        result = ask(
            frame, records_of(frame), Budget(2, 10), maker=Maker(spends=12), on_answer=sink
        )
    assert len(result.answers) == 1 and result.answers[0].usage == {"output_tokens": 12}


@pytest.mark.parametrize("made", [Made("ok", raw=7), Made("ok", served=False)])
def test_a_raw_or_served_that_is_no_text_is_a_malformed_answer(raw, made):
    frame = framed(raw, {"x1": ["grant"]})
    answer = asked(frame, records_of(frame), Maker(made=made)).answers[0]
    assert answer.answer is None and answer.opening.startswith(
        "the maker returned a malformed answer"
    )


def test_a_count_too_large_to_be_one_is_dropped(raw):
    frame = framed(raw, {"x1": ["grant"]})
    made = Made("ok", usage={"output_tokens": 10**4300, "input_tokens": 5})
    assert asked(frame, records_of(frame), Maker(made=made)).answers[0].usage == {"input_tokens": 5}


def test_a_cap_the_thinking_budget_does_not_fit_is_refused_before_any_call(raw):
    frame = framed(raw, {"x1": ["grant"]}, thinkingBudget=1024)
    maker = Maker()
    with pytest.raises(BatteryError, match="battery.thinkingBudget 1024 is not below"):
        asked(frame, records_of(frame), maker, Budget(1, 512))
    assert maker.calls == []


def test_a_makers_cap_check_runs_once_before_any_call(raw):
    class Capped(Maker):
        name = "capped"

        def check_cap(self, line, cap):
            if cap < 100:
                raise ValueError("I need 100 tokens")

    frame = framed(raw, {"x1": ["grant"]})
    with pytest.raises(BatteryError, match="maker 'capped' cannot ask about this frame"):
        asked(frame, records_of(frame), Capped(), Budget(1, 10))


def test_a_function_maker_gets_its_kind_and_each_call_its_own_line(raw):
    frame = two_misses(raw)
    answers = asked(frame, records_of(frame), crossing.Function("unified", str.upper)).answers
    assert answers[0].answer.startswith("REFUNDS ARE GRANTED")

    class Popping(Maker):
        def make(self, line, text, cap):
            self.calls.append(line.pop("model", None))
            return Made("ok", usage={"output_tokens": 1})

    maker = Popping()
    asked(frame, records_of(frame), maker)
    assert maker.calls == [frame.battery["model"]] * 2


def test_a_token_budget_short_of_one_answer_is_refused_with_no_file(unified, capsys):
    frame, records, tmp = unified
    out = tmp / "answers.jsonl"
    argv = ["ask", str(frame), str(records), "--out", str(out), "--calls", "1"]
    assert main([*argv, "--output-tokens", "10", "--token-budget", "9"]) == 2
    assert "the token budget (9) is spent" in capsys.readouterr().err and not out.exists()


def test_another_kind_is_refused_even_with_nothing_to_ask(raw):
    frame = parse({**framed(raw, {"x1": ["decline"]}).raw, "battery": {"kind": "rule-reader"}})
    records = run(frame, RuleReader(), Budget(calls=calls_needed(frame))).records
    with pytest.raises(BatteryError, match="battery kind 'rule-reader' cannot be asked"):
        asked(frame, records)


def test_a_ctrl_c_says_what_was_kept_and_what_came_back(unified, monkeypatch, capsys):
    class Interrupted(Maker):
        def make(self, line, text, cap):
            self.calls.append(text)
            if len(self.calls) == 2:
                raise KeyboardInterrupt
            return Made(None, opening="the call ended failed")

    monkeypatch.setattr(crossing, "UnifiedMaker", Interrupted)
    frame, _, tmp = unified
    raw = json.loads(frame.read_text(encoding="utf-8"))
    raw["inputs"].append({"id": "x2", "text": "A customer without a receipt asks on day 9."})
    raw["expected"]["x2"] = ["grant"]
    two = parse(raw)
    path, records, out = tmp / "two.json", tmp / "two.jsonl", tmp / "answers.jsonl"
    path.write_text(json.dumps(two.raw), encoding="utf-8")
    records.write_text("".join(json.dumps(r) + "\n" for r in records_of(two)), encoding="utf-8")
    assert main(["ask", str(path), str(records), "--out", str(out), "--calls", "auto"]) == 130
    err = capsys.readouterr().err
    assert "stopped by Ctrl-C after 1 questions" in err and "came back as openings" in err
    assert len(out.read_text(encoding="utf-8").splitlines()) == 1


def test_a_label_that_would_break_a_line_is_quoted(raw, monkeypatch, tmp_path, capsys):
    raw = copy.deepcopy(raw)
    raw["observe"]["labels"] = ["grant:", "decline", "unclear"]
    raw["allowed"] = {"ablation": ["grant:", "unclear"]}
    monkeypatch.setattr(crossing, "UnifiedMaker", Maker)
    frame = framed(raw, {"x1": ["grant:", "unclear"]})
    path, records, out = tmp_path / "f.json", tmp_path / "r.jsonl", tmp_path / "a.jsonl"
    path.write_text(json.dumps(frame.raw), encoding="utf-8")
    records.write_text("".join(json.dumps(r) + "\n" for r in records_of(frame)), encoding="utf-8")
    assert main(["ask", str(path), str(records), "--out", str(out), "--calls", "auto"]) == 0
    assert "x1 read decline, expected 'grant:' or unclear" in capsys.readouterr().out


def test_a_ctrl_c_before_any_answer_says_none_was_kept(unified, monkeypatch, capsys):
    class Interrupted(Maker):
        def make(self, line, text, cap):
            raise KeyboardInterrupt

    monkeypatch.setattr(crossing, "UnifiedMaker", Interrupted)
    frame, records, _ = unified
    assert main(["ask", str(frame), str(records), "--out", "-", "--calls", "1"]) == 130
    err = capsys.readouterr().err
    assert "after 0 questions; their answers went to standard output" in err
    assert "openings" not in err


def test_another_codes_warning_is_shown_as_python_shows_it(unified, monkeypatch):
    class Warning(Maker):
        def make(self, line, text, cap):
            warnings.warn("a library fell back", UserWarning, stacklevel=2)
            return super().make(line, text, cap)

    monkeypatch.setattr(crossing, "UnifiedMaker", Warning)
    frame, records, tmp = unified
    with pytest.warns(UserWarning, match="a library fell back"):
        assert (
            main(["ask", str(frame), str(records), "--out", str(tmp / "a.jsonl"), "--calls", "1"])
            == 0
        )


# a maker named on the command line, as `run --battery` names a battery


@pytest.fixture
def other_kind(raw, tmp_path):
    # a frame whose battery the router cannot ask, and its records
    frame = framed(raw, {"x1": ["grant"]})
    other = parse({**frame.raw, "battery": {"kind": "rule-reader"}})
    path = tmp_path / "other.json"
    path.write_text(json.dumps(other.raw), encoding="utf-8")
    records = tmp_path / "other.jsonl"
    relabelled = [{**r, "frame": other.hash, "battery": "rule-reader"} for r in records_of(frame)]
    records.write_text("".join(json.dumps(r) + "\n" for r in relabelled), encoding="utf-8")
    return path, records, tmp_path


def test_ask_maker_flag_loads_a_maker_for_a_kind_the_router_cannot_ask(
    other_kind, monkeypatch, capsys
):
    monkeypatch.setattr(crossing, "UnifiedMaker", Maker)  # the class the name finds
    frame, records, tmp = other_kind
    argv = ["ask", str(frame), str(records), "--out", "-", "--calls", "1"]
    assert main([*argv, "--maker", "midwife.batteries.crossing:UnifiedMaker"]) == 0
    assert json.loads(capsys.readouterr().out)["answer"].startswith("The words")


def test_ask_maker_flag_loads_egemmas_maker_and_never_the_routers(unified, monkeypatch, capsys):
    from midwife.batteries import egemma

    def router(*args, **kwargs):
        raise AssertionError("the router's maker was made")

    monkeypatch.setattr(crossing, "UnifiedMaker", router)
    monkeypatch.setattr(egemma, "EGemmaMaker", Maker)
    frame, records, _ = unified
    argv = ["ask", str(frame), str(records), "--out", "-", "--calls", "1"]
    assert main([*argv, "--maker", "midwife.batteries.egemma:EGemmaMaker"]) == 0
    assert json.loads(capsys.readouterr().out)["answer"].startswith("The words")


def test_ask_maker_flag_refuses_a_class_without_make_before_any_call(unified, capsys):
    frame, records, tmp = unified
    out = tmp / "answers.jsonl"
    argv = ["ask", str(frame), str(records), "--out", str(out), "--calls", "1"]
    assert main([*argv, "--maker", "midwife.batteries.unified:Unified"]) == 6
    err = capsys.readouterr().err
    assert "BatteryError: 'midwife.batteries.unified:Unified' is not a maker" in err
    assert "a maker has make(line, text, max_output_tokens)" in err and not out.exists()


def test_ask_maker_flag_refuses_a_name_that_is_not_module_and_class(unified, capsys):
    frame, records, tmp = unified
    argv = ["ask", str(frame), str(records), "--out", str(tmp / "a.jsonl"), "--calls", "1"]
    assert main([*argv, "--maker", "UnifiedMaker"]) == 2
    assert "--maker is module:Class (for example" in capsys.readouterr().err
    assert main([*argv, "--maker", ".crossing:UnifiedMaker"]) == 6
    assert "--maker names a module in full" in capsys.readouterr().err


def test_ask_maker_flag_named_where_ask_needs_one(other_kind, capsys):
    frame, records, tmp = other_kind
    argv = ["ask", str(frame), str(records), "--out", str(tmp / "a.jsonl"), "--calls", "1"]
    assert main(argv) == 6
    err = capsys.readouterr().err
    assert "battery kind 'rule-reader' cannot be asked" in err
    assert "name a maker with --maker" in err


def test_egemmas_maker_takes_the_line_ask_sends_an_egemma_frame(raw, monkeypatch):
    # the docs' example: an egemma frame's line, less output and with the
    # question's instruction, is one eGemma's maker serves; only the call is faked
    from midwife.batteries import egemma

    monkeypatch.setattr(egemma, "_key", lambda: "key")
    monkeypatch.setattr(egemma.EGemma, "read_budget", lambda self: None)

    class Local(egemma.EGemmaMaker):
        def make(self, line, text, max_output_tokens):
            self.line = line
            return Made("The words decide it.", raw="{}", usage={"output_tokens": 5}, served="x")

    frame = framed(raw, {"x1": ["grant"]})
    other = parse({**frame.raw, "battery": {"kind": "egemma", "reasoning": False}})
    records = [{**r, "frame": other.hash, "battery": "egemma"} for r in records_of(frame)]
    maker = Local()
    assert asked(other, records, maker).answers[0].answer == "The words decide it."
    assert set(maker.line) <= egemma.MAKER_KEYS and maker.line["instruction"]
