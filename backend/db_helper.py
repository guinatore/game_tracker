from database.config import database_path
from database.migrations import MIGRATIONS

import json
import sqlite3
from contextlib import contextmanager
import sqlite3
from itertools import zip_longest
from fastapi import HTTPException

# The schema_migration rows of a DB that ran this code's migrations: (number, sha256).
EXPECTED_MIGRATIONS = [
    (number, migration.sha256) for number, migration in enumerate(MIGRATIONS, start=1)
]


@contextmanager
def get_database_connection():
    """
    A connection for one request. 503 while the DB hasn't run exactly this code's
    migrations.
    """
    db = sqlite3.connect(database_path())
    db.row_factory = sqlite3.Row
    try:
        _check_migrations(db)
        yield db
    finally:
        db.close()


def _check_migrations(db: sqlite3.Connection):
    applied = [
        tuple(row)
        for row in db.execute(
            "select number, sha256 from schema_migration order by number"
        )
    ]
    # Not migrated yet (an update, a failed migration), or another branch's migrations.
    if applied != EXPECTED_MIGRATIONS:
        # The first migration the DB lacks, has in excess, or ran in another version.
        first = next(
            number
            for number, (ran, expected) in enumerate(
                zip_longest(applied, EXPECTED_MIGRATIONS), start=1
            )
            if ran != expected
        )
        raise HTTPException(
            status_code=503,
            detail=f"The DB doesn't match this code from migration {first} (the DB "
            f"ran {len(applied)}, the code has {len(EXPECTED_MIGRATIONS)}): see "
            "poller.log",
        )


def dictify_rows(
    rows: list[sqlite3.Row],
    bool_columns: tuple[str, ...] = (),
    json_columns: tuple[str, ...] = (),
):
    """
    Rows as dicts, ready to be sent as JSON.

    SQLite has no boolean type: it stores 0 and 1, and a row doesn't say which
    columns are booleans. bool_columns lists them, sent as true and false.
    Nor an array type: json_group_array() returns text. json_columns lists those
    columns, sent as the JSON they hold.
    """
    dicts = [dict(r) for r in rows]
    for row in dicts:
        for column in bool_columns:
            row[column] = bool(row[column])
        for column in json_columns:
            row[column] = json.loads(row[column])
    return dicts


def merge_params(*params: dict) -> dict:
    """
    Combine the named parameters of several SQL fragments into one dict.

    Two fragments using the same name would otherwise silently share the
    last value, so a repeated name raises instead.
    """
    merged = {}
    for fragment_params in params:
        repeated = merged.keys() & fragment_params.keys()
        if repeated:
            raise ValueError(f"SQL parameter names used twice: {sorted(repeated)}")
        merged.update(fragment_params)
    return merged
