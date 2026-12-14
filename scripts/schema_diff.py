"""
Run the pending migrations on a copy of a DB, one at a time, and print what each one
changes in the schema: the lines of the stored CREATE statements it removes (-) and
adds (+). A migration should change only what its description says.

The DB is only read: SQLite's backup API copies it into memory, as
database/snapshot.py does, so it is safe while the poller runs.

Run from the project root:
    python -m scripts.schema_diff                      # the dev DB, or GAME_TRACKER_DATA_DIR's
    python -m scripts.schema_diff %LOCALAPPDATA%\\GameTracker\\database\\game_tracker.db
"""

import argparse
import difflib
import re
import sqlite3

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
    for number in range(applied + 1, len(every_migration) + 1):
        # migrate() runs every migration of MIGRATIONS: give it one more each time.
        migrations.MIGRATIONS = every_migration[:number]
        migrations.migrate(copy)
        after = get_schema_lines(copy)
        print(f"== {number}: {every_migration[number - 1].description}")
        for line in difflib.unified_diff(before, after, lineterm="", n=0):
            if not line.startswith(("---", "+++", "@@")):
                print(f"  {line}")
        before = after
    if applied == len(every_migration):
        print(f"Nothing to run: the DB has run all {applied} migrations")


if __name__ == "__main__":
    main()
