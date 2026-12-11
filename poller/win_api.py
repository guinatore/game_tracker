import ctypes
import logging
from ctypes import wintypes
from dataclasses import dataclass

import psutil
import win32api
import win32con
import win32gui
import win32process

logger = logging.getLogger(__name__)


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
    A process, enriched with display information
    Answers the question : "Is this process' window in the foreground?"
    """

    process: psutil.Process
    is_foreground: bool

    @property
    def display_name(self) -> str:
        # The session's name, shown when the app has no name from its exe (docs/apps.md).
        return self.process.name().replace(".exe", "")  # "chrome.exe" -> "chrome"

    def __repr__(self):
        return self.display_name + (" *" if self.is_foreground else "")


@dataclass
class App:
    """
    An App is what a session tracks. Broader than an AppWindow: AppWindow are merged
    into Apps in apps_from_windows()
    """

    display_name: str
    exe_path: str
    # In the foreground if any of its windows is.
    is_foreground: bool

    def __repr__(self):
        return self.display_name + (" *" if self.is_foreground else "")


def get_process_from_hwnd(hwnd):
    _, pid = win32process.GetWindowThreadProcessId(hwnd)
    return psutil.Process(pid)


def get_alt_tab_windows() -> list[AppWindow]:
    """
    The windows of the open apps. An app is open if it has a window in Alt+Tab
    (is_in_alt_tab), or if its Store app frame holds the foreground: EnumWindows
    skips that frame while the app plays fullscreen.

    One entry per window: an app with several windows appears several times.
    apps_from_windows() makes them one.
    """
    windows: list[AppWindow] = []

    # Read once, outside the callback: the foreground window cannot change
    # halfway through an enumeration without making the results inconsistent.
    foreground_hwnd = win32gui.GetForegroundWindow()
    enumerated: set[int] = set()

    def add_if_in_alt_tab(hwnd: int) -> None:
        # Cheap window-style checks first. Resolving the process costs ~8us
        # against ~0.5us for the whole filter, so never do it before filtering.
        if not is_in_alt_tab(hwnd):
            return

        try:
            process = get_process_from_hwnd(hwnd)
            # psutil caches exe() and name() on the Process after the first
            # call, so warming them here keeps display_name and
            # apps_from_windows from hitting a dead process later.
            process.exe()
            process.name()
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            # The window outlived our lookup, or it belongs to a process we are
            # not allowed to inspect.
            return

        windows.append(
            AppWindow(process=process, is_foreground=hwnd == foreground_hwnd)
        )

    def callback(hwnd, extra):
        enumerated.add(hwnd)
        add_if_in_alt_tab(hwnd)

    win32gui.EnumWindows(callback, None)
    # EnumWindows only returns the desktop's z-order bands. A Store app playing
    # fullscreen (Films & TV) keeps the same frame, moved out of them. Shell surfaces
    # live outside them too and pass is_in_alt_tab: the lock screen (LockApp.exe) and
    # Start search (SearchHost.exe) hold the foreground while shown, so only a Store
    # frame is let in. FindWindowEx lists every band, but would add those too, and
    # explorer.exe's ImmersiveShellWindow at all times.
    if (
        foreground_hwnd
        and foreground_hwnd not in enumerated
        and win32gui.GetClassName(foreground_hwnd) == "ApplicationFrameWindow"
    ):
        add_if_in_alt_tab(foreground_hwnd)

    return windows


def apps_from_windows(windows: list[AppWindow]) -> dict[str, App]:
    """
    Deduplicate the process by display name. A merged process is in the foreground if
    one of its process is.

    Since display_name only depends on the executable name, this effectively merges :
    - 2 instances of the same app (2 chrome windows),
    - 2 different window whose executable has the same name (2 windows running Launcher.exe)
    The latter is logged as a warning, that's a limitation of the model.
    """
    apps: dict[str, App] = {}
    for window in windows:
        name = window.display_name
        app = apps.get(name)
        if app is None:
            apps[name] = App(
                display_name=name,
                exe_path=window.process.exe(),
                is_foreground=window.is_foreground,
            )
            continue
        # app.exe_path is the first one seen: a different one is a collision.
        if window.process.exe() != app.exe_path:
            logger.warning(
                "Display name collision on %r: %s and %s count as one session",
                name,
                app.exe_path,
                window.process.exe(),
            )
        app.is_foreground |= window.is_foreground
    return apps
