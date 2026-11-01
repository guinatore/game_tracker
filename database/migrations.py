import logging
import sqlite3

logger = logging.getLogger(__name__)

# Run in order, each once per DB: PRAGMA user_version stores how many have run.
# Append only. Editing or reordering one that has run would skip it on existing DBs.
MIGRATIONS = [
    # 1. IF NOT EXISTS: DBs made before migrations already have the table.
    """
    CREATE TABLE IF NOT EXISTS game_session (
        name TEXT NOT NULL,
        started_at TEXT NOT NULL,
        last_updated_at TEXT NOT NULL,
        activity_duration_seconds REAL NOT NULL,
        is_active_window BOOL NOT NULL
            CHECK (
                typeof(is_active_window) = 'integer'
                AND is_active_window IN (0, 1)
            ),
        idle_duration_seconds REAL NOT NULL,

        PRIMARY KEY (name, started_at)
    );
    """,
]


def migrate(con: sqlite3.Connection):
    """
    Run the migrations this DB has not run yet.

    Each one runs in a transaction with its version bump: a failed migration
    leaves neither its changes nor the new version, and runs again next time.
    """
    version = con.execute("PRAGMA user_version").fetchone()[0]
    for number, sql in enumerate(MIGRATIONS[version:], start=version + 1):
        try:
            con.executescript(f"BEGIN; {sql}; PRAGMA user_version = {number}; COMMIT;")
        except sqlite3.Error:
            if con.in_transaction:
                con.execute("ROLLBACK")
            raise
        logger.info(f"Applied DB migration {number}")
