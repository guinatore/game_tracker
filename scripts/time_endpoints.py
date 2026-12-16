"""
Time the endpoints the pages call, on a data folder: by default the simulated year
(scripts/simulate_year.py). Each range endpoint runs for every period the Dashboard
offers. Prints the median time and the response's size: the before and after of a
query change.

A call is the route's function and FastAPI's JSON encoding, in this process: what the
server spends on a request, without the HTTP around it.

Run from the project root:
    python -m scripts.time_endpoints
    python -m scripts.time_endpoints --data-dir %LOCALAPPDATA%\\GameTracker
"""

import argparse
import datetime as dt
import os
import statistics
import time

from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse

from backend.api.apps import get_apps
from backend.api.timeline import get_timeline
from backend.api.timeseries import get_timeseries
from backend.api.totals import get_summary
from database.config import DATA_DIR_ENV_VAR, database_path
from scripts.simulate_year import DEFAULT_DATA_DIR

RUNS = 15
# The Dashboard's periods (PERIOD_OPTIONS in useFilters.ts): days back from today,
# and their default bucket. 12 months by day too: the largest response.
PERIODS = [
    ("today", 0, ["hour"]),
    ("yesterday", 1, ["hour"]),
    ("7 days", 6, ["day"]),
    ("30 days", 29, ["day"]),
    ("12 months", 364, ["month", "day"]),
]


def _time(call) -> tuple[float, int]:
    """
    Median milliseconds of RUNS calls after a first one, and the response's size in
    bytes, encoded as FastAPI does for a route without a response model.
    """
    body = JSONResponse(jsonable_encoder(call())).body
    times = []
    for _ in range(RUNS):
        started = time.perf_counter()
        JSONResponse(jsonable_encoder(call()))
        times.append((time.perf_counter() - started) * 1000)
    return statistics.median(times), len(body)


def _print(label: str, call) -> None:
    milliseconds, size = _time(call)
    print(f"{label:38} {milliseconds:8.1f} ms {size / 1024:8.1f} KB")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--data-dir", default=DEFAULT_DATA_DIR)
    args = parser.parse_args()
    os.environ[DATA_DIR_ENV_VAR] = args.data_dir
    # sqlite3.connect() would create an empty DB, and every query would fail on it.
    if not os.path.exists(database_path()):
        parser.error(f"no DB at {database_path()}")
    print(database_path())

    today = dt.datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
    tomorrow = today + dt.timedelta(days=1)
    for name, days_back, buckets in PERIODS:
        start = today - dt.timedelta(days=days_back)
        # Yesterday ends at today's midnight, the other periods at tomorrow's.
        end = today if name == "yesterday" else tomorrow
        _print(f"/summary, {name}", lambda: get_summary(start, end))
        for bucket in buckets:
            _print(
                f"/timeseries, {name} by {bucket}",
                lambda: get_timeseries(start, end, bucket),
            )
    _print("/timeline, today", lambda: get_timeline(today.date()))
    _print("/apps", get_apps)


if __name__ == "__main__":
    main()
