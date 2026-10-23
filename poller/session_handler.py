from typing import Optional

from typing import TypedDict
import time
import datetime as dt
import logging

from poller.config import IDLE_THRESHOLD_SECONDS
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


class GameSession:
    """
    In memory object representation of the current Session.

    Time count definition : A game is considered active when in foreground, and idle when its last
    input was after a given delay. A game can be both active and idle, both counters are independant.

    Other possible definition : A game is either in background, foreground (active) or foreground (idle).
    This can be relevant to have MECE statuses, but is only possible once the liability of the last input is tested.
    """

    def __init__(self, name: str):
        self.name: str = name
        # Keep in memory both clocks to be able to reconcile unix from monotonic
        # Also useful to compute process start and end
        self.__created_at_unix = time.time()
        self.__created_at_monotonic = time.monotonic()

        # Useful for DB
        self.__time_in_foreground: float = 0
        self.__is_foreground: bool = False
        self.__time_idle: float = 0

        # For internal tracking
        self.__last_updated_at_monotonic: float = self.__created_at_monotonic
        self.__last_input_at_monotonic: float = self.__created_at_monotonic

    def update(
        self, cur, is_foreground: bool, last_input_at_unix: Optional[float] = None
    ) -> None:
        """
        Update the tracking attributes given what the windows context retrieved.
        For a better precision, we recompute the polling interval on each increment
        """

        now_monotonic: float = time.monotonic()
        last_polling_interval = now_monotonic - self.__last_updated_at_monotonic

        self.__is_foreground = is_foreground

        if is_foreground:
            # Update time at front
            self.__time_in_foreground += last_polling_interval

        if last_input_at_unix is not None:
            last_input_at_monotonic = self.get_monotonic(last_input_at_unix)
            # We get the last input info (because window is at foreground)
            # Do we need this check? we could directly rewrite without checking.
            if last_input_at_monotonic > self.__last_input_at_monotonic:
                # Last input changed, update accordingly
                self.__last_input_at_monotonic = last_input_at_monotonic
            else:
                if last_input_at_monotonic < self.__last_input_at_monotonic:
                    logger.warning(
                        f"""Received last input below expected :"""
                        f""" {last_input_at_monotonic} received, {self.__last_input_at_monotonic} recorded."""
                        f""" Delay {round(last_input_at_monotonic - self.__last_input_at_monotonic,2)}s"""
                    )

            # Increment idle mode if no update
            if now_monotonic > self.__last_input_at_monotonic + IDLE_THRESHOLD_SECONDS:
                self.__time_idle += last_polling_interval

        self.__last_updated_at_monotonic = now_monotonic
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
            activity_duration_seconds=self.__time_in_foreground,
            is_active_window=1 if self.__is_foreground else 0,
            idle_duration_seconds=self.__time_idle,
        )

    def write_to_db(self, cur):
        if not self.has_been_active_once():
            return
        pk_fields = ["name", "started_at"]
        row = self.to_database_session()
        statement = f"""
        INSERT INTO game_session ({",".join([k for k in row.keys()])})
        VALUES ({",".join([f"'{str(v)}'" for v in row.values()])}) 
        ON CONFLICT ({",".join([pk for pk in pk_fields])})
        DO UPDATE SET {",".join([f"{k} = EXCLUDED.{k}" for k in row.keys()])}
        """
        cur.execute(statement)

    def has_been_active_once(self) -> bool:
        "before we have filter to remove backgrounds and overlays, small tool to filter on only the windows that were open"
        return self.__time_in_foreground > 0

    def get_unix(self, monotonic: float):
        """
        Return the wall clock, from the session creation wall clock and elapsed time since creation.

        This computation ensures timestamps are consistent within a session, and will be off-sync
        with the OS clock if it gets adjusted.

        What we're trying to achieve here is that elapsed_time =  session_last_update - session_start,
        which isn't necessarily true if session_last_update is re-evaluated from the OS clock.
        """
        return monotonic - self.__created_at_monotonic + self.__created_at_unix

    def get_monotonic(self, unix: float):
        return unix - self.__created_at_unix + self.__created_at_monotonic

    def __repr__(self):
        return f"Game Session : {self.name}, started {dt.datetime.fromtimestamp(self.__created_at_unix).time()}, active for {self.__time_in_foreground}s"


class GameSessionRegistry:
    def __init__(self, connection):
        self.game_sessions: dict[str, GameSession] = {}
        self.connection = connection

    def register_session(self, name: str):
        """
        Update DB with end date, and remove from registry.
        """

        if name in self.game_sessions:
            raise KeyError(f"Session {name} already exists")

        self.game_sessions[name] = GameSession(name=name)

    def update_session(
        self, name: str, is_foreground: bool, last_input_at_unix: Optional[float]
    ):
        if name not in self.game_sessions:
            raise KeyError(f"Session {name} doesn't exists")
        self.game_sessions[name].update(
            cur=self.connection.cursor(),
            is_foreground=is_foreground,
            last_input_at_unix=last_input_at_unix,
        )
        self.connection.commit()

    def remove_session(self, name: str):
        if name not in self.game_sessions:
            raise KeyError(f"Session {name} doesn't exists")
        del self.game_sessions[name]

    def __repr__(self):
        return """Registered sessions:\n""" + "\n".join(
            [
                str(session)
                for session in self.game_sessions.values()
                if session.has_been_active_once()
            ]
        )
