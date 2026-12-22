import hashlib
import os

import win32api
import win32event
import winerror


def single_instance_mutex_name(data_dir: str) -> str:
    """
    One mutex per data folder.

    Mutex names cannot contain backslashes past the namespace prefix, hence the
    hash. normcase() because Windows paths are case-insensitive: "C:\\Users" and
    "c:\\users" are the same folder and must give the same lock. "Local\\"
    scopes the name to the logon session, which is shared by the startup task and
    a dev terminal.
    """
    key = os.path.normcase(os.path.abspath(data_dir)).encode("utf-8")
    return "Local\\game_tracker_poller_" + hashlib.sha256(key).hexdigest()[:16]


def acquire_single_instance_lock(data_dir: str):
    """
    Return a mutex handle if no other poller writes to this data folder, else None.

    A second poller on the same DB would register every open window again and
    write duplicate sessions. Unlike a lock file, the kernel frees a named mutex
    when its owning process dies, so a crash never leaves a stale lock behind.

    Keep a reference to the handle: the mutex is released when it is garbage collected.
    """
    handle = win32event.CreateMutex(None, False, single_instance_mutex_name(data_dir))
    if win32api.GetLastError() == winerror.ERROR_ALREADY_EXISTS:
        return None
    return handle
