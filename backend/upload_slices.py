"""Taking the part of an uploaded file that a unit is about.

A long file used to be read from its first page only: every unit that pointed
at it showed the whole file, and its quiz was written from the first 6,000
characters, whichever chapter the unit was about. Here the file is cut into
sections, and a unit gets the sections that share the most words with its
title and goal. No model call, no embeddings: the student's own notes mostly
use the words the units are named with, and a word match costs nothing.

The word matching knows Hebrew prefixes (ו, ה, ב, ל, מ, ש, כ), plurals and
final letters, the same way the catalog search in the web app does.
"""

import re

SLICE_CHARS = 6000      # what one unit's reading and quiz are written from
CHUNK_CHARS = 1500      # a section is cut to about this size
OUTLINE_CHARS = 1200    # what the track builder is shown of a long file

_FINALS = str.maketrans("ךםןףץ", "כמנפצ")
_NIQQUD = re.compile(r"[\u0591-\u05C7'’׳]")
_PREFIXES = "והבלמשכ"
_HEADING = re.compile(r"^(#{1,6}\s|(פרק|שיעור|יחידה|נושא|חלק|chapter|section|lesson|part)\s*\d*\s*[:.\-]?\s)", re.I)


def _words(text: str) -> list[str]:
    text = _NIQQUD.sub("", (text or "").lower()).translate(_FINALS)
    return [w for w in re.split(r"[^\w+#]+", text) if w]


_FILLER = set(_words(
    "להבין ללמוד לימוד להיות להפוך מאפס רוצה אני את של על עם איך קורס מבוא יסודות יחידה פרק שיעור "
    "קריאה בוחן דיון נושא חלק מתחילים מתקדמים"))


def _stems(word: str) -> set[str]:
    """The word as written, without up to two attached prefixes, and without a plural or feminine ending."""
    out = {word}
    rest = word
    for _ in range(2):
        if len(rest) > 3 and rest[0] in _PREFIXES:
            rest = rest[1:]
            out.add(rest)
        else:
            break
    for form in list(out):
        single = re.sub(r"(ימ|ות|ה|s)$", "", form)
        if single != form and len(single) >= 3:
            out.add(single)
    return out


def _keywords(query: str) -> set[str]:
    return {w for w in _words(query) if len(w) >= 2 and not (_stems(w) & _FILLER)}


def _split_long(paragraph: str) -> list[str]:
    """A paragraph longer than a section is cut at the last space before the limit."""
    parts = []
    while len(paragraph) > CHUNK_CHARS:
        cut = paragraph.rfind(" ", 0, CHUNK_CHARS)
        cut = cut if cut > CHUNK_CHARS // 2 else CHUNK_CHARS
        parts.append(paragraph[:cut].strip())
        paragraph = paragraph[cut:].strip()
    return parts + ([paragraph] if paragraph else [])


def _sections(text: str) -> list[tuple[str, str]]:
    """(heading it belongs to, text) in file order. A heading starts a new section; paragraphs
    are merged up to CHUNK_CHARS; the part of a long chapter after its first section keeps
    the chapter's heading, so it is still found by what the chapter is called."""
    out, current, heading, current_heading = [], "", "", ""
    for raw in re.split(r"\n\s*\n", (text or "").strip()):
        for paragraph in _split_long(raw.strip()):
            starts_section = bool(_HEADING.match(paragraph))
            if current and (starts_section or len(current) + len(paragraph) + 2 > CHUNK_CHARS):
                out.append((current_heading, current))
                current = ""
            if starts_section:
                heading = paragraph.split("\n", 1)[0].strip()
            if not current:
                current_heading = heading
            current = f"{current}\n\n{paragraph}" if current else paragraph
    if current:
        out.append((current_heading, current))
    return out


def chunks(text: str) -> list[str]:
    return [section for _, section in _sections(text)]


def _title(section: str) -> str:
    first = section.strip().split("\n", 1)[0].strip()
    return first[:70]


def outline(text: str, budget: int = OUTLINE_CHARS) -> str:
    """What a builder needs to split a long file between units: where its parts start.
    The headings when the file has them, otherwise the start of each section.
    A short file is shown whole."""
    text = (text or "").strip()
    if len(text) <= budget:
        return text
    sections = chunks(text)
    headed = [_title(s) for s in sections if _HEADING.match(s)]
    titles = headed if len(headed) >= 3 else [_title(s) for s in sections]
    average = max(1, sum(len(t) + 3 for t in titles) // len(titles))
    fit = max(3, budget // average)
    if len(titles) > fit:  # keep an even spread over the whole file, not only its beginning
        titles = [titles[round(i * (len(titles) - 1) / (fit - 1))] for i in range(fit)]
    return " | ".join(titles)[:budget]


def relevant(text: str, query: str, budget: int = SLICE_CHARS) -> str:
    """The sections of `text` most about `query`, in file order, within `budget`.
    A file that fits is returned whole; when nothing matches, the beginning, as before."""
    text = (text or "").strip()
    if len(text) <= budget:
        return text
    wanted = _keywords(query)
    scored = []
    for position, (heading, section) in enumerate(_sections(text)):
        have = set().union(*(_stems(w) for w in _words(f"{heading} {section}")))
        hits = sum(1 for k in wanted if _stems(k) & have)
        scored.append((hits, position, section))
    if not any(hits for hits, _, _ in scored):
        return text[:budget]
    picked, used = [], 0
    for hits, position, section in sorted(scored, key=lambda s: (-s[0], s[1])):
        if hits == 0 or used + len(section) + 2 > budget:
            continue
        picked.append((position, section))
        used += len(section) + 2
    return "\n\n".join(section for _, section in sorted(picked))
