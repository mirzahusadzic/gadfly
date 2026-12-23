"""The decision battery: a decision model through the unified model router.

A decision model picks one of the options it is given, says how sure it was of
each, and writes nothing. The [unified model
router](https://github.com/mirzahusadzic/unified-model-router) asks one at an
address of its own, `POST /v1/decisions`, once a request, and hands the reply
back as it came:

    "battery": {"kind": "decision",
                "model": "openrouter/google/gemini-decision-2",
                "endpoints": ["google-vertex/global"]}

Each call sends the trial's evidence as the state to judge, and one question:
the frame's instruction, a line `---`, and the input. The options are the
frame's labels, by name alone. The router's evidence gate sends a frame of this
kind the same way, so a frame it takes reads the same here and there.

What this battery promises, whatever the frame says:
- it talks only to a router on this machine (loopback), with no proxy and no
  redirect;
- before the first call it checks that the router lists the frame's model under
  `decisionModels` at `GET /health`, and refuses to run if not;
- the address asks OpenRouter only for endpoints that do not collect data, so
  nothing here can name a model that trains on what it reads;
- the label is the option the model picked, whatever its probability: the
  answer, its probabilities with it, is the record's raw, and a cut-off is the
  caller's to set;
- a question the provider declined, a pick that is no label of the frame, and a
  call that failed are openings, and no call is made again;
- each call has a deadline (`timeout` seconds for the whole answer) and a cap
  on what it reads back; the budget's cap on output tokens is not sent, since
  the model writes none;
- each record names the model and the provider the reply names;
- `endpoints` pins the endpoints the router may use, in order and without
  fallbacks, as for the unified battery;
- the router's token comes from the environment or the router's own env file
  and is never logged, returned or recorded.

It asks for no reason and reads none, so `gadfly ask` cannot ask it about a
miss.
"""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from urllib.parse import urlparse

from ..errors import BatteryError, quoted
from ..frame import Frame
from ..interventions import plan
from ..interventions import prompt as prompted
from ..types import Observation
from . import unified
from .critic import MAX_RESPONSE_BYTES, Late, loopback, opened, read_error, read_reply
from .crossing import SEPARATOR

DEFAULT_URL = "http://127.0.0.1:18766/v1/decisions"
BATTERY_KEYS = {"kind", "model", "endpoints"}
QUESTION = "label"  # the name the one question goes by, and its answer comes back under


def payload(frame: Frame, prompt: str) -> dict:
    """The request body: the evidence as the state, and one question whose
    options are the frame's labels. The endpoints go in the router's header."""
    evidence, _, question = prompt.rpartition(SEPARATOR)
    return {
        "model": frame.battery["model"],
        "state": evidence,
        "questions": {
            QUESTION: {
                "type": "choice",
                "instructions": f"{frame.instruction}{SEPARATOR}{question}",
                "criteria": dict.fromkeys(frame.labels),
            }
        },
    }


def _counts(usage: object) -> dict[str, int]:
    # the whole numbers of a reply's usage; its cost is a price, not a count
    return {
        key: value
        for key, value in (usage if isinstance(usage, dict) else {}).items()
        if key != "cost" and isinstance(value, int) and not isinstance(value, bool)
    }


class Decision:
    """`battery: {"kind": "decision", "model": "openrouter/google/gemini-decision-2"}`"""

    name = "decision"
    concurrent = True  # each call builds its own connection; the router takes several

    def __init__(
        self,
        url: str = DEFAULT_URL,
        timeout: float = 120.0,
        clock: Callable[[], float] = time.monotonic,
    ):
        self.url, self.timeout, self.clock = loopback(url, "the router"), timeout, clock
        self.health = urlparse(self.url)._replace(path="/health", query="", fragment="").geturl()

    def trains(self, frame: Frame) -> bool:
        """Never: the address asks only for endpoints that do not collect data."""
        return False

    def check(self, frame: Frame) -> None:
        """Refuse, before any call, a frame this battery must not serve:
        another battery's, an unknown key, a model the router does not ask at
        this address, a prompt whose evidence cannot be told from its
        question, or no router token."""
        battery = frame.battery
        if battery.get("kind") != self.name:
            raise BatteryError(f"this frame asks for battery {battery.get('kind')!r}")
        unknown = set(battery) - BATTERY_KEYS
        if unknown:
            raise BatteryError(
                f"the decision battery reads no {quoted(sorted(unknown))} under battery"
            )
        model = battery.get("model")
        if not isinstance(model, str) or not model.strip():
            raise BatteryError("battery.model is a decision model the router lists (GET /health)")
        unified.check_endpoints(battery)
        for trial in plan(frame):
            for x in frame.inputs:
                if prompted(frame, trial, x).rpartition(SEPARATOR)[0] != trial.text:
                    raise BatteryError(
                        f"input {x['id']!r} holds the line that parts a body from its input",
                        "the model gets the evidence and the question apart, split at the last "
                        "'---' line; keep such lines out of inputs and renamings",
                    )
        unified._token()  # no token, no run: refuse before the first call, not at each
        listed = unified.capabilities(self.health, self.timeout)
        models = listed.get("decisionModels")
        if not isinstance(models, list):
            raise BatteryError("the router asks no decision models", "update the router")
        if model not in models:
            raise BatteryError(
                f"the router does not ask {model!r} as a decision model",
                f"it lists {quoted(sorted(map(str, models)))}; a model that writes its answer "
                "is read with the unified battery",
            )
        if battery.get("endpoints") and listed.get("endpointPins") is not True:
            raise BatteryError(
                "the router takes no endpoint pins",
                "update the router, or leave battery.endpoints out",
            )

    def observe(self, frame: Frame, prompt: str, max_output_tokens: int) -> Observation:
        """One call through the router: the option the model picked, or an
        opening that says why there is none. The cap is not sent: a decision
        model writes nothing."""
        request = urllib.request.Request(
            self.url,
            data=json.dumps(payload(frame, prompt)).encode(),
            method="POST",
            headers={
                "content-type": "application/json",
                "x-codex-router-token": unified._token(),
                **unified.pinned(frame),
            },
        )
        deadline = self.clock() + self.timeout
        try:
            with opened(request, self.timeout) as response:
                body = read_reply(response, deadline, self.clock)
        except Late as late:  # what had arrived is kept, never read as an answer
            return Observation(label=None, opening="the call passed its timeout", raw=late.text)
        except urllib.error.HTTPError as error:
            return Observation(label=None, opening=self._refused(error, frame, deadline))
        except (TimeoutError, urllib.error.URLError, OSError) as error:
            reason = getattr(error, "reason", error)
            if isinstance(reason, TimeoutError):
                return Observation(label=None, opening="the call passed its timeout")
            return Observation(
                label=None, opening=f"the router could not be reached ({type(reason).__name__})"
            )
        if len(body) > MAX_RESPONSE_BYTES:
            return Observation(label=None, opening="the answer exceeded the size cap")
        return self._read(body, frame)

    def _refused(self, error: urllib.error.HTTPError, frame: Frame, deadline: float) -> str:
        # why there is no answer, in the router's words or OpenRouter's, quoted
        said = unified._refusal(read_error(error, deadline, self.clock))
        if said.get("code") == "data_policy":
            return (
                f"the router refused model {frame.battery['model']!r}, whose provider trains "
                "on its inputs"
            )
        reason, message = said.get("reason"), said.get("message")
        if said.get("code") == "openrouter_refused" and isinstance(reason, str) and reason:
            return f"OpenRouter refused the call ({reason[:200]!r})"
        if isinstance(message, str) and message:
            return f"the router answered {error.code} ({message[:200]!r})"
        return f"the router answered {error.code}"

    def _read(self, body: bytes, frame: Frame) -> Observation:
        # the reply as it came: the pick is the label, and the whole answer the raw
        try:
            reply = json.loads(body)
        except ValueError:
            return Observation(label=None, opening="the router's reply is not JSON")
        reply = reply if isinstance(reply, dict) else {}
        named = [reply.get("model"), reply.get("provider")]
        answers = reply.get("answers")
        answer = answers.get(QUESTION) if isinstance(answers, dict) else None
        seen = {
            "usage": _counts(reply.get("usage")),
            "served": " via ".join(part[:200] for part in named if isinstance(part, str) and part),
        }
        if not isinstance(answer, dict):
            opening = "the reply has no answer to the question"
            return Observation(label=None, opening=opening, **seen)
        seen["raw"] = json.dumps(answer, ensure_ascii=False, separators=(",", ":"))
        if answer.get("type") == "refusal":
            return Observation(label=None, opening="the provider declined this question", **seen)
        label = answer.get("choice")
        if not isinstance(label, str) or label not in frame.labels:
            opening = "the answer's 'choice' is not one of this frame's labels"
            return Observation(label=None, opening=opening, **seen)
        return Observation(label=label, **seen)
