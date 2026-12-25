"""
Copy a DB with SQLite's backup API: a consistent snapshot, even while a poller writes.

Run from the project root:
    python -m database.snapshot                 # back up the installed DB
    python -m database.snapshot --data-dir .    # back up the dev DB
    python -m database.snapshot --to-dev        # replace the dev DB with the installed one

Two kinds of backups, in <data folder>\\database\\backups:
- game_tracker_<date>_<time>.db: one per run of this module. install_startup.ps1 runs it
  at each deploy, and the installer at each update, before the new code migrates the DB:
  the updates are what can break it.
  The newest KEEP_BACKUPS are kept.
- last_start.db and previous_start.db: the DB as the last two poller starts found it
  (back_up_at_start), for a DB that gets corrupted or wrongly edited between deploys.
  The poller starts about once a day of use.

A copy that fails SQLite's quick_check is deleted: a corrupted DB never replaces or
pushes out a healthy backup. The source is only read.

--to-dev backs up the dev DB first, and refuses while a dev poller runs. The copy keeps
schema_migration: the next dev poller runs the branch's own migrations on it.
"""

import argparse
import datetime as dt
import glob
import logging
import os
import pathlib
import sqlite3
import sys
import tempfile
import time
from contextlib import closing

from database.config import DATABASE_NAME, INSTALLED_DATA_DIR, PROJECT_ROOT
from poller.lock import acquire_single_instance_lock

logger = logging.getLogger(__name__)

# Backups kept from the runs of this module, mostly deploys. About 0.6 MB each in prod.
KEEP_BACKUPS = 10
START_BACKUP_NAME = "last_start.db"
PREVIOUS_START_BACKUP_NAME = "previous_start.db"


def database_file(data_dir: str) -> str:
    return os.path.join(data_dir, "database", DATABASE_NAME)


def backups_dir(data_dir: str) -> str:
    return os.path.join(data_dir, "database", "backups")


def _snapshot(source_path: str, target_path: str) -> None:
    """
    Copy the source DB into target_path, replacing it in place if it exists. The source's wal commits
    are included and the backup API overwrites the destination's db and wal.

    Better suited to overwrite DBs that live with a wal file.

    Raises if the copy fails SQLite's quick_check, or if another connection holds
    a transaction on either DB for longer than the 5 s connection timeout.
    """

    def fail_if_busy(status: int, remaining: int, total: int) -> None:
        # Called after each backup step. On a busy DB, Python sleeps and retries
        # forever: raising stops it.
        if status in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED):
            raise RuntimeError(f"Could not copy to {target_path}: the DB is in use")

    source_uri = f"{pathlib.Path(source_path).resolve().as_uri()}?mode=ro"
    with closing(sqlite3.connect(source_uri, uri=True)) as source:
        with closing(sqlite3.connect(target_path)) as target:
            source.backup(target, progress=fail_if_busy)
            check = target.execute("PRAGMA quick_check").fetchone()[0]
    if check != "ok":
        raise RuntimeError(f"The copy at {target_path} failed its quick_check: {check}")


def _replace_with_verified_snapshot(
    source_path: str, target_path: str, previous_path: str | None = None
) -> None:
    """
    _snapshot() into a temporary file, renamed to target_path once it passes the
    check. If an error occurs when snapshotting, the file at target_path remains
    unchanged: only the .partial next to it is written. With previous_path, the file
    that was at target_path moves there, once the new copy has passed.

    The destination must be a backup, not a live DB. Live DB can't be renamed without
    handling their wal.
    """
    partial = target_path + ".partial"
    try:
        _snapshot(source_path, partial)
        # The copy keeps the source's WAL mode, stored in the file: any connection
        # opening the backup, even read-only, would create a -wal and -shm next to it.
        with closing(sqlite3.connect(partial)) as backup:
            backup.execute("PRAGMA journal_mode=DELETE")
    except BaseException:
        if os.path.exists(partial):
            os.remove(partial)
        raise
    if previous_path is not None and os.path.exists(target_path):
        os.replace(target_path, previous_path)
    os.replace(partial, target_path)


def back_up(data_dir: str) -> str | None:
    """
    Copy the data folder's DB to a new dated backup, then delete the oldest beyond
    KEEP_BACKUPS. Returns the backup's path, None without a DB.
    """
    source = database_file(data_dir)
    if not os.path.exists(source):
        return None
    os.makedirs(backups_dir(data_dir), exist_ok=True)
    stamp = dt.datetime.now().strftime("%Y-%m-%d_%H%M%S")
    target = os.path.join(backups_dir(data_dir), f"game_tracker_{stamp}.db")
    _replace_with_verified_snapshot(source, target)

    # The names sort by date: the oldest come first.
    backups = sorted(
        glob.glob(os.path.join(backups_dir(data_dir), "game_tracker_*.db"))
    )
    for old in backups[:-KEEP_BACKUPS]:
        os.remove(old)
    return target


def back_up_at_start(data_dir: str) -> None:
    """
    Replace the data folder's start backup, the one it replaces kept as the previous
    start backup. The poller calls it first thing at each start, before the
    migrations: the copy is the DB as this code found it.

    Never raises: a failed backup is logged, both start backups are kept, and the
    poller starts anyway. Without a DB (a first start), does nothing.
    """
    source = database_file(data_dir)
    if not os.path.exists(source):
        return
    target = os.path.join(backups_dir(data_dir), START_BACKUP_NAME)
    previous = os.path.join(backups_dir(data_dir), PREVIOUS_START_BACKUP_NAME)
    try:
        os.makedirs(backups_dir(data_dir), exist_ok=True)
        started = time.perf_counter()
        _replace_with_verified_snapshot(source, target, previous)
        elapsed_ms = (time.perf_counter() - started) * 1000
        logger.info(f"Backed up the DB to {target} ({elapsed_ms:.0f} ms)")
    except Exception:
        logger.exception(
            f"Could not back up the DB to {target}: the previous backup is kept"
        )


def copy_to_dev(source_dir: str) -> None:
    """Replace the dev DB with a snapshot of source_dir's DB."""
    source = database_file(source_dir)
    if not os.path.exists(source):
        sys.exit(f"No DB to copy at {source}")
    if os.path.normcase(os.path.abspath(source_dir)) == os.path.normcase(PROJECT_ROOT):
        sys.exit("The source is the dev data folder itself")

    # Held until the copy ends: a dev poller started meanwhile exits at once.
    lock = acquire_single_instance_lock(PROJECT_ROOT)
    if lock is None:
        sys.exit(
            "A dev poller is running: stop it first, it would keep its sessions in "
            "memory and write them over the copy"
        )
    backup = back_up(PROJECT_ROOT)
    if backup:
        print(f"Dev DB backed up to {backup}")
    # Verified before it touches the dev DB: a broken source never replaces it. In a
    # new folder, deleted whole: reading the staged copy leaves a -wal and -shm next to it.
    with tempfile.TemporaryDirectory() as staging:
        staged = os.path.join(staging, DATABASE_NAME)
        _snapshot(source, staged)
        # In place, through SQLite: a rename would leave the dev DB's -wal behind.
        _snapshot(staged, database_file(PROJECT_ROOT))
    print(f"Dev DB replaced by a copy of {source}")


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m database.snapshot")
    parser.add_argument(
        "--data-dir",
        default=INSTALLED_DATA_DIR,
        help="Data folder of the DB to copy. Default: %(default)s",
    )
    parser.add_argument(
        "--to-dev",
        action="store_true",
        help="Replace the dev DB (in the project folder) instead of making a backup.",
    )
    args = parser.parse_args()

    if args.to_dev:
        copy_to_dev(args.data_dir)
        return
    backup = back_up(args.data_dir)
    if backup is None:
        print(f"No DB at {database_file(args.data_dir)}: nothing to back up")
    else:
        print(f"Backed up to {backup} ({os.path.getsize(backup) / 1e6:.1f} MB)")


if __name__ == "__main__":
    main()
