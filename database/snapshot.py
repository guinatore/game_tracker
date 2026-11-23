"""
Copy a DB with SQLite's backup API: a consistent snapshot, even while a poller writes.

Run from the project root:
    python -m database.snapshot             # back up the installed DB
    python -m database.snapshot --to-dev    # replace the dev DB with the installed one

The source is only read. Each backup goes to <data folder>\\database\\backups, and only
the newest KEEP_BACKUPS are kept. install_startup.ps1 runs the first form at each deploy,
before the new code migrates the DB.

--to-dev backs up the dev DB first, and refuses while a dev poller runs. The copy keeps
schema_migration: the next dev poller runs the branch's own migrations on it.
"""

import argparse
import datetime as dt
import glob
import os
import pathlib
import sqlite3
import sys
from contextlib import closing

from database.config import DATABASE_NAME, INSTALLED_DATA_DIR, PROJECT_ROOT
from poller.lock import acquire_single_instance_lock

# Backups kept per data folder. Each one is the DB's size: about 0.6 MB in prod.
KEEP_BACKUPS = 10


def database_file(data_dir: str) -> str:
    return os.path.join(data_dir, "database", DATABASE_NAME)


def snapshot(source_path: str, target_path: str) -> None:
    """
    Copy the source DB into target_path, replacing it. The -wal's commits are
    included: the backup API reads the DB as a connection sees it.

    Raises if the copy fails SQLite's quick_check.
    """
    source_uri = f"{pathlib.Path(source_path).resolve().as_uri()}?mode=ro"
    with closing(sqlite3.connect(source_uri, uri=True)) as source:
        with closing(sqlite3.connect(target_path)) as target:
            source.backup(target)
            check = target.execute("PRAGMA quick_check").fetchone()[0]
    if check != "ok":
        raise RuntimeError(f"The copy at {target_path} failed its quick_check: {check}")


def back_up(data_dir: str) -> str | None:
    """
    Snapshot the data folder's DB into its backups folder, then delete the oldest
    backups beyond KEEP_BACKUPS. Returns the backup's path, None without a DB.
    """
    source = database_file(data_dir)
    if not os.path.exists(source):
        return None
    backups_dir = os.path.join(data_dir, "database", "backups")
    os.makedirs(backups_dir, exist_ok=True)
    stamp = dt.datetime.now().strftime("%Y-%m-%d_%H%M%S")
    target = os.path.join(backups_dir, f"game_tracker_{stamp}.db")
    snapshot(source, target)

    # The names sort by date: the oldest come first.
    backups = sorted(glob.glob(os.path.join(backups_dir, "game_tracker_*.db")))
    for old in backups[:-KEEP_BACKUPS]:
        os.remove(old)
    return target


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
    snapshot(source, database_file(PROJECT_ROOT))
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
