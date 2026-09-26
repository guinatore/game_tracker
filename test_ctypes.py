from ctypes import windll, c_int, byref, sizeof
from ctypes import wintypes
import win32gui
import win32process

DWMWA_CLOAKED = 14


def _cloaked(hwnd: int) -> int:
    v = c_int(0)
    hr = windll.dwmapi.DwmGetWindowAttribute(
        wintypes.HWND(hwnd), DWMWA_CLOAKED, byref(v), sizeof(v)
    )
    return 0 if hr else v.value


import time

time.sleep(3)
foreground_hwnd = win32gui.GetForegroundWindow()
print(win32gui.GetWindowText(foreground_hwnd), _cloaked(foreground_hwnd))
