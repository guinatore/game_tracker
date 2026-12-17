from database.config import database_path

import json
import sqlite3
from contextlib import contextmanager
import sqlite3


@contextmanager
def get_database_connection():
    db = sqlite3.connect(database_path())
    db.row_factory = sqlite3.Row
    try:
        yield db
    finally:
        db.close()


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
