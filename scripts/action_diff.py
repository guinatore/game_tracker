"""
Print what an action changes in a DB: per table, the rows it adds, removes and changes,
matched by rowid, and how many rows point to no row through a foreign key. Reads the
DB, waits while you act (a click in the dev dashboard, a poller run), then reads it
again.

The DB is only read. A running poller's writes show too: stop it for a clean reading.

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
from scripts.migration_diff import get_broken_foreign_keys, get_tables, print_changes

# Per table: its column names, and its rows by rowid.
Tables = dict[str, tuple[list[str], dict[int, tuple]]]


def read_tables(path: str) -> tuple[Tables, Counter[str]]:
    """Every row of every table, and the rows pointing to no row, read-only."""
    uri = f"{pathlib.Path(path).resolve().as_uri()}?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as con:
        tables = {}
        for table in get_tables(con):
            cur = con.execute(f'SELECT rowid, * FROM "{table}"')
            columns = [description[0] for description in cur.description[1:]]
            tables[table] = columns, {row[0]: row[1:] for row in cur}
        return tables, get_broken_foreign_keys(con)


def _show(value) -> str:
    """A value as Python writes it, a blob as its size: app.icon_png is a PNG."""
    return f"<{len(value)} bytes>" if isinstance(value, bytes) else repr(value)


def get_table_changes(
    before: dict[int, tuple], after: dict[int, tuple]
) -> tuple[list[int], list[int], list[int]]:
    """The rowids of a table's added, removed and changed rows."""
    added = sorted(after.keys() - before.keys())
    removed = sorted(before.keys() - after.keys())
    changed = sorted(r for r in before.keys() & after.keys() if before[r] != after[r])
    return added, removed, changed


def print_table_changes(
    table: str,
    columns: list[str],
    before: dict[int, tuple],
    after: dict[int, tuple],
    max_rows: int,
) -> None:
    """The table's added, removed and changed rows, max_rows of each kind."""
    added, removed, changed = get_table_changes(before, after)
    if not (added or removed or changed):
        return
    print(
        f"{table}: {len(added)} added, {len(removed)} removed, {len(changed)} changed"
    )
    for sign, rowids, rows in (("+", added, after), ("-", removed, before)):
        for rowid in rowids[:max_rows]:
            values = ", ".join(f"{c}={_show(v)}" for c, v in zip(columns, rows[rowid]))
            print(f"  {sign} {values}")
    for rowid in changed[:max_rows]:
        differences = ", ".join(
            f"{column} {_show(old)} -> {_show(new)}"
            for column, old, new in zip(columns, before[rowid], after[rowid])
            if old != new
        )
        print(f"  ~ rowid {rowid}: {differences}")
    hidden = sum(max(len(rowids) - max_rows, 0) for rowids in (added, removed, changed))
    if hidden:
        print(f"  ... and {hidden} more")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[1])
    parser.add_argument("db", nargs="?", default=database_path())
    parser.add_argument(
        "--max-rows", type=int, default=5, help="rows shown per table and kind"
    )
    args = parser.parse_args()

    before, broken = read_tables(args.db)
    input("DB read. Do the action, then press Enter.")
    after, new_broken = read_tables(args.db)
    if (before, broken) == (after, new_broken):
        print("No row changed")
    for table, (columns, rows) in before.items():
        print_table_changes(table, columns, rows, after[table][1], args.max_rows)
    print_changes(broken, new_broken, missing=0)


if __name__ == "__main__":
    main()
