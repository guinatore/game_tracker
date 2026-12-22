"""
Generate a year of made-up sessions at prod's rate, and tags, to measure queries on
realistic volumes. Same seed, same DB.

The DB goes in a data folder, by default %TEMP%\\game-tracker-simulated-year, replaced
at each run. Another folder must have no DB. Point a server at it with --data-dir to
see the dashboard on it.

Run from the project root:
    python -m scripts.simulate_year
    python -m backend.server --dev --data-dir %TEMP%\\game-tracker-simulated-year
"""

import argparse
import datetime as dt
import os
import random
import sqlite3
import tempfile

import database.migrations as migrations
from database.config import DATABASE_NAME
from poller.session_handler import datetime_to_naive_sqlite_ms

DEFAULT_DATA_DIR = os.path.join(tempfile.gettempdir(), "game-tracker-simulated-year")
DAYS = 365
# Prod's rates, measured on 2026-12-16: 55 apps, 1,733 sessions in 89 days.
APP_COUNT = 55
SESSIONS_PER_DAY = 20
MEAN_SESSION_SECONDS = 15 * 60
# docs/hourly-activity.md: 208,050 intervals for 6,935 sessions.
INTERVALS_PER_SESSION = 30
IDLE_INTERVAL_SHARE = 0.02
# Prod on 2026-12-18: 42 apps of 64 have a tag, all in the default group, its only one.
TAGGED_APP_SHARE = 2 / 3
# Groups a person creates, beside the default one: the Apps page and the Dashboard
# draw one column or one breakdown per group.
CREATED_TAG_GROUP_COUNT = 2
TAGS_PER_CREATED_GROUP = 3
DAY_START_HOUR = 9
MEAN_GAP_SECONDS = 10 * 60


def _insert_apps(con: sqlite3.Connection) -> list[int]:
    """
    APP_COUNT apps, with only the columns the schema requires: the others stay NULL,
    as for an app the poller hasn't read yet. Returns their ids.
    """
    con.executemany(
        "insert into app (exe_name, exe_stem) values (?, ?)",
        [
            (f"app{number:02}.exe", f"App{number:02}")
            for number in range(1, APP_COUNT + 1)
        ],
    )
    return [app_id for (app_id,) in con.execute("select id from app order by id")]


def _tag_apps(con: sqlite3.Connection, rng: random.Random, app_ids: list[int]) -> int:
    """
    CREATED_TAG_GROUP_COUNT groups beside the default one, TAGS_PER_CREATED_GROUP tags
    each, then in each group a tag drawn for TAGGED_APP_SHARE of the apps. Returns how
    many apps' tags it inserted.
    """
    for number in range(1, CREATED_TAG_GROUP_COUNT + 1):
        group_id = con.execute(
            "insert into tag_group (name) values (?)", (f"Group {number}",)
        ).lastrowid
        con.executemany(
            "insert into tag (name, tag_group_id) values (?, ?)",
            [(f"Tag {tag}", group_id) for tag in range(1, TAGS_PER_CREATED_GROUP + 1)],
        )
    tag_ids_per_group: dict[int, list[int]] = {}
    for group_id, tag_id in con.execute("select tag_group_id, id from tag order by id"):
        tag_ids_per_group.setdefault(group_id, []).append(tag_id)
    rows = [
        (app_id, group_id, rng.choice(tag_ids))
        for group_id, tag_ids in tag_ids_per_group.items()
        for app_id in app_ids
        if rng.random() < TAGGED_APP_SHARE
    ]
    con.executemany(
        "insert into app_tag (app_id, tag_group_id, tag_id) values (?, ?, ?)", rows
    )
    return len(rows)


def _simulate_session(rng: random.Random, app_id: int, start: dt.datetime):
    """
    One session from `start`, and its foreground intervals one after another: a
    session is in the foreground all along. Returns the session row, its intervals'
    rows and its end.
    """
    seconds = max(10.0, rng.expovariate(1 / MEAN_SESSION_SECONDS))
    cuts = sorted(rng.uniform(0, seconds) for _ in range(INTERVALS_PER_SESSION - 1))
    bounds = [0.0, *cuts, seconds]
    intervals, durations = [], {False: 0.0, True: 0.0}
    for lower, upper in zip(bounds, bounds[1:]):
        is_idle = rng.random() < IDLE_INTERVAL_SHARE
        durations[is_idle] += upper - lower
        intervals.append(
            (
                app_id,
                datetime_to_naive_sqlite_ms(start),
                datetime_to_naive_sqlite_ms(start + dt.timedelta(seconds=lower)),
                datetime_to_naive_sqlite_ms(start + dt.timedelta(seconds=upper)),
                int(is_idle),
            )
        )
    end = start + dt.timedelta(seconds=seconds)
    session = (
        f"App {app_id}",
        datetime_to_naive_sqlite_ms(start),
        datetime_to_naive_sqlite_ms(end),
        durations[False],
        durations[True],
        app_id,
    )
    return session, intervals, end


def simulate(con: sqlite3.Connection, seed: int) -> None:
    """
    DAYS days up to now, today included, SESSIONS_PER_DAY a day from DAY_START_HOUR,
    one after another. An app is drawn with a 1/rank weight: a few apps take most of
    the time, as in prod. Then the apps' tags (_tag_apps).
    """
    rng = random.Random(seed)
    app_ids = _insert_apps(con)
    weights = [1 / rank for rank in range(1, len(app_ids) + 1)]
    now = dt.datetime.now()
    today = now.replace(hour=0, minute=0, second=0, microsecond=0)
    sessions, intervals = [], []
    for days_ago in range(DAYS - 1, -1, -1):
        moment = (
            today - dt.timedelta(days=days_ago) + dt.timedelta(hours=DAY_START_HOUR)
        )
        for _ in range(SESSIONS_PER_DAY):
            moment += dt.timedelta(seconds=rng.expovariate(1 / MEAN_GAP_SECONDS))
            app_id = rng.choices(app_ids, weights)[0]
            session, session_intervals, moment = _simulate_session(rng, app_id, moment)
            # Today stops at now: a later session would look open to the server.
            if moment > now:
                break
            sessions.append(session)
            intervals += session_intervals
    con.executemany(
        """
        insert into game_session (name, started_at, last_updated_at,
            activity_duration_seconds, idle_duration_seconds, app_id,
            is_foreground_window)
        values (?, ?, ?, ?, ?, ?, 0)
        """,
        sessions,
    )
    con.executemany(
        """
        insert into game_session_foreground_interval
            (app_id, session_started_at, started_at, ended_at, is_idle)
        values (?, ?, ?, ?, ?)
        """,
        intervals,
    )
    app_tag_count = _tag_apps(con, rng, app_ids)
    con.commit()
    print(
        f"{len(app_ids)} apps, {len(sessions)} sessions, {len(intervals)} intervals,"
        f" {app_tag_count} app tags"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--data-dir", type=os.path.abspath, default=DEFAULT_DATA_DIR)
    parser.add_argument("--seed", type=int, default=1)
    args = parser.parse_args()

    path = os.path.join(args.data_dir, "database", DATABASE_NAME)
    # Another folder's DB may hold real sessions.
    if os.path.exists(path) and args.data_dir != DEFAULT_DATA_DIR:
        parser.error(f"{path} exists: only the default folder's DB is replaced")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    for suffix in ("", "-wal", "-shm"):
        if os.path.exists(path + suffix):
            os.remove(path + suffix)
    con = sqlite3.connect(path)
    migrations.migrate(con)
    simulate(con, args.seed)
    con.close()
    print(path)


if __name__ == "__main__":
    main()
