"""The unified battery: an LLM critic through the unified model router.

The [unified model router](https://github.com/mirzahusadzic/unified-model-router)
serves the Responses API on loopback and maps a model slug to the provider
that serves it, with the router's own key: this battery sees only the router.
Which models train is the router's declaration, never this battery's: every
call goes under the router's deny data policy unless the frame names its exact
slug under `trainsOnInputs`.

One battery covers them all; calling a provider's own endpoint is a
different battery (a native one). An unprefixed slug is OpenAI's, which the
router reaches only with the caller's Codex sign-in: this battery refuses
it.

The critic answers in JSON to a schema, by default `{"label": <one of the
frame's labels>}`. A critic of your own (its output schema, as your project
already has it) is adapted by saying where in its answer the label is:

    "battery": {"kind": "unified", "model": "anthropic/claude-sonnet-5-5",
                "reasoning": "low", "fallback": "none",
                "output": {"schema": {...}, "label": "/verdict"}}

What this battery promises, whatever the frame says:
- it talks only to a router on this machine (loopback);
- it sends no tools: the router's web search runs on another provider, and a
  body would leave the model's own provider with it;
- it sends every call under the router's deny data policy
  (`X-Codex-Router-Data-Policy: deny`) unless the frame names that exact model
  under `battery.trainsOnInputs`, so the router refuses a model it declares
  training-tier, before anything is sent upstream, and that call is an
  opening, and on OpenRouter reaches only endpoints that keep no data; before the
  first call it checks that the router lists the policy at `GET /health`, and
  refuses to run if not. A router with an OpenAI key of its own sends an
  `openrouter/openai/` model to OpenAI's API, where OpenAI's terms hold and the
  policy adds nothing, unless `endpoints` keeps it on OpenRouter;
- it uses no proxy and follows no redirect, so the body and the token go to
  the loopback address named and nowhere else;
- each call has a deadline (`timeout` seconds for the whole answer), the
  budget's cap on output tokens, and a cap on what it reads back;
- each record names what served it: the model the response names, and the
  provider the router reports (`X-Codex-Router-Report: provider`, asked when
  the router lists it), or, for one pinned endpoint, that endpoint's tag;
  never a provider the router calls unknown; then the route the router
  names, the upstream the call went to (`anthropic`, `openrouter`, `openai`),
  and on Anthropic's API how the router says the call thought (`off`,
  `adaptive`, `budget`), never a guess;
- `fallback: "none"` keeps an `anthropic/` model's calls on Anthropic's API,
  never moved to another provider (`X-Codex-Router-Fallback: none`): a
  refusal there is an opening that says why;
- `thinkingBudget` gives an `anthropic/` model that still takes one a fixed
  budget of thinking tokens on every call, in place of adaptive thinking and
  of `reasoning`, through `X-Codex-Router-Thinking-Budget`, which also keeps
  the call on Anthropic's API; it must be below each answer's cap, and a
  model that takes no budget answers each call with an opening;
- the router must list each of these at `GET /health` for a frame that names it;
- `endpoints` pins the endpoints the router may use, in order and without
  fallbacks, through the router's `X-Codex-Router-Endpoints`, so one endpoint
  reads a quorum; the router must list endpoint pins at `GET /health`;
- the router's token comes from the environment or the router's own env file
  and is never logged, returned or recorded.
"""

from __future__ import annotations

import json
import os
import re
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from pathlib import Path
from urllib.parse import urlparse

from ..errors import BatteryError, quoted
from ..frame import Frame
from ..types import Observation
from .critic import (
    MAX_RESPONSE_BYTES,
    check_output,
    loopback,
    opened,
    output_schema,
    read_error,
    read_label,
    read_reply,
    wait_at_most,
)

DEFAULT_URL = "http://127.0.0.1:18766/v1/responses"
ENV_FILE = Path.home() / ".codex" / "unified-router" / "openrouter.env"
# The router's diagnostic when no endpoint it may use for the model keeps no
# data: which endpoints serve a model is the router's provider setting.
NO_ENDPOINT_WITHOUT_DATA = "openrouter-data-policy"
EFFORTS = ("none", "minimal", "low", "medium", "high", "xhigh", "max")
# The router's data policy for a call whose frame gives no consent to train:
# the router refuses a model whose provider trains (HTTP 409, data_policy) and
# reaches only endpoints that keep no data.
DATA_POLICY = "deny"
MAX_ENDPOINTS = 16  # the most tags the router's endpoints header takes
# Values of the router's X-Codex-Router-Fallback a frame may name: none keeps
# an anthropic/ model's calls on Anthropic's API.
FALLBACKS = ("none",)
# A thinking budget in tokens: Anthropic's least, and the most the router takes.
LEAST_THINKING, MOST_THINKING = 1_024, 999_999
# The upstream the router says a call went to, as a plain lowercase name.
ROUTE = re.compile(r"[a-z][a-z0-9-]{0,31}")
# How the router says a call on Anthropic's API thought, in its own words.
THINKING = ("off", "adaptive", "budget")
CLAUDE = "anthropic/"  # the slugs the router may keep on Anthropic's API
# Providers the router reaches with its own keys. An unprefixed slug is OpenAI's,
# which the router reaches only with the caller's Codex sign-in.
ROUTED_PREFIXES = ("anthropic/", "openrouter/", "deepseek/", "ultra-spark/", "ultra-spark-private/")
BATTERY_KEYS = {
    "kind", "model", "reasoning", "output", "trainsOnInputs", "tools", "endpoints",
    "fallback", "thinkingBudget",
}  # fmt: skip
CHUNK = 65_536  # the most one read asks the socket for


def _token() -> str:
    token = os.environ.get("CODEX_ROUTER_TOKEN", "")
    if not token and ENV_FILE.is_file():
        for line in ENV_FILE.read_text(encoding="utf-8").splitlines():
            key, _, value = line.partition("=")
            if key.strip() == "CODEX_ROUTER_TOKEN":
                token = value.strip().strip("'\"")
    if not re.fullmatch(r"[0-9a-f]{64}", token):
        raise BatteryError(
            "no router token",
            "set the environment variable CODEX_ROUTER_TOKEN, or install the router",
        )
    return token


def _refusal(body: bytes) -> dict:
    # the router's refusal, {"error": {"code": ..., "reason": ...}}, or nothing
    try:
        reply = json.loads(body)
    except ValueError:
        return {}
    error = reply.get("error") if isinstance(reply, dict) else None
    return error if isinstance(error, dict) else {}


def consented(battery: dict) -> bool:
    """Whether the frame lets this model go where inputs train: its slug,
    exactly, in the list under trainsOnInputs (a string is no list)."""
    named = battery.get("trainsOnInputs")
    return isinstance(named, list) and battery.get("model") in named


def policy(frame: Frame) -> dict[str, str]:
    """The router's headers each call of this frame sends: the deny data
    policy, unless the frame names its model under trainsOnInputs."""
    return _policy(frame.battery)


def pinned(frame: Frame) -> dict[str, str]:
    """The router's header that pins this frame's endpoints, in order and
    without fallbacks; none when the frame names none."""
    return _pinned(frame.battery)


def check_endpoints(battery: dict) -> None:
    """Refuse a battery.endpoints that is not 1 to 16 of the router's tags."""
    endpoints = battery.get("endpoints", ["any"])
    if not (
        isinstance(endpoints, list)
        and endpoints
        and all(isinstance(e, str) and e for e in endpoints)
    ):
        raise BatteryError("battery.endpoints lists the router's endpoint tags, in order")
    if len(endpoints) > MAX_ENDPOINTS or any(
        "," in e or any(c.isspace() or not c.isprintable() for c in e) for e in endpoints
    ):
        raise BatteryError(
            f"battery.endpoints lists 1 to {MAX_ENDPOINTS} endpoint tags",
            "each a tag the router knows, with no comma, space or control character in it",
        )


def _policy(battery: dict) -> dict[str, str]:
    return {} if consented(battery) else {"x-codex-router-data-policy": DATA_POLICY}


def _pinned(battery: dict) -> dict[str, str]:
    endpoints = battery.get("endpoints")
    return {"x-codex-router-endpoints": ",".join(endpoints)} if endpoints else {}


def routing(frame: Frame) -> dict[str, str]:
    """The router's headers that keep this frame's calls on Anthropic's API
    (`fallback`) and give its model a fixed thinking budget
    (`thinkingBudget`); none when the frame names neither."""
    return _routing(frame.battery)


def _routing(battery: dict) -> dict[str, str]:
    headers = {}
    if battery.get("fallback") is not None:
        headers["x-codex-router-fallback"] = battery["fallback"]
    if battery.get("thinkingBudget") is not None:
        headers["x-codex-router-thinking-budget"] = str(battery["thinkingBudget"])
    return headers


def over_cap(battery: dict, cap: int) -> str | None:
    """Why a battery line's thinking budget does not fit under a call's cap
    on output tokens, which holds the thinking and the answer both; None
    when it fits or the line names no budget."""
    budget = battery.get("thinkingBudget")
    if budget is None or budget < cap:
        return None
    return f"battery.thinkingBudget {budget!r} is not below each answer's cap of {cap!r} tokens"


def capabilities(url: str, timeout: float) -> dict:
    """What the router lists under `capabilities` at its health address,
    which takes no token; empty when it lists nothing. The whole answer, its
    body too, is read within `timeout` seconds."""
    deadline = time.monotonic() + timeout
    try:
        with opened(urllib.request.Request(url, method="GET"), timeout) as response:
            reply = json.loads(read_reply(response, deadline, time.monotonic))
    except (urllib.error.URLError, OSError, ValueError):
        raise BatteryError(
            f"the router at {url!r} could not be asked what it takes",
            "start the router, or install it",
        ) from None
    found = reply.get("capabilities") if isinstance(reply, dict) else None
    return found if isinstance(found, dict) else {}


def payload(frame: Frame, text: str, max_output_tokens: int) -> dict:
    """The request body. No `tools` key, ever; the data policy and the
    endpoints go in the router's headers (`policy`, `pinned`)."""
    schema, _ = output_schema(frame)
    return request_body(frame.battery, frame.instruction, text, schema, max_output_tokens)


def request_body(
    battery: dict, instructions: str, text: str, schema: dict, max_output_tokens: int
) -> dict:
    """A request for one answer to `schema`, under `instructions`, from the
    battery line's model: what `payload` sends for a frame, and what a maker
    sends for an artefact. No `tools` key, ever."""
    if not isinstance(battery.get("model"), str) or not battery["model"].strip():
        raise BatteryError("battery.model is a slug the router serves (GET /v1/models)")
    body = {
        "model": battery["model"],
        "instructions": instructions,
        "input": [{"role": "user", "content": [{"type": "input_text", "text": text}]}],
        "text": {
            "format": {
                "type": "json_schema",
                "name": "observation",
                "schema": schema,
                "strict": True,
            }
        },
        "max_output_tokens": max_output_tokens,
        "store": False,
        "stream": True,
    }
    if battery.get("reasoning"):
        body["reasoning"] = {"effort": battery["reasoning"]}
    return body


def _lines(response, deadline: float, clock=time.monotonic):
    """The response's lines as they arrive. It reads what the socket has, in
    chunks, and joins a line across them, so an event longer than a chunk
    arrives whole; each read waits at most until the deadline, so a stream
    that never ends a line is still cut there (TimeoutError)."""
    pending = bytearray()
    while True:
        left = deadline - clock()
        if left <= 0:
            raise TimeoutError("the call passed its timeout")
        wait_at_most(response, left)
        chunk = response.read1(CHUNK)
        if not chunk:
            break
        pending += chunk
        while (end := pending.find(b"\n")) >= 0:
            yield bytes(pending[: end + 1])
            del pending[: end + 1]
        if len(pending) > MAX_RESPONSE_BYTES:  # one line past the cap: parse_stream says so
            break
    if pending:
        yield bytes(pending)


def parse_stream(
    lines, deadline: float | None = None, clock=time.monotonic, pin: str | None = None
) -> tuple[str, dict[str, int], str | None, str]:
    """The answer's text, its usage, an opening if the call did not complete,
    and what served it, from the router's server-sent events: the model the
    response names, then the provider the router reports, or the endpoint it
    names, or `pin`, the one endpoint the call was pinned to, joined by
    " via "; then the route the router names, as "(route anthropic)", and
    after it how the router says the call thought, where it says so, as
    "(route anthropic; thinking off)". A stream still coming at `deadline`
    (on `clock`) is cut there, and a connection that times out or fails
    mid-stream keeps what arrived."""
    deltas: list[str] = []
    usage: dict[str, int] = {}
    final_text = ""
    status = None
    served = ""
    read = 0
    try:
        for raw in lines:
            read += len(raw)
            if read > MAX_RESPONSE_BYTES:
                return "".join(deltas), usage, "the answer exceeded the size cap", served
            if deadline is not None and clock() > deadline:
                return "".join(deltas), usage, "the call passed its timeout", served
            line = raw.decode("utf-8", "replace").strip() if isinstance(raw, bytes) else raw.strip()
            if not line.startswith("data:"):
                continue
            try:
                event = json.loads(line[5:].strip())
            except json.JSONDecodeError:
                continue
            if not isinstance(event, dict):
                continue
            kind = event.get("type")
            if kind == "response.output_text.delta":
                deltas.append(str(event.get("delta", "")))
            elif kind in ("response.completed", "response.failed", "response.incomplete"):
                response = event.get("response")
                response = response if isinstance(response, dict) else {}
                status = kind.rsplit(".", 1)[1]
                model = response.get("model") if isinstance(response.get("model"), str) else ""
                by = response.get("provider")
                if not (isinstance(by, str) and by and by != "unknown"):  # never a guess
                    by = response.get("endpoint")
                by = by[:200] if isinstance(by, str) else ""
                if not by and model and pin:
                    by = pin  # one pin: no other endpoint could serve
                served = " via ".join(part for part in (model, by) if part)
                route = response.get("route")
                if isinstance(route, str) and ROUTE.fullmatch(route):
                    thinking = response.get("thinking")
                    if isinstance(thinking, str) and thinking in THINKING:  # never a guess
                        # a semicolon, not a comma: a crossing joins its sides with one
                        route = f"{route}; thinking {thinking}"
                    served = f"{served} (route {route})".lstrip()
                reported = response.get("usage")
                for key, value in (reported if isinstance(reported, dict) else {}).items():
                    if isinstance(value, int) and not isinstance(value, bool):
                        usage[key] = value
                    elif key.endswith("_details") and isinstance(value, dict):
                        # a provider's breakdown, such as the reasoning a call
                        # spent: each whole count kept under its own name
                        for name, count in value.items():
                            if isinstance(count, int) and not isinstance(count, bool):
                                usage.setdefault(name, count)
                for item in response.get("output") or []:
                    for part in item.get("content") or [] if isinstance(item, dict) else []:
                        if isinstance(part, dict) and part.get("type") == "output_text":
                            final_text += str(part.get("text", ""))
    except TimeoutError:
        return "".join(deltas) or final_text, usage, "the call passed its timeout", served
    except OSError as error:
        opening = f"the connection failed ({type(error).__name__})"
        return "".join(deltas) or final_text, usage, opening, served
    text = "".join(deltas) or final_text
    if status != "completed":
        return text, usage, f"the call ended {status or 'without completing'}", served
    return text, usage, None, served


class Unified:
    """`battery: {"kind": "unified", "model": "anthropic/claude-sonnet-5-5"}`"""

    name = "unified"
    concurrent = True  # each call builds its own connection; the router takes several

    def __init__(
        self,
        url: str = DEFAULT_URL,
        timeout: float = 120.0,
        clock: Callable[[], float] = time.monotonic,
    ):
        self.url, self.timeout, self.clock = loopback(url, "the router"), timeout, clock
        self.health = urlparse(self.url)._replace(path="/health", query="", fragment="").geturl()
        self.reports = False  # whether to ask what served each call; check() reads it

    def trains(self, frame: Frame) -> bool:
        """Whether this frame's calls may reach a reader that trains on them:
        only when the frame names its model under trainsOnInputs, since every
        other call goes under the router's deny data policy."""
        return consented(frame.battery)

    def check(self, frame: Frame) -> None:
        """Refuse, before any call, a frame this battery must not serve: another
        battery's, an unknown key, an OpenAI slug, tools, or no router
        token. Which models train is the router's to say: without the
        frame's consent each call goes under the deny data policy, and the
        router refuses a training-tier model then."""
        battery = frame.battery
        if battery.get("kind") != self.name:
            raise BatteryError(f"this frame asks for battery {battery.get('kind')!r}")
        unknown = set(battery) - BATTERY_KEYS
        if unknown:
            raise BatteryError(
                f"the unified battery reads no {quoted(sorted(unknown))} under battery"
            )
        self._check_line(battery)

    def _check_line(self, battery: dict) -> None:
        # what any line sent to the router must hold: a model it serves, no
        # tools, consent where the provider trains, a token, and a router that
        # takes the policy and pins the line needs
        model = battery.get("model")
        if not isinstance(model, str) or not model.strip():
            raise BatteryError("battery.model is a slug the router serves (GET /v1/models)")
        if not model.startswith(ROUTED_PREFIXES):
            raise BatteryError(
                f"model {model!r} is an OpenAI slug",
                "the router reaches OpenAI only with the caller's Codex sign-in, which this "
                "battery does not send; choose another model",
            )
        if "tools" in battery:  # any value, even an empty list: the critic sends none
            raise BatteryError("the critic sends no tools")
        check_endpoints(battery)
        if battery.get("reasoning") not in (None, *EFFORTS):
            raise BatteryError(f"battery.reasoning is one of {', '.join(EFFORTS)}")
        if battery.get("fallback") not in (None, *FALLBACKS):
            raise BatteryError("battery.fallback is 'none' or left out")
        budget = battery.get("thinkingBudget")
        if budget is not None and not (
            isinstance(budget, int)
            and not isinstance(budget, bool)
            and LEAST_THINKING <= budget <= MOST_THINKING
        ):
            raise BatteryError(
                "battery.thinkingBudget is a whole number of tokens from 1,024 to 999,999"
            )
        for key in ("fallback", "thinkingBudget"):
            if battery.get(key) is not None and not model.startswith(CLAUDE):
                raise BatteryError(
                    f"battery.{key} applies only to an anthropic/ model",
                    "the router keeps only Claude's calls on Anthropic's API; leave it out",
                )
        if budget is not None and battery.get("reasoning") is not None:
            raise BatteryError(
                "battery.reasoning and battery.thinkingBudget cannot both be set",
                "a thinking budget replaces the effort, which the router then does not send; "
                "keep one",
            )
        check_output(battery)
        named = battery.get("trainsOnInputs", [])
        if not (isinstance(named, list) and all(isinstance(m, str) and m for m in named)):
            raise BatteryError("battery.trainsOnInputs lists the model slugs that may train")
        _token()  # no token, no run: refuse before the first call, not at each
        # A router without the policy could reach an endpoint that keeps data,
        # and one without pins could spread a quorum: either refuses the run.
        # What served each call is asked only of a router that reports it.
        needed = bool(_policy(battery) or _pinned(battery) or _routing(battery))
        try:
            listed = capabilities(self.health, self.timeout)
        except BatteryError:
            if needed:
                raise
            listed = {}
        taken = listed.get("dataPolicies")
        if _policy(battery) and not (isinstance(taken, list) and DATA_POLICY in taken):
            raise BatteryError(
                "the router takes no data policy",
                "update the router, so that each call reaches only endpoints that keep no data",
            )
        if _pinned(battery) and listed.get("endpointPins") is not True:
            raise BatteryError(
                "the router takes no endpoint pins",
                "update the router, or leave battery.endpoints out",
            )
        fallbacks = listed.get("fallbackPolicies")
        if battery.get("fallback") is not None and not (
            isinstance(fallbacks, list) and battery["fallback"] in fallbacks
        ):
            raise BatteryError(
                "the router takes no fallback policy",
                "update the router, or leave battery.fallback out",
            )
        if budget is not None and listed.get("thinkingBudgets") is not True:
            raise BatteryError(
                "the router takes no thinking budget",
                "update the router, or leave battery.thinkingBudget out",
            )
        reports = listed.get("reports")
        self.reports = isinstance(reports, list) and "provider" in reports

    def check_cap(self, frame: Frame, cap: int) -> None:
        """Refuse, before any call, a cap on each answer that leaves the
        frame's thinking budget no room: the cap holds the thinking and the
        answer both, and Anthropic takes a budget only below it."""
        over = over_cap(frame.battery, cap)
        if over:
            raise BatteryError(over, "raise --output-tokens above the budget, or lower the budget")

    def observe(self, frame: Frame, prompt: str, max_output_tokens: int) -> Observation:
        """One call through the router: the prompt under the frame's
        instruction, answered to its schema; the label at the frame's
        pointer, or an opening that says why there is none."""
        body = payload(frame, prompt, max_output_tokens)
        text, usage, opening, served = self._call(frame.battery, body)
        if opening:
            return Observation(label=None, opening=opening, raw=text, usage=usage, served=served)
        label, opening = read_label(text, frame)
        if label is None:
            return Observation(label=None, opening=opening, raw=text, usage=usage, served=served)
        return Observation(label=label, raw=text, usage=usage, served=served)

    def _call(self, battery: dict, body: dict) -> tuple[str, dict[str, int], str | None, str]:
        """One request through the router, with the battery line's headers:
        the answer's text, its usage, an opening when there is no answer to
        read, and what served it. The battery's `observe` and a maker share
        it."""
        over = over_cap(battery, body.get("max_output_tokens", 0))
        if over:  # the router would refuse it: no call is made
            return "", {}, over, ""
        request = urllib.request.Request(
            self.url,
            data=json.dumps(body).encode(),
            method="POST",
            headers={
                "content-type": "application/json",
                "x-codex-router-token": _token(),
                **_policy(battery),
                **_pinned(battery),
                **_routing(battery),
                **({"x-codex-router-report": "provider"} if self.reports else {}),
            },
        )
        deadline = self.clock() + self.timeout
        try:
            with opened(request, self.timeout) as response:
                if response.headers.get("x-codex-router-diagnostic"):
                    diagnostic = response.headers["x-codex-router-diagnostic"][:200]
                    if diagnostic == NO_ENDPOINT_WITHOUT_DATA:
                        opening = (
                            "no endpoint that keeps no data serves this model (the router's "
                            "provider setting); naming it under trainsOnInputs allows one "
                            "that may train"
                        )
                        return "", {}, opening, ""
                    return "", {}, f"the router reports {diagnostic!r}", ""
                lines = _lines(response, deadline, self.clock)
                endpoints = battery.get("endpoints") or []
                pin = endpoints[0] if len(endpoints) == 1 else None
                return parse_stream(lines, deadline, self.clock, pin)
        except urllib.error.HTTPError as error:
            # only a refusal whose body says why is read: 409 data_policy, 429 the
            # provider's limit, as the router passes it on, 502 anthropic_refused
            said = {}
            if error.code in (409, 429, 502):
                said = _refusal(read_error(error, deadline, self.clock))
            if error.code == 429:
                message = said.get("message")
                if isinstance(message, str) and message:
                    return "", {}, f"the router answered 429 ({message[:200]!r})", ""
            if error.code == 409 and said.get("code") == "data_policy":
                model = battery["model"]
                opening = f"the router refused model {model!r}, whose provider trains on its inputs"
                return "", {}, opening, ""
            if error.code == 502 and said.get("code") == "anthropic_refused":
                reason = said.get("reason")
                opening = "Anthropic's API refused the call, and the battery line keeps it there"
                if isinstance(reason, str) and reason:
                    opening = (
                        f"Anthropic's API refused the call ({reason[:200]!r}), and the battery "
                        "line keeps it there"
                    )
                return "", {}, opening, ""
            return "", {}, f"the router answered {error.code}", ""
        except (TimeoutError, urllib.error.URLError, OSError) as error:
            reason = getattr(error, "reason", error)
            if isinstance(reason, TimeoutError):
                return "", {}, "the call passed its timeout", ""
            return "", {}, f"the router could not be reached ({type(reason).__name__})", ""
