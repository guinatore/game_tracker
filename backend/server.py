"""
Production entry point: serve the API and the built dashboard, no reload.

Starts uvicorn itself rather than `fastapi run`, to choose where the logs go.

Dev keeps using `fastapi dev` on port 8000, which the Vite dev server proxies to.
The startup task runs this module instead, on its own port so both can run at once.
"""

import argparse
import logging
import os

import uvicorn

from database.config import DATA_DIR_ENV_VAR, data_dir
from database.logging_setup import setup_logging

logger = logging.getLogger(__name__)

STARTUP_TASK_NAME = "GameTrackerServer"  # Must match scripts/install_startup.ps1
HOST = "127.0.0.1"
DEFAULT_PORT = 8765  # Must match the README and scripts/install_startup.ps1


def run_server(port: int):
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
    )
    uvicorn.Server(config).run()


if __name__ == "__main__":

    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--data-dir",
        help=f"Folder to read the DB from and write logs to. Same as setting {DATA_DIR_ENV_VAR}. "
        "Defaults to the project folder.",
    )
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    args = parser.parse_args()
    if args.data_dir:
        # Through the environment so that every data_dir() call agrees.
        os.environ[DATA_DIR_ENV_VAR] = args.data_dir

    setup_logging("server.log")
    logger.info(
        f"Attempting to start server on http://{HOST}:{args.port}, data folder: {data_dir()}"
    )

    # No single-instance lock: the server only reads the DB, and a busy port refuses the bind.
    try:
        run_server(args.port)
    except SystemExit as exc:
        # uvicorn reports its own startup failures (port in use, ...) with a
        # one-line error then sys.exit(3). The traceback logged here chains to
        # the original exception.
        if exc.code not in (None, 0):
            logger.exception(
                f"Server failed to start. If port {args.port} is held by the "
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
