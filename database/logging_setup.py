import logging
import os
import sys
from logging.handlers import RotatingFileHandler

from database.config import log_dir


def setup_logging(file_name: str):
    """
    Log to <data folder>/logs/<file_name>, and to the terminal if there is one.

    The startup tasks run the poller and the server under pythonw.exe, where
    sys.stdout and sys.stderr are None: print() and logging's fallback handler
    silently drop everything, tracebacks included. The log file is the only
    output that survives.

    Each process gets its own file: two processes rotating the same file would
    fail on Windows, which cannot rename a file another process has open.

    The file is capped at 4 MB in total: 1 MB per file, 3 rotated backups.
    """
    os.makedirs(log_dir(), exist_ok=True)
    file_handler = RotatingFileHandler(
        os.path.join(log_dir(), file_name),
        maxBytes=1_000_000,
        backupCount=3,
        encoding="utf-8",
    )
    file_handler.setLevel(logging.INFO)
    handlers: list[logging.Handler] = [file_handler]

    # From a terminal, keep the per-poll debug output that used to be printed.
    if sys.stderr is not None:
        console_handler = logging.StreamHandler()
        console_handler.setLevel(logging.DEBUG)
        handlers.append(console_handler)

    logging.basicConfig(
        level=logging.DEBUG,
        # Process ID: a refused second instance logs to the same file, so its
        # "Exiting" must not read as the running instance's.
        format="%(asctime)s [pid %(process)d] %(levelname)s %(name)s: %(message)s",
        handlers=handlers,
    )
