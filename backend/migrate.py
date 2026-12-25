from sqlalchemy import text

from app.database.session import get_engine

STATEMENTS = (
    "ALTER TABLE queries ADD COLUMN IF NOT EXISTS recent_count FLOAT NOT NULL DEFAULT 0.0",
    "ALTER TABLE queries ADD COLUMN IF NOT EXISTS last_decay_at TIMESTAMPTZ NOT NULL DEFAULT NOW()",
    "ALTER TABLE queries ADD COLUMN IF NOT EXISTS last_searched_at TIMESTAMPTZ NOT NULL DEFAULT NOW()",
    # The expression index on the trending score is never used by the (read-time decayed) ranking
    # and only costs write maintenance, so older databases drop it.
    "DROP INDEX IF EXISTS idx_trending_score",
)


def migrate() -> None:
    # One transaction; an error propagates so that a deployment script sees a non-zero exit code.
    with get_engine().begin() as conn:
        for statement in STATEMENTS:
            conn.execute(text(statement))
    print("Migration completed successfully.")


if __name__ == "__main__":
    migrate()
