from contextlib import contextmanager
from typing import TypedDict
import time
import datetime as dt
import logging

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
    is_active_window: Literal[0, 1]
    idle_duration_seconds: float
    is_idle: Literal[0, 1]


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

    def __init__(self, name: str):
        self.name: str = name
        self.__created_at_unix = time.time()

        # Useful for DB
        self.__time_active: float = 0
        self.__time_idle: float = 0
        self.__is_foreground: bool = False
        self.__is_idle: bool = False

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
        self.write_to_db(cur)

    def to_database_session(self) -> DatabaseGameSession:
        return DatabaseGameSession(
            name=self.name,
            started_at=datetime_to_naive_sqlite_ms(
                dt.datetime.fromtimestamp(self.__created_at_unix)
            ),
            last_updated_at=datetime_to_naive_sqlite_ms(
                dt.datetime.fromtimestamp(self.__last_updated_at_unix)
            ),
            activity_duration_seconds=self.__time_active,
            is_active_window=1 if self.__is_foreground else 0,
            idle_duration_seconds=self.__time_idle,
            is_idle=1 if self.__is_idle else 0,
        )

    def write_to_db(self, cur):
        if not self.has_been_active_once():
            return
        pk_fields = ["name", "started_at"]
        row = self.to_database_session()
        statement = f"""
        INSERT INTO game_session ({",".join(row.keys())})
        VALUES ({",".join(f":{k}" for k in row.keys())})
        ON CONFLICT ({",".join(pk_fields)})
        DO UPDATE SET {",".join([f"{k} = EXCLUDED.{k}" for k in row.keys()])}
        """
        cur.execute(statement, row)

    def live_state(self) -> tuple[bool, bool]:
        """is_active_window and is_idle, as last written. If they ever move, the frontend needs to be updated."""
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
        self.game_sessions: dict[str, GameSession] = {}
        self.connection = connection
        # The open transaction's cursor, None outside one: see __transaction.
        self.__cursor = None
        # time.time() and time.monotonic() at the start of the last poll. None
        # before the first poll and after an interruption.
        self.__last_poll_wall, self.__last_poll_monotonic = None, None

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
        for name in list(self.game_sessions):
            self.__end_session(name, interrupted=True)
        self.__last_poll_wall, self.__last_poll_monotonic = None, None

    def close_session(self, name: str):
        """End a session whose window is gone, as of now. Inside poll()."""
        self.__end_session(name, interrupted=False)

    def __end_session(self, name: str, interrupted: bool):
        """
        The only way a session leaves the registry: write its last state with the
        live flags cleared, then forget it. The caller's transaction commits it.

        interrupted: end it at its last update. Otherwise as of now. Both save the
        session as not in the foreground.
        """
        if name not in self.game_sessions:
            raise KeyError(f"Session {name} doesn't exists")
        cur = self.__write_cursor()
        session = self.game_sessions.pop(name)
        if interrupted:
            session.clear_live_flags(cur)
        else:
            # Counted as background, regardless of its foreground status.
            session.update(
                cur,
                is_foreground=False,
                seconds_since_input=0,  # Unused: not in the foreground.
            )

    def register_session(self, name: str):
        """
        Update DB with end date, and remove from registry.
        """

        if name in self.game_sessions:
            raise KeyError(f"Session {name} already exists")

        self.game_sessions[name] = GameSession(name=name)

    def update_session(
        self, name: str, is_foreground: bool, seconds_since_input: float
    ):
        """Count the time since the session's last update. Inside poll()."""
        if name not in self.game_sessions:
            raise KeyError(f"Session {name} doesn't exists")
        self.game_sessions[name].update(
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
            (name, *session.live_state())
            for name, session in self.game_sessions.items()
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
