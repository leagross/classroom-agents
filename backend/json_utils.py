"""Shared helper for parsing structured JSON out of a model response.

Used by both quiz.py (JSON array) and lesson_plan.py (JSON object) — the
model is instructed to return raw JSON in both cases, so the extraction
rules are identical and belong in exactly one place.
"""

import json


def extract_json(raw: str):
    """Models occasionally wrap raw JSON in a ```json code fence anyway —
    strip that defensively before parsing instead of failing over a
    formatting slip."""
    text = raw.strip()
    if text.startswith("```"):
        text = text.strip("`")
        if text.startswith("json"):
            text = text[4:]
        text = text.strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        # The model sometimes adds a sentence before or after the JSON. Take
        # the first complete object or array that starts anywhere in the text.
        decoder = json.JSONDecoder()
        for i, ch in enumerate(text):
            if ch in "{[":
                try:
                    return decoder.raw_decode(text, i)[0]
                except json.JSONDecodeError:
                    continue
        raise
