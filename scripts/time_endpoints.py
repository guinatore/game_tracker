"""
Time the endpoints the pages call, on a data folder: by default the simulated year
(scripts/simulate_year.py). Each range endpoint runs for every period the Dashboard
offers. Prints the median time and the response's size.

Two uses:
- the before and after of a change, with --compare: the same endpoints timed on a git
  ref's code and on this checkout's, side by side. Both on the same DB, one after the
  other, --rounds times: times vary up to 2x between sittings (18 to 43 ms for 12 months
  by day, 2026-12-16), so runs made at different moments don't compare. The ref's code
  is checked out in a temporary git worktree, removed at exit. On the same code, lines
  differ by up to 2x under 3 ms and by about 15% above (2026-12-16): a smaller
  difference is noise.
- the cost of a new endpoint, once _calls() lists it. On a ref without it, its line
  shows "-".

Each process times a copy of the data folder's DB, migrated by the code it times: with
--compare, each side has its own schema, so an index shows. The DB itself is only opened
read-only, so it is never migrated, even prod's. It must not have run a migration the
ref doesn't have, or the ref's migrate() refuses it: build the simulated year on main.

A call is the route's function and FastAPI's JSON encoding, in this process: what the
server spends on a request, without the HTTP around it. Each endpoint is called once for
its size, then --runs times for its median.

How long it takes. A process starts and copies the DB in P, then calls every endpoint
once in C, runs + 1 times. --compare also starts its own process and a git worktree, W.
    without --compare:  P + (runs + 1) * C
    with --compare:     W + rounds * (2 * P + (runs + 1) * (C_ref + C_here))
On the simulated year, 2026-12-17: P = 0.5 s, C = 0.04 s, W = 0.6 s. So --runs 1 takes
0.6 s, --compare --runs 1 --rounds 1 1.7 s, the defaults 1.2 s and 7.6 s. C is the sum
of the endpoints' times: one endpoint at 32 s makes --compare's defaults take 26
minutes, and --runs 1 --rounds 1 one minute.

Run from the project root:
    python -m scripts.time_endpoints
    python -m scripts.time_endpoints --compare origin/main
    python -m scripts.time_endpoints --data-dir %LOCALAPPDATA%\\GameTracker
"""

import argparse
import datetime as dt
import importlib
import json
import os
import pathlib
import sqlite3
import statistics
import subprocess
import sys
import tempfile
import time
from contextlib import closing

from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse

from database import migrations
from database.config import DATA_DIR_ENV_VAR, database_path

DEFAULT_RUNS = 15
# With --compare: each side runs this many times, alternately, each in a new process.
DEFAULT_ROUNDS = 3
# The Dashboard's periods (PERIOD_OPTIONS in useFilters.ts): days back from today,
# and their default bucket. 12 months by day too: the largest response.
PERIODS = [
    ("today", 0, ["hour"]),
    ("yesterday", 1, ["hour"]),
    ("7 days", 6, ["day"]),
    ("30 days", 29, ["day"]),
    ("12 months", 364, ["month", "day"]),
]
# One run's results: per label, the median milliseconds and the size in bytes, or
# None for an endpoint the code doesn't have.
Results = dict[str, tuple[float, int] | None]


def _calls() -> list[tuple[str, str, str, tuple]]:
    """What a run times: (label, module, route function, its arguments)."""
    today = dt.datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
    tomorrow = today + dt.timedelta(days=1)
    calls = []
    for name, days_back, buckets in PERIODS:
        start = today - dt.timedelta(days=days_back)
        # Yesterday ends at today's midnight, the other periods at tomorrow's.
        end = today if name == "yesterday" else tomorrow
        calls.append(
            (f"/summary, {name}", "backend.api.totals", "get_summary", (start, end))
        )
        for bucket in buckets:
            calls.append(
                (
                    f"/timeseries, {name} by {bucket}",
                    "backend.api.timeseries",
                    "get_timeseries",
                    (start, end, bucket),
                )
            )
    calls.append(
        ("/timeline, today", "backend.api.timeline", "get_timeline", (today.date(),))
    )
    calls.append(("/apps", "backend.api.apps", "get_apps", ()))
    return calls


def _time(call, runs: int) -> tuple[float, int]:
    """
    Median milliseconds of `runs` calls after a first one, and the response's size in
    bytes, encoded as FastAPI does for a route without a response model.
    """
    body = JSONResponse(jsonable_encoder(call())).body
    times = []
    for _ in range(runs):
        started = time.perf_counter()
        JSONResponse(jsonable_encoder(call()))
        times.append((time.perf_counter() - started) * 1000)
    return statistics.median(times), len(body)


def _run(runs: int) -> Results:
    """Time every call of _calls() on the code this process imports."""
    results: Results = {}
    for label, module, function, arguments in _calls():
        try:
            route = getattr(importlib.import_module(module), function)
        # An endpoint this code doesn't have: a ref older than the endpoint.
        except (ImportError, AttributeError):
            results[label] = None
            continue
        results[label] = _time(lambda: route(*arguments), runs)
    return results


def _run_on_migrated_copy(source: str, runs: int) -> Results:
    """
    _run() on a copy of the DB at `source`, migrated by the code this process imports.
    The copy uses SQLite's backup API rather than database/snapshot.py's: on --compare,
    this process imports a ref's database package, whose private helpers may differ.
    """
    with tempfile.TemporaryDirectory() as folder:
        os.environ[DATA_DIR_ENV_VAR] = folder
        os.makedirs(os.path.dirname(database_path()))
        # Read-only: SQLite refuses any write to the source through this connection.
        source_uri = f"{pathlib.Path(source).resolve().as_uri()}?mode=ro"
        with closing(sqlite3.connect(source_uri, uri=True)) as original:
            with closing(sqlite3.connect(database_path())) as copy:
                original.backup(copy)
                migrations.migrate(copy)
        return _run(runs)


def _run_in(root: str, data_dir: str, runs: int) -> Results:
    """
    _run() in a new process that imports the code of the checkout at `root`: Python
    can't import two versions of a module in one process.
    """
    output = subprocess.run(
        [
            sys.executable,
            os.path.abspath(__file__),
            "--data-dir",
            data_dir,
            "--runs",
            str(runs),
            "--json",
        ],
        cwd=root,
        env={**os.environ, "PYTHONPATH": root},
        stdout=subprocess.PIPE,
        text=True,
        check=True,
    ).stdout
    return {
        label: value and tuple(value) for label, value in json.loads(output).items()
    }


def _median_of(runs: list[Results]) -> Results:
    """Per label, the median time of the runs. The size is the same in each run."""
    return {
        label: value and (statistics.median(run[label][0] for run in runs), value[1])
        for label, value in runs[0].items()
    }


def _compare(
    ref: str, data_dir: str, rounds: int, runs: int
) -> tuple[Results, Results]:
    """
    The ref's results and this checkout's, each the median of `rounds` runs made
    alternately, so a machine that slows down slows both.
    """
    here = os.getcwd()
    with tempfile.TemporaryDirectory() as folder:
        ref_root = os.path.join(folder, "ref")
        subprocess.run(
            ["git", "worktree", "add", "--quiet", "--detach", ref_root, ref], check=True
        )
        try:
            ref_runs, here_runs = [], []
            for _ in range(rounds):
                ref_runs.append(_run_in(ref_root, data_dir, runs))
                here_runs.append(_run_in(here, data_dir, runs))
        finally:
            subprocess.run(["git", "worktree", "remove", "--force", ref_root])
    return _median_of(ref_runs), _median_of(here_runs)


def _format(value: tuple[float, int] | None) -> str:
    if value is None:
        return f"{'-':>8}    {'-':>8}   "
    milliseconds, size = value
    return f"{milliseconds:8.1f} ms {size / 1024:8.1f} KB"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--data-dir", help="default: the simulated year's")
    parser.add_argument(
        "--compare", metavar="REF", help="a git ref: origin/main, a SHA"
    )
    parser.add_argument(
        "--runs",
        type=int,
        default=DEFAULT_RUNS,
        help="calls per endpoint for its median (default: %(default)s)",
    )
    parser.add_argument(
        "--rounds",
        type=int,
        default=DEFAULT_ROUNDS,
        help="with --compare, processes per side (default: %(default)s)",
    )
    # One run's results as JSON, for --compare's processes.
    parser.add_argument("--json", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.data_dir is None:
        # Imported here: --compare's processes run on a ref's code, which may be older
        # than scripts/simulate_year.py. They always get --data-dir.
        from scripts.simulate_year import DEFAULT_DATA_DIR

        args.data_dir = DEFAULT_DATA_DIR
    os.environ[DATA_DIR_ENV_VAR] = args.data_dir
    source = database_path()
    # sqlite3.connect() would create an empty DB, and every query would fail on it.
    if not os.path.exists(source):
        parser.error(f"no DB at {source}")

    if args.json:
        print(json.dumps(_run_on_migrated_copy(source, args.runs)))
        return
    print(source)
    if args.compare is None:
        for label, value in _run_on_migrated_copy(source, args.runs).items():
            print(f"{label:38} {_format(value)}")
        return
    ref_results, here_results = _compare(
        args.compare, args.data_dir, args.rounds, args.runs
    )
    print(f"{'':38} {args.compare:>23}    this checkout")
    for label, here in here_results.items():
        print(f"{label:38} {_format(ref_results[label])} -> {_format(here)}")


if __name__ == "__main__":
    main()
