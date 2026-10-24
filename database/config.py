import os

# Everything an instance writes (DB, logs) lives under one data folder. Two
# instances run side by side as long as their data folders differ: the real
# one started at logon, and a dev one from a terminal.
DATA_DIR_ENV_VAR = "GAME_TRACKER_DATA_DIR"
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATABASE_NAME = "game_tracker.db"


def data_dir() -> str:
    """
    GAME_TRACKER_DATA_DIR if set, else the project folder (the dev instance).

    Read at call time, not import time: the poller's --data-dir sets the
    environment variable after this module has been imported.
    """
    return os.path.abspath(os.environ.get(DATA_DIR_ENV_VAR) or PROJECT_ROOT)


def database_path() -> str:
    return os.path.join(data_dir(), "database", DATABASE_NAME)


def log_dir() -> str:
    return os.path.join(data_dir(), "logs")
