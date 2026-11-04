"""
Entry point: `python -m poller`. Sets up logging, the single-instance lock, the
DB and the tray icon, then runs the poll loop (poller/poller.py).
"""

import argparse
import logging
import os
import sys
import threading

from database.config import DATA_DIR_ENV_VAR, data_dir
from database.logging_setup import setup_logging
from poller.lock import acquire_single_instance_lock
from poller.poller import poll_and_register_windows, reset_active_windows, setup_database

logger = logging.getLogger(__name__)

STARTUP_TASK_NAME = "GameTrackerPoller"  # Must match scripts/install_startup.ps1


def main():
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
    args = parser.parse_args()
    if args.data_dir:
        # Through the environment so that every data_dir() call agrees.
        os.environ[DATA_DIR_ENV_VAR] = args.data_dir

    setup_logging("poller.log")
    logger.info(f"Attempting to start poller, data folder: {data_dir()}")

    tray = None
    try:
        # Keep a reference: the mutex is released when the handle is garbage collected.
        lock = acquire_single_instance_lock(data_dir())
        if lock is None:
            logger.warning(
                f"Another poller is already writing to {data_dir()}. "
                f"If it is the startup task: Stop-ScheduledTask {STARTUP_TASK_NAME}"
            )
            sys.exit(0)

        logger.info("Starting poller")
        setup_database()
        reset_active_windows()
        # Set while tracking runs; the tray's Pause clears it.
        tracking = threading.Event()
        tracking.set()
        if args.tray:
            # Imported here so that without --tray, pystray and Pillow are not needed.
            from poller.tray import PollerTrayIcon

            # The poll loop keeps the main thread: only there do its exceptions and
            # Ctrl+C reach the except/finally below. The icon gets a thread of its own.
            tray = PollerTrayIcon(tracking)
            tray.start()
        poll_and_register_windows(tracking)
    except Exception:
        logger.exception("Poller crashed")
        raise
    finally:
        # Covers a normal exit, a refused start, a crash and Ctrl+C. Not a kill
        # (Stop-ScheduledTask, Task Manager): the process gets no chance to run
        # code, and its tray icon lingers until the mouse hovers over it.
        if tray is not None:
            tray.stop()
        logger.info("Exiting")


if __name__ == "__main__":
    main()
