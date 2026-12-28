"""A unit built from a long uploaded file gets the part of it the unit is about."""

import json

import unit_content
from domain.curriculum import Component, ComponentKind, Source, Unit
from tests.conftest import FakeClient
from tests.test_unit_content import QUIZ
from upload_slices import SLICE_CHARS, chunks, outline, relevant


def notes(chapters=10, words_each=400):
    """Ten chapters of ~4,000 characters, each with a word found nowhere else."""
    return "\n\n".join(
        f"# פרק {i}: נושא{i}\n\n" + " ".join([f"מילהייחודית{i}"] * words_each) for i in range(1, chapters + 1))


def test_a_short_file_is_used_whole():
    assert relevant("קצר מאוד", "כל נושא") == "קצר מאוד"
    assert outline("קצר מאוד") == "קצר מאוד"


def test_headings_start_new_sections_and_long_paragraphs_are_cut():
    parts = chunks(notes(3))
    assert len(parts) >= 3 and all(len(p) <= 1600 for p in parts)
    assert parts[0].startswith("# פרק 1")
    assert sum(p.startswith("# פרק") for p in parts) == 3  # every chapter begins a section, none is glued to another


def test_the_unit_gets_its_own_chapter_not_the_first_page():
    text = notes()
    picked = relevant(text, "מילהייחודית7 נושא7")
    assert "מילהייחודית7" in picked and "מילהייחודית1 " not in picked
    assert len(picked) <= SLICE_CHARS and len(picked) < len(text)


def test_sections_come_back_in_file_order():
    text = notes()
    picked = relevant(text, "נושא2 נושא8 מילהייחודית2 מילהייחודית8")
    assert picked.index("מילהייחודית2") < picked.index("מילהייחודית8")


def test_hebrew_prefixes_plurals_and_final_letters_still_match():
    text = "# פרק 1: משתנים\n\n" + "טקסט כללי " * 500 + "\n\n# פרק 2: לולאות\n\n" + "בלולאות משתמשים כדי לחזור " * 200
    assert "לולאות" in relevant(text, "ללמוד על הלולאה")  # ה + singular of the chapter's word
    assert "משתנים" in relevant(text, "המשתנים")


def test_the_later_part_of_a_long_chapter_is_found_by_the_chapters_heading():
    # The word in the heading is not repeated in the body, and the body spans several sections.
    chapters = [f"# פרק {i}: {name}\n\n" + " ".join([f"גוף{i}"] * 900) for i, name in enumerate(["רקורסיה", "מחסניות"], 1)]
    picked = relevant("\n\n".join(chapters) + "\n\n" + "נוסף " * 3000, "רקורסיה")
    assert picked.count("גוף1") > 600 and "גוף2" not in picked  # the whole chapter, not just its first section


def test_nothing_matching_falls_back_to_the_beginning_as_before():
    text = notes()
    assert relevant(text, "בישול איטלקי") == text.strip()[:SLICE_CHARS]


def test_the_outline_is_short_and_covers_the_whole_file():
    text = notes(30)
    shown = outline(text)
    assert len(shown) <= 1200
    assert "פרק 1:" in shown and "פרק 30:" in shown  # an even spread, not only the first page


def test_a_unit_quiz_is_written_from_its_own_chapter(monkeypatch):
    seen = {}

    def quiz(prompt):
        seen["quiz"] = prompt
        return json.dumps(QUIZ)

    client = FakeClient([(lambda s, p: "כותב בוחן קצר" in s, quiz), (lambda s, p: "כותב הנחיות" in s, "הנחיות")])
    monkeypatch.setattr(unit_content, "get_client", lambda api_key=None: client)

    unit = Unit(id="u7", title="נושא7", goal="להבין את מילהייחודית7")
    unit.components = [Component(ComponentKind.READING, "קריאה", source=Source.UPLOAD, upload_id="f", minutes=10),
                       Component(ComponentKind.QUIZ, "בוחן"), Component(ComponentKind.DISCUSSION, "דיון", topic="x")]
    whole = notes()
    content = unit_content.build_unit_content(unit, None, [{"id": "f", "title": "סיכום", "text": whole}])

    reading = content["readings"]["0"]
    assert "מילהייחודית7" in reading["text"] and "מילהייחודית1 " not in reading["text"]
    assert reading["source_chars"] == len(whole) and len(reading["text"]) <= SLICE_CHARS  # what is shown is what the quiz saw
    assert "מילהייחודית7" in seen["quiz"] and "מילהייחודית1 " not in seen["quiz"]
