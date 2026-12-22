"""The teacher's system prompt and the per-action prompts are both sent to
the model on every turn, so they must not give opposite instructions."""

from agents import TEACHER
from domain.teacher_actions import teaching_contract_for


def test_system_prompt_sets_no_length_or_teaching_style_the_actions_could_contradict():
    p = TEACHER.system_prompt
    assert "משפט-שניים" not in p  # the contract asks for detail and an example
    assert "תשובה ישירה" not in p  # the contract says explain first
    assert "גוברת" in p  # and when a style does conflict, the message's instruction wins


def test_the_contract_and_the_system_prompt_share_no_rule():
    contract = teaching_contract_for(None)
    for rule in ("קודם מסבירים", "כידוע", "דוגמה קונקרטית"):
        assert rule in contract and rule not in TEACHER.system_prompt


def test_discussion_replies_are_kept_short_by_their_own_prompt():
    import unit_discussion
    src = open(unit_discussion.__file__, encoding="utf-8").read()
    assert "2-4 משפטים" in src
