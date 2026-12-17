from contextlib import contextmanager
from dataclasses import dataclass
from typing import TypedDict
import time
import datetime as dt
import logging

from poller.app_resolver import AppResolver
from poller.config import IDLE_THRESHOLD_SECONDS, MAX_EXPECTED_POLLING_INTERVAL_SECONDS
from typing import Literal

logger = logging.getLogger(__name__)


def datetime_to_naive_sqlite(dt: dt.datetime | dt.date) -> str:
    """Whole seconds: for range bounds. See datetime_to_naive_sqlite_ms for stored timestamps."""
    return dt.strftime("%Y-%m-%d %H:%M:%S")


def datetime_to_naive_sqlite_ms(value: dt.datetime) -> str:
    """
    With milliseconds, e.g. "2026-11-14 15:20:17.123"
    """
    return value.isoformat(sep=" ", timespec="milliseconds")


class DatabaseGameSession(TypedDict):
    """Insertable object"""

    name: str
    started_at: str
    last_updated_at: str
    activity_duration_seconds: float
    is_foreground_window: Literal[0, 1]
    idle_duration_seconds: float
    is_idle: Literal[0, 1]
    app_id: int


@dataclass(frozen=True)
class OpenForegroundInterval:
    """
    The game_session_foreground_interval row that the next update extends, and the
    state it was opened in: only an update in that same state extends it.
    """

    id: int
    is_idle: bool


class GameSession:
    """
    In memory object representation of the current Session.

    Each poll interval counts as a whole as exactly one of, from what the poll
    at its end sees:
    - active: in the foreground, with an input in the last IDLE_THRESHOLD_SECONDS;
    - idle: in the foreground, with no input for that long (is_idle);
    - background: everything else, not stored.

    Two separate measures, from two clocks:
    - started_at, last_updated_at: the OS clock (time.time()), as times of day.
    - active, idle: sums of time.monotonic() intervals, so OS clock adjustments don't change them.
    Not guaranteed: last_updated_at - started_at = active + idle + background. An OS clock
    adjustment during the session, or a DST change (naive local time), breaks it.
    """

    def __init__(self, name: str, app_id: int):
        self.name: str = name
        self.app_id: int = app_id
        self.__created_at_unix = time.time()
        # The session's key with app_id, also written on its foreground intervals.
        self.__started_at: str = datetime_to_naive_sqlite_ms(
            dt.datetime.fromtimestamp(self.__created_at_unix)
        )

        # Useful for DB
        self.__time_active: float = 0
        self.__time_idle: float = 0
        self.__is_foreground: bool = False
        self.__is_idle: bool = False

        # The foreground interval the next update may extend. None when the session
        # isn't in the foreground.
        self.__open_interval: OpenForegroundInterval | None = None

        # Both clocks at the last update: monotonic for the next interval, unix for the DB.
        self.__last_updated_at_monotonic: float = time.monotonic()
        self.__last_updated_at_unix: float = self.__created_at_unix

    def update(self, cur, is_foreground: bool, seconds_since_input: float) -> None:
        """
        Count the whole time since the previous update as active, idle or background.
        For a better precision, we recompute the polling interval on each increment
        """

        now_monotonic: float = time.monotonic()
        now_unix: float = time.time()
        interval = now_monotonic - self.__last_updated_at_monotonic

        self.__is_foreground = is_foreground
        self.__is_idle = is_foreground and seconds_since_input >= IDLE_THRESHOLD_SECONDS

        if is_foreground:
            if self.__is_idle:
                self.__time_idle += interval
            else:
                self.__time_active += interval

        self.__track_foreground(cur, self.__last_updated_at_unix, now_unix)

        self.__last_updated_at_monotonic = now_monotonic
        self.__last_updated_at_unix = now_unix
        self.write_to_db(cur)

    def clear_live_flags(self, cur) -> None:
        """
        Write the session with its live flags cleared. No time is counted: the
        session's end stays at its last update.
        """
        self.__is_foreground = False
        self.__is_idle = False
        # __is_foreground was just set to False, so __track_foreground will forget the
        # open interval. The start/end timestamps don't matter here.
        self.__track_foreground(
            cur, self.__last_updated_at_unix, self.__last_updated_at_unix
        )
        self.write_to_db(cur)

    def __track_foreground(self, cur, start_unix: float, end_unix: float) -> None:
        """
        One game_session_foreground_interval row per continuous stretch in the
        foreground, in one state. [start, end) is the time since the previous update.
        Like the session's totals, all of it goes to the state this update sees, even
        if the state changed in between.
        """
        # Not in the foreground: the open row ends where it is, at the previous update.
        # Nothing to write.
        if not self.__is_foreground:
            self.__open_interval = None
            return
        ended_at = datetime_to_naive_sqlite_ms(dt.datetime.fromtimestamp(end_unix))
        # Same state as the open row: its end moves to now.
        if (
            self.__open_interval is not None
            and self.__open_interval.is_idle == self.__is_idle
        ):
            cur.execute(
                "UPDATE game_session_foreground_interval SET ended_at = ? WHERE id = ?",
                (ended_at, self.__open_interval.id),
            )
            return
        # Otherwise: a new row, from the previous update to now.
        # fetchall(): RETURNING's write completes once every row is read.
        [(row_id,)] = cur.execute(
            """
            INSERT INTO game_session_foreground_interval
                (app_id, session_started_at, started_at, ended_at, is_idle)
            VALUES (?, ?, ?, ?, ?) RETURNING id
            """,
            (
                self.app_id,
                self.__started_at,
                datetime_to_naive_sqlite_ms(dt.datetime.fromtimestamp(start_unix)),
                ended_at,
                int(self.__is_idle),
            ),
        ).fetchall()
        self.__open_interval = OpenForegroundInterval(row_id, self.__is_idle)

    def to_database_session(self) -> DatabaseGameSession:
        return DatabaseGameSession(
            name=self.name,
            started_at=self.__started_at,
            last_updated_at=datetime_to_naive_sqlite_ms(
                dt.datetime.fromtimestamp(self.__last_updated_at_unix)
            ),
            activity_duration_seconds=self.__time_active,
            is_foreground_window=1 if self.__is_foreground else 0,
            idle_duration_seconds=self.__time_idle,
            is_idle=1 if self.__is_idle else 0,
            app_id=self.app_id,
        )

    def write_to_db(self, cur):
        if not self.has_been_active_once():
            return
        pk_fields = ["started_at", "app_id"]
        row = self.to_database_session()
        statement = f"""
        INSERT INTO game_session ({",".join(row.keys())})
        VALUES ({",".join(f":{k}" for k in row.keys())})
        ON CONFLICT ({",".join(pk_fields)})
        DO UPDATE SET {",".join([f"{k} = EXCLUDED.{k}" for k in row.keys()])}
        """
        cur.execute(statement, row)

    def live_state(self) -> tuple[bool, bool]:
        """is_foreground_window and is_idle, as last written. If they ever move, the frontend needs to be updated."""
        return self.__is_foreground, self.__is_idle

    def has_been_active_once(self) -> bool:
        """
        Only sessions that were in the foreground at least once are written (and notified).
        Without this, each poller start, resume and pause would write a zero-duration row per background app.
        """
        return self.__time_active + self.__time_idle > 0

    def __repr__(self):
        return f"Game Session : {self.name}, started {dt.datetime.fromtimestamp(self.__created_at_unix).time()}, active for {self.__time_active}s, idle for {self.__time_idle}s"


class GameSessionRegistry:
    def __init__(self, connection):
        # Exe name -> its open session: one session per app (AppResolver.exe_name).
        self.game_sessions: dict[str, GameSession] = {}
        self.connection = connection
        # The open transaction's cursor, None outside one: see __transaction.
        self.__cursor = None
        # time.time() and time.monotonic() at the start of the last poll. None
        # before the first poll and after an interruption.
        self.__last_poll_wall, self.__last_poll_monotonic = None, None
        # Exe name -> app id cached lookup. For the apps registered over time during this run. See __get_or_create_app_id.
        self.__app_ids: dict[str, int] = {}
        # App id -> exe path, for the apps resolve_new_apps() has to read: each app
        # once per run, so a better resolver or an updated exe is read again.
        self.__apps_to_resolve: dict[int, str] = {}

    @contextmanager
    def poll(self):
        """
        Wrap every poll: session writes happen inside, in one transaction,
        committed on exit and rolled back on error.

        On entry, if the previous poll is too far back, the poller did not run
        (sleep, a frozen machine): interrupt first.

        Both clocks: the wall clock always advances during sleep, the gap in
        time.monotonic() tells whether it does too.
        """
        with self.__transaction():
            poll_wall, poll_monotonic = time.time(), time.monotonic()
            if self.__last_poll_wall is not None:
                wall_gap = poll_wall - self.__last_poll_wall
                monotonic_gap = poll_monotonic - self.__last_poll_monotonic
                if max(wall_gap, monotonic_gap) > MAX_EXPECTED_POLLING_INTERVAL_SECONDS:
                    logger.warning(
                        f"Poll gap: {wall_gap:.0f} s wall clock, {monotonic_gap:.0f} s monotonic. "
                        "Tracking was interrupted: open sessions end at their last poll"
                    )
                    self.__interrupt()
            self.__last_poll_wall, self.__last_poll_monotonic = (
                poll_wall,
                poll_monotonic,
            )
            yield

    @contextmanager
    def __transaction(self):
        """
        The only place that commits. Hands out the cursor that session writes
        need (__write_cursor), so a write outside a transaction fails instead of
        staying uncommitted.
        """
        if self.__cursor is not None:
            raise RuntimeError("Already in a transaction")
        self.__cursor = self.connection.cursor()
        try:
            # Commits on exit, rolls back if the block raises.
            with self.connection:
                yield
        finally:
            self.__cursor = None

    def __write_cursor(self):
        if self.__cursor is None:
            raise RuntimeError("Session writes happen inside poll() or interrupt()")
        return self.__cursor

    def interrupt(self):
        """
        End every open session at its last update, and forget it: tracking is
        paused, or was interrupted.

        The time since the last poll belongs to no session: nothing tells what
        happened during it. The next poll starts new sessions, with no previous
        poll to compare with.
        """
        with self.__transaction():
            self.__interrupt()

    def __interrupt(self):
        """interrupt(), inside the current transaction: poll() calls it on a gap."""
        for exe_name in list(self.game_sessions):
            self.__end_session(exe_name, interrupted=True)
        self.__last_poll_wall, self.__last_poll_monotonic = None, None

    def close_session(self, exe_name: str):
        """End a session whose window is gone, as of now. Inside poll()."""
        self.__end_session(exe_name, interrupted=False)

    def __end_session(self, exe_name: str, interrupted: bool):
        """
        The only way a session leaves the registry: write its last state with the
        live flags cleared, then forget it. The caller's transaction commits it.

        interrupted: end it at its last update. Otherwise as of now. Both save the
        session as not in the foreground.
        """
        if exe_name not in self.game_sessions:
            raise KeyError(f"Session {exe_name} doesn't exists")
        cur = self.__write_cursor()
        session = self.game_sessions.pop(exe_name)
        if interrupted:
            session.clear_live_flags(cur)
        else:
            # Counted as background, regardless of its foreground status.
            session.update(
                cur,
                is_foreground=False,
                seconds_since_input=0,  # Unused: not in the foreground.
            )

    def register_session(self, exe_path: str):
        """Start tracking a session, and give it an app_id. Inside poll()."""
        app = AppResolver(exe_path)
        if app.exe_name in self.game_sessions:
            raise KeyError(f"Session {app.exe_name} already exists")

        app_id = self.__get_or_create_app_id(app)
        self.game_sessions[app.exe_name] = GameSession(name=app.exe_stem, app_id=app_id)

    def __get_or_create_app_id(self, app: AppResolver) -> int:
        """
        Add a new app to the table if it doesn't exist. Return the app_id eitherway.
        The only place that adds an app.

        A new app gets its file name (AppResolver.exe_stem) and its default tags. The
        names read from its store and its exe go to store_name and
        exe_version_info_name (docs/apps.md).

        This is a cheap method: there is no exe parsing here, we're just registering the path and id.
        The icon and name are resolved at the end of the poll, the first time this run sees the app.
        """
        if app.exe_name in self.__app_ids:
            return self.__app_ids[app.exe_name]
        cur = self.__write_cursor()
        # fetchall(): RETURNING's write completes once every row is read. No row when
        # the app exists: DO NOTHING returns none.
        inserted = cur.execute(
            """
            INSERT INTO app (exe_name, exe_path, exe_stem) VALUES (?, ?, ?)
            ON CONFLICT (exe_name) DO NOTHING
            RETURNING id
            """,
            (app.exe_name, app.exe_path, app.exe_stem),
        ).fetchall()
        # A new app: its tags are suggested now, and never again.
        if inserted:
            [(app_id,)] = inserted
            self.__add_default_tags(app_id, app.default_tag_keys)
        # A known app keeps the latest path: it changes on updates (docs/apps.md).
        else:
            self.__add_default_tags_to_app_without_path(app)  # TEMPORARY: see there
            [(app_id,)] = cur.execute(
                "UPDATE app SET exe_path = ? WHERE exe_name = ? RETURNING id",
                (app.exe_path, app.exe_name),
            ).fetchall()
        self.__app_ids[app.exe_name] = app_id
        self.__apps_to_resolve[app_id] = app.exe_path
        return app_id

    def __add_default_tags_to_app_without_path(self, app: AppResolver):
        """
        TEMPORARY, and AGAINST CLAUDE.md ("No code for one special case or for legacy
        rows"), kept on purpose: it spares tagging these apps by hand. The apps #45
        created from old session names have no path, so neither migration 22 nor a new
        app's insert could suggest their tags. Such an app gets them here, the first
        time the poller sees its path, unless it already has tags. Removed by todo.md's
        "default tags of the apps without a path" item.
        """
        updated = (
            self.__write_cursor()
            .execute(
                """
                UPDATE app SET exe_path = ?
                WHERE app.exe_name = ? AND app.exe_path IS NULL
                    AND NOT EXISTS (SELECT 1 FROM app_tag WHERE app_tag.app_id = app.id)
                RETURNING app.id
                """,
                (app.exe_path, app.exe_name),
            )
            .fetchall()
        )
        if updated:
            [(app_id,)] = updated
            self.__add_default_tags(app_id, app.default_tag_keys)

    def __add_default_tags(self, app_id: int, keys: list[str]):
        """Tag an app with the default tags of these keys (tag.default_key)."""
        cur = self.__write_cursor()
        cur.executemany(
            """
            INSERT INTO app_tag (app_id, tag_id)
            SELECT ?, id FROM tag WHERE default_key = ?
            """,
            [(app_id, key) for key in keys],
        )
        # A key no tag has: the code and migration 21 disagree. Logged, not raised: a
        # missing tag isn't worth stopping the tracking.
        if cur.rowcount != len(keys):
            logger.error(
                f"Some of the default tags {keys} don't exist in the tag table"
            )

    def resolve_new_apps(self):
        """
        Read the name and icon of the apps registered since the last call, and write
        them. Up to 15ms per app, once per run.

        Never raises: a failure is logged, and the app is read again on the next
        run.
        """
        if not self.__apps_to_resolve:
            return
        apps, self.__apps_to_resolve = self.__apps_to_resolve, {}
        try:
            resolved = {
                app_id: AppResolver(path).resolve() for app_id, path in apps.items()
            }
            with self.__transaction():
                cur = self.__write_cursor()
                for app_id, app in resolved.items():
                    cur.execute(
                        """
                        UPDATE app SET store = COALESCE(:store, store),
                            store_app_id = COALESCE(:store_app_id, store_app_id),
                            store_name = COALESCE(:store_name, store_name),
                            exe_version_info_name = COALESCE(
                                :exe_version_info_name, exe_version_info_name
                            ),
                            icon_png = COALESCE(:icon_png, icon_png)
                        WHERE id = :id
                        """,
                        {
                            "id": app_id,
                            "store": app.store,
                            "store_app_id": app.store_app_id,
                            "store_name": app.store_name,
                            "exe_version_info_name": app.exe_version_info_name,
                            "icon_png": app.icon_png,
                        },
                    )
        except Exception:
            logger.exception(f"Could not resolve the apps {sorted(apps.values())}")
            return
        for app in resolved.values():
            icon = f"{len(app.icon_png)} B icon" if app.icon_png else "no icon"
            logger.info(
                f"Resolved app {app.exe_name}: store={app.store}"
                f" store_app_id={app.store_app_id}"
                f" store_name={app.store_name!r}"
                f" exe_version_info_name={app.exe_version_info_name!r}, {icon}"
            )

    def update_session(
        self, exe_name: str, is_foreground: bool, seconds_since_input: float
    ):
        """Count the time since the session's last update. Inside poll()."""
        if exe_name not in self.game_sessions:
            raise KeyError(f"Session {exe_name} doesn't exists")
        self.game_sessions[exe_name].update(
            cur=self.__write_cursor(),
            is_foreground=is_foreground,
            seconds_since_input=seconds_since_input,
        )

    def live_state(self) -> frozenset[tuple[str, bool, bool]]:
        """
        What the dashboard shows of the open sessions, besides their durations:
        the ones written to the DB, with their live flags. A change is worth
        notifying the server (poller.notify).
        """
        return frozenset(
            (exe_name, *session.live_state())
            for exe_name, session in self.game_sessions.items()
            if session.has_been_active_once()
        )

    def __repr__(self):
        return """Registered sessions:\n""" + "\n".join(
            [
                str(session)
                for session in self.game_sessions.values()
                if session.has_been_active_once()
            ]
        )
