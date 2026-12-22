"""
Run the pending migrations on a copy of a DB, one at a time, and print what each one
changes: the lines of the stored CREATE statements it removes (-) and adds (+), the
tables whose row count changes, and how many rows point to no row through a foreign
key. Then SQLite's integrity check of the result. A migration should change only what
its description says.

The DB is only read: SQLite's backup API copies it into memory, as
database/snapshot.py does, so it is safe while the poller runs.

Run from the project root:
    python -m scripts.migration_diff                      # the dev DB, or GAME_TRACKER_DATA_DIR's
    python -m scripts.migration_diff %LOCALAPPDATA%\\GameTracker\\database\\game_tracker.db
"""

import argparse
import difflib
import re
import sqlite3
from collections import Counter

import database.migrations as migrations
from database.config import database_path


def get_schema_lines(con: sqlite3.Connection) -> list[str]:
    """
    Every CREATE statement SQLite stores (sqlite_master.sql, kept up to date by ALTER
    TABLE), one line per column or constraint, whitespace ignored.
    """
    lines = []
    for name, sql in con.execute(
        "SELECT name, sql FROM sqlite_master WHERE sql IS NOT NULL ORDER BY tbl_name, name"
    ):
        sql = re.sub(r"\s+", " ", sql)
        # "CREATE TABLE app (id INTEGER PRIMARY KEY, name TEXT)": split the part in
        # parentheses at its top-level commas, not those inside a CHECK (...).
        head, body = sql[: sql.index("(")], sql[sql.index("(") + 1 : sql.rindex(")")]
        clauses, depth, current = [], 0, ""
        for char in body:
            depth += {"(": 1, ")": -1}.get(char, 0)
            if char == "," and depth == 0:
                clauses.append(current)
                current = ""
            else:
                current += char
        lines += [f"{name}: {head.strip()}"]
        lines += [f"{name}:     {clause.strip()}" for clause in clauses + [current]]
    return lines


def get_tables(con: sqlite3.Connection) -> list[str]:
    """
    The tables, but SQLite's own and schema_migration, which gets a row from every
    migration.
    """
    return [
        name
        for (name,) in con.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table'"
            " AND name NOT LIKE 'sqlite_%' AND name <> 'schema_migration'"
        )
    ]


def get_row_counts(con: sqlite3.Connection) -> dict[str, int]:
    """Rows per table of get_tables()."""
    return {
        table: con.execute(f'SELECT count(*) FROM "{table}"').fetchone()[0]
        for table in get_tables(con)
    }


def get_broken_foreign_keys(con: sqlite3.Connection) -> Counter[str]:
    """
    How many rows point to no row through a foreign key, per table and the table it
    points to: "game_session pointing to no app".
    """
    return Counter(
        f"{table} pointing to no {parent}"
        for table, _, parent, _ in con.execute("PRAGMA foreign_key_check")
    )


def print_changes(before: dict, after: dict, missing: int | str) -> None:
    """One line per key whose value differs: '  rows key: before -> after'."""
    for key in sorted(before.keys() | after.keys()):
        if before.get(key, missing) != after.get(key, missing):
            print(
                f"  rows {key}: {before.get(key, missing)} -> {after.get(key, missing)}"
            )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[1])
    parser.add_argument("db", nargs="?", default=database_path())
    args = parser.parse_args()

    copy = sqlite3.connect(":memory:")
    with sqlite3.connect(f"file:{args.db}?mode=ro", uri=True) as source:
        source.backup(copy)
    applied = copy.execute("SELECT count(*) FROM schema_migration").fetchone()[0]

    every_migration = list(migrations.MIGRATIONS)
    before = get_schema_lines(copy)
    counts, broken = get_row_counts(copy), get_broken_foreign_keys(copy)
    if broken:
        print(f"Rows pointing to no row before the migrations: {dict(broken)}")
    for number in range(applied + 1, len(every_migration) + 1):
        # migrate() runs every migration of MIGRATIONS: give it one more each time.
        migrations.MIGRATIONS = every_migration[:number]
        migrations.migrate(copy)
        after = get_schema_lines(copy)
        print(f"== {number}: {every_migration[number - 1].description}")
        for line in difflib.unified_diff(before, after, lineterm="", n=0):
            if not line.startswith(("---", "+++", "@@")):
                print(f"  {line}")
        new_counts, new_broken = get_row_counts(copy), get_broken_foreign_keys(copy)
        # A table that doesn't exist has no count: '-'. A key with no broken row: 0.
        print_changes(counts, new_counts, missing="-")
        print_changes(broken, new_broken, missing=0)
        before, counts, broken = after, new_counts, new_broken
    if applied == len(every_migration):
        print(f"Nothing to run: the DB has run all {applied} migrations")
    print(
        "integrity_check:",
        ", ".join(row for (row,) in copy.execute("PRAGMA integrity_check")),
    )


if __name__ == "__main__":
    main()
