import ctypes
import logging
import os
from ctypes import wintypes
from dataclasses import dataclass

import psutil
import pywintypes
import win32api
import win32con
import win32gui
import win32process
from win32com.propsys import propsys, pscon

from poller.store import windows

logger = logging.getLogger(__name__)

# Windows' program that owns the windows of UWP apps (docs/apps.md, "Windows packages").
UWP_FRAME_EXE = "applicationframehost.exe"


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

    ex_style = win32gui.GetWindowLong(hwnd, win32con.GWL_EXSTYLE)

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


def get_seconds_since_input() -> float:
    """
    Seconds since the last keyboard, mouse or controller input, in any app.

    Both values are GetTickCount() milliseconds, a 32-bit counter that wraps
    every 49.7 days: the masked difference stays right across the wrap.
    """
    elapsed_ms = (win32api.GetTickCount() - win32api.GetLastInputInfo()) & 0xFFFFFFFF
    return elapsed_ms / 1000


@dataclass
class AppWindow:
    """
    A window's exe, enriched with display information
    Answers the question : "Is this exe's window in the foreground?"
    """

    exe_path: str
    is_foreground: bool

    def __repr__(self):
        return os.path.basename(self.exe_path) + (" *" if self.is_foreground else "")


def get_window_aumid(hwnd: int) -> str | None:
    """
    The AppUserModelID set on a window, None for most desktop apps: Films & TV's is
    "Microsoft.ZuneVideo_8wekyb3d8bbwe!Microsoft.ZuneVideo", Chrome's "Chrome".
    """
    try:
        store = propsys.SHGetPropertyStoreForWindow(hwnd, propsys.IID_IPropertyStore)
        return store.GetValue(pscon.PKEY_AppUserModel_ID).GetValue()
    except pywintypes.com_error:
        # The window closed since it was listed.
        return None


def get_exe_path(hwnd: int) -> str:
    """
    The exe that runs a window's app: the window's process, or for a UWP app the exe
    named by its package (docs/apps.md, "Windows packages").
    """
    _, pid = win32process.GetWindowThreadProcessId(hwnd)
    exe_path = psutil.Process(pid).exe()
    # A UWP app: the process is only its frame. Kept when the package can't be read.
    if os.path.basename(exe_path).lower() == UWP_FRAME_EXE:
        aumid = get_window_aumid(hwnd)
        if aumid:
            package_exe_path = windows.read_exe_path(aumid)
            if package_exe_path:
                return package_exe_path
    return exe_path


def get_alt_tab_windows() -> list[AppWindow]:
    """
    One entry per window the user would see in Alt+Tab: an app with several
    windows appears several times. apps_from_windows() makes them one.
    """
    windows: list[AppWindow] = []

    # Read once, outside the callback: the foreground window cannot change
    # halfway through an enumeration without making the results inconsistent.
    foreground_hwnd = win32gui.GetForegroundWindow()

    def callback(hwnd, extra):
        # Cheap window-style checks first. Resolving the exe costs ~25us
        # against ~0.5us for the whole filter, so never do it before filtering.
        if not is_in_alt_tab(hwnd):
            return

        try:
            exe_path = get_exe_path(hwnd)
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            # The window outlived our lookup, or it belongs to a process we are
            # not allowed to inspect.
            return

        windows.append(
            AppWindow(exe_path=exe_path, is_foreground=hwnd == foreground_hwnd)
        )

    win32gui.EnumWindows(callback, None)

    return windows
