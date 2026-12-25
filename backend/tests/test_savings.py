"""The cheaper shapes of the calls: low effort, a short window for classmates,
and a cached context for discussions."""

import session_state
from agent_calls import call_agent, low_effort
from agents import STUDENT_DANI, TEACHER
from session_state import PEER_WINDOW, ChatMessage, remember


def test_only_models_that_accept_effort_are_sent_it():
    assert low_effort("claude-haiku-5-5") and low_effort("claude-sonnet-5-5")
    assert low_effort("claude-haiku-4-5") == {} and low_effort("claude-sonnet-4-5") == {}


def test_context_goes_into_a_cached_system_block(fake_anthropic):
    fake = fake_anthropic([(lambda s, p: True, "ת")])
    call_agent(TEACHER, "תמליל", api_key="k", context="חומר היחידה")
    system = fake.messages.calls[0]["system"]
    assert system[1] == {"type": "text", "text": "חומר היחידה", "cache_control": {"type": "ephemeral"}}
    assert "חומר היחידה" not in str(fake.messages.calls[0]["messages"])
    call_agent(STUDENT_DANI, "תמליל", api_key="k")
    assert fake.messages.calls[1]["system"] == STUDENT_DANI.system_prompt


def test_a_classmate_sees_only_the_latest_messages():
    session = session_state.create_session("נושא")
    for i in range(PEER_WINDOW + 3):
        remember(session, ChatMessage("user", "את/ה", "#000", f"הודעה-{i}"))
    short = session.transcript_text(PEER_WINDOW)
    assert "הודעה-2" not in short and "הודעה-3" in short and "נושא" in short
    assert "הודעה-0" in session.transcript_text()
