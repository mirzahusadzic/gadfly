import copy
import re
from pathlib import Path
from unittest.mock import patch

import pytest

from midwife.frame import FrameError, parse
from midwife.interventions import plan, prompt, rename


def test_a_frame_is_hashed_whole_and_any_coordinate_changes_it(raw):
    first = parse(raw).hash
    assert parse(raw).hash == first
    raw["grain"] = "one sentence"
    assert parse(raw).hash != first


@pytest.mark.parametrize(
    "change, message",
    [
        (lambda r: r.pop("promise"), "promise"),
        (lambda r: r.update(anchors=["r9"]), "the body has no span"),
        (lambda r: r.update(anchors=[]), "at least one anchor"),
        (lambda r: r["interventions"].pop("ablation"), "ablation"),
        (lambda r: r["interventions"].update(teleport=True), "unknown interventions"),
        (lambda r: r.update(allowed={"ablation": ["maybe"]}), "allowed lists one or more"),
        (lambda r: r.update(allowed={"ablation": "lower"}), "needs observe.order"),
        (lambda r: r.update(standing={"quorum": 3, "agree": 4}), "agree is between"),
        (lambda r: r["body"]["spans"].append(dict(r["body"]["spans"][0])), "share an id"),
        (lambda r: r["interventions"].update(bypass=["r9"]), "bypass names span"),
        (lambda r: r.update(inputs=[{"id": "x1"}]), "inputs are"),
        (lambda r: r["observe"].update(labels=["grant"]), "at least two labels"),
        # a frame that would run, spend its calls, and only then be refused
        (lambda r: r.update(inputs=[{"id": "x", "text": "a"}, {"id": "x", "text": "b"}]), "share"),
        (lambda r: r.update(inputs=[{"id": 1, "text": "a"}]), "inputs are"),
        # a declaration that would be read as something else, or not at all
        (lambda r: (r["standing"].update(stable=True), r["interventions"].pop("repeat")), "repeat"),
        (lambda r: r["standing"].update(stable="no"), "stable is true or false"),
        (lambda r: r["standing"].update(stabel=True), "standing says"),
        (lambda r: r.pop("baseline"), "baseline"),
        (lambda r: r.update(materialised=True), "unknown keys"),
        (lambda r: r.update(materialized="yes"), "materialized is true or false"),
        (lambda r: r.update(outsideScope=True), "outsideScope"),
        (lambda r: r["observe"].update(instruction=" "), "instruction"),
        # a wrong type is a FrameError, not a TypeError
        (lambda r: r.update(allowed={"ablation": [{"a": 1}]}), "allowed lists"),
        (lambda r: r.update(allowed={"ablation": []}), "allowed lists"),
        (lambda r: r["observe"].update(order=5), "observe.order orders"),
        (lambda r: r["allowed"].update(bypass=["maybe"]), "allowed lists one or more"),
        (lambda r: r["allowed"].update(sham=["grant"]), "allowed says"),
        (
            lambda r: (r["allowed"].update(bypass=["grant"]), r["interventions"].pop("bypass")),
            "allowed.bypass needs a bypass trial",
        ),
        # a trial that cannot change anything would clear its check unearned
        (lambda r: r["interventions"].update(presentation={"reciept": "slip"}), "renames nothing"),
        (lambda r: r["interventions"].update(presentation={"a": "x", "A": "y"}), "twice"),
        (lambda r: r["interventions"].update(bypass=["r2"]), "the ablation again"),
        (lambda r: r["interventions"].update(cumulative=["r2"]), "adds no span"),
        (lambda r: r["interventions"].update(control=["r2"]), "the ablation again"),
        (lambda r: r["interventions"].update(control=["r9"]), "control names span"),
        (lambda r: r["interventions"].update(sham={"draws": 1, "kinds": {}}), "sham is true"),
        (lambda r: r["interventions"].update(sham={"draws": 1, "kind": "note"}), "sham kind maps"),
        (lambda r: r["interventions"].update(sham={"draws": 1, "kind": None}), "sham kind maps"),
        (
            lambda r: r["interventions"].update(sham={"draws": 1, "kind": {"r9": "note"}}),
            "no anchor",
        ),
        (
            lambda r: r["interventions"].update(sham={"draws": 1, "kind": {"r2": "x"}}),
            "no span has",
        ),
        (
            lambda r: r["interventions"].update(sham={"draws": 1, "kind": {"r2": "rule"}}),
            "own kind",
        ),
        (lambda r: r.update(carriage="lenient"), "carriage is all-checks or listed"),
        (lambda r: r.update(scopeCheck={"owner": "o"}), "scopeCheck checks an outsideScope"),
        (
            lambda r: r.update(outsideScope="x", scopeCheck={"owner": "o", "statement": "s"}),
            "scopeCheck says who checked",
        ),
    ],
)
def test_a_frame_that_cannot_be_assessed_is_refused(raw, change, message):
    change(raw)
    with pytest.raises(FrameError, match=message):
        parse(raw)


def test_presentation_must_reach_every_input(raw):
    # "day" is only in x1's text; x2's presentation prompt would be its baseline's
    raw["interventions"]["presentation"] = {"day": "date"}
    raw["inputs"].append({"id": "x2", "text": "A customer asks for a refund."})
    with pytest.raises(FrameError, match="renames nothing input 'x2' reads"):
        parse(raw)


def test_the_plan_is_fixed_by_the_frame_alone(raw):
    frame = parse(raw)
    trials = plan(frame)
    assert [t.id for t in trials] == [
        "baseline",
        "repeat",
        "ablation",
        "sham-1",
        "sham-2",
        "presentation",
        "bypass",
    ]
    assert [t.id for t in plan(parse(raw))] == [t.id for t in trials]
    assert [t.removed for t in plan(parse(raw))] == [t.removed for t in trials]


def test_the_control_removes_what_it_names_last(raw):
    raw["interventions"]["control"] = ["r1", "r2", "r3", "r4"]
    *_, control = plan(parse(raw))
    assert control.id == "control" and control.removed == ("r1", "r2", "r3", "r4")
    assert control.text == "These rules decide every request."


def test_ablation_removes_the_anchors_and_nothing_else(raw):
    ablation = next(t for t in plan(parse(raw)) if t.id == "ablation")
    assert ablation.removed == ("r2",)
    assert "receipt" not in ablation.text and "30 days" in ablation.text


def test_shams_remove_as_much_of_the_same_kind_closest_in_length_and_never_twice(raw):
    shams = [t for t in plan(parse(raw)) if t.kind == "sham"]
    # r2 is 28 characters: r3 (30) is closest, then r4 (40); r1 (48) is left
    assert [t.removed for t in shams] == [("r3",), ("r4",)]
    raw["interventions"]["sham"] = {"draws": 4}
    assert [t.id for t in plan(parse(raw)) if t.kind == "sham"] == ["sham-1", "sham-2", "sham-3"]


def test_the_prompt_is_the_body_a_rule_and_the_input(raw):
    # the form the batteries page promises: the spans by line breaks, a rule
    # between blank lines, then the input, renamed under presentation
    frame = parse(raw)
    x = frame.inputs[0]
    for trial in plan(frame):
        asked = rename(x["text"], trial.renamed)
        body = "\n".join(span.text for span in trial.spans)
        assert prompt(frame, trial, x) == f"{body}\n\n---\n\n{asked}"
    page = (Path(__file__).parent.parent / "docs/batteries.md").read_text(encoding="utf-8")
    assert "<the trial's spans, one per line>\n\n---\n\n<the input>" in page


def test_a_sham_never_cuts_a_declared_fallback(raw):
    # a fallback is declared to carry the relation, so cutting it is no sham:
    # r3, the closest in length to the anchor r2, is declared one
    raw["interventions"]["cumulative"] = ["r3"]
    shams = [t for t in plan(parse(raw)) if t.kind == "sham"]
    assert [t.removed for t in shams] == [("r4",), ("r1",)]


def test_a_sham_that_cannot_be_matched_is_left_out(raw):
    for span in raw["body"]["spans"]:
        if span["id"] != "r2":
            span["kind"] = "note"
    assert not [t for t in plan(parse(raw)) if t.kind == "sham"]


def test_a_sham_draws_from_the_kind_the_frame_names_for_its_anchor(raw):
    # r2 alone of its kind gets no sham, so carried is out of reach; named,
    # its shams come from the rules, closest in length as before
    from midwife.verdict import CARRIED, unreachable

    next(span for span in raw["body"]["spans"] if span["id"] == "r2")["kind"] = "failure"
    raw.update(carriage="all-checks", materialized=True)
    frame = parse(raw)
    assert not [t for t in plan(frame) if t.kind == "sham"]
    assert unreachable(frame)[CARRIED][0].startswith("specificity (0 sham trial(s), 2 declared;")
    raw["interventions"]["sham"] = {"draws": 2, "kind": {"r2": "rule"}}
    frame = parse(raw)
    assert [t.removed for t in plan(frame) if t.kind == "sham"] == [("r3",), ("r4",)]
    assert CARRIED not in unreachable(frame)


def test_presentation_renames_whole_words_in_body_and_input(raw):
    frame = parse(raw)
    presentation = next(t for t in plan(frame) if t.id == "presentation")
    assert "proof of purchase" in presentation.text
    assert "proof of purchase" in prompt(frame, presentation, frame.inputs[0])
    assert rename("Receipts and a Receipt", (("receipt", "slip"),)) == "Receipts and a Slip"


def test_presentation_renames_each_word_once_and_the_longest_phrase_first():
    swap = (("cat", "dog"), ("dog", "cat"))
    assert rename("The cat chased the dog", swap) == "The dog chased the cat"
    assert rename("a then b", (("a", "b"), ("b", "c"))) == "b then c"
    longer = (("refund", "credit"), ("refund policy", "terms"))
    assert rename("the refund policy, a refund", longer) == "the terms, a credit"
    assert rename("RECEIPT, Receipt, receipt", (("receipt", "slip"),)) == "SLIP, Slip, slip"


@pytest.mark.parametrize("value", [float("nan"), float("inf"), {1, 2}, "\ud800", {1: "a"}])
def test_a_frame_is_plain_json_or_refused(raw, value):
    # NaN would be hashed and could not be read back by a strict JSON reader;
    # the rest escaped as TypeError or UnicodeEncodeError
    raw["baseline"] = {"pinned": value}
    with pytest.raises(FrameError, match="plain JSON"):
        parse(raw)


def test_a_number_too_long_to_write_is_refused(raw):
    # Python writes no integer past its digit limit, so none could be hashed
    raw["baseline"] = {"pinned": 10**5000}
    with pytest.raises(FrameError, match="plain JSON"):
        parse(raw)


class CountingRandom:
    """A seeded random source that counts its draws (and always ties)."""

    calls = 0

    def __init__(self, seed):
        self.seed = seed

    def random(self):
        type(self).calls += 1
        return 0.5


def draws_to_plan(raw, anchors):
    spans = [{"id": f"a{i}", "text": "anchor " + "x" * i, "kind": "rule"} for i in range(anchors)]
    free = range(4 * anchors)
    spans += [{"id": f"f{i}", "text": "free " + "y" * i, "kind": "rule"} for i in free]
    raw.update(body={"spans": spans}, anchors=[f"a{i}" for i in range(anchors)])
    raw["interventions"] = {"ablation": True, "sham": {"draws": 4}}
    raw["inputs"] = [{"id": "x", "text": "a request"}]
    CountingRandom.calls = 0
    with patch("midwife.interventions.random.Random", CountingRandom):
        assert len([t for t in plan(parse(raw)) if t.kind == "sham"]) == 4
    return CountingRandom.calls


def test_sham_draws_grow_with_the_spans_not_their_square(raw):
    small, large = draws_to_plan(copy.deepcopy(raw), 5), draws_to_plan(copy.deepcopy(raw), 10)
    assert large <= 2.5 * max(small, 1), (small, large)


def mapping_bytes_to_parse(raw, words):
    # a map that renames only the input still had to be rebuilt for every span
    raw["body"] = {
        "spans": [
            *[{"id": f"s{i}", "text": f"policy line {i}", "kind": "rule"} for i in range(words)],
            {"id": "anchor", "text": "the rule under test", "kind": "rule"},
        ]
    }
    raw["anchors"] = ["anchor"]
    mapping = {f"absent{i}": f"replacement{i}" for i in range(words)}
    raw["interventions"] = {"ablation": True, "presentation": mapping}
    raw["inputs"] = [{"id": "x", "text": " ".join(mapping)}]
    touched = [0]

    def counting(text, pairs):
        touched[0] += len(text) + sum(len(a) + len(b) for a, b in pairs)
        return rename(text, pairs)

    with patch("midwife.interventions.rename", counting):
        parse(raw)
    return touched[0]


def test_the_presentation_map_is_built_once_per_frame(raw):
    small = mapping_bytes_to_parse(copy.deepcopy(raw), 20)
    large = mapping_bytes_to_parse(copy.deepcopy(raw), 40)
    assert large <= 2.5 * max(small, 1), (small, large)


def test_placement_moves_one_span_after_another_and_nothing_else(raw):
    raw["interventions"]["placement"] = {"span": "r2", "after": "r4"}
    frame = parse(raw)
    trials = {t.id: t for t in plan(frame)}
    ids = [t.id for t in plan(frame)]
    assert ids.index("presentation") < ids.index("placement") < ids.index("bypass")
    assert [s.id for s in trials["placement"].spans] == ["r1", "r3", "r4", "r2", "r5"]
    assert sorted(trials["placement"].text.split("\n")) == sorted(
        trials["baseline"].text.split("\n")
    )
    assert trials["placement"].body_hash != trials["baseline"].body_hash


@pytest.mark.parametrize(
    "placement, message",
    [
        ({"span": "r2", "after": "r1"}, "leaves the order as it is"),  # r2 already follows r1
        ({"span": "r2", "after": "r2"}, "after another span"),
        ({"span": "r9", "after": "r1"}, "placement names span"),
        ({"span": "r2"}, "placement moves one span"),
    ],
)
def test_a_placement_that_cannot_move_anything_is_refused(raw, placement, message):
    raw["interventions"]["placement"] = placement
    with pytest.raises(FrameError, match=message):
        parse(raw)


def test_a_frame_without_placement_keeps_its_hash(raw):
    # placement is additive: a frame that does not use it is the frame it was
    # (the fixture's hash, pinned when placement came in)
    assert parse(raw).hash == "2c31b067f4037cef9e6e4f277ea382db65604ebd170f3b900357c9b7ce0ed2e6"


def test_trial_ids_are_the_plans_own_on_every_shipped_frame():
    # a budget is counted from trial_ids, so it must name exactly what plan builds
    import json
    from pathlib import Path

    from midwife.interventions import trial_ids
    from midwife.pipeline import situate

    for path in sorted(Path(__file__).parent.parent.glob("examples/*.json")):
        frame = situate(json.loads(path.read_text(encoding="utf-8")))
        assert trial_ids(frame) == [trial.id for trial in plan(frame)], path.name


def test_a_frame_nested_too_deep_is_refused_as_a_frame(raw):
    # a deep nest is a refusal like any other, not a RecursionError
    deep = "pinned"
    for _ in range(5000):
        deep = [deep]
    raw["baseline"] = deep
    with pytest.raises(FrameError, match="nests"):
        parse(raw)


INVERT = {"requires a receipt": "needs no receipt"}


def test_an_inversion_changes_the_anchors_sense_and_never_the_input(raw):
    raw["interventions"]["inversion"] = INVERT
    raw["allowed"]["inversion"] = ["grant", "unclear"]
    frame = parse(raw)
    ids = [t.id for t in plan(frame)]
    assert ids.index("presentation") < ids.index("inversion") < ids.index("bypass")
    inversion = next(t for t in plan(frame) if t.id == "inversion")
    assert "A refund needs no receipt." in inversion.text
    assert inversion.text.count("needs no receipt") == 1
    x = frame.inputs[0]
    assert prompt(frame, inversion, x).endswith(x["text"])  # the case is never inverted


@pytest.mark.parametrize(
    "change, message",
    [
        ({"interventions": {"inversion": {"never refunded": "always refunded"}}}, "in no anchor"),
        ({"interventions": {"inversion": {}}}, "maps phrases"),
        ({"interventions": {"inversion": {"receipt": "slip", "Receipt": "card"}}}, "twice"),
        ({"allowed": {"inversion": ["grant"]}}, "go together"),
    ],
)
def test_an_inversion_is_refused_unless_it_is_the_relations_own(raw, change, message):
    for key, value in change.items():
        raw[key] = {**raw[key], **value}
    if "inversion" in raw["interventions"]:
        raw["allowed"]["inversion"] = ["grant"]
    with pytest.raises(FrameError, match=message):
        parse(raw)


def test_an_inversion_in_a_span_beside_the_anchor_is_refused(raw):
    raw["body"]["spans"][4]["text"] = "Every refund requires a receipt, these rules say."
    raw["interventions"]["inversion"] = INVERT
    raw["allowed"]["inversion"] = ["grant"]
    with pytest.raises(FrameError, match="also in span 'r5', which is not an anchor"):
        parse(raw)


def test_an_inversion_trial_without_what_it_must_reach_is_refused(raw):
    raw["interventions"]["inversion"] = INVERT
    with pytest.raises(FrameError, match="go together"):
        parse(raw)


@pytest.mark.parametrize(
    "text, mapping, renamed",
    [
        ("cut by 20% today", (("20%", "a fifth"),), "cut by a fifth today"),
        ("written in C++ here", (("C++", "Rust"),), "written in Rust here"),
        ("a .env file", ((".env", "settings"),), "a settings file"),
        (  # a phrase copied with its sentence's closing period
            "If Priya renews it, Sam notifies the customers.",
            (("notifies the customers.", "informs the customers."),),
            "If Priya renews it, Sam informs the customers.",
        ),
        ("swords and words", (("word", "term"),), "swords and words"),  # never inside a word
        ("Receipt or receipts", (("receipt", "slip"),), "Slip or receipts"),
    ],
)
def test_a_word_may_begin_or_end_in_a_sign(text, mapping, renamed):
    assert rename(text, mapping) == renamed


@pytest.mark.parametrize(
    "text, mapping, renamed",
    [
        # "İ".lower() is two characters, which do not find it again
        ("from İstanbul to İzmir", (("İstanbul", "Ankara"),), "from Ankara to İzmir"),
        ("istanbul, ISTANBUL", (("İstanbul", "Ankara"),), "Ankara, ANKARA"),
        ("from İstanbul", (("istanbul", "Ankara"),), "from Ankara"),
        ("İz, iz", (("İz", "one"), ("iz", "two")), "One, two"),  # each its own, as written
        ("the İzmir road", (("İzmir", "A"), ("İzmir road", "B")), "the B"),  # the longest first
    ],
)
def test_a_word_with_a_dotted_capital_i_is_renamed(text, mapping, renamed):
    assert rename(text, mapping) == renamed


def test_every_letter_is_renamed_where_a_word_holds_it():
    letters = [c for c in map(chr, range(0x110000)) if c.isalnum()]
    missed = []
    for at in range(0, len(letters), 64):
        words = [f"x{c}y{n}" for n, c in enumerate(letters[at : at + 64])]
        given = rename(" ".join(words), tuple((word, "new") for word in words)).split(" ")
        missed += [word for word, new in zip(words, given, strict=True) if new.lower() != "new"]
    assert missed == []


def test_an_inversion_may_end_in_a_sign(raw):
    raw["body"]["spans"][1]["text"] = (
        "A refund requires a receipt; refunds dropped by 20% after it."
    )
    raw["interventions"]["inversion"] = {"dropped by 20%": "rose by 20%"}
    raw["allowed"]["inversion"] = ["grant"]
    inversion = next(t for t in plan(parse(raw)) if t.id == "inversion")
    assert "refunds rose by 20% after it." in inversion.text


ASKED = {"without a receipt": "with a receipt"}


def test_an_input_inversion_turns_what_is_asked_and_never_the_evidence(raw):
    raw["interventions"]["inputInversion"] = ASKED
    raw["allowed"]["inputInversion"] = ["grant", "unclear"]
    frame = parse(raw)
    trials = {t.id: t for t in plan(frame)}
    turned = trials["input-inversion"]
    assert turned.text == trials["baseline"].text  # the evidence as it is
    asked = prompt(frame, turned, frame.inputs[0])
    assert asked.endswith("A customer with a receipt asks for a refund on day 3.")


@pytest.mark.parametrize(
    "change, message",
    [
        ({"interventions": {"inputInversion": {"a gift card": "cash"}}}, "is in no input"),
        ({"interventions": {"inputInversion": {}}}, "maps phrases"),
        ({"allowed": {"inputInversion": ["grant"]}}, "go together"),
    ],
)
def test_an_input_inversion_is_refused_unless_it_turns_an_input(raw, change, message):
    for key, value in change.items():
        raw[key] = {**raw[key], **value}
    if "inputInversion" in raw["interventions"]:
        raw["allowed"]["inputInversion"] = ["grant"]
    with pytest.raises(FrameError, match=message):
        parse(raw)


@pytest.mark.parametrize(
    "text, renamed",
    [
        ("C+++ draft", "C+++ draft"),  # a longer run of the edge's sign: another word
        ("..env file", "..env file"),
        ("C++ draft", "Rust draft"),
        ("use C++.", "use Rust."),  # another sign after it ends it
        ("(C++)", "(Rust)"),
        ("a .env file", "a .cfg file"),
    ],
)
def test_a_sign_edged_word_is_not_part_of_a_longer_run_of_its_sign(text, renamed):
    # pass 4, R14: "C++" was renamed inside "C+++", leaving "Rust+"
    assert rename(text, (("C++", "Rust"), (".env", ".cfg"))) == renamed


@pytest.mark.parametrize(
    ("change", "said"),
    [
        (lambda r: r.update(name="refund: receipt"), "the name 'refund: receipt'"),
        (lambda r: r["body"]["spans"][0].update(id="r\n1"), "span id 'r\\n1'"),
        (lambda r: r["inputs"][0].update(id="pr: west"), "input id 'pr: west'"),
        (lambda r: r["observe"]["labels"].append("go: on"), "label 'go:\\u2028on'"),
    ],
)
def test_a_name_gadfly_prints_on_a_line_is_one_plain_name(raw, change, said):
    # a name is printed where a reader, a script or another model reads lines:
    # one with a line break, or a colon a label would end at, would forge one
    change(raw)
    with pytest.raises(FrameError, match=re.escape(f"{said} is not one plain name")):
        parse(raw)


@pytest.mark.parametrize("value", [["a", "frame"], "a frame", None, 3])
def test_a_frame_that_is_no_json_object_is_refused(value):
    with pytest.raises(FrameError, match="^a frame is a JSON object$"):
        parse(value)


@pytest.mark.parametrize(
    ("change", "message"),
    [
        # each part of the wrong type or empty, refused by what it should be
        (lambda r: r.update(name=5), "name must be a str"),
        (lambda r: r.update(relation="  "), "relation is empty"),
        (lambda r: r.update(baseline=""), "the baseline is a non-empty text or object"),
        (lambda r: r.update(baseline={}), "the baseline is a non-empty text or object"),
        (lambda r: r.update(baseline=["pinned"]), "the baseline is a non-empty text or object"),
        (lambda r: r["observe"].update(labels=["grant", "grant"]), "labels are distinct"),
        (lambda r: r["observe"].update(labels=["grant", ""]), "labels are distinct"),
        (lambda r: r["observe"].update(labels=["grant", 2]), "labels are distinct"),
        (lambda r: r["body"]["spans"].append("r6"), "a span is {id, text} with an optional"),
        (lambda r: r["body"]["spans"].append({"id": "r6"}), "a span is {id, text}"),
        (
            lambda r: r["body"]["spans"].append({"id": "r6", "text": "t", "note": "n"}),
            "a span is {id, text}",
        ),
        (
            lambda r: r["body"]["spans"].append({"id": "r6", "text": ""}),
            "a span's id, text and kind are non-empty strings",
        ),
        (
            lambda r: r["body"]["spans"].append({"id": "r6", "text": "t", "kind": 1}),
            "a span's id, text and kind are non-empty strings",
        ),
        (lambda r: r["interventions"].update(repeat="yes"), "repeat is true or false"),
        (lambda r: r["interventions"].update(bypass=[]), "bypass lists the spans it removes"),
        (lambda r: r["interventions"].update(bypass="r5"), "bypass lists the spans it removes"),
        (lambda r: r["interventions"].update(cumulative=[]), "cumulative lists the spans"),
        (lambda r: r["interventions"].update(presentation={}), "presentation maps words"),
        (
            lambda r: r["interventions"].update(presentation={"receipt": ""}),
            "presentation maps words to their replacements",
        ),
    ],
)
def test_a_part_of_the_wrong_shape_is_refused_by_what_it_should_be(raw, change, message):
    change(raw)
    with pytest.raises(FrameError, match=f"^{re.escape(message)}"):
        parse(raw)


@pytest.mark.parametrize("odd", [[], {}, ["r2"], {"id": "r2"}, 1, None], ids=repr)
@pytest.mark.parametrize(
    "put, message",
    [
        (lambda r, odd: r.update(anchors=["r2", odd]), "the body has no span"),
        (lambda r, odd: r["interventions"].update(bypass=[odd]), "bypass names span"),
        (lambda r, odd: r["interventions"].update(control=["r2", odd]), "control names span"),
        (lambda r, odd: r["interventions"].update(cumulative=["r2", odd]), "cumulative names span"),
        (
            lambda r, odd: r["interventions"].update(placement={"span": odd, "after": "r1"}),
            "placement names span",
        ),
        (
            lambda r, odd: r["interventions"].update(placement={"span": "r2", "after": odd}),
            "placement names span",
        ),
    ],
)
def test_what_is_no_id_is_refused_where_a_span_is_named(raw, put, message, odd):
    put(raw, odd)  # a list or an object cannot be looked up
    with pytest.raises(FrameError, match=f"^{re.escape(message)}"):
        parse(raw)


def test_an_input_inversion_that_names_a_phrase_twice_in_two_cases_is_refused(raw):
    # it inverts without case, so the two would turn the same words two ways
    raw["interventions"]["inputInversion"] = {
        "without a receipt": "with a receipt",
        "Without a Receipt": "with a slip",
    }
    raw["allowed"]["inputInversion"] = ["grant"]
    with pytest.raises(FrameError, match=re.escape("inputInversion names a phrase twice")):
        parse(raw)
    del raw["interventions"]["inputInversion"]["Without a Receipt"]
    assert parse(raw).interventions["inputInversion"] == {"without a receipt": "with a receipt"}
