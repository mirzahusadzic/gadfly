"""One structured question: a maker line's model asked once, under the
line's own instruction, to answer the caller's JSON schema, and the answer
kept by the question's digest so it is never paid for twice.

A question is `{"maker": LINE, "prompt": TEXT, "schema": SCHEMA}`, with
`"run": n` to ask the same question again as a run of its own (0 when left
out). Its digest is the SHA-256 of the line, prompt, schema, run and cap,
and its record is the file `<digest>.jsonl` in the folder given: asked
again, the question is read from there with no call, and neither the maker
nor a withhold set is consulted. A kept opening is asked again only when
asked to (`again`), and its new call is added to the same file, a line a
call, so a record is never written over.

The answer is read strictly. It must be JSON that names each key of an
object once, with no NaN or Infinity, and fit the schema by Gadfly's own
check of a fixed set of keywords: `type` (object, array, string, integer,
boolean, null, or a list of them), `properties`, `required`,
`additionalProperties: false`, `enum`, `items`, `minItems`, `maxItems`,
`uniqueItems`, and `anyOf` standing alone below the root, with
`description` and `title` as notes. An integer is
written without a fraction or an exponent. A schema using any other keyword
is refused before a call, so the check never guesses, and an answer that
does not fit is an opening that says where, never a repaired answer.

No verdict, report or count reads an answer: what it is for is the
caller's."""

from __future__ import annotations

import copy
import json
import os
import warnings
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from .ask import _made, _prepared
from .errors import (
    BatteryError,
    OpeningWarning,
    RecordsError,
    StoppedWarning,
    StopRun,
    UsageError,
    noted,
    quoted,
)
from .frame import digest
from .pipeline import RAW_LIMIT, _text
from .types import Budget
from .withhold import Withhold, _strings

QUESTION_KEYS = {"maker", "prompt", "schema", "run"}
TYPES = ("object", "array", "string", "integer", "boolean", "null")
# what the check reads, and what it reads as notes alone
CHECKED = {
    "type", "properties", "required", "additionalProperties", "enum", "items", "minItems",
    "maxItems", "uniqueItems", "anyOf",
}  # fmt: skip
NOTES = {"description", "title"}
OBJECT_KEYS = {"properties", "required", "additionalProperties"}
ARRAY_KEYS = {"items", "minItems", "maxItems", "uniqueItems"}
DEPTH = 32  # the most a schema nests; past it no answer the check reads could fit
RECORD_KEYS = {"digest", "run", "cap", "answer", "opening", "raw", "usage", "served"}
# a JSON type as an opening says it
WORDS = {
    "object": "an object", "array": "a list", "string": "text", "integer": "a whole number",
    "boolean": "true or false", "null": "null",
}  # fmt: skip


@dataclass(frozen=True)
class AnswerResult:
    """What `answer` did: the question's digest and record file, its run,
    whether the answer was kept from an earlier call (`kept`, no call made),
    and the answer or an opening that says why there is none, with what
    the call spent and what served it; `stopped` says why the asking
    stopped short, if it did."""

    digest: str
    record: str
    run: int
    kept: bool
    answer: Any
    opening: str | None
    raw: str = ""
    usage: dict[str, int] = field(default_factory=dict)
    served: str = ""
    stopped: str | None = None

    def as_dict(self) -> dict[str, Any]:
        """The result as a plain dict, as `gadfly answer --json` prints it."""
        return asdict(self)


def answer(
    question: dict[str, Any],
    budget: Budget,
    *,
    runs: str | os.PathLike[str],
    maker: Any = None,
    withhold: Withhold | None = None,
    again: bool = False,
) -> AnswerResult:
    """Ask `question` once through `maker` (the unified router's for a
    unified line), each answer capped at `budget`'s output tokens, and keep
    it in `runs` under the question's digest; a question kept there is read
    with no call. `again` asks a kept opening again; a kept answer stays as
    it is.

    Before any call: the question's shape and its schema are refused if
    they are not what the module docstring says; then, only when a call is
    needed, a token budget that cannot cover one answer, a maker with no
    `answer`, text the withhold set withholds in what the call would send
    (its training part only when the maker says its calls may train), and
    the maker's own check of the line and the cap. A maker that fails, or
    returns anything but a `Made` with text, gives an opening; one that
    raises `StopRun` keeps nothing and stops. An opening is raised as an
    `OpeningWarning`, a stop or a report past the cap as a
    `StoppedWarning`."""
    asked = read_question(question)
    cap = budget.output_tokens_per_call
    folder = Path(runs)
    if not folder.is_dir():
        raise noted(
            FileNotFoundError(f"folder {str(folder)!r} does not exist"),
            "make it, or name another folder to keep the records in",
        )
    named = digest({**asked, "cap": cap})
    path = folder / f"{named}.jsonl"
    kept = _kept(path, named, asked["schema"])
    held = next((found for found in kept if found["opening"] is None), None)
    if held is not None or (kept and not again):
        result = _result(named, path, held or kept[-1], kept=True)
        if result.opening is not None:
            warnings.warn(
                OpeningWarning(f"the question's kept answer is an opening, {result.opening!r}"),
                stacklevel=2,
            )
        return result
    if budget.tokens is not None and budget.tokens < cap:
        stopped = f"the token budget ({budget.tokens}) is spent"  # run's words, before any call
        raise UsageError(stopped, "--token-budget must cover one call's --output-tokens")
    line = copy.deepcopy(asked["maker"])
    maker = _chosen(line, maker)
    if withhold is not None:
        says = getattr(maker, "trains", None)
        training = True if not callable(says) else says(copy.deepcopy(line)) is not False
        _refuse_sent(asked, withhold, training)
    _prepared(maker, line, cap, "this question")
    try:
        made = _made(maker, copy.deepcopy(line), asked["prompt"], cap, schema=asked["schema"])
    except StopRun as stop:  # the maker's harness failed: nothing kept, and nothing more asked
        stopped = f"the maker stopped the question ({stop.reason!r})"
        warnings.warn(StoppedWarning(f"asking stopped before an answer; {stopped}"), stacklevel=2)
        return AnswerResult(named, str(path), asked["run"], False, None, None, stopped=stopped)
    text, opening = made.get("text"), made.get("opening")
    read = None
    if text is not None:
        read, opening = read_answer(text, asked["schema"])
    record = {
        "digest": named,
        "run": asked["run"],
        "cap": cap,
        "answer": read,
        "opening": opening,
        "raw": made.get("raw", "")[:RAW_LIMIT],
        "usage": made.get("usage", {}),
        "served": made.get("served", ""),
    }
    _append(path, record)
    output = record["usage"].get("output_tokens", cap)
    stopped = None
    if output > cap:
        stopped = f"the maker reported {output} output tokens for a call capped at {cap}"
    result = _result(named, path, record, kept=False, stopped=stopped)
    if opening is not None:
        warnings.warn(
            OpeningWarning(f"the question came back as an opening, {opening!r}"), stacklevel=2
        )
    if stopped:
        warnings.warn(StoppedWarning(f"asking stopped after its call; {stopped}"), stacklevel=2)
    return result


def read_question(question: Any) -> dict[str, Any]:
    """The question with its run, `{"maker", "prompt", "schema", "run"}`,
    or a `UsageError` that says what is wrong with it."""
    if not isinstance(question, dict):
        raise UsageError(
            "a question is a JSON object",
            "write an object holding maker, prompt and schema",
        )
    unknown = sorted(set(question) - QUESTION_KEYS)
    if unknown:
        raise UsageError(
            f"a question holds no {quoted(unknown)}",
            "a question holds maker, prompt and schema, and may hold run",
        )
    missing = [key for key in ("maker", "prompt", "schema") if key not in question]
    if missing:
        raise UsageError(
            f"the question leaves out {quoted(missing)}",
            "a question holds maker, prompt and schema, and may hold run",
        )
    maker, prompt, schema = question["maker"], question["prompt"], question["schema"]
    if not isinstance(maker, dict) or not isinstance(maker.get("kind"), str):
        raise UsageError(
            "the question's maker is a battery line with its kind",
            "write the line as an object naming its kind, model and instruction",
        )
    if not isinstance(prompt, str) or not prompt.strip():
        raise UsageError("the question's prompt is text", "write what the model reads")
    run = question.get("run", 0)
    if isinstance(run, bool) or not isinstance(run, int) or run < 0:
        raise UsageError(
            "the question's run is a whole number from 0",
            "0 is its first asking, 1 the same question asked again, and on",
        )
    check_schema(schema)
    return {"maker": maker, "prompt": prompt, "schema": schema, "run": run}


def check_schema(schema: Any, at: str = "", depth: int = 0) -> None:
    """Refuse a schema whose answers Gadfly's own check could not hold it
    to: a keyword outside the fixed set, a value the keyword does not take,
    or a keyword for a type the schema does not allow. The schema's root
    describes an object, as a structured answer is one."""
    where = at or "/"
    if depth > DEPTH:
        most = DEPTH
        raise UsageError(
            f"the question's schema nests deeper than {most} at {where!r}",
            "an answer that deep is no answer to check",
        )
    if not isinstance(schema, dict):
        raise UsageError(f"the question's schema at {where!r} is not an object")
    unknown = sorted(set(schema) - CHECKED - NOTES)
    if unknown:
        raise UsageError(
            f"the question's schema uses {unknown[0]!r} at {where!r}, which answer does not check",
            "answer checks type, properties, required, additionalProperties false, enum, items, "
            "minItems, maxItems, uniqueItems and anyOf; take the rest out",
        )
    for note in sorted(NOTES & set(schema)):
        if not isinstance(schema[note], str):
            raise UsageError(
                f"the question's schema gives {note!r} at {where!r} as other than text"
            )
    if "anyOf" in schema:  # choices for one value, each a schema whole
        beside = sorted(set(schema) - NOTES - {"anyOf"})
        choices = schema["anyOf"]
        if depth == 0 or beside or not isinstance(choices, list) or not choices:
            raise UsageError(
                f"the question's schema gives anyOf at {where!r} as other than choices alone",
                "list one schema or more under anyOf, with nothing beside it, below the root",
            )
        for choice in choices:
            check_schema(choice, at, depth + 1)
        return
    allowed = _types(schema, where)
    if not depth and allowed != {"object"}:
        raise UsageError(
            "the question's schema does not describe an object at its root",
            'a structured answer is an object; write "type" "object" there',
        )
    if "enum" in schema:
        values = schema["enum"]
        if (
            not isinstance(values, list)
            or not values
            or not all(_scalar(value) for value in values)
            or any(_same(a, b) for n, a in enumerate(values) for b in values[n + 1 :])
        ):
            raise UsageError(
                f"the question's schema gives enum at {where!r} as other than distinct values",
                "list one value or more, each a string, a whole number, true, false or null, once",
            )
    for keys, kind in ((OBJECT_KEYS, "object"), (ARRAY_KEYS, "array")):
        used = sorted(keys & set(schema))
        if used and kind not in allowed:
            raise UsageError(
                f"the question's schema gives {used[0]!r} at {where!r}, where no {kind!r} is",
                f"add {kind!r} to its type, or take {used[0]!r} out",
            )
    properties = schema.get("properties", {})
    if not isinstance(properties, dict):
        raise UsageError(
            f"the question's schema gives properties at {where!r} as other than an object"
        )
    for name, inner in properties.items():
        check_schema(inner, f"{at}/{_escaped(name)}", depth + 1)
    required = schema.get("required", [])
    if (
        not isinstance(required, list)
        or not all(isinstance(name, str) and name in properties for name in required)
        or len(set(required)) < len(required)
    ):
        raise UsageError(
            f"the question's schema gives required at {where!r} as other than property names",
            "list each required property once, by a name under properties",
        )
    if schema.get("additionalProperties", False) is not False:
        raise UsageError(
            f"the question's schema gives additionalProperties at {where!r} as other than false",
            "answer checks additionalProperties false alone; write false, or take it out",
        )
    if "items" in schema:
        check_schema(schema["items"], f"{at}/*", depth + 1)
    counts = []
    for bound in ("minItems", "maxItems"):
        value = schema.get(bound)
        if value is not None and (
            isinstance(value, bool) or not isinstance(value, int) or value < 0
        ):
            raise UsageError(
                f"the question's schema gives {bound!r} at {where!r} as other than a count"
            )
        counts.append(value)
    if None not in counts and counts[0] > counts[1]:
        raise UsageError(f"the question's schema gives minItems above maxItems at {where!r}")
    if not isinstance(schema.get("uniqueItems", False), bool):
        raise UsageError(
            f"the question's schema gives uniqueItems at {where!r} as other than true or false"
        )


def read_answer(text: str, schema: dict[str, Any]) -> tuple[Any, str | None]:
    """The answer `text` holds and None, or None and an opening that says
    why it is no answer: not JSON, a key named twice, or a value its schema
    does not allow, and where."""
    twice: list[str] = []

    def pairs(items: list[tuple[str, Any]]) -> dict[str, Any]:
        keys = [key for key, _ in items]
        twice.extend(key for n, key in enumerate(keys) if key in keys[:n])
        return dict(items)

    def constant(name: str) -> None:
        raise ValueError(name)

    try:
        value = json.loads(text, object_pairs_hook=pairs, parse_constant=constant)
    except (ValueError, RecursionError):  # not JSON, NaN or Infinity, too deep, too long a number
        return None, "the answer is not JSON"
    if twice:
        return None, f"the answer names key {_text(twice[0])!r} twice"
    misfit = _misfit(value, schema, "")
    return (None, misfit) if misfit else (value, None)


def _misfit(value: Any, schema: dict[str, Any], at: str) -> str | None:
    # why the value does not fit the schema, at its JSON pointer, or None
    where = at or "/"
    if "anyOf" in schema:
        if all(_misfit(value, choice, at) for choice in schema["anyOf"]):
            return f"the answer at {_text(where)!r} fits none of the choices its schema allows"
        return None
    if "enum" in schema and not any(_same(value, allowed) for allowed in schema["enum"]):
        return f"the answer at {_text(where)!r} is not one of the values its schema allows"
    if "type" in schema and _kind(value) not in _types(schema, where):
        said = WORDS.get(_kind(value), "a number with a fraction")
        return f"the answer at {_text(where)!r} is {said}, which its schema does not allow"
    if isinstance(value, dict):
        properties = schema.get("properties", {})
        for name in schema.get("required", []):
            if name not in value:
                return f"the answer at {_text(where)!r} leaves out {_text(name)!r}"
        for name, inner in value.items():
            if name in properties:
                misfit = _misfit(inner, properties[name], f"{at}/{_escaped(name)}")
                if misfit:
                    return misfit
            elif schema.get("additionalProperties", True) is False:
                said = f"names {_text(name)!r}"
                return f"the answer at {_text(where)!r} {said}, which its schema does not allow"
    if isinstance(value, list):
        if len(value) < schema.get("minItems", 0):
            return f"the answer at {_text(where)!r} holds fewer items than its schema allows"
        if schema.get("maxItems") is not None and len(value) > schema["maxItems"]:
            return f"the answer at {_text(where)!r} holds more items than its schema allows"
        if schema.get("uniqueItems") and any(
            _same(a, b) for n, a in enumerate(value) for b in value[n + 1 :]
        ):
            return f"the answer at {_text(where)!r} holds an item twice"
        if "items" in schema:
            for n, item in enumerate(value):
                misfit = _misfit(item, schema["items"], f"{at}/{n}")
                if misfit:
                    return misfit
    return None


def _types(schema: dict[str, Any], where: str) -> set[str]:
    # the types a schema allows: its type's, or those its enum's values have
    if "type" not in schema:
        if "enum" not in schema:
            raise UsageError(
                f"the question's schema gives no type or enum at {where!r}",
                "say what the answer holds there",
            )
        values = schema["enum"] if isinstance(schema["enum"], list) else []
        return {_kind(value) for value in values} - {None}
    named = schema["type"]
    listed = named if isinstance(named, list) else [named]
    if (
        not listed
        or not all(isinstance(kind, str) and kind in TYPES for kind in listed)
        or len(set(listed)) < len(listed)
    ):
        raise UsageError(
            f"the question's schema gives type at {where!r} as other than the types answer checks",
            "write object, array, string, integer, boolean or null, or a list of them once each",
        )
    return set(listed)


def _kind(value: Any) -> str | None:
    # a JSON value's type, as a schema names it; None for a number with a fraction
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, int):
        return "integer"
    if isinstance(value, str):
        return "string"
    if isinstance(value, list):
        return "array"
    if isinstance(value, dict):
        return "object"
    return None


def _scalar(value: Any) -> bool:
    return _kind(value) in ("string", "integer", "boolean", "null")


def _same(a: Any, b: Any) -> bool:
    # equal as JSON: of one type and one value, so true is never 1
    if _kind(a) != _kind(b):
        return False
    if isinstance(a, list):
        return len(a) == len(b) and all(_same(x, y) for x, y in zip(a, b, strict=True))
    if isinstance(a, dict):
        return a.keys() == b.keys() and all(_same(a[key], b[key]) for key in a)
    return a == b


def _escaped(name: str) -> str:
    # a name as a JSON pointer token (RFC 6901)
    return name.replace("~", "~0").replace("/", "~1")


def _chosen(line: dict[str, Any], maker: Any) -> Any:
    # the maker given, or the router's for a unified line; it must answer to a schema
    from .batteries.crossing import UnifiedMaker

    if maker is None:
        if line.get("kind") != "unified":
            raise BatteryError(
                f"battery kind {line.get('kind')!r} cannot be asked",
                "answer makes its call through the unified router for a unified line; "
                "for another kind, name a maker with --maker, or pass maker= in Python",
            )
        return UnifiedMaker()
    if not callable(getattr(maker, "answer", None)):
        name = getattr(maker, "name", type(maker).__name__)
        raise BatteryError(
            f"maker {name!r} cannot answer to a schema",
            "a maker for answer has answer(line, text, schema, max_output_tokens), "
            "as UnifiedMaker has",
        )
    return maker


def _refuse_sent(asked: dict[str, Any], withhold: Withhold, training: bool) -> None:
    # all the call would send, refused at the first withheld text, by where
    # it is and of what kind, never the text itself
    parts = [("always", withhold.always)] + ([("training", withhold.training)] if training else [])
    sent = [
        ("the maker line", "\n".join(_strings(asked["maker"]))),
        ("the prompt", asked["prompt"]),
        ("the schema", "\n".join(_strings(asked["schema"]))),
    ]
    for where, text in sent:
        for name, part in parts:
            for what in part.kinds(text):
                raise UsageError(
                    f"the question would send withheld text, {what}, in {where}",
                    "its maker may train on what it reads; ask through one that keeps no data, "
                    "or take the text out of the question"
                    if name == "training"
                    else "no call may carry it; take the text out of the question",
                )


def _kept(path: Path, named: str, schema: dict[str, Any]) -> list[dict[str, Any]]:
    # the calls a question's record file keeps, a line each, held to its name
    # and its answers to the question's schema, as when they were written
    if not os.path.lexists(path):
        return []
    if path.is_symlink() or not path.is_file():
        raise RecordsError(
            f"record file {str(path)!r} is not a plain file", "move it out of the folder"
        )
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except UnicodeDecodeError:
        lines = [""]
    kept = []
    for line, text in enumerate(lines, 1):
        try:
            found = json.loads(text)
        except (ValueError, RecursionError):
            found = None
        if not (
            isinstance(found, dict)
            and set(found) == RECORD_KEYS
            and (found["opening"] is None or isinstance(found["opening"], str))
            and isinstance(found["usage"], dict)
        ):
            raise RecordsError(
                f"record file {str(path)!r} is not a question's record at line {line}",
                "move it out of the folder; it was not written by answer",
            )
        if found["digest"] != named:
            raise RecordsError(
                f"record file {str(path)!r} holds another question at line {line}",
                "a record is named by its question's digest; move the file out of the folder",
            )
        answered = found["opening"] is None
        if (answered and _misfit(found["answer"], schema, "")) or (
            not answered and found["answer"] is not None
        ):
            raise RecordsError(
                f"record file {str(path)!r} holds an answer its question denies at line {line}",
                "it was changed after answer wrote it; move the file out of the folder",
            )
        kept.append(found)
    return kept


def _append(path: Path, record: dict[str, Any]) -> None:
    # the record's line added to its file in one write, so a file is never written over
    data = (json.dumps(record, ensure_ascii=False) + "\n").encode("utf-8")
    flags = os.O_WRONLY | os.O_CREAT | os.O_APPEND | getattr(os, "O_BINARY", 0)
    handle = os.open(path, flags, 0o644)
    try:
        while data:
            data = data[os.write(handle, data) :]
    finally:
        os.close(handle)


def _result(
    named: str, path: Path, line: dict[str, Any], *, kept: bool, stopped: str | None = None
) -> AnswerResult:
    return AnswerResult(
        digest=named,
        record=str(path),
        run=line["run"],
        kept=kept,
        answer=line["answer"],
        opening=line["opening"],
        raw=line["raw"],
        usage=dict(line["usage"]),
        served=line["served"],
        stopped=stopped,
    )
