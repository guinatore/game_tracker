"""
List the sessions with idle time recorded: tells whether the poller ever writes any.

Opens the database read-only, so it is safe while the poller runs.

Run from the project root:
    python -m debug.idle_sessions                       # the installed instance
    python -m debug.idle_sessions --data-dir .          # the dev instance
"""

import argparse
import os
import sqlite3

from database.config import DATA_DIR_ENV_VAR, database_path

# Must match the -DataDir default in scripts/install_startup.ps1.
INSTALLED_DATA_DIR = os.path.join(os.environ.get("LOCALAPPDATA", ""), "GameTracker")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[1])
    parser.add_argument("--data-dir", default=INSTALLED_DATA_DIR, help="default: %(default)s")
    args = parser.parse_args()

    os.environ[DATA_DIR_ENV_VAR] = args.data_dir
    db = database_path()
    if not os.path.exists(db):
        raise SystemExit(f"No database at {db}")

    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    rows = con.execute(
        """
        SELECT name, started_at, last_updated_at,
               activity_duration_seconds / 60, idle_duration_seconds / 60
        FROM game_session
        WHERE idle_duration_seconds > 0
        ORDER BY last_updated_at DESC
        """
    ).fetchall()
    total = con.execute("SELECT count(*) FROM game_session").fetchone()[0]

    print(f"{db}\n")
    print(f"{'name':<25}  {'started':<19}  {'last updated':<19}  {'active min':>10}  {'idle min':>8}")
    for name, started, updated, active, idle in rows:
        print(f"{name:<25}  {started:<19}  {updated:<19}  {active:>10.1f}  {idle:>8.1f}")
    print(f"\n{len(rows)} session(s) with idle time, out of {total}")


if __name__ == "__main__":
    main()
