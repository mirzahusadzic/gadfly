"""Asking the reader: for each input whose baseline did not read a label its
frame names under `expected`, one fixed question to the frame's own model
about what it read. The answers are hints for whoever writes the next frame:
they are kept apart from the records, and no verdict, report or count reads
them, so no model judges anything.

A miss is asked through a maker of the frame's battery kind (the unified
router's, unless another is given), under the frame's own model, reasoning
and data policy, with the frame's reading instruction quoted as the rules the
input was read under. The question offers no choice between answers: it asks
which words decide the answer read, and what the lines would need where they
do not settle it. The calls are counted before any is made, a withhold set is
applied first, and the budget is never passed."""

from __future__ import annotations

import copy
import warnings
from collections import Counter
from collections.abc import Callable, Iterable
from dataclasses import asdict, dataclass, field, replace
from typing import Any

from .errors import (
    BatteryError,
    FrameError,
    GadflyError,
    OpeningWarning,
    RecordsError,
    StoppedWarning,
    StopRun,
    UsageError,
)
from .frame import Frame, digest
from .interventions import plan, prompt
from .pipeline import _text, judge, summed_usage
from .types import Budget, Record
from .verdict import check_records
from .withhold import Withhold, _shown, _strings, refuse_withheld

# the rules the input was read under, then what to answer; the frame's own
# instruction is quoted whole, so the reader is asked under its own rules
INSTRUCTION = (
    "You were given lines, then an input, parted by a line of dashes, and read them under "
    'these rules: "{rules}" Here are the same lines and input, then a question about what you '
    "answered, parted by another line of dashes. Answer the question in plain words, from the "
    "lines alone."
)
# what is asked of a baseline that read a label, and of one whose answers did not agree
ASKED = (
    "You answered {label}. Which words in the lines decide that answer? Quote them. If the "
    "lines do not settle it, say what fact or line they would need."
)
UNAGREED = (
    "Your answers to this were not the same each time. Which words in the lines decide it? "
    "Quote them. If the lines do not settle it, say what fact or line they would need."
)


@dataclass(frozen=True)
class Answer:
    """One miss asked about: the input, the label its baseline read (None
    where its calls did not agree), the labels it was expected to read, the
    question, the prompt's digest, and the answer or an opening that says why
    there is none, with what the call spent and what served it."""

    frame: str
    input: str
    label: str | None
    expected: list[str]
    question: str
    prompt: str
    answer: str | None
    opening: str | None
    raw: str = ""
    usage: dict[str, int] = field(default_factory=dict)
    served: str = ""

    def as_dict(self) -> dict[str, Any]:
        """The answer as a plain dict, as a caller keeps it (JSON Lines, say)."""
        return asdict(self)


@dataclass
class AskResult:
    """What `ask` did: the answers, in input order; the inputs that read as
    expected (`met`) and those whose baseline read no label at all
    (`unread`), neither asked; and why it stopped, if it stopped short."""

    answers: list[Answer]
    met: list[str]
    planned: int
    stopped: str | None = None
    unread: list[str] = field(default_factory=list)

    @property
    def usage(self) -> dict[str, int]:
        """Each count the calls reported, summed by name, as `run` sums them."""
        return summed_usage(answer.as_dict() for answer in self.answers)


def _sorted(frame: Frame, kept: list[dict[str, Any]]):
    # each input that missed, with the label its baseline is asked about (None
    # where its calls read two labels or more); the inputs that read as
    # expected; and those whose baseline read no label, so nothing to ask about
    asked, met, unread = [], [], []
    for finding in judge(frame, kept):
        if finding.expected is None:
            continue
        if finding.expected["met"]:
            met.append(finding.input)
            continue
        read = {
            r["observation"]
            for r in kept
            if r["input"] == finding.input and r["trial"] == "baseline" and r["observation"]
        }
        label = finding.levels.get("baseline")
        if label is None and len(read) == 1:
            label = next(iter(read))  # one label read, too few calls to agree
        if label is None and not read:
            unread.append(finding.input)
        else:
            asked.append((finding, label))
    return asked, met, unread


def _misses(frame: Frame, records: Iterable[Record | dict[str, Any]]) -> list[str]:
    # the inputs ask asks about, a call each, in the frame's input order
    return [f.input for f, _ in _sorted(frame, _checked(frame, records))[0]]


def ask(
    frame: Frame,
    records: Iterable[Record | dict[str, Any]],
    budget: Budget,
    *,
    maker: Any = None,
    withhold: Withhold | None = None,
    on_answer: Callable[[Answer], None] = lambda answer: None,
    on_start: Callable[[], None] = lambda: None,
) -> AskResult:
    """Ask the frame's own model about each input whose baseline missed its
    expected labels, once each, and hand each answer on as it exists.

    `maker` makes the call, a crossing maker (`make(line, text, cap)`); by
    default the unified router's, for a frame whose battery is unified. Its
    line is the frame's battery line without `output`, with the question's
    instruction, a copy for each call, so a maker refuses what it does not
    read (a `Function` maker gets its kind alone). A frame with no
    `expected` is refused, and so are records another frame made, or a
    baseline record whose prompt is not the baseline's; an input read as
    expected asks nothing, and nor does one whose baseline read no label. A
    baseline that read one label is asked about it; one whose calls read two
    or more, and did not agree, is asked the second question.

    Before any call, and before the maker sees the line: a budget that cannot
    cover every question, or a token budget that cannot cover one answer, is
    refused; with `withhold`, a frame whose text, or any question or
    instruction ask would send, the set withholds (its training part only
    when the maker says its calls may train); then the maker's own check of
    the line and the cap. `on_start` is called once all of that has passed,
    just before the first call. A maker that fails, or returns anything but a
    `Made` with text, gives an opening, never a guessed answer; each usage
    count is kept only if it is a whole number, not negative and not huge,
    and a call with no sound output count is charged the cap. One that
    reports more output than the cap, or raises `StopRun`, stops the asking.
    Openings and a stop are raised as warnings, as `run` raises them."""
    if not frame.expected:
        raise UsageError(
            f"frame {frame.name!r} names no expected answer",
            "ask asks about the inputs whose baseline missed theirs; "
            "name them under expected in a new frame, and run it",
        )
    kept = _checked(frame, records)
    missed, met, unread = _sorted(frame, kept)
    maker = _chosen(frame, maker)
    many, most, cap = len(missed), budget.calls, budget.output_tokens_per_call
    if missed and most < many:
        raise UsageError(
            f"asking needs {many} calls and the budget allows {most}",
            "allow one call for each input that missed its expected answer, or --calls auto",
        )
    if missed and budget.tokens is not None and budget.tokens < cap:
        stopped = f"the token budget ({budget.tokens}) is spent"  # run's words, before any call
        raise UsageError(stopped, "--token-budget must cover one call's --output-tokens")
    if not missed:
        return AskResult([], met, 0, unread=unread)
    baseline = next(trial for trial in plan(frame) if trial.id == "baseline")
    inputs = {x["id"]: x for x in frame.inputs}
    texts = {}
    for finding, label in missed:
        question = UNAGREED if label is None else ASKED.format(label=label)
        planned = prompt(frame, baseline, inputs[finding.input])
        for record in kept:
            if (record["input"], record["trial"]) == (finding.input, "baseline") and record[
                "prompt"
            ] != digest(planned):
                raise RecordsError("a kept record of trial 'baseline' was made from another prompt")
        texts[finding.input] = (question, f"{planned}\n\n---\n\n{question}")
    line = _line(frame, maker)
    instruction = INSTRUCTION.format(rules=frame.instruction)
    if withhold is not None:
        says = getattr(maker, "trains", None)
        training = True if not callable(says) else says(copy.deepcopy(line)) is not False
        refuse_withheld(frame, withhold, training=training)
        _refuse_sent(frame, withhold, training, instruction, line, texts)
    if not isinstance(maker, _function()):
        line["instruction"] = instruction
    _prepared(maker, line, cap)
    on_start()
    answers: list[Answer] = []
    spent, stopped = 0, None
    for finding, label in missed:
        if budget.tokens is not None and spent + cap > budget.tokens:
            stopped = "the token budget cannot cover another answer"
            break
        question, text = texts[finding.input]
        try:
            made = _made(maker, copy.deepcopy(line), text, cap)
        except StopRun as stop:  # the maker's harness failed: no answer, and no more asked
            stopped = f"the maker stopped the asking ({stop.reason!r})"
            break
        answer = Answer(
            frame=frame.hash,
            input=finding.input,
            label=label,
            expected=list(finding.expected["labels"]),
            question=question,
            prompt=digest(text),
            answer=made.get("text"),
            opening=made.get("opening"),
            raw=made.get("raw", ""),
            usage=made.get("usage", {}),
            served=made.get("served", ""),
        )
        output = answer.usage.get("output_tokens", cap)  # charged before anyone sees the answer
        answers.append(answer)
        on_answer(replace(answer, usage=dict(answer.usage)))
        spent += output
        if output > cap:
            stopped = f"the maker reported {output} output tokens for a call capped at {cap}"
            break
    result = AskResult(answers, met, len(missed), stopped, unread)
    openings = Counter(a.opening for a in answers if a.opening is not None)
    made = len(answers)
    if openings:
        reason, times = openings.most_common(1)[0]
        many, often = sum(openings.values()), "once" if times == 1 else f"({times} times)"
        warnings.warn(
            OpeningWarning(
                f"{many} of {made} questions came back as openings, most often {reason!r} {often}"
            ),
            stacklevel=2,
        )
    if stopped:
        many = len(missed)
        warnings.warn(
            StoppedWarning(f"asking stopped after {made} of {many} questions; {stopped}"),
            stacklevel=2,
        )
    return result


def _checked(frame: Frame, records: Iterable[Record | dict[str, Any]]) -> list[dict[str, Any]]:
    # the records as plain dicts, held to the frame that made them, as report holds them
    kept = [r.as_dict() if isinstance(r, Record) else r for r in records]
    check_records(frame, kept)
    return kept


def _function() -> type:
    from .batteries.crossing import Function

    return Function


def _chosen(frame: Frame, maker: Any) -> Any:
    # the maker given, or the router's for a unified frame; any other kind
    # needs one given, whatever the records hold
    from .batteries.crossing import UnifiedMaker

    if maker is not None:
        return maker
    if frame.battery.get("kind") != "unified":
        raise BatteryError(
            f"battery kind {frame.battery.get('kind')!r} cannot be asked",
            "ask makes its calls through the unified router for a unified frame; "
            "for another kind, name a maker with --maker, or pass maker= in Python",
        )
    return UnifiedMaker()


def _line(frame: Frame, maker: Any) -> dict[str, Any]:
    # the line a maker is sent: the frame's battery line without what only a
    # reader takes, or for a function its kind alone, as a function reads
    if isinstance(maker, _function()):
        return {"kind": frame.battery.get("kind")}
    return {key: copy.deepcopy(value) for key, value in frame.battery.items() if key != "output"}


def _refuse_sent(
    frame: Frame,
    withhold: Withhold,
    training: bool,
    instruction: str,
    line: dict[str, Any],
    texts: dict[str, tuple[str, str]],
) -> None:
    # the frame's own text is checked by refuse_withheld; what ask adds to it,
    # the instruction quoting the rules and each question with the label it
    # names, is checked as it will be sent, every one before the first call
    parts = [("always", withhold.always)] + ([("training", withhold.training)] if training else [])
    sent = [("the instruction the question carries", instruction)]
    sent.append(("the battery line", "\n".join(_strings(line))))
    sent += [(f"the question about input {_shown(withhold, x, f'input {at}')!r}", text)
             for at, (x, (_, text)) in enumerate(texts.items(), 1)]  # fmt: skip
    for where, text in sent:
        for name, part in parts:
            for kind in part.kinds(text):
                error = FrameError(f"asking would send withheld text, {kind}, in {where}")
                error.add_note(
                    "its maker may train on what it reads; ask with one that keeps no data, "
                    "or take the text out of the frame"
                    if name == "training"
                    else "no call may carry it; take the text out of the frame"
                )
                raise error


def _prepared(maker: Any, line: dict[str, Any], cap: int, what: str = "this frame") -> None:
    # the maker's own check of the line, then of the cap, before any call; a
    # maker's refusal of either is a BatteryError, as a battery's is
    from .batteries.unified import over_cap

    over = over_cap(line, cap)
    if over:
        raise BatteryError(over, "raise --output-tokens above the budget, or lower the budget")
    for hook in ("check", "check_cap"):
        method = getattr(maker, hook, None)
        if not callable(method):
            continue
        try:
            method(copy.deepcopy(line)) if hook == "check" else method(copy.deepcopy(line), cap)
        except GadflyError:
            raise  # a shipped maker's refusal, in Gadfly's own words
        except ValueError as error:  # a maker refuses with a ValueError, as a battery does
            name = getattr(maker, "name", type(maker).__name__)
            raise BatteryError(
                f"maker {name!r} cannot ask about {what}", f"it said {str(error)!r}"
            ) from None


HUGE = 2**63  # a count no call reports; past it a count is no count, and JSON can still hold it


def _sound(usage: Any) -> dict[str, int]:
    # each whole count, not negative and not huge, kept by its own name; any
    # other is dropped alone, so a call is charged its cap only where its
    # output count is not sound, as a crossing charges a side
    if not isinstance(usage, dict):
        return {}
    return {
        _text(k): v
        for k, v in usage.items()
        if isinstance(k, str) and isinstance(v, int) and not isinstance(v, bool) and 0 <= v < HUGE
    }


def _made(
    maker: Any, line: dict[str, Any], text: str, cap: int, schema: dict | None = None
) -> dict[str, Any]:
    # one call: what was made, or an opening that says why nothing was; a
    # maker that fails or returns what it should not is an opening, never an
    # answer, as run keeps a battery's; its sound counts are kept either way
    from .batteries.crossing import Made

    try:
        made = (
            maker.make(line, text, cap) if schema is None else maker.answer(line, text, schema, cap)
        )
        usage = _sound(getattr(made, "usage", None))
        if not isinstance(made, Made):
            return {
                "opening": "the maker returned neither an answer nor an opening",
                "usage": usage,
            }
        wrong = [
            name
            for name, ok in (
                ("text", made.text is None or (isinstance(made.text, str) and made.text.strip())),
                (
                    "opening",
                    made.opening is None
                    or (isinstance(made.opening, str) and made.opening.strip()),
                ),
                ("raw", isinstance(made.raw, str)),
                ("served", isinstance(made.served, str)),
            )
            if not ok
        ]
        if "text" in wrong or "opening" in wrong:
            return {
                "opening": "the maker returned neither an answer nor an opening",
                "usage": usage,
            }
        if wrong:
            return {
                "opening": f"the maker returned a malformed answer ({', '.join(wrong)})",
                "usage": usage,
            }
    except StopRun:
        raise
    except Exception as error:  # noqa: BLE001 — the failure is what came back
        return {"opening": f"the maker failed ({type(error).__name__})"}
    # text a file can hold: each lone surrogate becomes U+FFFD, as run keeps a record's
    return {
        "text": None if made.text is None else _text(made.text),
        "opening": None if made.opening is None else _text(made.opening),
        "raw": _text(made.raw),
        "usage": usage,
        "served": _text(made.served),
    }
