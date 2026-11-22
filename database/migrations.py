import hashlib
import logging
import sqlite3
from dataclasses import dataclass

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Migration:
    description: str
    sql: str

    @property
    def sha256(self) -> str:
        return hashlib.sha256(self.sql.strip().encode()).hexdigest()


# Run in order, each once per DB. Append only: a migration that has run must not
# change, or migrate() refuses that DB.
MIGRATIONS = [
    Migration(
        # IF NOT EXISTS: DBs made before migrations already have the table.
        "game_session table",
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
    ),
    Migration(
        "game_session.is_idle: in the foreground with no recent input, at the last poll",
        """
        ALTER TABLE game_session ADD COLUMN is_idle BOOL NOT NULL DEFAULT 0
            CHECK (typeof(is_idle) = 'integer' AND is_idle IN (0, 1));
        """,
    ),
    Migration(
        # exe_name: see AppResolver.exe_name. name and icon_png: NULL until resolved,
        # or when the exe has none. A unique index, not a UNIQUE column: an index can
        # be dropped, when Store apps make exe_name non-unique. See docs/apps.md.
        "app table: one row per exe name, with the name and icon read from the exe",
        """
        CREATE TABLE app (
            id INTEGER PRIMARY KEY,
            exe_name TEXT NOT NULL,
            exe_path TEXT NOT NULL,
            name TEXT,
            icon_png BLOB
        );
        CREATE UNIQUE INDEX app_exe_name ON app (exe_name);
        """,
    ),
    Migration(
        # NULL for sessions written before it. Not enforced: foreign_keys is off.
        "game_session.app_id: the app the session tracks",
        """
        ALTER TABLE game_session ADD COLUMN app_id INTEGER REFERENCES app (id);
        """,
    ),
    Migration(
        # To prepare the app backfill, we allow exe_path to be NULL
        # We want old sessions to get an app id, but we can't guess their exe_path
        # until they're re-run.
        "app.exe_path nullable : re-build the table",
        """
        CREATE TABLE app_new (
            id INTEGER PRIMARY KEY,
            exe_name TEXT NOT NULL,
            exe_path TEXT,
            name TEXT,
            icon_png BLOB
        );
        INSERT INTO app_new (id, exe_name, exe_path, name, icon_png)
            SELECT id, exe_name, exe_path, name, icon_png FROM app;
        DROP TABLE app;
        ALTER TABLE app_new RENAME TO app;
        CREATE UNIQUE INDEX app_exe_name ON app (exe_name);
        """,
    ),
    Migration(
        # Session names are converted back into exe, which is the key of the app table.
        "Backfill the app table for every session with no app_id",
        """
        CREATE TEMP TABLE session_exe AS
            SELECT DISTINCT
                name,
                CASE name WHEN 'VS Code' THEN 'code.exe' ELSE lower(name) || '.exe' END
                    AS exe_name
            FROM game_session
            WHERE app_id IS NULL;
        INSERT INTO app (exe_name) SELECT exe_name FROM session_exe WHERE true
            ON CONFLICT (exe_name) DO NOTHING;
        UPDATE game_session SET app_id = (
            SELECT app.id FROM session_exe JOIN app USING (exe_name)
            WHERE session_exe.name = game_session.name
        )
        WHERE app_id IS NULL;
        DROP TABLE session_exe;
        """,
    ),
]


class MigrationMismatch(RuntimeError):
    """The DB ran migrations this code doesn't have: another branch's, or an edited one."""


def migrate(con: sqlite3.Connection):
    """
    Check the migrations this DB has run against MIGRATIONS, then run the missing ones.

    Each one runs in a transaction with its schema_migration row: a failed
    migration leaves neither, and runs again next time.
    """
    con.execute("""
        CREATE TABLE IF NOT EXISTS schema_migration (
            number INTEGER PRIMARY KEY,
            description TEXT NOT NULL,
            sha256 TEXT NOT NULL,
            applied_at TEXT NOT NULL
        )
    """)
    con.commit()
    applied = con.execute(
        "SELECT number, description, sha256 FROM schema_migration ORDER BY number"
    ).fetchall()
    for number, description, sha256 in applied:
        if number > len(MIGRATIONS):
            raise MigrationMismatch(
                f"The DB ran migration {number} ({description}), which this code doesn't have"
            )
        if sha256 != MIGRATIONS[number - 1].sha256:
            raise MigrationMismatch(
                f"Migration {number} differs from the one the DB ran ({description})"
            )

    for number, migration in enumerate(
        MIGRATIONS[len(applied) :], start=len(applied) + 1
    ):
        try:
            # executescript() takes no parameters: its BEGIN stays open for the insert.
            con.executescript(f"BEGIN; {migration.sql}")
            con.execute(
                "INSERT INTO schema_migration VALUES (?, ?, ?, datetime('now', 'localtime'))",
                (number, migration.description, migration.sha256),
            )
            con.commit()
        except sqlite3.Error:
            if con.in_transaction:
                con.rollback()
            raise
        logger.info(f"Applied DB migration {number}: {migration.description}")
