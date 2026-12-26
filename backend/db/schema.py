"""Table definitions and the idempotent migrations for databases created earlier."""

STATEMENTS = [
    """
    CREATE TABLE IF NOT EXISTS course_catalog (
        id TEXT PRIMARY KEY,
        data TEXT NOT NULL,
        updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS lessons (
        id TEXT PRIMARY KEY,
        topic TEXT NOT NULL,
        pool_keys TEXT NOT NULL,
        round_count INTEGER NOT NULL DEFAULT 0,
        pool_turn_index INTEGER NOT NULL DEFAULT 0,
        next_jester_round INTEGER NOT NULL,
        user_email TEXT,
        created_at TIMESTAMPTZ NOT NULL DEFAULT now()
    )
    """,
    # Older deployments created the table before these columns existed.
    "ALTER TABLE lessons ADD COLUMN IF NOT EXISTS user_email TEXT",
    "CREATE INDEX IF NOT EXISTS idx_lessons_user_email ON lessons(user_email)",
    "ALTER TABLE lessons ADD COLUMN IF NOT EXISTS plan TEXT",
    "ALTER TABLE lessons ADD COLUMN IF NOT EXISTS activity_index INTEGER NOT NULL DEFAULT 0",
    "ALTER TABLE lessons ADD COLUMN IF NOT EXISTS autonomous_turns_used INTEGER NOT NULL DEFAULT 0",
    "ALTER TABLE lessons ADD COLUMN IF NOT EXISTS awaiting_user BOOLEAN NOT NULL DEFAULT true",
    # The teacher's explicit mode (domain/teacher_mode.py). Before this column
    # existed, the mode had to be guessed from awaiting_user/activity_index,
    # which cannot distinguish "about to teach" from "re-teaching after a
    # misunderstanding" from "mid-chatter" — so a restart mid-activity
    # re-taught material the student had already heard. NULL means a row
    # written before this column existed; SessionRepository derives a safe
    # mode for those (see _mode_from_legacy_row).
    "ALTER TABLE lessons ADD COLUMN IF NOT EXISTS teacher_mode TEXT",
    "ALTER TABLE lessons ADD COLUMN IF NOT EXISTS resume_mode TEXT",
    "ALTER TABLE lessons ADD COLUMN IF NOT EXISTS homework_delivered BOOLEAN NOT NULL DEFAULT false",
    # Token usage so far, as JSON (usage.py). NULL for lessons from before it existed.
    "ALTER TABLE lessons ADD COLUMN IF NOT EXISTS usage TEXT",
    # Stages 4-7 (after_lesson.py), as JSON. NULL until the student opens them.
    "ALTER TABLE lessons ADD COLUMN IF NOT EXISTS after_lesson TEXT",
    """
    CREATE TABLE IF NOT EXISTS tracks (
        id TEXT PRIMARY KEY,
        user_email TEXT,
        data TEXT NOT NULL,
        updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS messages (
        id SERIAL PRIMARY KEY,
        lesson_id TEXT NOT NULL REFERENCES lessons(id) ON DELETE CASCADE,
        agent_key TEXT NOT NULL,
        display_name TEXT NOT NULL,
        color TEXT NOT NULL,
        content TEXT NOT NULL,
        created_at TIMESTAMPTZ NOT NULL DEFAULT now()
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_messages_lesson_id ON messages(lesson_id)",
    """
    CREATE TABLE IF NOT EXISTS users (
        email TEXT PRIMARY KEY,
        name TEXT,
        picture TEXT,
        created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        last_login_at TIMESTAMPTZ NOT NULL DEFAULT now()
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS subscriptions (
        user_email TEXT PRIMARY KEY,
        stripe_customer_id TEXT,
        stripe_subscription_id TEXT,
        plan TEXT NOT NULL DEFAULT 'free',
        status TEXT NOT NULL DEFAULT 'none',
        current_period_end TIMESTAMPTZ,
        updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS syllabi (
        id TEXT PRIMARY KEY,
        topic TEXT NOT NULL,
        lessons TEXT NOT NULL,
        user_email TEXT,
        created_at TIMESTAMPTZ NOT NULL DEFAULT now()
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_syllabi_user_email ON syllabi(user_email)",
    # The learner profile a syllabus was built for, so each lesson's plan —
    # generated lazily, possibly days later — is written for the same student.
    "ALTER TABLE syllabi ADD COLUMN IF NOT EXISTS profile TEXT",
    "ALTER TABLE lessons ADD COLUMN IF NOT EXISTS syllabus_id TEXT",
    "ALTER TABLE lessons ADD COLUMN IF NOT EXISTS syllabus_lesson_index INTEGER",
]
