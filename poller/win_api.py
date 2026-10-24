import ctypes
import hashlib
import os
from ctypes import wintypes
from dataclasses import dataclass

import psutil
import win32api
import win32con
import win32event
import win32gui
import win32process
import winerror

executable_to_game: dict[str, str] = {"Code.exe": "VS Code"}


# --- DWM cloaking ----------------------------------------------------------
# pywin32 wraps user32.dll but nobody ever wrapped dwmapi.dll, so this single
# attribute has to go through ctypes. DWMWA_CLOAKED is index 14 of the
# DWMWINDOWATTRIBUTE enum -- which starts at 1, not 0, per the MS docs note.
DWMWA_CLOAKED = 14
_dwmapi = ctypes.windll.dwmapi


def is_cloaked(hwnd: int) -> bool:
    """
    True when the compositor refuses to draw a window that USER32 still reports
    as visible. IsWindowVisible() only reads the WS_VISIBLE style bit, which
    predates DWM and knows nothing about compositing.
    """
    value = ctypes.c_int(0)
    failed = _dwmapi.DwmGetWindowAttribute(
        wintypes.HWND(hwnd),
        DWMWA_CLOAKED,
        ctypes.byref(value),
        ctypes.sizeof(value),
    )
    return False if failed else value.value != 0


def is_in_alt_tab(hwnd: int) -> bool:
    """
    Reimplement the rule the Windows taskbar uses to populate Alt+Tab.

    A minimised window still counts: it is open, just not in the foreground.
    """

    # Hidden windows -- WS_VISIBLE is off.
    # Excludes: windows created but never shown, or explicitly hidden.
    # Example: a tray app's settings window before you ever open it.
    if not win32gui.IsWindowVisible(hwnd):
        return False

    ex_style = win32gui.GetWindowLong(hwnd, win32con.GWL_EXSTYLE)  # read once, used twice

    # UI furniture -- the program declares "I am not an application window".
    # Excludes: shells, overlays, floating toolbars.
    # Example: explorer.exe's Progman (the desktop) and Shell_TrayWnd (the
    #          taskbar); NVIDIA Overlay's CEF-OSC-WIDGET.
    if ex_style & win32con.WS_EX_TOOLWINDOW:
        return False

    # Secondary windows belonging to another window.
    # Excludes: dialogs that are top-level (EnumWindows returns them) but are
    #           part of a parent app. WS_EX_APPWINDOW is the app's opt-out.
    # Example: Chrome's "Save as..." box, which would otherwise be logged as an
    #          application of its own.
    owner = win32gui.GetWindow(hwnd, win32con.GW_OWNER)
    if owner and not (ex_style & win32con.WS_EX_APPWINDOW):
        return False

    # Windows the compositor refuses to paint. WS_VISIBLE stays on forever here.
    # Excludes: suspended Store apps frozen in the background.
    # Example: Films et TV and Parametres sitting suspended after you close them.
    if is_cloaked(hwnd):
        return False

    return True


# --- Single instance -------------------------------------------------------
def single_instance_mutex_name(data_dir: str) -> str:
    """
    One mutex per data folder: pollers on different DBs run side by side.

    Mutex names cannot contain backslashes past the namespace prefix, hence the
    hash. normcase() because Windows paths are case-insensitive: "C:\\Users" and
    "c:\\users" are the same folder and must give the same lock. "Local\\"
    scopes the name to the logon session, which the startup task shares with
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
    """
    handle = win32event.CreateMutex(None, False, single_instance_mutex_name(data_dir))
    if win32api.GetLastError() == winerror.ERROR_ALREADY_EXISTS:
        return None
    return handle


@dataclass
class RichProcess:
    process: psutil.Process
    is_foreground: bool

    @property
    def display_name(self) -> str:
        name = self.process.name()
        if name in executable_to_game:
            return executable_to_game[name]
        else:
            return name.replace(".exe", "")

    def __repr__(self):
        return self.display_name + (" *" if self.is_foreground else "")


def get_process_from_hwnd(hwnd):
    _, pid = win32process.GetWindowThreadProcessId(hwnd)
    return psutil.Process(pid)


def get_foreground_pids() -> list[RichProcess]:
    """
    Collect deduplicated pids from the windows the user would see in Alt+Tab.

    We identify processes by their executable path.
    """
    processes: list[RichProcess] = []
    seen_executables = set()

    # Read once, outside the callback: the foreground window cannot change
    # halfway through an enumeration without making the results inconsistent.
    foreground_hwnd = win32gui.GetForegroundWindow()

    def callback(hwnd, extra):
        # Cheap window-style checks first. Resolving the process costs ~8us
        # against ~0.5us for the whole filter, so never do it before filtering.
        if not is_in_alt_tab(hwnd):
            return

        try:
            process = get_process_from_hwnd(hwnd)
            executable = process.exe()
            # psutil caches name() on Windows after the first call, so warming
            # it here keeps display_name from hitting a dead process later.
            process.name()
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            # The window outlived our lookup, or it belongs to a process we are
            # not allowed to inspect.
            return

        if executable in seen_executables:
            return

        processes.append(
            RichProcess(
                process=process,
                is_foreground=hwnd == foreground_hwnd,
            )
        )
        seen_executables.add(executable)

    win32gui.EnumWindows(callback, None)

    return processes
