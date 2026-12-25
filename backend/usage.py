"""What the model calls cost: tokens per call, summed per lesson and per track.

The key is the student's own, so this is their money. Every call to the model
goes through a client that records the token counts the API reports (see
`metered`); nothing else in the code has to remember to do it.

Dollar amounts are ESTIMATES: tokens x a price table. Prices change and differ
by plan, so the table is a default that CLASSROOM_PRICES can override, and a
model with no known price shows tokens only rather than a made-up cost.
"""

import logging
import contextlib
import contextvars
import json
import os
from dataclasses import dataclass, field

log = logging.getLogger("usage")

# USD per million tokens (input, output), by model family: matched on a
# substring of the model name. These are assumptions to check against the
# current price list; override with CLASSROOM_PRICES='{"sonnet": [3, 15]}'.
DEFAULT_PRICES = {"haiku": (0.1, 0.5), "sonnet": (2.0, 10.0), "opus": (4.0, 20.0)}


def prices() -> dict:
    table = dict(DEFAULT_PRICES)
    try:
        for family, (inp, out) in json.loads(os.environ.get("CLASSROOM_PRICES", "{}")).items():
            table[family] = (float(inp), float(out))
    except (ValueError, TypeError):
        log.warning("[usage] CLASSROOM_PRICES is not valid JSON of {family: [input, output]}; using the defaults")
    return table


def price_for(model: str):
    for family, price in prices().items():
        if family in (model or "").lower():
            return price
    return None


@dataclass
class Usage:
    """Token totals per model: {model: {"input": n, "output": n, "calls": n}}."""

    by_model: dict = field(default_factory=dict)

    def record(self, model: str, input_tokens: int, output_tokens: int):
        row = self.by_model.setdefault(model or "unknown", {"input": 0, "output": 0, "calls": 0})
        row["input"] += int(input_tokens or 0)
        row["output"] += int(output_tokens or 0)
        row["calls"] += 1

    def add(self, other: "Usage"):
        for model, row in other.by_model.items():
            mine = self.by_model.setdefault(model, {"input": 0, "output": 0, "calls": 0})
            for k in mine:
                mine[k] += row[k]

    @property
    def input_tokens(self) -> int:
        return sum(r["input"] for r in self.by_model.values())

    @property
    def output_tokens(self) -> int:
        return sum(r["output"] for r in self.by_model.values())

    @property
    def calls(self) -> int:
        return sum(r["calls"] for r in self.by_model.values())

    def cost_usd(self):
        """None when some model has no known price: a partial sum would look like a total."""
        total = 0.0
        for model, row in self.by_model.items():
            price = price_for(model)
            if price is None:
                return None
            total += row["input"] / 1e6 * price[0] + row["output"] / 1e6 * price[1]
        return round(total, 4)

    def to_dict(self) -> dict:
        return {"by_model": self.by_model}

    @classmethod
    def from_dict(cls, data) -> "Usage":
        out = cls()
        for model, row in ((data or {}).get("by_model") or {}).items():
            try:
                out.by_model[str(model)] = {k: int(row.get(k, 0)) for k in ("input", "output", "calls")}
            except (TypeError, ValueError, AttributeError):
                continue
        return out

    def summary(self) -> dict:
        """The shape the web app shows."""
        return {
            "input_tokens": self.input_tokens, "output_tokens": self.output_tokens,
            "calls": self.calls, "cost_usd": self.cost_usd(), "estimate": True,
        }


# ---- recording --------------------------------------------------------------

_current: contextvars.ContextVar = contextvars.ContextVar("usage_meter", default=None)


@contextlib.contextmanager
def measure():
    """Everything the model is asked inside this block is added to the yielded Usage."""
    meter = Usage()
    token = _current.set(meter)
    try:
        yield meter
    finally:
        _current.reset(token)


def activate(meter: Usage):
    return _current.set(meter)


def deactivate(token):
    _current.reset(token)


def record_response(model, usage_obj):
    """Add one response's reported tokens to the active meter, if there is one."""
    meter = _current.get()
    if meter is None or usage_obj is None:
        return
    inp = (getattr(usage_obj, "input_tokens", 0) or 0) + (getattr(usage_obj, "cache_creation_input_tokens", 0) or 0) \
        + (getattr(usage_obj, "cache_read_input_tokens", 0) or 0)
    meter.record(model, inp, getattr(usage_obj, "output_tokens", 0) or 0)


# The models think before they answer, and thinking counts against max_tokens.
# Each caller's max_tokens is the size of the ANSWER it expects; without room on
# top, a short limit can be spent entirely on thinking and the reply arrives
# empty or cut off. A higher ceiling costs nothing by itself: only tokens
# actually produced are billed.
THINKING_ROOM = 8000
NON_STREAMING_LIMIT = 21_000  # above this the SDK refuses a non-streaming call


def with_thinking_room(kwargs: dict) -> dict:
    asked = kwargs.get("max_tokens")
    if not asked:
        return kwargs
    return {**kwargs, "max_tokens": max(asked, min(asked + THINKING_ROOM, NON_STREAMING_LIMIT))}


def _warn_if_unfinished(model, response):
    """Say why a reply is unusable, whichever caller then rejects it."""
    stop = getattr(response, "stop_reason", None)
    blocks = [getattr(b, "type", "?") for b in (getattr(response, "content", None) or [])]
    if stop in ("max_tokens", "refusal") or "text" not in blocks:
        log.warning("[model] no complete answer: stop_reason=%s blocks=%s", stop, blocks, extra={"model": model})


class _MeteredStream:
    """Wraps anthropic's messages.stream(): usage is only known once the stream ends."""

    def __init__(self, inner, model):
        self._inner, self._model = inner, model

    def __enter__(self):
        self._stream = self._inner.__enter__()
        return self._stream

    def __exit__(self, exc_type, exc, tb):
        try:
            if exc_type is None:
                final = self._stream.get_final_message()
                _warn_if_unfinished(self._model, final)
                record_response(self._model, final.usage)
        except Exception as e:  # noqa: BLE001 — measuring must never break a lesson
            log.warning("[usage] could not read streamed usage: %r", e)
        return self._inner.__exit__(exc_type, exc, tb)


class _MeteredMessages:
    def __init__(self, messages):
        self._messages = messages

    def create(self, *args, **kwargs):
        response = self._messages.create(*args, **with_thinking_room(kwargs))
        _warn_if_unfinished(kwargs.get("model"), response)
        try:
            record_response(kwargs.get("model"), getattr(response, "usage", None))
        except Exception as e:  # noqa: BLE001
            log.warning("[usage] could not record usage: %r", e)
        return response

    def stream(self, *args, **kwargs):
        return _MeteredStream(self._messages.stream(*args, **with_thinking_room(kwargs)), kwargs.get("model"))

    def __getattr__(self, name):
        return getattr(self._messages, name)


class metered:
    """A client that behaves like anthropic.Anthropic but reports every call's tokens."""

    def __init__(self, client):
        self._client = client
        self.messages = _MeteredMessages(client.messages)

    def __getattr__(self, name):
        return getattr(self._client, name)
