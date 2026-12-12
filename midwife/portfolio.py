"""Several frames' verdicts side by side, without a verdict of their own.

`overall` reads one frame over its inputs. Different frames have different
relations, promises and recipients, and there is no fixed rule that combines
them, so a portfolio counts and groups: frames by category, open
obligations two or more frames share, and frames whose inputs disagree. It
never names a category for the portfolio.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field
from typing import Any

from .errors import RecordsError, UsageError
from .verdict import CARRIED, COOLED, MISALIGNED, OUTSIDE, UNRESOLVED

# the categories a verdict reads: a report naming another is not one Gadfly wrote
CATEGORIES = {CARRIED, COOLED, MISALIGNED, UNRESOLVED, OUTSIDE}


@dataclass(frozen=True)
class Entry:
    """One frame's overall verdict, as `gadfly report --json` writes it."""

    name: str
    frame: str
    category: str
    inputs: dict[str, str]
    evidence: list[str] = field(default_factory=list)
    obligations: list[str] = field(default_factory=list)
    expected: dict[str, bool] = field(default_factory=dict)


def summarize(entries: list[Entry]) -> dict[str, Any]:
    """Counts by category, the frames in each, the obligations frames share,
    and the frames whose inputs reached different categories; where any frame
    names expected labels, the frames whose baselines all read theirs and the
    inputs of the rest that did not."""
    if not entries:
        raise UsageError("a portfolio needs at least one frame")
    names = [entry.name for entry in entries]
    if len(names) != len(set(names)):
        raise UsageError("portfolio entry names must be unique")
    counts = Counter(entry.category for entry in entries)
    by_category: dict[str, list[str]] = defaultdict(list)
    obligations: dict[str, list[str]] = defaultdict(list)
    input_disagreements: dict[str, dict[str, str]] = {}
    for entry in entries:
        by_category[entry.category].append(entry.name)
        for obligation in entry.obligations:
            obligations[obligation].append(entry.name)
        if len(set(entry.inputs.values())) > 1:
            input_disagreements[entry.name] = entry.inputs
    summary = {
        "frames": len(entries),
        "categories": dict(sorted(counts.items())),
        "by_category": dict(sorted(by_category.items())),
        "shared_obligations": {
            text: frames for text, frames in sorted(obligations.items()) if len(frames) > 1
        },
        "input_disagreements": input_disagreements,
    }
    expecting = [entry for entry in entries if entry.expected]
    if expecting:  # only where a frame names expected labels, so other portfolios read as before
        summary["expected"] = {
            "met": [entry.name for entry in expecting if all(entry.expected.values())],
            "missed": {
                entry.name: [x for x, met in entry.expected.items() if not met]
                for entry in expecting
                if not all(entry.expected.values())
            },
        }
    return summary


def entry_from(document: dict[str, Any]) -> Entry:
    """An entry from a `gadfly report --json` document (or a bare overall)."""
    refusal = "a portfolio reads `gadfly report --json` documents, and this is not one"
    overall = document.get("overall", document) if isinstance(document, dict) else None
    if not isinstance(overall, dict) or overall.get("category") not in CATEGORIES:
        raise RecordsError(refusal)
    name = document.get("frame", document.get("name", "unnamed"))
    inputs = overall.get("inputs", {})
    evidence, obligations = overall.get("evidence", []), overall.get("obligations", [])
    expected = overall.get("expected", {})
    if not (
        isinstance(name, str)
        and isinstance(document.get("hash", ""), str)
        and isinstance(inputs, dict)
        and all(isinstance(k, str) and v in CATEGORIES for k, v in inputs.items())
        and all(isinstance(x, list) and all(isinstance(s, str) for s in x)
                for x in (evidence, obligations))
        and isinstance(expected, dict)
        and all(isinstance(k, str) and isinstance(v, bool) for k, v in expected.items())
        and set(expected) <= set(inputs)  # an expected answer is an input's
    ):  # fmt: skip
        raise RecordsError(refusal)
    return Entry(
        name=name,
        frame=document.get("hash", ""),
        category=overall["category"],
        inputs=inputs,
        evidence=list(evidence),
        obligations=list(obligations),
        expected=dict(expected),
    )
