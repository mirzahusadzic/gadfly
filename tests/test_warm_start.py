"""With calls at once, the first call of each prompt goes alone, and the
calls that share its prompt wait until it has ended: a provider that caches
a prompt can serve them from it, where calls that leave together each write
it. Prompts that differ still go side by side, and the verdict reads as one
call at a time."""

import threading
import time
from collections import Counter

import pytest

from midwife.pipeline import calls_needed, judge, run, situate
from midwife.types import Budget, Observation


class Watched:
    """Grants unless the receipt rule is in the prompt, and counts each call
    that left beside another of its prompt before any of that prompt had
    ended: one a cache could not have served."""

    name = "rules"
    concurrent = True

    def __init__(self, answer=None):
        self.answer, self.lock = answer, threading.Lock()
        self.out, self.ended, self.asked = Counter(), set(), Counter()
        self.early = self.most = 0

    def check(self, frame):
        pass

    def observe(self, frame, prompt, max_output_tokens):
        with self.lock:
            if self.out[prompt] and prompt not in self.ended:
                self.early += 1
            self.out[prompt] += 1
            self.asked[prompt] += 1
            n = self.asked[prompt]
            self.most = max(self.most, sum(1 for calls in self.out.values() if calls))
        time.sleep(0.01)
        with self.lock:
            self.out[prompt] -= 1
            self.ended.add(prompt)
        if self.answer:
            return self.answer(n)
        label = "decline" if "requires a receipt" in prompt else "grant"
        return Observation(label=label, usage={"output_tokens": 1})


@pytest.fixture
def raw(raw):
    raw["battery"] = {"kind": "rules"}
    raw["standing"] = {"quorum": 5, "agree": 4}
    return raw


@pytest.mark.parametrize(
    "asked",
    [{}, {"settle": True}, {"stop_unresolved": True}, {"short_of": "carried"}],
    ids=["plain", "settle", "stop_unresolved", "short_of"],
)
def test_the_first_call_of_each_prompt_goes_alone(raw, asked):
    frame = situate(raw)
    whole = judge(frame, run(frame, Watched(), Budget(calls=calls_needed(frame))).records)
    battery = Watched()
    result = run(frame, battery, Budget(calls=calls_needed(frame)), parallel=7, **asked)
    assert battery.early == 0
    assert battery.most > 1  # prompts that differ still leave together
    assert result.stopped is None
    if "short_of" not in asked:  # cut short, a run says only what it does not read
        assert [f.as_dict() for f in judge(frame, result.records)] == [f.as_dict() for f in whole]


def test_a_first_call_that_opens_still_lets_its_prompt_go(raw):
    # an opening ends the wait as an answer does: no call waits for ever
    def first_opens(n):
        if n == 1:
            return Observation(label=None, opening="refused", usage={"output_tokens": 0})
        return Observation(label="grant", usage={"output_tokens": 1})

    frame = situate(raw)
    battery = Watched(answer=first_opens)
    with pytest.warns(UserWarning, match="came back as openings"):
        result = run(frame, battery, Budget(calls=calls_needed(frame)), parallel=7)
    assert len(result.records) == calls_needed(frame) and battery.early == 0
