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
