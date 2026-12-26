"""Optional Postgres persistence, split by what is stored.

The rest of the app keeps calling `db.<function>`: every function is
re-exported here, so no caller needed to change. If DATABASE_URL is not set,
or the database is unreachable, every function is a no-op and the app runs
with in-memory state only (see connection.py).
"""

from db import connection  # noqa: F401  (tests swap connection._engine)
from db.accounts import get_subscription, upsert_subscription, upsert_user  # noqa: F401
from db.catalog import delete_catalog_entry, list_catalog_entries, load_catalog_entry, save_catalog_entry  # noqa: F401
from db.connection import init_db, is_enabled  # noqa: F401
from db.lessons import (  # noqa: F401
    count_lessons_this_month,
    delete_lesson,
    insert_lesson,
    insert_message,
    list_lessons_for_user,
    load_lesson,
    load_messages,
    update_lesson_plan_state,
    update_lesson_state,
)
from db.syllabi import insert_syllabus, list_syllabi_for_user, load_syllabus, update_syllabus_lessons  # noqa: F401
from db.tracks import list_tracks_for_user, load_track, save_track  # noqa: F401
