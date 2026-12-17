"""
Print what an action changes in a DB: the tables whose row count changes, and how many
rows point to no row through a foreign key. Takes the counts, waits while you act (a
click in the dev dashboard, a poller run), then takes them again.

Catches rows added or deleted, not rows updated. The DB is only read. Rows a running
poller writes meanwhile show too: stop it for a clean reading.

Run from the project root:
    python -m scripts.action_diff                      # the dev DB, or GAME_TRACKER_DATA_DIR's
    python -m scripts.action_diff path\\to\\game_tracker.db
"""

import argparse
import pathlib
import sqlite3
from collections import Counter
from contextlib import closing

from database.config import database_path
from scripts.migration_diff import (
    get_broken_foreign_keys,
    get_row_counts,
    print_changes,
)


def _read(path: str) -> tuple[dict[str, int], Counter[str]]:
    """Row counts and rows pointing to no row, through a read-only connection."""
    uri = f"{pathlib.Path(path).resolve().as_uri()}?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as con:
        return get_row_counts(con), get_broken_foreign_keys(con)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[1])
    parser.add_argument("db", nargs="?", default=database_path())
    args = parser.parse_args()

    counts, broken = _read(args.db)
    input("Counts taken. Do the action, then press Enter.")
    new_counts, new_broken = _read(args.db)
    if (counts, broken) == (new_counts, new_broken):
        print("No row added or deleted")
    print_changes(counts, new_counts, missing="-")
    print_changes(broken, new_broken, missing=0)


if __name__ == "__main__":
    main()
