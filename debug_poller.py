from poller.win_api import get_process_from_hwnd, RichProcess
import time
import win32gui
import win32process
from ctypes import windll, c_int, byref, sizeof
from ctypes import wintypes

DWMWA_CLOAKED = 14


def _cloaked(hwnd: int) -> int:
    v = c_int(0)
    hr = windll.dwmapi.DwmGetWindowAttribute(
        wintypes.HWND(hwnd), DWMWA_CLOAKED, byref(v), sizeof(v)
    )
    return 0 if hr else v.value


def get_foreground_pids() -> list[RichProcess]:
    """
    Collect deduplicated pids from top-level windows (not background processes)

    We identify processes by their executable path
    """
    processes: list[RichProcess] = []
    seen_executables = set()

    def callback(hwnd, extra):
        # The foreground Handle to a Window is evaluated after the list of active window.
        foreground_hwnd = win32gui.GetForegroundWindow()
        process = get_process_from_hwnd(hwnd)

        if not win32gui.IsWindowVisible(hwnd):
            return

        # if hwnd != foreground_hwnd:
        if process.name() != "explorer.exe":
            return
        print(
            process.pid,
            hwnd,
            process.name(),
            process.exe(),
            " visible ",
            bool(win32gui.IsWindowVisible(hwnd)),
            " focused ",
            hwnd == foreground_hwnd,
            " cloaked ",
            _cloaked(hwnd),
            " name ",
            win32gui.GetWindowText(hwnd),
            win32gui.GetClassName(hwnd),
        )
        return

        # Remove invisible windows (overlays etc)
        # Todo : cache this information
        if not win32gui.IsWindowVisible(hwnd):
            return

        if process.exe() in seen_executables:
            # print("already seen this PID")
            return

        processes.append(
            RichProcess(
                process=process,
                is_foreground=hwnd == foreground_hwnd,
            )
        )
        seen_executables.add(process.exe())

    win32gui.EnumWindows(callback, None)

    return processes


import win32con


def is_in_alt_tab(hwnd: int) -> bool:
    """Reimplement the rule the Windows taskbar uses to populate Alt+Tab."""

    # Hidden windows — WS_VISIBLE is off.
    # Excludes: windows created but never shown, or explicitly hidden.
    # Example: a tray app's settings window before you ever open it.
    if not win32gui.IsWindowVisible(hwnd):
        return False

    ex = win32gui.GetWindowLong(hwnd, win32con.GWL_EXSTYLE)  # read once, used twice

    # UI furniture — the program declares "I am not an application window".
    # Excludes: shells, overlays, floating toolbars.
    # Example: explorer.exe's Progman (desktop) and Shell_TrayWnd (taskbar);
    #          NVIDIA Overlay's CEF-OSC-WIDGET.
    if ex & win32con.WS_EX_TOOLWINDOW:
        return False

    # Secondary windows belonging to another window.
    # Excludes: dialogs that are top-level (EnumWindows returns them) but are part
    #           of a parent app. WS_EX_APPWINDOW is the app's opt-out.
    # Example: Chrome's "Save as..." box — would otherwise log as its own application.
    if win32gui.GetWindow(hwnd, win32con.GW_OWNER) and not (
        ex & win32con.WS_EX_APPWINDOW
    ):
        return False

    # Windows the compositor refuses to paint. WS_VISIBLE stays on forever here.
    # Excludes: suspended Store apps frozen in the background.
    # Example: Films et TV and Paramètres, currently suspended on your machine.
    if _is_cloaked(hwnd):
        return False

    return True


if __name__ == "__main__":

    while True:

        foreground_pids = get_foreground_pids()

        # Should this logic live in session handler? would require to move richProcess
        foreground_pids_dict = {p.display_name: p for p in foreground_pids}

        # If this is false, this means there are 2 processes with the same display name but different exe().
        assert len(foreground_pids) == len(foreground_pids)

        pid_names = set(foreground_pids_dict.keys())

        print(foreground_pids)
        # print(pid_names)

        time.sleep(5)
