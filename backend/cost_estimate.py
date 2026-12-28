"""A price range for a track, before anything is built.

Nothing has been measured on a real model yet, so every number here is an
assumption about the pipeline's shape, written down in one place and shown to
the student as a RANGE. Once real tracks exist, `usage` on a finished record
holds the true figures and these constants can be calibrated against them.

What is counted: the build (goal analysis, the builder, the coverage reviewer,
up to MAX_ROUNDS fix rounds) and then studying (a unit's reading, its
fact-check, and its quiz, written when the student first opens the unit).
Discussion and project work depend on how much the student writes, so they are
left out and the screen says so.
"""

from agent_calls import MODEL
from track_builder import BUILDER_MAX_TOKENS, MAX_ROUNDS
from usage import Usage

# Assumed unit length in minutes (a unit is a reading, a short quiz, a discussion).
UNIT_MINUTES = (15, 30)

# Hebrew costs many tokens per word; these are rough per-call sizes.
ANALYSIS = (700, 400)                 # (input, output)
BUILDER_BASE_IN = 2500                # system prompt + goal + profile
BUILDER_IN_PER_SOURCE = 45            # one "title | url" line
BUILDER_OUT_PER_UNIT = (350, 650)     # JSON for one unit with its components
REVIEW = (900, 250)                   # coverage reviewer; input grows with the outline
REVIEW_IN_PER_UNIT = 60
UPLOAD_EXCERPT_TOKENS = 500           # per uploaded file; the builder sees only the start of each section
SOURCES_FOUND = 12                    # typical; the client searches per sub-topic

# Per unit, when the student first opens it.
STUDY_IN = (3500, 7000)               # reading request + fact-check reads the text + quiz reads the text
STUDY_OUT = (2200, 4500)              # reading (capped at 3000) + quiz + verifier verdicts


def _usage(inp: int, out: int, calls: int) -> Usage:
    u = Usage()
    u.by_model[MODEL] = {"input": int(inp), "output": int(out), "calls": calls,
                         "cache_read": 0, "cache_write": 0}
    return u


def _view(low: Usage, high: Usage) -> dict:
    return {"low": low.summary(), "high": high.summary()}


def estimate(minutes: int, uploads: int = 0) -> dict:
    minutes = max(30, min(int(minutes), 20_000))
    units_low = max(1, round(minutes / UNIT_MINUTES[1]))
    units_high = max(units_low, round(minutes / UNIT_MINUTES[0]))
    extra_in = uploads * UPLOAD_EXCERPT_TOKENS + SOURCES_FOUND * BUILDER_IN_PER_SOURCE

    def build(units: int, rounds: int, per_unit_out: int) -> Usage:
        inp, out, calls = ANALYSIS[0], ANALYSIS[1], 1
        for r in range(rounds):
            builder_out = min(BUILDER_MAX_TOKENS, units * per_unit_out)
            # a revision also re-reads the previous outline and the reviewers' notes
            inp += BUILDER_BASE_IN + extra_in + (units * REVIEW_IN_PER_UNIT if r else 0)
            out += builder_out
            inp += REVIEW[0] + units * REVIEW_IN_PER_UNIT
            out += REVIEW[1]
            calls += 2
        return _usage(inp, out, calls)

    build_low = build(units_low, 1, BUILDER_OUT_PER_UNIT[0])
    build_high = build(units_high, MAX_ROUNDS, BUILDER_OUT_PER_UNIT[1])
    study_low = _usage(units_low * STUDY_IN[0], units_low * STUDY_OUT[0], units_low * 3)
    study_high = _usage(units_high * STUDY_IN[1], units_high * STUDY_OUT[1], units_high * 5)

    return {
        "units": {"low": units_low, "high": units_high},
        "build": _view(build_low, build_high),
        "study": _view(study_low, study_high),
        "model": MODEL,
        "left_out": ["דיון בכיתה", "שיעורים בכיתה החיה", "עבודה על הפרויקט", "טוקני החשיבה של המודל (יכולים להגדיל משמעותית)"],
        "estimate": True,
    }
