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
    Migration(
        # Every session has an app since migration 6, and the API groups sessions by
        # app: a NULL app_id would merge sessions of unrelated apps. SQLite can't add a
        # NOT NULL: the table is copied into a new one, by column name. DBs made before
        # migrations had another column order, and no CHECK on is_active_window: they
        # get the same table as a new DB.
        "game_session.app_id NOT NULL",
        """
        CREATE TABLE game_session_new (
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
            is_idle BOOL NOT NULL DEFAULT 0
                CHECK (typeof(is_idle) = 'integer' AND is_idle IN (0, 1)),
            app_id INTEGER NOT NULL REFERENCES app (id),

            PRIMARY KEY (name, started_at)
        );
        INSERT INTO game_session_new (
            name, started_at, last_updated_at, activity_duration_seconds,
            is_active_window, idle_duration_seconds, is_idle, app_id
        )
        SELECT
            name, started_at, last_updated_at, activity_duration_seconds,
            is_active_window, idle_duration_seconds, is_idle, app_id
        FROM game_session;
        DROP TABLE game_session;
        ALTER TABLE game_session_new RENAME TO game_session;
        """,
    ),
    Migration(
        # The poller named code.exe's sessions "VS Code" with a hand-written mapping,
        # removed since the app's name is read from its exe. New sessions are named
        # after the exe, "Code": the old ones get the same name, so an app's sessions
        # all have one name (docs/apps.md).
        "Rename the VS Code sessions to Code, their exe's name",
        """
        UPDATE game_session SET name = 'Code' WHERE name = 'VS Code';
        """,
    ),
    Migration(
        # "Active" means in the foreground with recent input: an idle session is in
        # the foreground without being active. SQLite renames the column in the
        # CHECK constraint too.
        "game_session.is_active_window renamed is_foreground_window",
        """
        ALTER TABLE game_session RENAME COLUMN is_active_window TO is_foreground_window;
        """,
    ),
    Migration(
        # When the activity happened, which a session's totals can't say: one row per
        # continuous stretch in the foreground, in one state (active or idle)
        # (docs/hourly-activity.md).
        # - app_id and session_started_at name the session the stretch belongs to:
        #   game_session's (app_id, started_at). Unique in practice (no duplicate on
        #   2026-12-12), not enforced.
        # - Read by time range, today the most: the index on ended_at reads only the
        #   rows ending after the range starts.
        "game_session_foreground_interval table, continuous stretches in the foreground",
        """
        CREATE TABLE game_session_foreground_interval (
            id INTEGER PRIMARY KEY,
            app_id INTEGER NOT NULL REFERENCES app (id),
            session_started_at TEXT NOT NULL,
            started_at TEXT NOT NULL,
            ended_at TEXT NOT NULL,
            is_idle BOOL NOT NULL
                CHECK (typeof(is_idle) = 'integer' AND is_idle IN (0, 1))
        );
        CREATE INDEX game_session_foreground_interval_ended_at
            ON game_session_foreground_interval (ended_at);
        """,
    ),
    Migration(
        # The sessions recorded before the table existed, as intervals: one active stretch
        # each, from the session's start, as long as its active time. Totals per session
        # stay exact; when inside the session is a guess. Their idle time isn't
        # backfilled, nor sessions with no active time.
        # Sessions that already have intervals are skipped, so the poller's rows are
        # never doubled. The link keeps the session's started_at as is (seconds only
        # before 2026-11); the interval's own times are to the millisecond, like the
        # poller's.
        "game_session_foreground_interval backfilled from the sessions recorded before it",
        """
        INSERT INTO game_session_foreground_interval
            (app_id, session_started_at, started_at, ended_at, is_idle)
        SELECT
            app_id,
            started_at,
            strftime('%Y-%m-%d %H:%M:%f', started_at),
            strftime(
                '%Y-%m-%d %H:%M:%f',
                julianday(started_at) + activity_duration_seconds / 86400.0
            ),
            0
        FROM game_session
        WHERE activity_duration_seconds > 0
            AND (app_id, started_at) NOT IN (
                SELECT app_id, session_started_at FROM game_session_foreground_interval
            )
        ORDER BY started_at;
        """,
    ),
    Migration(
        # /summary and /timeseries (day, week, month) read sessions by started_at
        # range. The primary key, (name, started_at), can't serve that: it is sorted by
        # name first, so each read scanned the table. 12 months by day on a simulated
        # year (6,935 sessions): 209 ms scanning, 7 ms with the index. started_at never
        # changes after the insert: a poll's upserts measured the same with it.
        "game_session_started_at index, for reads by date range",
        """
        CREATE INDEX game_session_started_at ON game_session (started_at);
        """,
    ),
    Migration(
        # The apps whose exe gave no name: the poller now names a new app after its
        # session, the exe file name without .exe, and the exe's name replaces it. The
        # older ones get their sessions' name: an app's sessions all have the same one
        # (55 apps and 55 session names in prod on 2026-12-14).
        "app.name backfilled from the sessions' name, for the apps the exe didn't name",
        """
        UPDATE app SET name = (
            SELECT max(game_session.name) FROM game_session
            WHERE game_session.app_id = app.id
        )
        WHERE name IS NULL;
        """,
    ),
    Migration(
        # Every app has a name since the previous migration. SQLite can't add a NOT NULL:
        # the table is copied into a new one.
        "app.name NOT NULL",
        """
        CREATE TABLE app_new (
            id INTEGER PRIMARY KEY,
            exe_name TEXT NOT NULL,
            exe_path TEXT,
            name TEXT NOT NULL,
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
        # The poller keys sessions by app: one open session per app, as the foreground
        # intervals already link them (app_id, session_started_at). No duplicate in prod
        # on 2026-12-14. name stays, read by nothing.
        # started_at first: the key's index also serves the reads by date range, so the
        # game_session_started_at index goes with the old table. On a simulated year
        # (6,935 sessions), 2026-12-14, the same as (app_id, started_at) with that index:
        # /timeseries 12 months by day 12.7 vs 12.8 ms, a poll's 4 upserts 285 vs 290 us.
        "game_session primary key (started_at, app_id), instead of (name, started_at)",
        """
        CREATE TABLE game_session_new (
            name TEXT NOT NULL,
            started_at TEXT NOT NULL,
            last_updated_at TEXT NOT NULL,
            activity_duration_seconds REAL NOT NULL,
            is_foreground_window BOOL NOT NULL
                CHECK (
                    typeof(is_foreground_window) = 'integer'
                    AND is_foreground_window IN (0, 1)
                ),
            idle_duration_seconds REAL NOT NULL,
            is_idle BOOL NOT NULL DEFAULT 0
                CHECK (typeof(is_idle) = 'integer' AND is_idle IN (0, 1)),
            app_id INTEGER NOT NULL REFERENCES app (id),

            PRIMARY KEY (started_at, app_id)
        );
        INSERT INTO game_session_new (
            name, started_at, last_updated_at, activity_duration_seconds,
            is_foreground_window, idle_duration_seconds, is_idle, app_id
        )
        SELECT
            name, started_at, last_updated_at, activity_duration_seconds,
            is_foreground_window, idle_duration_seconds, is_idle, app_id
        FROM game_session;
        DROP TABLE game_session;
        ALTER TABLE game_session_new RENAME TO game_session;
        """,
    ),
    Migration(
        # The name a person chose on the Apps page, NULL when they didn't. It wins over
        # app.name, which the poller rewrites from the exe at each run. Stored trimmed,
        # never empty: removing the name stores NULL.
        "app.display_name: the name a person chose, over the exe's",
        """
        ALTER TABLE app ADD COLUMN display_name TEXT
            CHECK (display_name = trim(display_name) AND display_name <> '');
        """,
    ),
    Migration(
        # app.name is the name read from the exe, else the exe file name: the two can't
        # be told apart. The file name gets its own column, from the sessions' name:
        # every app has sessions, and they all have that name (55 apps in prod on
        # 2026-12-14, none with two session names).
        "app.exe_stem: the exe file name without .exe, from the sessions' name",
        """
        ALTER TABLE app ADD COLUMN exe_stem TEXT;
        UPDATE app SET exe_stem = (
            SELECT max(game_session.name) FROM game_session
            WHERE game_session.app_id = app.id
        );
        """,
    ),
    Migration(
        # The table is copied into a new one: SQLite can't drop a NOT NULL, nor add one.
        "app.name renamed exe_version_info_name and nullable, app.exe_stem NOT NULL",
        """
        CREATE TABLE app_new (
            id INTEGER PRIMARY KEY,
            exe_name TEXT NOT NULL,
            exe_path TEXT,
            exe_version_info_name TEXT,
            icon_png BLOB,
            display_name TEXT
                CHECK (display_name = trim(display_name) AND display_name <> ''),
            exe_stem TEXT NOT NULL
        );
        INSERT INTO app_new (
            id, exe_name, exe_path, exe_version_info_name, icon_png, display_name,
            exe_stem
        )
        SELECT id, exe_name, exe_path, name, icon_png, display_name, exe_stem
        FROM app;
        DROP TABLE app;
        ALTER TABLE app_new RENAME TO app;
        CREATE UNIQUE INDEX app_exe_name ON app (exe_name);
        """,
    ),
    Migration(
        # The apps whose exe gave no name hold their file name in
        # exe_version_info_name. An exe whose name is its file name (Celeste, Discord)
        # loses it too, until the poller reads it again: the dashboard shows the same
        # name meanwhile.
        "app.exe_version_info_name NULL where it is the file name",
        """
        UPDATE app SET exe_version_info_name = NULL
        WHERE exe_version_info_name = exe_stem;
        """,
    ),
    Migration(
        # The store an app was installed from ('steam'), the app's id there, and its
        # name there, the one its store page shows. An exe is in one store's folder at
        # most, so the three columns serve every store. TEXT ids: other stores' aren't
        # numbers. Not unique: a game's exes share its id. NULL for the other apps, and
        # until the poller reads the app again.
        "app.store, store_app_id and store_name: where the app was installed from, "
        "its id and name there",
        """
        ALTER TABLE app ADD COLUMN store TEXT;
        ALTER TABLE app ADD COLUMN store_app_id TEXT;
        ALTER TABLE app ADD COLUMN store_name TEXT;
        """,
    ),
    Migration(
        # Tags group apps in the Dashboard's filter (docs/tags.md), any number per
        # app. default_key names a tag this code ships, the same on every machine and
        # through a rename: code finds a tag by it, never by its name or id. NULL for
        # a tag a person creates.
        "tag and app_tag tables, and the default tags",
        """
        CREATE TABLE tag (
            id INTEGER PRIMARY KEY,
            name TEXT NOT NULL UNIQUE CHECK (name = trim(name) AND name <> ''),
            default_key TEXT UNIQUE
        );
        CREATE TABLE app_tag (
            app_id INTEGER NOT NULL REFERENCES app (id),
            tag_id INTEGER NOT NULL REFERENCES tag (id),
            PRIMARY KEY (app_id, tag_id)
        );
        INSERT INTO tag (name, default_key) VALUES
            ('game', 'game'),
            ('launcher', 'launcher'),
            ('browser', 'browser'),
            ('social', 'social'),
            ('media', 'media'),
            ('dev', 'dev'),
            ('office', 'office'),
            ('system', 'system');
        """,
    ),
    Migration(
        # Two rules give the existing apps a default tag: an exe Steam installed is a
        # game, an exe in Windows' folder is a system tool, on any drive ('_' is one
        # character). LIKE ignores case, and \ is no escape character in it. The apps
        # without a path get none.
        "app_tag: the existing apps' games and system tools",
        """
        INSERT INTO app_tag (app_id, tag_id)
        SELECT app.id, tag.id
        FROM app
        JOIN tag
            ON (tag.default_key = 'game' AND app.exe_path LIKE '%\\steamapps\\common\\%')
            OR (tag.default_key = 'system' AND app.exe_path LIKE '_:\\Windows\\%');
        """,
    ),
    Migration(
        # A tag's name is unique whatever its case: "Game" can't sit beside "game". The
        # column's UNIQUE compares the text as is; this index ignores case. NOCASE folds
        # only A to Z: "Été" and "été" stay two names. A rule, not a speed-up: no
        # measurement, the table holds a few rows.
        "tag.name unique, case ignored",
        """
        CREATE UNIQUE INDEX tag_name_nocase ON tag (name COLLATE NOCASE);
        """,
    ),
    Migration(
        # The colour a person gave a tag, by name ('blue'): the frontend draws each name
        # in each colour mode (docs/tags.md). The names are checked by the route that
        # writes them, not by a CHECK: a new name would then be a table rebuild. NULL:
        # no colour, the neutral chip.
        "tag.color: the colour a person gave a tag",
        """
        ALTER TABLE tag ADD COLUMN color TEXT;
        """,
    ),
    Migration(
        # A tag group is one way to split the apps, its tags the parts
        # (docs/tag-groups.md). default_key names a group this code ships, as
        # tag.default_key does. The name is unique whatever its case: the index alone
        # says it, as tag_name_nocase does for tags.
        "tag_group table, and the default group Category",
        """
        CREATE TABLE tag_group (
            id INTEGER PRIMARY KEY,
            name TEXT NOT NULL CHECK (name = trim(name) AND name <> ''),
            default_key TEXT UNIQUE
        );
        CREATE UNIQUE INDEX tag_group_name_nocase ON tag_group (name COLLATE NOCASE);
        INSERT INTO tag_group (name, default_key) VALUES ('Category', 'category');
        """,
    ),
    Migration(
        # Every tag is in a group: the existing ones, default or made by a person, go
        # to Category. A tag's name is unique inside its group only, case ignored: two
        # groups can each have a "yes". SQLite can't add a NOT NULL column with no
        # default, nor drop a UNIQUE: the table is copied into a new one.
        "tag.tag_group_id: each tag in a group, its name unique inside it",
        """
        CREATE TABLE tag_new (
            id INTEGER PRIMARY KEY,
            name TEXT NOT NULL CHECK (name = trim(name) AND name <> ''),
            default_key TEXT UNIQUE,
            color TEXT,
            tag_group_id INTEGER NOT NULL REFERENCES tag_group (id)
        );
        INSERT INTO tag_new (id, name, default_key, color, tag_group_id)
            SELECT tag.id, tag.name, tag.default_key, tag.color, tag_group.id
            FROM tag
            JOIN tag_group ON tag_group.default_key = 'category';
        DROP TABLE tag;
        ALTER TABLE tag_new RENAME TO tag;
        CREATE UNIQUE INDEX tag_name_nocase ON tag (tag_group_id, name COLLATE NOCASE);
        """,
    ),
    Migration(
        # The PK (app_id, tag_group_id) ensures an app has at most one tag per group.
        # tag_id points at the tag of this group. app_tag.tag_group_id exists only for
        # that PK check, since it's already known by tag. The foreign key states that
        # the app_tag's tag_group_id is consistent with the tag one: foreign_keys is
        # off, so scripts/migration_diff.py checks it. A foreign key needs a unique
        # index on the columns it points to: tag_group_tag is there for that. Backfill :
        # an app with two tags of one group keeps the lowest id (oldest, i.e default
        # ones come first)
        "app_tag: at most one tag per app and group",
        """
        CREATE UNIQUE INDEX tag_group_tag ON tag (tag_group_id, id);
        CREATE TABLE app_tag_new (
            app_id INTEGER NOT NULL REFERENCES app (id),
            tag_group_id INTEGER NOT NULL,
            tag_id INTEGER NOT NULL,
            PRIMARY KEY (app_id, tag_group_id),
            FOREIGN KEY (tag_group_id, tag_id) REFERENCES tag (tag_group_id, id)
        );
        INSERT INTO app_tag_new (app_id, tag_group_id, tag_id)
            SELECT app_tag.app_id, tag.tag_group_id, min(app_tag.tag_id)
            FROM app_tag
            JOIN tag ON tag.id = app_tag.tag_id
            GROUP BY app_tag.app_id, tag.tag_group_id;
        DROP TABLE app_tag;
        ALTER TABLE app_tag_new RENAME TO app_tag;
        """,
    ),
]


class MigrationMismatch(RuntimeError):
    """The DB ran migrations this code doesn't have: another branch's, or an edited one."""


def migrate(con: sqlite3.Connection):
    """
    Check the migrations already run on this DB against MIGRATIONS, then run the
    missing ones.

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
        except sqlite3.Error as error:
            if con.in_transaction:
                con.rollback()
            error.add_note(f"In DB migration {number}: {migration.description}")
            raise
        logger.info(f"Applied DB migration {number}: {migration.description}")
