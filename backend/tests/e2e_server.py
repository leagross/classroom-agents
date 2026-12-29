"""The real app with a scripted model, for the browser (Playwright) tests.

    python tests/e2e_server.py            # port from E2E_PORT, default 8765

Everything is real — routes, state machines, the database-less repository, the
built web app — except the Anthropic client, which answers from a script keyed
on the system prompt. Nothing here touches the network.
"""

import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

os.environ.setdefault("RATE_LIMIT_SCALE", "100")  # before main is imported

import uvicorn  # noqa: E402

import agent_calls  # noqa: E402
import main  # noqa: E402
import track_builder as tb  # noqa: E402
from domain.teacher_actions import BOARD_MARKER, UNDERSTOOD_MARKER  # noqa: E402
from tests.conftest import FakeClient, is_verifier  # noqa: E402
from tests.test_after_lesson import EXERCISE  # noqa: E402
from tests.helpers import valid_track  # noqa: E402,F401
from tests.test_discussion import Talk  # noqa: E402
from tests.test_orchestrator_pipeline import PLAN  # noqa: E402
from tests.test_project import ONE_UNIT, project  # noqa: E402
from tests.test_track_service import ANALYSIS  # noqa: E402
from tests.test_unit_content import Script, rich_track  # noqa: E402

REVIEW = json.dumps({"verdict": "accepted", "met": ["הוגש קוד"], "missing": [], "feedback": "יפה מאוד"})
# A session whose topic carries this marker gets a Python exercise instead of
# the default JavaScript one — lets a Playwright test exercise the real
# Pyodide runner (web/public/pyodide/) without touching every other test.
PYTHON_TOPIC_MARKER = "קורס-python-e2e"
PYTHON_EXERCISE = {"track": "code", "language": "python", "title": "תרגיל Python",
                   "instructions": "כתוב קוד שמדפיס 2", "criteria": ["הדפיס 2"]}


# First match wins, so the live-lesson rules go first: the track/unit/discussion
# helpers below also answer "the teacher" generically and would shadow them.
LESSON_RULES = [
    (is_verifier, "תקין"),
    (lambda s, p: '"המורה" בכיתה' in s and "שאלת הבדיקה" in p and "אחת מהשתיים" in p,
     f"כל הכבוד, הבנת.\n{UNDERSTOOD_MARKER}"),
    (lambda s, p: '"המורה" בכיתה' in s and "במהלך דיון" not in p and "נושא הדיון" not in p,
     f"זה ההסבר של המורה.\n\n**שלב 1:** חיבור\n- נקודה ראשונה\n- נקודה שנייה\n{BOARD_MARKER}\n• נקודה מרכזית"),
]

SCRIPT = [
    *LESSON_RULES,
    ANALYSIS,
    (lambda s, p: "בונה תרגיל אחד" in s and PYTHON_TOPIC_MARKER in p, json.dumps(PYTHON_EXERCISE)),
    (lambda s, p: "בונה תרגיל אחד" in s, json.dumps(EXERCISE)),
    (lambda s, p: "בודק פתרון" in s, json.dumps({"verdict": "accepted", "feedback": "עובד"})),
    (lambda s, p: "בסוף שיעור ותרגול" in s, json.dumps({"feedback": "כל הכבוד", "homework": "כתוב עוד"})),
    (lambda s, p: "בודק שיעורי בית" in s, json.dumps({"grade": 90, "feedback": "טוב", "gaps": []})),
    (lambda s, p: "בונה מסלולי" in s, json.dumps(rich_track())),
    (lambda s, p: "מבקר כיסוי" in s, json.dumps({"issues": []})),
    (lambda s, p: "בודק עקביות" in s, json.dumps({"issues": []})),
    (lambda s, p: "מתכנן פרויקט" in s, json.dumps(project(ONE_UNIT))),
    (lambda s, p: "בודק הגשות" in s, REVIEW),
    (lambda s, p: "מתכנן מערכי שיעור" in s, json.dumps(PLAN)),
    *Script().rules(),
    *Talk().rules()[1:],
    (lambda s, p: True, "תגובה של תלמיד מהכיתה."),
]


def install_fake_model():
    client = FakeClient(SCRIPT)
    import usage

    metered_client = usage.metered(client)
    stub = lambda api_key=None: metered_client  # noqa: E731
    original = agent_calls.get_client
    import sys as _sys
    for module in list(_sys.modules.values()):
        if module is not None and getattr(module, "get_client", None) is original:
            module.get_client = stub
    # No link-liveness check: the links in the scripted track are not real.
    tb.default_reviewers = lambda: [tb.review_coverage]


if __name__ == "__main__":
    install_fake_model()
    uvicorn.run(main.app, port=int(os.environ.get("E2E_PORT", "8765")), log_level="warning")
