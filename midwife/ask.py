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

import warnings
from collections import Counter
from collections.abc import Callable, Iterable
from dataclasses import asdict, dataclass, field
from typing import Any

from .errors import BatteryError, OpeningWarning, StoppedWarning, StopRun, UsageError
from .frame import Frame, digest
from .interventions import plan, prompt
from .pipeline import judge, summed_usage
from .types import Budget, Record
from .verdict import check_records
from .withhold import Withhold, refuse_withheld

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
    expected and were not asked; and why it stopped, if it stopped short."""

    answers: list[Answer]
    expected: list[str]
    planned: int
    stopped: str | None = None

    @property
    def usage(self) -> dict[str, int]:
        """Each count the calls reported, summed by name, as `run` sums them."""
        return summed_usage(answer.as_dict() for answer in self.answers)


def _misses(frame: Frame, records: Iterable[Record | dict[str, Any]]) -> list[str]:
    # the inputs whose baseline did not read a label the frame names for it
    # under expected, in the frame's input order: what ask asks about, a call
    # each; an input the frame names no expected labels for is no miss
    kept = _checked(frame, records)
    return [f.input for f in judge(frame, kept) if f.expected is not None and not f.expected["met"]]


def ask(
    frame: Frame,
    records: Iterable[Record | dict[str, Any]],
    budget: Budget,
    *,
    maker: Any = None,
    withhold: Withhold | None = None,
    on_answer: Callable[[Answer], None] = lambda answer: None,
) -> AskResult:
    """Ask the frame's own model about each input whose baseline missed its
    expected labels, once each, and hand each answer on as it exists.

    `maker` makes the call, a crossing maker (`make(line, text, cap)`); by
    default the unified router's, for a frame whose battery is unified, under
    the battery's own line. A frame with no `expected` is refused, and so are
    records another frame made; every input read as expected asks nothing.
    Before any call: a budget that cannot cover every question is refused,
    and with `withhold` a frame whose text the set withholds (its training
    part only when the maker says its calls may train). A maker that fails
    gives an opening, never a guessed answer; one that reports more output
    than the cap stops the asking after its call. Openings and a stop are
    raised as warnings, as `run` raises them."""
    if not frame.expected:
        raise UsageError(
            f"frame {frame.name!r} names no expected answer",
            "ask asks about the inputs whose baseline missed theirs; "
            "name them under expected in a new frame, and run it",
        )
    kept = _checked(frame, records)
    findings = judge(frame, kept)
    missed = [f for f in findings if f.expected is not None and not f.expected["met"]]
    met = [f.input for f in findings if f.expected is not None and f.expected["met"]]
    many, most = len(missed), budget.calls
    if missed and most < many:
        raise UsageError(
            f"asking needs {many} calls and the budget allows {most}",
            "allow one call for each input that missed its expected answer, or --calls auto",
        )
    if not missed:
        return AskResult([], met, 0)
    maker, line = _maker(frame, maker)
    if withhold is not None:
        says = getattr(maker, "trains", None)
        training = True if not callable(says) else says(line) is not False
        refuse_withheld(frame, withhold, training=training)
    baseline = next(trial for trial in plan(frame) if trial.id == "baseline")
    inputs = {x["id"]: x for x in frame.inputs}
    answers: list[Answer] = []
    spent, stopped = 0, None
    for finding in missed:
        if budget.tokens is not None and spent + budget.output_tokens_per_call > budget.tokens:
            stopped = "the token budget cannot cover another answer"
            break
        label = finding.levels.get("baseline")
        question = UNAGREED if label is None else ASKED.format(label=label)
        text = f"{prompt(frame, baseline, inputs[finding.input])}\n\n---\n\n{question}"
        made = _made(maker, line, text, budget.output_tokens_per_call)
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
        answers.append(answer)
        on_answer(answer)
        output = answer.usage.get("output_tokens", budget.output_tokens_per_call)
        spent += output
        if output > budget.output_tokens_per_call:
            stopped = (
                f"the maker reported {output} output tokens for a call capped at "
                f"{budget.output_tokens_per_call}"
            )
            break
    result = AskResult(answers, met, len(missed), stopped)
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


def _maker(frame: Frame, maker: Any) -> tuple[Any, dict[str, Any]]:
    # the maker and the line it is sent: the frame's battery line, with what
    # a maker of its kind reads and the question's instruction
    from .batteries.crossing import MAKER_KEYS, UnifiedMaker

    battery = frame.battery
    if maker is None:
        if battery.get("kind") != "unified":
            raise BatteryError(
                f"battery kind {battery.get('kind')!r} cannot be asked",
                "ask makes its calls through the unified router for a unified frame; "
                "for another kind, give midwife.ask.ask a maker in Python",
            )
        maker = UnifiedMaker()
    line = {key: value for key, value in battery.items() if key in MAKER_KEYS}
    line["instruction"] = INSTRUCTION.format(rules=frame.instruction)
    check = getattr(maker, "check", None)
    if callable(check):
        check(line)
    return maker, line


def _made(maker: Any, line: dict[str, Any], text: str, cap: int) -> dict[str, Any]:
    # one call: what was made, or an opening that says why nothing was; a
    # maker that fails is an opening, never an answer, as run keeps a battery's
    try:
        made = maker.make(line, text, cap)
    except StopRun:
        raise
    except Exception as error:  # noqa: BLE001 — the failure is what came back
        return {"opening": f"the maker failed ({type(error).__name__})"}
    text_made, opening = getattr(made, "text", None), getattr(made, "opening", None)
    if (text_made is None) == (opening is None) or not isinstance(text_made or opening, str):
        return {"opening": "the maker returned neither an answer nor an opening"}
    usage = getattr(made, "usage", {})
    if not isinstance(usage, dict) or not all(
        isinstance(k, str) and isinstance(v, int) and not isinstance(v, bool)
        for k, v in usage.items()
    ):
        usage = {}
    return {
        "text": text_made,
        "opening": opening,
        "raw": getattr(made, "raw", "") if isinstance(getattr(made, "raw", ""), str) else "",
        "usage": dict(usage),
        "served": getattr(made, "served", "")
        if isinstance(getattr(made, "served", ""), str)
        else "",
    }
