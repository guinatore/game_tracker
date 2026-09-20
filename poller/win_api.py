import psutil
import win32gui
import win32process
from dataclasses import dataclass

executable_to_game: dict[str, str] = {"Code.exe": "VS Code"}


@dataclass
class RichProcess:
    process: psutil.Process
    is_foreground: bool

    @property
    def display_name(self) -> str:
        if self.process.name in executable_to_game:
            return executable_to_game[self.process.name()]
        else:
            return self.process.name().replace(".exe", "")

    def __repr__(self):
        return self.display_name + (" *" if self.is_foreground else "")


def get_process_from_hwnd(hwnd):
    _, pid = win32process.GetWindowThreadProcessId(hwnd)
    return psutil.Process(pid)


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
