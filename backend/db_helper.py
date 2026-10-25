from database.config import database_path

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


def dictify_rows(rows: list[sqlite3.Row]):
    return [dict(r) for r in rows]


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
