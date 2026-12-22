"""Users and Stripe subscriptions."""

from sqlalchemy import text

from db import connection


def upsert_user(email: str, name: str | None, picture: str | None):
    """Record of who has signed in — identity only. Never stores the user's
    Anthropic API key (that stays browser-only, per the app's BYOK policy)."""
    if not connection._engine:
        return
    with connection._engine.begin() as conn:
        conn.execute(
            text(
                """
                INSERT INTO users (email, name, picture)
                VALUES (:email, :name, :picture)
                ON CONFLICT (email) DO UPDATE SET
                    name = EXCLUDED.name,
                    picture = EXCLUDED.picture,
                    last_login_at = now()
                """
            ),
            {"email": email, "name": name, "picture": picture},
        )


def get_subscription(user_email: str):
    if not connection._engine:
        return None
    with connection._engine.begin() as conn:
        row = conn.execute(
            text(
                "SELECT plan, status, current_period_end, stripe_customer_id, stripe_subscription_id "
                "FROM subscriptions WHERE user_email = :email"
            ),
            {"email": user_email},
        ).mappings().first()
        return dict(row) if row else None


def upsert_subscription(
    user_email: str,
    plan: str,
    status: str,
    stripe_customer_id: str | None = None,
    stripe_subscription_id: str | None = None,
    current_period_end=None,
):
    if not connection._engine:
        return
    with connection._engine.begin() as conn:
        conn.execute(
            text(
                """
                INSERT INTO subscriptions
                    (user_email, plan, status, stripe_customer_id, stripe_subscription_id, current_period_end)
                VALUES
                    (:email, :plan, :status, :customer_id, :subscription_id, :period_end)
                ON CONFLICT (user_email) DO UPDATE SET
                    plan = EXCLUDED.plan,
                    status = EXCLUDED.status,
                    stripe_customer_id = COALESCE(EXCLUDED.stripe_customer_id, subscriptions.stripe_customer_id),
                    stripe_subscription_id = EXCLUDED.stripe_subscription_id,
                    current_period_end = EXCLUDED.current_period_end,
                    updated_at = now()
                """
            ),
            {
                "email": user_email,
                "plan": plan,
                "status": status,
                "customer_id": stripe_customer_id,
                "subscription_id": stripe_subscription_id,
                "period_end": current_period_end,
            },
        )
