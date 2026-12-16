import time
import sqlite3
import os
import logging
from database.config import data_dir, database_path
from database.migrations import migrate
from database.snapshot import back_up_at_start
from poller.notify import ServerNotifier
from poller.app_resolver import apps_from_windows
from poller.session_handler import GameSessionRegistry
from poller.tracking import TrackingEvent
from poller.win_api import get_alt_tab_windows, get_seconds_since_input
from poller.config import POLLING_INTERVAL_SECONDS

logger = logging.getLogger(__name__)


def poll_and_register_windows(
    tracking: TrackingEvent, notifier: ServerNotifier | None = None
):
    """
    Main poller loop. Read all open windows at each poll,
    and translate window data to session data, writing or updating database rows.

    While `tracking` is cleared (paused), or after a gap between polls, no
    session stays open: GameSession.update counts the time since its previous
    update, so a session kept open across a pause or a sleep would count all of it.

    After a commit that changed what the dashboards show (pause, focus, idle, a
    new session written), `notifier` tells the server to push it to them.
    """

    sessions = GameSessionRegistry(get_database_connection())
    sessions.resume()

    def notify_if_changed():
        # What the dashboards show: whether tracking runs, and the open sessions.
        if notifier is not None:
            notifier.notify_if_changed((tracking.is_set(), sessions.live_state()))

    while True:
        if not tracking.is_set():
            if sessions.game_sessions:
                logger.debug(f"Paused, closing: {set(sessions.game_sessions)}")
            sessions.pause()
            notify_if_changed()
            # Sleeps until Resume sets it: nothing runs while paused.
            tracking.wait()
            sessions.resume()
            continue

        # One transaction per poll: every session write below commits together.
        with sessions.poll():
            apps = apps_from_windows(get_alt_tab_windows())
            # Once per poll: input is system-wide, not per app.
            seconds_since_input = get_seconds_since_input()

            open_exe_names = apps.keys()
            session_exe_names = sessions.game_sessions.keys()
            to_update = open_exe_names & session_exe_names
            to_register = open_exe_names - session_exe_names
            to_remove = session_exe_names - open_exe_names
            logger.debug(f"new: {to_register},\ndied: {to_remove},\nkept: {to_update}")
            for exe_name in to_update:
                sessions.update_session(
                    exe_name=exe_name,
                    is_foreground=apps[exe_name].is_foreground,
                    seconds_since_input=seconds_since_input,
                )

            for exe_name in to_register:
                sessions.register_session(exe_path=apps[exe_name].exe_path)

            for exe_name in to_remove:
                sessions.close_session(exe_name)

        # Fetch new names and icons before notifying the backend
        sessions.resolve_new_apps()
        # After the commits: the server reads what the notification announces.
        # The first poll always notifies because the startup cleared the live flags.
        notify_if_changed()
        logger.debug(sessions)

        time.sleep(POLLING_INTERVAL_SECONDS)


def get_database_connection():
    """
    A connection with synchronous=NORMAL, set on every connection: SQLite doesn't store it in
    the DB file.
    Paired with the wal mode, this offers better performance (see docs/cost.md)
    """
    con = sqlite3.connect(database_path())
    con.execute("PRAGMA synchronous=NORMAL")
    return con


def enable_wal(con: sqlite3.Connection):
    """
    Switch the DB to the WAL journal, stored in the DB file: done once, then a no-op.

    Raises if the switch fails: synchronous=NORMAL is only safe with WAL.
    """
    previous = con.execute("PRAGMA journal_mode").fetchone()[0]
    if previous == "wal":
        return
    mode = con.execute("PRAGMA journal_mode=WAL").fetchone()[0]
    if mode != "wal":
        raise RuntimeError(f"Could not switch the DB to WAL: it stays in {mode}")
    logger.info(f"Switched the DB from the {previous} journal to WAL")


def setup_database():
    """Create the DB if needed, and bring its schema up to date. Runs at every start."""
    if not os.path.exists(database_path()):
        logger.info(f"Setting up database at {database_path()}")
    # sqlite creates the file but not its folder, missing in a fresh data folder.
    os.makedirs(os.path.dirname(database_path()), exist_ok=True)
    con = get_database_connection()
    try:
        enable_wal(con)
        migrate(con)
    finally:
        con.close()


def prepare_database():
    """
    Back up the DB, bring its schema up to date, and clear what a previous run left live.

    The backup first: it is the DB as this code found it, before its migrations.
    """
    back_up_at_start(data_dir())
    setup_database()
    reset_live_flags()


def reset_live_flags():
    """
    Clear is_foreground_window and is_idle on every stored session.

    A poller that is killed (Stop-ScheduledTask, shutdown) cannot write the end
    of its sessions, so the app in the foreground at that moment stays flagged.
    At startup no stored session can be live: the lock keeps other pollers off
    this DB, and this one has not started any session yet.
    """
    with get_database_connection() as con:
        cleared = con.execute(
            "UPDATE game_session SET is_foreground_window = 0, is_idle = 0 "
            "WHERE is_foreground_window = 1 OR is_idle = 1"
        ).rowcount
    if cleared:
        logger.info(
            f"Cleared is_foreground_window and is_idle on {cleared} session(s) left by a previous run"
        )
