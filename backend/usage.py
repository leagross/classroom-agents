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

import agents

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


# Prompt caching: writing a prefix to the cache costs more than plain input,
# reading it back costs a fraction. As multiples of the input price; assumptions,
# like the table above.
CACHE_WRITE = 1.25
CACHE_READ = {"haiku": 0.1, "sonnet": 0.05, "opus": 0.05}

FIELDS = ("input", "output", "calls", "cache_read", "cache_write")

# Which job a call was doing, told by its system prompt, so that "where does the
# money go" needs nothing from the callers.
KINDS = {
    "VERIFIER": "בדיקת עובדות", "DISCUSSION_GATE": "בדיקת נושא בדיון", "QUIZ": "בוחן שיעור",
    "FLASHCARDS": "כרטיסיות", "LESSON_PLAN": "מערך שיעור", "DIAGNOSTIC": "אבחון", "SLIDES": "שקופיות",
    "SYLLABUS": "סילבוס", "TRACK_BUILDER": "בניית מסלול", "TRACK_COVERAGE": "בדיקת כיסוי",
    "GOAL_ANALYSIS": "ניתוח המטרה", "PROJECT": "תכנון פרויקט", "PROJECT_CHECK": "בדיקת פרויקט",
    "PROJECT_REVIEW": "בדיקת הגשות", "TRACK_EDITOR": "עדכון מסלול", "UNIT_READING": "כתיבת חומר",
    "UNIT_QUIZ": "כתיבת בוחן", "UNIT_PROJECT_BRIEF": "הנחיות לפרויקטון", "EXERCISE_BUILDER": "בניית תרגיל",
    "EXERCISE_CHECK": "בדיקת תרגיל", "AFTER_FEEDBACK": "משוב ושיעורי בית", "HOMEWORK_GRADER": "בדיקת שיעורי בית",
}
_KIND_BY_PROMPT = {getattr(agents, f"{name}_SYSTEM_PROMPT"): label for name, label in KINDS.items()}
_KIND_BY_PROMPT.update({a.system_prompt: "תלמידים בכיתה" for a in agents.AGENTS_BY_KEY.values()})
_KIND_BY_PROMPT[agents.TEACHER.system_prompt] = "המורה"


def kind_of(system) -> str:
    if isinstance(system, list):  # blocks: the first one is the role's prompt
        system = system[0].get("text") if system else None
    return _KIND_BY_PROMPT.get(system, "אחר")


def _empty() -> dict:
    return dict.fromkeys(FIELDS, 0)


def _merge(table: dict, key: str, row: dict):
    mine = table.setdefault(key, _empty())
    for k in FIELDS:
        mine[k] += row.get(k, 0)


def _cost(by_model: dict):
    """None when some model has no known price: a partial sum would look like a total."""
    total = 0.0
    for model, row in by_model.items():
        price = price_for(model)
        if price is None:
            return None
        read = next((m for f, m in CACHE_READ.items() if f in model.lower()), 0.1)
        plain = row["input"] - row["cache_read"] - row["cache_write"]
        paid_input = plain + row["cache_write"] * CACHE_WRITE + row["cache_read"] * read
        total += paid_input / 1e6 * price[0] + row["output"] / 1e6 * price[1]
    return round(total, 4)


def _parse_rows(rows) -> dict:
    out = {}
    for key, row in (rows or {}).items():
        try:
            out[str(key)] = {k: int(row.get(k, 0)) for k in FIELDS}
        except (TypeError, ValueError, AttributeError):
            continue
    return out


def price_for(model: str):
    for family, price in prices().items():
        if family in (model or "").lower():
            return price
    return None


@dataclass
class Usage:
    """Token totals per model, and the same split by the job the call did.
    "input" is all input; cache_read and cache_write are the parts of it that
    went through the prompt cache."""

    by_model: dict = field(default_factory=dict)
    by_kind: dict = field(default_factory=dict)  # {kind: {model: row}}

    def record(self, model: str, input_tokens: int, output_tokens: int, kind: str = "אחר",
               cache_read: int = 0, cache_write: int = 0):
        model = model or "unknown"
        row = {"input": int(input_tokens or 0), "output": int(output_tokens or 0), "calls": 1,
               "cache_read": int(cache_read or 0), "cache_write": int(cache_write or 0)}
        _merge(self.by_model, model, row)
        _merge(self.by_kind.setdefault(kind, {}), model, row)

    def add(self, other: "Usage"):
        for model, row in other.by_model.items():
            _merge(self.by_model, model, row)
        for kind, models in other.by_kind.items():
            for model, row in models.items():
                _merge(self.by_kind.setdefault(kind, {}), model, row)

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
        return _cost(self.by_model)

    def breakdown(self) -> list:
        """One line per kind of job, the most expensive first. Calls recorded
        before this split existed are in the totals only."""
        lines = []
        for kind, models in self.by_kind.items():
            lines.append({
                "kind": kind, "cost_usd": _cost(models),
                "input_tokens": sum(r["input"] for r in models.values()),
                "output_tokens": sum(r["output"] for r in models.values()),
                "cache_read_tokens": sum(r["cache_read"] for r in models.values()),
                "calls": sum(r["calls"] for r in models.values()),
            })
        return sorted(lines, key=lambda x: (x["cost_usd"] or 0, x["output_tokens"]), reverse=True)

    def to_dict(self) -> dict:
        return {"by_model": self.by_model, "by_kind": self.by_kind}

    @classmethod
    def from_dict(cls, data) -> "Usage":
        if isinstance(data, str):  # a JSON column that came back unparsed: read it rather than lose the lesson
            try:
                data = json.loads(data)
            except ValueError:
                data = None
        data = data if isinstance(data, dict) else {}
        out = cls(by_model=_parse_rows(data.get("by_model")))
        for kind, models in (data.get("by_kind") or {}).items():
            out.by_kind[str(kind)] = _parse_rows(models)
        return out

    def summary(self) -> dict:
        """The shape the web app shows."""
        return {
            "input_tokens": self.input_tokens, "output_tokens": self.output_tokens,
            "calls": self.calls, "cost_usd": self.cost_usd(), "estimate": True,
            "breakdown": self.breakdown(),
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


def record_response(model, usage_obj, system=None):
    """Add one response's reported tokens to the active meter, if there is one."""
    meter = _current.get()
    if meter is None or usage_obj is None:
        return
    read = getattr(usage_obj, "cache_read_input_tokens", 0) or 0
    write = getattr(usage_obj, "cache_creation_input_tokens", 0) or 0
    inp = (getattr(usage_obj, "input_tokens", 0) or 0) + read + write
    out = getattr(usage_obj, "output_tokens", 0) or 0
    kind = kind_of(system)
    meter.record(model, inp, out, kind=kind, cache_read=read, cache_write=write)
    log.info("[usage] call", extra={"kind": kind, "model": model, "input_tokens": inp,
                                    "output_tokens": out, "cache_read": read, "cache_write": write})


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

    def __init__(self, inner, model, system):
        self._inner, self._model, self._system = inner, model, system

    def __enter__(self):
        self._stream = self._inner.__enter__()
        return self._stream

    def __exit__(self, exc_type, exc, tb):
        try:
            if exc_type is None:
                final = self._stream.get_final_message()
                _warn_if_unfinished(self._model, final)
                record_response(self._model, final.usage, self._system)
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
            record_response(kwargs.get("model"), getattr(response, "usage", None), kwargs.get("system"))
        except Exception as e:  # noqa: BLE001
            log.warning("[usage] could not record usage: %r", e)
        return response

    def stream(self, *args, **kwargs):
        return _MeteredStream(self._messages.stream(*args, **with_thinking_room(kwargs)), kwargs.get("model"), kwargs.get("system"))

    def __getattr__(self, name):
        return getattr(self._messages, name)


class metered:
    """A client that behaves like anthropic.Anthropic but reports every call's tokens."""

    def __init__(self, client):
        self._client = client
        self.messages = _MeteredMessages(client.messages)

    def __getattr__(self, name):
        return getattr(self._client, name)
