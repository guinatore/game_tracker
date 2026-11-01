from typing import TypedDict
import time
import datetime as dt
import logging

from poller.config import IDLE_THRESHOLD_SECONDS, MAX_EXPECTED_POLLING_INTERVAL_SECONDS
from typing import Literal

logger = logging.getLogger(__name__)


def datetime_to_naive_sqlite(dt: dt.datetime | dt.date) -> str:
    # To move somewhere else
    return dt.strftime("%Y-%m-%d %H:%M:%S")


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

    Each second of the session counts as exactly one of:
    - active: in the foreground, with an input in the last IDLE_THRESHOLD_SECONDS;
    - idle: in the foreground, with no input for that long (AFK);
    - background: everything else. Not stored: (last_updated_at - started_at) - active - idle.
    """

    def __init__(self, name: str):
        self.name: str = name
        # Keep in memory both clocks to be able to reconcile unix from monotonic
        # Also useful to compute process start and end
        self.__created_at_unix = time.time()
        self.__created_at_monotonic = time.monotonic()

        # Useful for DB
        self.__time_active: float = 0
        self.__time_idle: float = 0
        self.__is_foreground: bool = False
        self.__is_idle: bool = False

        # For internal tracking
        self.__last_updated_at_monotonic: float = self.__created_at_monotonic

    def update(self, cur, is_foreground: bool, seconds_since_input: float) -> None:
        """
        Count the time since the previous update as active, idle or background.
        For a better precision, we recompute the polling interval on each increment
        """

        now_monotonic: float = time.monotonic()
        interval = now_monotonic - self.__last_updated_at_monotonic

        self.__is_foreground = is_foreground
        self.__is_idle = is_foreground and seconds_since_input >= IDLE_THRESHOLD_SECONDS

        if is_foreground:
            # AFK started IDLE_THRESHOLD_SECONDS after the last input: only the
            # part of the interval past that point is idle.
            idle_part = min(max(seconds_since_input - IDLE_THRESHOLD_SECONDS, 0), interval)
            self.__time_idle += idle_part
            self.__time_active += interval - idle_part

        self.__last_updated_at_monotonic = now_monotonic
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
            started_at=datetime_to_naive_sqlite(
                dt.datetime.fromtimestamp(self.__created_at_unix)
            ),
            last_updated_at=datetime_to_naive_sqlite(
                dt.datetime.fromtimestamp(
                    self.get_unix(self.__last_updated_at_monotonic)
                )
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

    def has_been_active_once(self) -> bool:
        "before we have filter to remove backgrounds and overlays, small tool to filter on only the windows that were open"
        return self.__time_active + self.__time_idle > 0

    def get_unix(self, monotonic: float):
        """
        Return the wall clock, from the session creation wall clock and elapsed time since creation.

        This computation ensures timestamps are consistent within a session, and will be off-sync
        with the OS clock if it gets adjusted.

        What we're trying to achieve here is that elapsed_time =  session_last_update - session_start,
        which isn't necessarily true if session_last_update is re-evaluated from the OS clock.
        """
        return monotonic - self.__created_at_monotonic + self.__created_at_unix

    def __repr__(self):
        return f"Game Session : {self.name}, started {dt.datetime.fromtimestamp(self.__created_at_unix).time()}, active for {self.__time_active}s, idle for {self.__time_idle}s"


class GameSessionRegistry:
    def __init__(self, connection):
        self.game_sessions: dict[str, GameSession] = {}
        self.connection = connection
        # time.time() and time.monotonic() at the start of the last poll. None
        # before the first poll and after an interruption.
        self.__last_poll_wall, self.__last_poll_monotonic = None, None

    def start_poll(self):
        """
        Call at the start of every poll. If the previous poll is too far back,
        the poller did not run (sleep, a frozen machine): interrupt first.

        Both clocks: the wall clock always advances during sleep, the gap in
        time.monotonic() tells whether it does too.
        """
        poll_wall, poll_monotonic = time.time(), time.monotonic()
        if self.__last_poll_wall is not None:
            wall_gap = poll_wall - self.__last_poll_wall
            monotonic_gap = poll_monotonic - self.__last_poll_monotonic
            if max(wall_gap, monotonic_gap) > MAX_EXPECTED_POLLING_INTERVAL_SECONDS:
                logger.warning(
                    f"Poll gap: {wall_gap:.0f} s wall clock, {monotonic_gap:.0f} s monotonic. "
                    "Tracking was interrupted: open sessions end at their last poll"
                )
                self.interrupt()
        self.__last_poll_wall, self.__last_poll_monotonic = poll_wall, poll_monotonic

    def interrupt(self):
        """
        End every open session at its last update, and forget it: tracking is
        paused, or was interrupted.

        The time since the last poll belongs to no session: nothing tells what
        happened during it. The next poll starts new sessions, with no previous
        poll to compare with.
        """
        for name in list(self.game_sessions):
            self.__end_session(name, interrupted=True)
        self.__last_poll_wall, self.__last_poll_monotonic = None, None

    def close_session(self, name: str):
        """End a session whose window is gone, as of now."""
        self.__end_session(name, interrupted=False)

    def __end_session(self, name: str, interrupted: bool):
        """
        The only way a session leaves the registry: write its last state with the
        live flags cleared, commit, then forget it.

        interrupted: end it at its last update. Otherwise as of now. Both save the
        session as not in the foreground.
        """
        if name not in self.game_sessions:
            raise KeyError(f"Session {name} doesn't exists")
        session = self.game_sessions.pop(name)
        cur = self.connection.cursor()
        if interrupted:
            session.clear_live_flags(cur)
        else:
            # Counted as background, regardless of its foreground status.
            session.update(
                cur,
                is_foreground=False,
                seconds_since_input=0,  # Unused: not in the foreground.
            )
        self.connection.commit()

    def register_session(self, name: str):
        """
        Update DB with end date, and remove from registry.
        """

        if name in self.game_sessions:
            raise KeyError(f"Session {name} already exists")

        self.game_sessions[name] = GameSession(name=name)

    def update_session(self, name: str, is_foreground: bool, seconds_since_input: float):
        if name not in self.game_sessions:
            raise KeyError(f"Session {name} doesn't exists")
        self.game_sessions[name].update(
            cur=self.connection.cursor(),
            is_foreground=is_foreground,
            seconds_since_input=seconds_since_input,
        )
        self.connection.commit()

    def __repr__(self):
        return """Registered sessions:\n""" + "\n".join(
            [
                str(session)
                for session in self.game_sessions.values()
                if session.has_been_active_once()
            ]
        )
