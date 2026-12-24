"""
Entry point: `python -m poller`. Sets up logging, the single-instance lock, the
DB and the tray icon, then runs the poll loop (poller/poller.py).
"""

import argparse
import logging
import os
import subprocess
import sys

from database.config import (
    DATA_DIR_ENV_VAR,
    DEV_SERVER_PORT,
    PROJECT_ROOT,
    app_version,
    data_dir,
)
from database.logging_setup import setup_logging
from poller.lock import acquire_single_instance_lock
from poller.notify import ServerNotifier
from poller.poller import poll_and_register_windows, prepare_database
from poller.tracking import TrackingEvent

logger = logging.getLogger(__name__)

STARTUP_TASK_NAME = "GameTrackerPoller"  # Must match installer/startup_tasks.ps1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m poller")
    parser.add_argument(
        "--data-dir",
        help=f"Folder for everything the poller writes. Same as setting {DATA_DIR_ENV_VAR}. "
        "Defaults to the project folder.",
    )
    parser.add_argument(
        "--tray",
        action="store_true",
        help="Show an icon in the notification area to see the status and pause tracking.",
    )
    parser.add_argument(
        "--server-port",
        type=int,
        default=DEV_SERVER_PORT,
        help="Port of the server reading this data folder, notified when the foreground "
        "app changes so the dashboards refresh. Defaults to the dev server's.",
    )
    return parser


def acquire_lock_or_exit():
    """
    Take the data folder's single-instance lock, or exit if another poller holds it.

    Returns the lock: keep a reference, the mutex is released when the handle is
    garbage collected.
    """
    lock = acquire_single_instance_lock(data_dir())
    if lock is None:
        logger.warning(
            f"Another poller is already writing to {data_dir()}. "
            f"If it is the startup task: Stop-ScheduledTask {STARTUP_TASK_NAME}"
        )
        sys.exit(0)
    return lock


def _code_version() -> str:
    """
    The version of the code run by this poller: "0.1.0". From a git checkout, also its
    commit, as given by git: "0.1.0, 55857b0 feat(scripts) : Deploy script runs its
    latest version (#188)". The maintainer's deploy is one: the origin/main checked out
    by scripts/install_startup.ps1.
    """
    version = app_version()
    # A release has no .git (a folder in a clone, a file in a worktree): its version
    # names its code.
    if not os.path.exists(os.path.join(PROJECT_ROOT, ".git")):
        return version
    try:
        commit = subprocess.run(
            ["git", "-C", PROJECT_ROOT, "log", "-1", "--format=%h %s"],
            capture_output=True,
            # git writes a subject in UTF-8; Python's default here is cp1252.
            encoding="utf-8",
            check=True,
            # The startup task runs pythonw, which has no console: git would open one.
            creationflags=subprocess.CREATE_NO_WINDOW,
        ).stdout.strip()
    # Logged, not raised: an unknown commit isn't worth stopping the tracking.
    except (OSError, subprocess.CalledProcessError) as error:
        logger.error(f"Could not read the code's commit: {error}")
        commit = "commit unknown"
    return f"{version}, {commit}"


def start_tray(tracking: TrackingEvent, server_port: int):
    """Show the tray icon and return it, or None if it fails: the icon is optional."""
    try:
        # Imported here so that without --tray, pystray and Pillow are not needed.
        from poller.tray import PollerTrayIcon

        tray = PollerTrayIcon(tracking, server_port)
        tray.start()
        return tray
    except Exception:
        logger.exception("Could not show the tray icon, tracking goes on without it")
        return None


def main():
    args = build_parser().parse_args()
    if args.data_dir:
        # Through the environment so that every data_dir() call agrees.
        os.environ[DATA_DIR_ENV_VAR] = args.data_dir

    setup_logging("poller.log")
    logger.info(f"Attempting to start poller, data folder: {data_dir()}")

    lock = acquire_lock_or_exit()  # Held until main() returns.
    logger.info(f"Starting poller, version {_code_version()}")
    prepare_database()
    # Set while tracking runs; the tray's Pause clears it. The server reads it.
    tracking = TrackingEvent(data_dir())
    tracking.set()
    # The poll loop keeps the main thread: only there do its exceptions and
    # Ctrl+C reach the handlers below. The icon gets a thread of its own.
    tray = start_tray(tracking, args.server_port) if args.tray else None
    try:
        poll_and_register_windows(tracking, ServerNotifier(args.server_port))
    finally:
        # Covers a normal exit, a crash and Ctrl+C. Not a kill (Stop-ScheduledTask,
        # Task Manager): the process gets no chance to run code, and its tray icon
        # lingers until the mouse hovers over it.
        if tray is not None:
            tray.stop()


if __name__ == "__main__":
    # Under pythonw (the startup task) nothing shows an uncaught exception:
    # log whatever ends the process, startup included.
    try:
        main()
    except Exception:
        logger.exception("Poller crashed")
        raise
    finally:
        logger.info("Exiting")
