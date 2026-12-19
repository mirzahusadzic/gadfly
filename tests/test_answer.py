"""One structured question: asked once through a maker, read strictly, and
kept by its digest so it is never paid for twice. No call reaches a model
here: a fake maker answers."""

import copy
import json
import os
import warnings

import pytest

from midwife.answer import answer, check_schema, read_answer, read_question
from midwife.batteries import crossing
from midwife.batteries.crossing import Made
from midwife.cli import main
from midwife.errors import (
    BatteryError,
    OpeningWarning,
    RecordsError,
    StoppedWarning,
    StopRun,
    UsageError,
)
from midwife.frame import digest
from midwife.types import Budget
from midwife.withhold import line_sha256, read_withhold

LINE = {
    "kind": "unified",
    "model": "openrouter/openai/gpt-6-luna",
    "reasoning": "none",
    "instruction": "For each label id, answer the line that witnesses it, or null.",
}
SHOWN = {"anyOf": [{"type": "integer", "enum": [1, 2]}, {"type": "null"}]}
SCHEMA = {
    "type": "object",
    "properties": {
        "witnessed": {
            "type": "object",
            "properties": {"a1": SHOWN, "b2": SHOWN},
            "required": ["a1", "b2"],
            "additionalProperties": False,
        }
    },
    "required": ["witnessed"],
    "additionalProperties": False,
}
PROMPT = "1 The cache is cleared on deploy.\n2 The page reloads.\n---\n[a1] reload\n[b2] cache"
QUESTION = {"maker": LINE, "prompt": PROMPT, "schema": SCHEMA}
REPLY = '{"witnessed": {"a1": 2, "b2": null}}'


class Maker:
    """Answers each call with the next reply it was given (the last again
    once they run out), reporting `spends` output tokens."""

    name = "fake"

    def __init__(self, replies=(REPLY,), spends=7, trains=False):
        self.replies, self.spends, self.training, self.calls = list(replies), spends, trains, []

    def check(self, line):
        pass

    def trains(self, line):
        return self.training

    def make(self, line, text, cap):
        raise AssertionError("answer asks through answer(), never make()")

    def answer(self, line, text, schema, cap):
        self.calls.append((line, text, schema, cap))
        reply = self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]
        if isinstance(reply, Made):
            return reply
        usage = {"output_tokens": self.spends, "input_tokens": 40}
        return Made(reply, raw=reply, usage=usage, served="fake")


def asked(tmp_path, maker=None, question=QUESTION, budget=None, **given):
    maker = Maker() if maker is None else maker
    budget = budget or Budget(1, 256)
    return answer(copy.deepcopy(question), budget, runs=tmp_path, maker=maker, **given)


def records(tmp_path):
    return {
        path.name: [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
        for path in tmp_path.glob("*.jsonl")
    }


# asked once, kept by its digest


def test_an_answer_is_asked_once_and_read_again_with_no_call(tmp_path):
    maker = Maker()
    first = asked(tmp_path, maker)
    assert (first.answer, first.opening, first.kept) == (
        {"witnessed": {"a1": 2, "b2": None}},
        None,
        False,
    )
    assert first.usage == {"output_tokens": 7, "input_tokens": 40} and first.served == "fake"
    again = asked(tmp_path, maker)
    assert again.kept and again.answer == first.answer and len(maker.calls) == 1
    assert again.as_dict() | {"kept": False} == first.as_dict()


def test_the_record_is_one_line_a_call_named_by_the_questions_digest(tmp_path):
    result = asked(tmp_path)
    named = digest({**QUESTION, "run": 0, "cap": 256})
    assert result.digest == named and result.record == str(tmp_path / f"{named}.jsonl")
    (line,) = records(tmp_path)[f"{named}.jsonl"]
    assert line == {
        "digest": named,
        "run": 0,
        "cap": 256,
        "answer": {"witnessed": {"a1": 2, "b2": None}},
        "opening": None,
        "raw": REPLY,
        "usage": {"output_tokens": 7, "input_tokens": 40},
        "served": "fake",
    }


def test_the_call_carries_the_line_its_prompt_schema_and_cap(tmp_path):
    maker = Maker()
    asked(tmp_path, maker)
    assert maker.calls == [(LINE, PROMPT, SCHEMA, 256)]


@pytest.mark.parametrize(
    "change",
    [
        lambda q: q.update(run=1),  # a repeat is a run of its own
        lambda q: q.update(prompt=q["prompt"] + " "),
        lambda q: q["maker"].update(reasoning="medium"),
        lambda q: q["schema"]["properties"]["witnessed"].update(description="the lines"),
    ],
)
def test_any_change_to_what_is_asked_is_another_question(tmp_path, change):
    maker = Maker()
    asked(tmp_path, maker)
    changed = copy.deepcopy(QUESTION)
    change(changed)
    assert not asked(tmp_path, maker, changed).kept and len(maker.calls) == 2
    assert len(records(tmp_path)) == 2


def test_another_cap_is_another_question(tmp_path):
    maker = Maker()
    asked(tmp_path, maker)
    assert not asked(tmp_path, maker, budget=Budget(1, 300)).kept and len(maker.calls) == 2


def test_a_kept_opening_is_read_again_until_asked_again(tmp_path):
    maker = Maker(replies=["not json", REPLY])
    with pytest.warns(OpeningWarning, match="came back as an opening, 'the answer is not JSON'"):
        first = asked(tmp_path, maker)
    assert first.answer is None and first.opening == "the answer is not JSON"
    with pytest.warns(OpeningWarning, match="the question's kept answer is an opening"):
        kept = asked(tmp_path, maker)
    assert kept.kept and kept.opening == first.opening and len(maker.calls) == 1
    again = asked(tmp_path, maker, again=True)
    assert not again.kept and again.answer is not None and len(maker.calls) == 2
    (lines,) = records(tmp_path).values()
    assert [line["opening"] for line in lines] == ["the answer is not JSON", None]
    assert asked(tmp_path, maker, again=True).kept and len(maker.calls) == 2  # answered: stays


def test_a_kept_answer_needs_neither_the_maker_nor_the_withhold_set(tmp_path):
    asked(tmp_path)
    held = read_withhold(json.dumps({"always": {"names": ["cache"]}}))
    kept = asked(tmp_path, maker=object(), budget=Budget(1, 256, 0), withhold=held)
    assert kept.kept and kept.answer is not None


# the answer, read strictly


@pytest.mark.parametrize(
    "reply, opening",
    [
        ("not json", "the answer is not JSON"),
        ('{"witnessed": {"a1": NaN, "b2": null}}', "the answer is not JSON"),
        ("[" * 100_000, "the answer is not JSON"),
        ('{"witnessed": {"a1": 2, "a1": 1, "b2": null}}', "the answer names key 'a1' twice"),
        ('{"witnessed": {"a1": 3, "b2": null}}', "the answer at '/witnessed/a1' fits none of"),
        ('{"witnessed": {"a1": true, "b2": null}}', "the answer at '/witnessed/a1' fits none of"),
        ('{"witnessed": {"a1": 2}}', "the answer at '/witnessed' leaves out 'b2'"),
        ('{"witnessed": {"a1": 2, "b2": 1, "c3": 1}}', "the answer at '/witnessed' names 'c3'"),
        ('{"witnessed": []}', "the answer at '/witnessed' is a list, which its schema"),
        ("[]", "the answer at '/' is a list"),
    ],
)
def test_an_answer_that_does_not_fit_is_an_opening(tmp_path, reply, opening):
    with pytest.warns(OpeningWarning):
        result = asked(tmp_path, Maker(replies=[reply]))
    assert result.answer is None and result.opening.startswith(opening)
    (lines,) = records(tmp_path).values()
    assert lines[0]["answer"] is None and lines[0]["raw"] == reply[:2000]


ITEMS = {
    "type": "object",
    "properties": {
        "tasks": {
            "type": "array",
            "items": {"type": ["array", "object"]},
            "minItems": 1,
            "maxItems": 2,
            "uniqueItems": True,
        },
        "kind": {"enum": ["a", 1, False, None]},
        "count": {"type": "integer"},
        "free": {"type": "object"},
    },
}


@pytest.mark.parametrize(
    "value, opening",
    [
        ({"tasks": [[1], [1, 2]]}, None),
        ({"tasks": [{"a": 1}, {"b": 1}]}, None),
        ({"tasks": [{"a": 1}, {"a": 2}]}, None),
        ({"tasks": [[1], {"a": 1}]}, None),
        ({"tasks": [[1, 2], [1, 3]]}, None),
        ({"free": {"anything": [1, {"x": None}]}, "other": 1}, None),  # no false: more allowed
        ({"tasks": []}, "holds fewer items than its schema allows"),
        ({"tasks": [[1], [2], [3]]}, "holds more items than its schema allows"),
        ({"tasks": [[1], [1]]}, "holds an item twice"),
        ({"tasks": [{"a": 1}, {"a": 1}]}, "holds an item twice"),
        ({"tasks": ["x"]}, "the answer at '/tasks/0' is text"),
        ({"kind": 0}, "the answer at '/kind' is not one of the values"),
        ({"kind": True}, "the answer at '/kind' is not one of the values"),
        ({"kind": None}, None),
        ({"count": 2.0}, "the answer at '/count' is a number with a fraction"),
        ({"count": "2"}, "the answer at '/count' is text"),
    ],
)
def test_each_keyword_is_read_as_json_reads_it(value, opening):
    check_schema(ITEMS)
    read, said = read_answer(json.dumps(value), ITEMS)
    assert said is None if opening is None else said.endswith(opening) or opening in said
    assert (read == value) if opening is None else read is None


def test_a_pointer_escapes_a_names_tilde_and_slash():
    schema = {
        "type": "object",
        "properties": {"a/b~c": {"type": "integer"}},
        "additionalProperties": False,
    }
    check_schema(schema)
    assert read_answer('{"a/b~c": "x"}', schema)[1].startswith("the answer at '/a~1b~0c'")


# the question and its schema, refused before any call


@pytest.mark.parametrize(
    "question, said",
    [
        ([], "a question is a JSON object"),
        ({**QUESTION, "note": 1}, "a question holds no 'note'"),
        ({"maker": LINE, "prompt": PROMPT}, "the question leaves out 'schema'"),
        ({**QUESTION, "maker": "unified"}, "the question's maker is a battery line"),
        ({**QUESTION, "maker": {"model": "x"}}, "the question's maker is a battery line"),
        ({**QUESTION, "prompt": "  "}, "the question's prompt is text"),
        ({**QUESTION, "prompt": 3}, "the question's prompt is text"),
        ({**QUESTION, "run": -1}, "the question's run is a whole number from 0"),
        ({**QUESTION, "run": True}, "the question's run is a whole number from 0"),
        ({**QUESTION, "run": 1.5}, "the question's run is a whole number from 0"),
    ],
)
def test_a_question_of_another_shape_is_refused(tmp_path, question, said):
    maker = Maker()
    with pytest.raises(UsageError, match=said):
        asked(tmp_path, maker, question)
    assert maker.calls == [] and records(tmp_path) == {}


def nest(inner):
    return {"type": "object", "properties": {"x": inner}}


DEEP = {"type": "object"}
for _ in range(40):
    DEEP = nest(DEEP)


@pytest.mark.parametrize(
    "schema, said",
    [
        ([], "the question's schema at '/' is not an object"),
        ({"type": "array"}, "does not describe an object at its root"),
        ({"type": ["object", "null"]}, "does not describe an object at its root"),
        ({"enum": ["a"]}, "does not describe an object at its root"),
        ({"type": "object", "pattern": "x"}, "uses 'pattern' at '/', which answer does not check"),
        ({"type": "object", "title": 3}, "gives 'title' at '/' as other than text"),
        ({"anyOf": [{"type": "object"}]}, "gives anyOf at '/' as other than choices alone"),
        (nest({"anyOf": []}), "gives anyOf at '/x' as other than choices alone"),
        (nest({"anyOf": {}}), "gives anyOf at '/x' as other than choices alone"),
        (nest({"anyOf": [{"type": "null"}], "type": "null"}), "as other than choices alone"),
        (nest({"anyOf": [{"type": "number"}]}), "gives type at '/x' as other than the types"),
        (nest({}), "gives no type or enum at '/x'"),
        (nest({"type": []}), "gives type at '/x' as other than the types"),
        (nest({"type": ["string", "string"]}), "gives type at '/x' as other than the types"),
        (nest({"type": 3}), "gives type at '/x' as other than the types"),
        (nest({"enum": "a"}), "gives enum at '/x' as other than distinct values"),
        (nest({"enum": []}), "gives enum at '/x' as other than distinct values"),
        (nest({"enum": [[1]]}), "gives enum at '/x' as other than distinct values"),
        (nest({"enum": [1.5]}), "gives enum at '/x' as other than distinct values"),
        (nest({"enum": ["a", "a"]}), "gives enum at '/x' as other than distinct values"),
        (
            nest({"type": "string", "properties": {}}),
            "gives 'properties' at '/x', where no 'object'",
        ),
        (nest({"type": "string", "items": {}}), "gives 'items' at '/x', where no 'array'"),
        ({"type": "object", "properties": []}, "gives properties at '/' as other than an object"),
        ({"type": "object", "required": "x"}, "gives required at '/' as other than property names"),
        (
            {"type": "object", "required": ["x"]},
            "gives required at '/' as other than property names",
        ),
        (
            {"type": "object", "properties": {"x": {"type": "null"}}, "required": ["x", "x"]},
            "gives required at '/' as other than property names",
        ),
        ({"type": "object", "additionalProperties": True}, "gives additionalProperties at '/'"),
        ({"type": "object", "additionalProperties": {}}, "gives additionalProperties at '/'"),
        (
            nest({"type": "array", "items": []}),
            "the question's schema at '/x/\\*' is not an object",
        ),
        (nest({"type": "array", "minItems": -1}), "gives 'minItems' at '/x' as other than a count"),
        (
            nest({"type": "array", "maxItems": True}),
            "gives 'maxItems' at '/x' as other than a count",
        ),
        (
            nest({"type": "array", "maxItems": "2"}),
            "gives 'maxItems' at '/x' as other than a count",
        ),
        (nest({"type": "array", "minItems": 3, "maxItems": 2}), "gives minItems above maxItems"),
        (nest({"type": "array", "uniqueItems": 1}), "gives uniqueItems at '/x' as other than true"),
        (DEEP, "nests deeper than 32"),
    ],
)
def test_a_schema_the_check_cannot_hold_is_refused_before_any_call(tmp_path, schema, said):
    maker = Maker()
    with pytest.raises(UsageError, match=said):
        asked(tmp_path, maker, {**QUESTION, "schema": schema})
    assert maker.calls == [] and records(tmp_path) == {}


def test_the_notes_and_an_enum_alone_are_read():
    check_schema(
        {
            "type": "object",
            "title": "points",
            "description": "a line or null for each id",
            "properties": {"x": {"enum": ["a", None], "description": "one"}},
        }
    )
    assert read_question(QUESTION)["run"] == 0


def test_a_missing_folder_is_refused(tmp_path):
    with pytest.raises(FileNotFoundError, match="does not exist"):
        asked(tmp_path / "none")


# the call, refused or failed


def test_a_token_budget_below_the_cap_is_refused_before_any_call(tmp_path):
    maker = Maker()
    with pytest.raises(UsageError, match=r"the token budget \(100\) is spent"):
        asked(tmp_path, maker, budget=Budget(1, 256, 100))
    assert maker.calls == []


def test_a_unified_line_is_asked_through_the_router_maker(tmp_path, monkeypatch):
    monkeypatch.setattr(crossing, "UnifiedMaker", Maker)
    result = answer(copy.deepcopy(QUESTION), Budget(1, 256), runs=tmp_path)
    assert result.answer is not None


def test_a_line_of_another_kind_needs_a_maker(tmp_path):
    question = {**QUESTION, "maker": {**LINE, "kind": "egemma"}}
    with pytest.raises(BatteryError, match="battery kind 'egemma' cannot be asked"):
        answer(question, Budget(1, 256), runs=tmp_path)


def test_a_maker_with_no_answer_is_refused(tmp_path):
    class Writer:
        name = "writer"

        def make(self, line, text, cap):
            return Made("text")

    with pytest.raises(BatteryError, match="maker 'writer' cannot answer to a schema"):
        asked(tmp_path, Writer())


def test_a_maker_refusing_the_line_is_a_battery_error(tmp_path):
    class Picky(Maker):
        def check(self, line):
            raise ValueError("no such model")

    with pytest.raises(BatteryError, match="maker 'fake' cannot ask about this question"):
        asked(tmp_path, Picky())


@pytest.mark.parametrize(
    "held, where",
    [
        ({"always": {"names": ["gpt-6-luna"]}}, "the maker line"),
        ({"always": {"names": ["reloads"]}}, "the prompt"),
        ({"always": {"names": ["witnessed"]}}, "the schema"),
        ({"training": {"lines": [line_sha256("2 The page reloads.")]}}, "the prompt"),
    ],
)
def test_withheld_text_is_refused_before_any_call(tmp_path, held, where):
    maker = Maker(trains=True)
    with pytest.raises(UsageError, match=f"the question would send withheld text, .*, in {where}"):
        asked(tmp_path, maker, withhold=read_withhold(json.dumps(held)))
    assert maker.calls == [] and records(tmp_path) == {}


def test_the_training_part_is_read_only_when_the_maker_may_train(tmp_path):
    held = read_withhold(json.dumps({"training": {"lines": [line_sha256("2 The page reloads.")]}}))
    assert asked(tmp_path, Maker(trains=False), withhold=held).answer is not None

    class Silent(Maker):
        trains = None  # says nothing: taken to train

    with pytest.raises(UsageError, match="its maker may train"):
        asked(tmp_path, Silent(replies=[REPLY]), {**QUESTION, "run": 1}, withhold=held)


def test_a_maker_that_stops_keeps_nothing(tmp_path):
    class Halting(Maker):
        def answer(self, line, text, schema, cap):
            raise StopRun("the harness is down")

    with pytest.warns(StoppedWarning, match="asking stopped before an answer"):
        result = asked(tmp_path, Halting())
    assert result.stopped == "the maker stopped the question ('the harness is down')"
    assert (result.answer, result.opening) == (None, None) and records(tmp_path) == {}


def test_a_report_past_the_cap_is_kept_and_said(tmp_path):
    with pytest.warns(StoppedWarning, match="reported 999 output tokens for a call capped at 256"):
        result = asked(tmp_path, Maker(spends=999))
    assert result.answer is not None and result.stopped.startswith("the maker reported 999")


def test_a_makers_opening_is_kept_as_its_opening(tmp_path):
    down = Made(None, opening="the call ended failed", usage={"output_tokens": 0})
    with pytest.warns(OpeningWarning, match="the call ended failed"):
        result = asked(tmp_path, Maker(replies=[down]))
    assert result.opening == "the call ended failed" and result.usage == {"output_tokens": 0}


# a kept record, held to its question


@pytest.mark.parametrize(
    "content, said",
    [
        (b"\xff\n", "is not a question's record at line 1"),
        (b"not json\n", "is not a question's record at line 1"),
        (b'{"digest": "x"}\n', "is not a question's record at line 1"),
        (None, "holds another question at line 1"),
    ],
)
def test_a_record_that_is_not_its_questions_is_refused(tmp_path, content, said):
    asked(tmp_path)
    (path,) = tmp_path.glob("*.jsonl")
    if content is None:
        line = json.loads(path.read_text(encoding="utf-8"))
        content = (json.dumps(line | {"digest": "0" * 64}) + "\n").encode()
    path.write_bytes(content)
    with pytest.raises(RecordsError, match=said):
        asked(tmp_path)


@pytest.mark.parametrize(
    "change",
    [
        {"opening": 3},
        {"usage": []},
        {"answer": {"witnessed": {"a1": 9, "b2": None}}},
        {"opening": "the call failed"},  # an opening that kept an answer
    ],
)
def test_a_record_changed_after_it_was_written_is_refused(tmp_path, change):
    asked(tmp_path)
    (path,) = tmp_path.glob("*.jsonl")
    line = json.loads(path.read_text(encoding="utf-8"))
    path.write_text(json.dumps(line | change) + "\n", encoding="utf-8")
    with pytest.raises(RecordsError):
        asked(tmp_path)


def test_a_folder_where_a_record_would_be_is_refused(tmp_path):
    named = digest({**QUESTION, "run": 0, "cap": 256})
    (tmp_path / f"{named}.jsonl").mkdir()
    with pytest.raises(RecordsError, match="is not a plain file"):
        asked(tmp_path)


def test_a_link_where_a_record_would_be_is_refused(tmp_path):
    named = digest({**QUESTION, "run": 0, "cap": 256})
    target = tmp_path / "elsewhere.txt"
    target.write_text("", encoding="utf-8")
    try:
        os.symlink(target, tmp_path / f"{named}.jsonl")
    except OSError:  # no links on this system without privilege
        pytest.skip("symbolic links need privilege here")
    with pytest.raises(RecordsError, match="is not a plain file"):
        asked(tmp_path)


# the command line


@pytest.fixture
def question(tmp_path, monkeypatch):
    monkeypatch.setattr(crossing, "UnifiedMaker", Maker)
    path = tmp_path / "question.json"
    path.write_text(json.dumps(QUESTION), encoding="utf-8")
    runs = tmp_path / "runs"
    runs.mkdir()
    return path, runs


def command(path, runs, *more):
    return main(["answer", str(path), "--runs", str(runs), "--calls", "1", *more])


def test_the_command_prints_the_answer_and_says_where_it_is_kept(question, capsys):
    path, runs = question
    assert command(path, runs) == 0
    captured = capsys.readouterr()
    assert json.loads(captured.out) == {"witnessed": {"a1": 2, "b2": None}}
    assert captured.err.startswith("kept in ") and str(runs) in captured.err
    assert command(path, runs) == 0
    assert capsys.readouterr().err.startswith("read with no call from ")


def test_the_command_prints_its_result_as_json(question, capsys):
    path, runs = question
    assert command(path, runs, "--output-tokens", "300", "--json") == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["digest"] == digest({**QUESTION, "run": 0, "cap": 300})
    assert (payload["kept"], payload["exit"], payload["warnings"]) == (False, 0, [])
    assert payload["usage"] == {"output_tokens": 7, "input_tokens": 40}


def test_an_opening_exits_1_and_says_how_to_ask_again(question, monkeypatch, capsys):
    class Down(Maker):
        def __init__(self):
            super().__init__(replies=["{}"])

    monkeypatch.setattr(crossing, "UnifiedMaker", Down)
    path, runs = question
    assert command(path, runs) == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "OpeningWarning: the question came back as an opening" in captured.err
    assert "the opening is kept; --again asks the question again" in captured.err
    assert command(path, runs, "--json") == 1
    payload = json.loads(capsys.readouterr().out)
    assert payload["kept"] and payload["warnings"][0]["type"] == "OpeningWarning"


def test_a_stop_exits_3_and_says_nothing_was_kept(question, monkeypatch, capsys):
    class Halting(Maker):
        def answer(self, line, text, schema, cap):
            raise StopRun("the harness is down")

    monkeypatch.setattr(crossing, "UnifiedMaker", Halting)
    path, runs = question
    assert command(path, runs) == 3
    captured = capsys.readouterr()
    assert (
        captured.out == "" and "nothing was kept; ask again once the maker answers" in captured.err
    )


def test_a_report_past_the_cap_exits_3_and_keeps_the_answer(question, monkeypatch, capsys):
    class Spender(Maker):
        def __init__(self):
            super().__init__(spends=999)

    monkeypatch.setattr(crossing, "UnifiedMaker", Spender)
    path, runs = question
    assert command(path, runs) == 3
    captured = capsys.readouterr()
    assert json.loads(captured.out)["witnessed"]["a1"] == 2
    assert "StoppedWarning" in captured.err and "nothing was kept" not in captured.err


def test_the_command_refuses_a_key_named_twice_in_the_question(question, capsys):
    path, runs = question
    text = json.dumps(QUESTION).replace('"prompt":', '"run": 0, "run": 1, "prompt":')
    path.write_text(text, encoding="utf-8")
    assert command(path, runs) == 2
    assert "names key 'run' twice" in capsys.readouterr().err


def test_the_command_asks_through_a_maker_it_names(question, capsys):
    path, runs = question
    assert command(path, runs, "--maker", "tests.test_answer:Maker") == 0
    assert json.loads(capsys.readouterr().out)["witnessed"]["b2"] is None


def test_another_codes_warning_is_shown_as_python_shows_it(question, monkeypatch, capsys):
    class Noisy(Maker):
        def answer(self, line, text, schema, cap):
            warnings.warn("a library's own warning", UserWarning, stacklevel=1)
            return super().answer(line, text, schema, cap)

    monkeypatch.setattr(crossing, "UnifiedMaker", Noisy)
    path, runs = question
    with pytest.warns(UserWarning, match="^a library's own warning$"):
        assert command(path, runs) == 0
    assert json.loads(capsys.readouterr().out)["witnessed"]["a1"] == 2


def test_the_command_refuses_a_missing_runs_folder(question, capsys):
    path, runs = question
    assert command(path, runs / "none") == 7
    assert "make it, or choose another --runs" in capsys.readouterr().err
