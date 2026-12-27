"""
Server entry point, prod and dev. uvicorn takes options here that `fastapi run`
and `fastapi dev` don't pass on (log_config, timeout_graceful_shutdown).

- Prod (the startup task): `python -m backend.server --data-dir ... --port ...`,
  logs to <data folder>/logs/server.log, no reload.
- Dev: `python -m backend.server --dev`, on port 8000 which the Vite dev server
  proxies to, logs to the terminal, restarts on a change in backend/ or database/.
"""

import argparse
import logging
import os

import uvicorn

from database.config import (
    DATA_DIR_ENV_VAR,
    DEV_SERVER_PORT,
    PROJECT_ROOT,
    SERVER_PORT,
    data_dir,
)
from database.logging_setup import setup_logging

logger = logging.getLogger(__name__)

STARTUP_TASK_NAME = "GameTrackerServer"  # Must match installer/startup_tasks.ps1
HOST = "127.0.0.1"
APP = "backend.main:app"
# uvicorn waits for every open response before stopping, with no limit by
# default. A dashboard's event stream (backend/events.py) never ends on its own:
# without a limit, an open dashboard blocks a Ctrl+C, even a second one, and every
# dev reload. Past it, uvicorn cancels the stream and logs it as an error.
GRACEFUL_SHUTDOWN_SECONDS = 1


def create_server(port: int) -> uvicorn.Server:
    """
    The app's server, not started. The scenarios in scripts/scenarios/ run it in a
    thread.
    """
    # After setup_logging, so a missing frontend build is logged.
    from backend.main import app

    config = uvicorn.Config(
        app,
        host=HOST,
        port=port,
        # uvicorn's default logging config writes to stdout and stderr, which
        # are None under pythonw: its formatter calls sys.stdout.isatty() and
        # Config() raises before serving anything. None leaves logging alone,
        # so uvicorn's loggers propagate to the root handlers set up above.
        log_config=None,
        # The dashboard polls every 30 s: an access log would rotate crash tracebacks out.
        access_log=False,
        timeout_graceful_shutdown=GRACEFUL_SHUTDOWN_SECONDS,
    )
    return uvicorn.Server(config)


def run_prod_server(port: int):
    setup_logging("server.log")
    logger.info(
        f"Attempting to start server on http://{HOST}:{port}, data folder: {data_dir()}"
    )

    # No single-instance lock: SQLite queues the server's writes (docs/apps.md), and a busy
    # port refuses the bind.
    try:
        create_server(port).run()
    except SystemExit as exc:
        # uvicorn reports its own startup failures (port in use, ...) with a
        # one-line error then sys.exit(3). The traceback logged here chains to
        # the original exception.
        if exc.code not in (None, 0):
            logger.exception(
                f"Server failed to start. If port {port} is held by the "
                f"startup task: Stop-ScheduledTask {STARTUP_TASK_NAME}"
            )
        raise
    except Exception:
        logger.exception("Server crashed")
        raise
    finally:
        # Covers a normal exit, a failed start, a crash and Ctrl+C. Not a kill
        # (Stop-ScheduledTask, Task Manager): the process gets no chance to run code.
        logger.info("Exiting")


def run_dev_server(port: int):
    """
    With reload, uvicorn runs the app in a child process it restarts on each
    change, so it takes the app as an import string. The child inherits the
    environment (the data folder) but not this process's logging setup:
    uvicorn's default logging, to the terminal.
    """
    print(f"Data folder: {data_dir()}")
    uvicorn.run(
        APP,
        host=HOST,
        port=port,
        reload=True,
        reload_dirs=[
            os.path.join(PROJECT_ROOT, "backend"),
            os.path.join(PROJECT_ROOT, "database"),
        ],
        timeout_graceful_shutdown=GRACEFUL_SHUTDOWN_SECONDS,
    )


if __name__ == "__main__":

    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--data-dir",
        help=f"Folder to read the DB from and write logs to. Same as setting {DATA_DIR_ENV_VAR}. "
        "Defaults to data in the project folder.",
    )
    parser.add_argument(
        "--dev",
        action="store_true",
        help="Reload on code changes, log to the terminal only. Port defaults to "
        f"{DEV_SERVER_PORT}, which the Vite dev server proxies to.",
    )
    parser.add_argument(
        "--port",
        type=int,
        help=f"Defaults to {SERVER_PORT}, {DEV_SERVER_PORT} with --dev.",
    )
    args = parser.parse_args()
    if args.data_dir:
        # Through the environment so that every data_dir() call agrees, in
        # uvicorn's reload child too.
        os.environ[DATA_DIR_ENV_VAR] = args.data_dir

    if args.dev:
        run_dev_server(args.port or DEV_SERVER_PORT)
    else:
        run_prod_server(args.port or SERVER_PORT)
