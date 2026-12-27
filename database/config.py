import os

# At most one poller per data folder can run. Servers only read it, so any number can.
DATA_DIR_ENV_VAR = "GAME_TRACKER_DATA_DIR"
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATABASE_NAME = "game_tracker.db"
# The dev instance's data folder, not tracked by git.
DEV_DATA_DIR = os.path.join(PROJECT_ROOT, "data")
# The startup tasks' data folder. Must match DataDir in installer/game_tracker.iss.
INSTALLED_DATA_DIR = os.path.join(os.environ.get("LOCALAPPDATA", ""), "GameTracker")
# The production server's port without --port. The startup tasks pass the one the
# installer chose, from the same 8765 (installer/game_tracker.iss).
SERVER_PORT = 8765
# The dev server's port (backend.server --dev), which the Vite dev server proxies to.
DEV_SERVER_PORT = 8000
# The code's version, X.Y.Z. A release is tagged vX.Y.Z (docs/install.md).
VERSION_FILE = os.path.join(PROJECT_ROOT, "VERSION")


def data_dir() -> str:
    """
    GAME_TRACKER_DATA_DIR if set, else DEV_DATA_DIR.

    Read at call time, not import time: the poller's and the server's --data-dir
    set the environment variable after this module has been imported.
    """
    return os.path.abspath(os.environ.get(DATA_DIR_ENV_VAR) or DEV_DATA_DIR)


def database_path() -> str:
    return os.path.join(data_dir(), "database", DATABASE_NAME)


def log_dir() -> str:
    return os.path.join(data_dir(), "logs")


def app_version() -> str:
    with open(VERSION_FILE, encoding="utf-8") as file:
        return file.read().strip()
