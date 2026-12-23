"""The decision battery, against a fake router on loopback: what it sends,
what it refuses, and how it reads a pick. No model is called."""

import json
import socket

import pytest

from midwife.ask import ask
from midwife.batteries import unified
from midwife.batteries.decision import Decision, payload
from midwife.errors import BatteryError
from midwife.interventions import plan, prompt
from midwife.pipeline import Budget, calls_needed, judge, run, situate
from midwife.withhold import trains
from tests.fakes import Fake

TOKEN = "ab" * 32
MODEL = "openrouter/google/gemini-decision-2"
OTHER = "openrouter/openai/gpt-6-luna-decisions"
FULL = {"decisionModels": [MODEL, OTHER], "endpointPins": True}


def reply(choice="decline", **fields):
    """A decision model's reply, as OpenRouter writes it."""
    answer = {
        "type": "choice",
        "choice": choice,
        "probabilities": {"grant": 0.02, "decline": 0.97, "unclear": 0.01},
        "confidence": 0.97,
    }
    usage = {"input_tokens": 41, "output_tokens": 0, "cost": 0.0000041, "is_byok": False}
    whole = {
        "id": "gen-dec-1",
        "model": "google/gemini-decision-2-20261215",
        "provider": "Google",
        "answers": {"label": answer},
        "usage": usage | {"cost_details": {"upstream_inference_cost": 0.0000041}},
    } | fields
    return 200, {"content-type": "application/json"}, json.dumps(whole).encode()


def refusal(status, **error):
    return status, {}, json.dumps({"error": error}).encode()


@pytest.fixture(autouse=True)
def token(monkeypatch, tmp_path):
    monkeypatch.setenv("CODEX_ROUTER_TOKEN", TOKEN)
    monkeypatch.setattr(unified, "ENV_FILE", tmp_path / "absent.env")


@pytest.fixture
def router():
    servers = []

    def start(answer, listed=FULL):
        health = (200, {}, json.dumps({"ok": True, "capabilities": listed}).encode())
        servers.append(Fake(answer, {"/health": health}))
        servers[-1].url = servers[-1].base + "/v1/decisions"
        return servers[-1]

    yield start
    for server in servers:
        server.close()


@pytest.fixture
def asked(raw):
    raw["battery"] = {"kind": "decision", "model": MODEL}
    return raw


def first(frame):
    """The baseline's prompt for the frame's first input."""
    return prompt(frame, plan(frame)[0], frame.inputs[0])


def test_a_call_sends_the_evidence_the_question_and_the_labels(asked, router):
    frame, fake = situate(asked), router(reply())
    observation = Decision(fake.url).observe(frame, first(frame), 16)
    [(headers, body)] = fake.requests
    assert headers["x-codex-router-token"] == TOKEN
    assert "x-codex-router-endpoints" not in headers
    # to the letter what the router's evidence gate sends for the same trial
    assert body == {
        "model": MODEL,
        "state": plan(frame)[0].text,
        "questions": {
            "label": {
                "type": "choice",
                "instructions": f"{frame.instruction}\n\n---\n\n{frame.inputs[0]['text']}",
                "criteria": {"grant": None, "decline": None, "unclear": None},
            }
        },
    }
    assert observation.label == "decline" and observation.opening is None


def test_the_record_keeps_the_probabilities_the_counts_and_who_answered(asked, router):
    frame, fake = situate(asked), router(reply())
    observation = Decision(fake.url).observe(frame, first(frame), 16)
    assert json.loads(observation.raw)["probabilities"]["decline"] == 0.97
    assert observation.usage == {"input_tokens": 41, "output_tokens": 0}  # a cost is no count
    assert observation.served == "google/gemini-decision-2-20261215 via Google"


def test_a_cost_of_nothing_is_still_no_count(asked, router):
    frame = situate(asked)
    fake = router(reply(usage={"input_tokens": 41, "cost": 0}))
    assert Decision(fake.url).observe(frame, first(frame), 16).usage == {"input_tokens": 41}


def test_the_pick_is_the_label_however_unsure_the_model_was(asked, router):
    unsure = {"type": "choice", "choice": "grant", "probabilities": {"grant": 0.34}}
    frame, fake = situate(asked), router(reply(answers={"label": unsure}))
    assert Decision(fake.url).observe(frame, first(frame), 16).label == "grant"


def test_endpoints_are_pinned_through_the_routers_header(asked, router):
    asked["battery"]["endpoints"] = ["google-vertex/global"]
    frame, fake = situate(asked), router(reply())
    battery = Decision(fake.url)
    battery.check(frame)
    battery.observe(frame, first(frame), 16)
    [(headers, body)] = fake.requests
    assert headers["x-codex-router-endpoints"] == "google-vertex/global"
    assert "provider" not in body  # the router's header, never its field


@pytest.mark.parametrize(
    "answer, opening",
    [
        ((200, {}, b"not json"), "the router's reply is not JSON"),
        ((200, {}, b"[]"), "the reply has no answer to the question"),
        (reply(answers=[]), "the reply has no answer to the question"),
        (reply(answers={"other": {}}), "the reply has no answer to the question"),
        (reply(answers={"label": {"type": "refusal"}}), "the provider declined this question"),
        (reply("refund"), "the answer's 'choice' is not one of this frame's labels"),
        (reply(answers={"label": {}}), "the answer's 'choice' is not one of this frame's labels"),
        ((200, {}, b"x" * 1_000_001), "the answer exceeded the size cap"),
        ((500, {}, b"no"), "the router answered 500"),
        (refusal(429, message="slow down"), "the router answered 429 ('slow down')"),
        (
            refusal(400, code="decisions_request", message="models could let another answer"),
            "the router answered 400 ('models could let another answer')",
        ),
        (
            refusal(502, code="openrouter_refused", reason="http_402", message="no credits"),
            "OpenRouter refused the call ('http_402')",
        ),
        (
            refusal(409, code="data_policy", message="it trains"),
            f"the router refused model {MODEL!r}, whose provider trains on its inputs",
        ),
    ],
)
def test_anything_but_a_pick_is_an_opening_and_is_not_asked_again(asked, router, answer, opening):
    frame, fake = situate(asked), router(answer)
    observation = Decision(fake.url).observe(frame, first(frame), 16)
    assert observation.label is None and observation.opening == opening
    assert len(fake.requests) == 1


def test_an_answer_that_is_no_label_is_kept_beside_its_opening(asked, router):
    frame, fake = situate(asked), router(reply("refund"))
    observation = Decision(fake.url).observe(frame, first(frame), 16)
    assert json.loads(observation.raw)["choice"] == "refund"
    assert observation.usage["input_tokens"] == 41 and observation.served


def test_a_redirect_is_not_followed(asked, router):
    elsewhere = router(reply("grant"))
    fake = router((302, {"location": elsewhere.url}, b""))
    frame = situate(asked)
    observation = Decision(fake.url).observe(frame, first(frame), 16)
    assert observation.opening == "the router answered 302" and elsewhere.requests == []


def test_a_call_that_cannot_be_made_or_runs_late_is_an_opening(asked):
    frame = situate(asked)
    with socket.socket() as closed:
        closed.bind(("127.0.0.1", 0))
        port = closed.getsockname()[1]
    away = Decision(f"http://127.0.0.1:{port}/v1/decisions").observe(frame, first(frame), 16)
    assert away.opening.startswith("the router could not be reached (")
    with socket.socket() as silent:  # it takes the call and never answers
        silent.bind(("127.0.0.1", 0))
        silent.listen()
        url = f"http://127.0.0.1:{silent.getsockname()[1]}/v1/decisions"
        late = Decision(url, timeout=0.2).observe(frame, first(frame), 16)
    assert late.opening == "the call passed its timeout"


def test_what_had_arrived_at_the_deadline_is_kept_and_never_read(asked, router):
    ticks = iter([0.0, 0.0, 999.0, 999.0, 999.0])
    frame, fake = situate(asked), router(reply())
    battery = Decision(fake.url, clock=lambda: next(ticks, 999.0))
    observation = battery.observe(frame, first(frame), 16)
    assert observation.label is None and observation.opening == "the call passed its timeout"


def test_check_refuses_what_the_address_cannot_be_asked(asked, router, monkeypatch):
    battery = Decision(router(reply()).url)
    battery.check(situate(asked))
    for change, message in [
        ({"kind": "unified"}, "asks for battery 'unified'"),
        ({"reasoning": "low"}, "the decision battery reads no 'reasoning' under battery"),
        ({"trainsOnInputs": [MODEL]}, "the decision battery reads no 'trainsOnInputs'"),
        ({"model": " "}, "a decision model the router lists"),
        ({"model": None}, "a decision model the router lists"),
        ({"endpoints": []}, "battery.endpoints lists the router's endpoint tags"),
        ({"endpoints": ["a,b"]}, "battery.endpoints lists 1 to 16 endpoint tags"),
        ({"model": "openrouter/openai/gpt-6-luna"}, "does not ask 'openrouter/openai/gpt-6-luna'"),
    ]:
        with pytest.raises(BatteryError, match=message):
            battery.check(situate({**asked, "battery": {**asked["battery"], **change}}))
    monkeypatch.setenv("CODEX_ROUTER_TOKEN", "short")
    with pytest.raises(BatteryError, match="no router token"):
        battery.check(situate(asked))


def test_a_router_that_asks_no_decision_models_or_takes_no_pins_is_refused(asked, router):
    with pytest.raises(BatteryError, match="the router asks no decision models"):
        Decision(router(reply(), listed={"endpointPins": True}).url).check(situate(asked))
    asked["battery"]["endpoints"] = ["google-vertex/global"]
    unpinned = router(reply(), listed={"decisionModels": [MODEL]})
    with pytest.raises(BatteryError, match="the router takes no endpoint pins"):
        Decision(unpinned.url).check(situate(asked))


def test_a_question_that_cannot_be_told_from_the_evidence_is_refused(asked, router):
    asked["inputs"][0]["text"] = "First part.\n\n---\n\nSecond part."
    with pytest.raises(BatteryError, match="holds the line that parts a body from its input"):
        Decision(router(reply()).url).check(situate(asked))


def test_the_router_must_be_on_this_machine_and_the_model_never_trains(asked):
    with pytest.raises(BatteryError, match="not on this machine"):
        Decision("https://openrouter.ai/api/v1/decisions")
    assert trains(Decision(), situate(asked)) is False


def test_a_run_makes_one_call_a_trial_and_its_records_are_judged(asked, router):
    asked["standing"] = {"quorum": 1, "agree": 1}
    frame = situate(asked)
    fake = router(reply())
    result = run(frame, Decision(fake.url), Budget(calls=calls_needed(frame)))
    trials = len(plan(frame)) * len(frame.inputs)
    assert calls_needed(frame) == trials == len(fake.requests) == len(result.records)
    assert {record.served for record in result.records} == {
        "google/gemini-decision-2-20261215 via Google"
    }
    assert judge(frame, result.records)  # one finding an input, by the same rules


def test_a_miss_is_not_asked_of_a_model_that_writes_nothing(asked, router):
    asked["standing"] = {"quorum": 1, "agree": 1}
    asked["expected"] = {"x1": ["grant"]}
    frame, fake = situate(asked), router(reply("decline"))
    budget = Budget(calls=calls_needed(frame))
    kept = run(frame, Decision(fake.url), budget).records
    with pytest.raises(BatteryError, match="battery kind 'decision' cannot be asked"):
        ask(frame, kept, budget)


def test_the_body_holds_no_tools_no_cap_and_no_policy_of_its_own(asked):
    frame = situate(asked)
    assert set(payload(frame, first(frame))) == {"model", "state", "questions"}
