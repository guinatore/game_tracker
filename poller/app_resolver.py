"""
Identify an app from its executable path and retrieve its name and icon, from that executable

The icons are deliberately extracted at a big size to make sure we don't display pixelated icons.
It results in rewriting logic that wouldn't have been needed if we used pywin32's ExtractIconEx (which gives the 32px version of the icons)
- largest_icon_size() reads the exe to get the size of the largest stored icon
- _extract_icon(size) reads the icon at the specified size

See docs/apps.md for more detail.
"""

import ctypes
import glob
import io
import logging
import os
import re
import struct
from ctypes import wintypes
from dataclasses import dataclass
from typing import Any, cast

import pywintypes
import win32api
import win32con
import win32gui
import win32ui
from PIL import Image

from poller.win_api import AppWindow

logger = logging.getLogger(__name__)

# Largest stored icon size, in px. It is the largest size exes hold. An uninstalled
# app can't be read again, so we keep the best image: the browser shrinks it.
ICON_SIZE = 256

LOAD_LIBRARY_AS_DATAFILE = 0x2
LOAD_LIBRARY_AS_IMAGE_RESOURCE = 0x20
# Map the exe file into this process to read its resources, without loading it as
# code: none of it runs. Microsoft's docs advise both flags for reading resources.
LOAD_AS_RESOURCES = LOAD_LIBRARY_AS_DATAFILE | LOAD_LIBRARY_AS_IMAGE_RESOURCE

# Identifier of the group icon resources.
RT_GROUP_ICON: Any = win32con.RT_GROUP_ICON

# The string table of US English in Unicode, (language, codepage): where most exes
# store their names, even some that list another table (see
# AppResolver.exe_version_info_name).
US_ENGLISH_UNICODE = (0x0409, 0x04B0)

# app.store of a game Steam installed.
STEAM_STORE = "steam"
# Where Steam installs a game: <library>\steamapps\common\<install folder>\...
STEAM_GAME_PATH = re.compile(
    r"^(?P<steamapps>.+\\steamapps)\\common\\(?P<installdir>[^\\]+)\\",
    re.IGNORECASE,
)
# The fields read from a Steam manifest, one per line: "name"<tabs>"Hollow Knight".
STEAM_MANIFEST_FIELD = re.compile(
    r'^\s*"(appid|name|installdir)"\s+"(.*)"$', re.MULTILINE
)

_user32 = ctypes.windll.user32
_user32.PrivateExtractIconsW.argtypes = [
    wintypes.LPCWSTR,
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_int,
    ctypes.POINTER(wintypes.HICON),
    ctypes.POINTER(wintypes.UINT),
    wintypes.UINT,
    wintypes.UINT,
]
_user32.PrivateExtractIconsW.restype = wintypes.UINT


@dataclass(frozen=True)
class ResolvedApp:
    """
    What the exe tells about its app: the columns the resolver fills in the app
    table. The DB adds its own: the row id, and the names a person chose.
    """

    exe_name: str  # The identity, e.g 'discord.exe'
    exe_path: str  # Input of the other fields. Changes over the app's life
    store: str | None  # Where the app was installed from: 'steam', None when unknown
    store_app_id: str | None  # The app's id in that store, e.g '367520'
    store_name: str | None  # The app's name in that store
    exe_version_info_name: str | None
    icon_png: bytes | None


class AppResolver:
    """
    Reads an app's identity, name and icon from its executable path.

    Never raises on an unreadable exe: a part that can't be read is None, and the
    caller falls back to the exe name. About 1 ms for the name and 0.5 to 15 ms for
    the icon (docs/apps.md).
    """

    def __init__(self, exe_path: str):
        self.exe_path = exe_path

    def resolve(self) -> ResolvedApp:
        steam_app_id, steam_name = self.steam_app() or (None, None)
        return ResolvedApp(
            exe_name=self.exe_name,
            exe_path=self.exe_path,
            store=STEAM_STORE if steam_name else None,
            store_app_id=steam_app_id,
            store_name=steam_name,
            exe_version_info_name=self.exe_version_info_name(),
            icon_png=self.icon_png(),
        )

    @property
    def exe_name(self) -> str:
        """
        What identifies an app: its exe file name, lowercased ("discord.exe").
        """
        return os.path.basename(self.exe_path).lower()

    @property
    def exe_stem(self) -> str:
        """
        The app's name when the exe has none, and its sessions' name: the exe file
        name without `.exe`, case kept ("Discord").
        """
        return os.path.basename(self.exe_path).removesuffix(".exe")

    def exe_version_info_name(self) -> str | None:
        """
        The App name, as shown by Explorer in the exe's Properties > Details: FileDescription,
        else ProductName. None when the exe has no version resource, or no name in it.

        1. GetFileVersionInfo(\\VarFileInfo\\Translation): list the string tables,
           one per language. Discord: ((1033, 1200),), US English in Unicode.
        2. GetFileVersionInfo(\\StringFileInfo\\<table>\\<field>): read the field
           from each table, then from US English's if it isn't listed. Discord:
           \\StringFileInfo\\040904b0\\FileDescription gives "Discord". Notepad lists
           ((0, 1200),), an empty table, and stores its names under 040904b0.

        A FileDescription that is only the file name is skipped: Notepad's is
        "Notepad.exe", its ProductName "Notepad".
        """
        try:
            translations = win32api.GetFileVersionInfo(
                self.exe_path, r"\VarFileInfo\Translation"
            )
        except pywintypes.error:
            return None
        tables = list(translations)
        if US_ENGLISH_UNICODE not in tables:
            tables.append(US_ENGLISH_UNICODE)
        for field in ("FileDescription", "ProductName"):
            for language, codepage in tables:
                try:
                    value = win32api.GetFileVersionInfo(
                        self.exe_path,
                        rf"\StringFileInfo\{language:04x}{codepage:04x}\{field}",
                    )
                except pywintypes.error:
                    continue  # This table lacks the field.
                # Typed as a union of every query's result: a string query gives str.
                if not isinstance(value, str) or not value.strip():
                    continue
                name = value.strip()
                if field == "FileDescription" and name.lower() == self.exe_name:
                    continue
                return name
        return None

    def steam_app(self) -> tuple[str | None, str | None] | None:
        """
        The game's Steam app id and its name there, the one its store page shows, for
        an exe Steam installed: ("367520", "Hollow Knight") for hollow_knight.exe, whose
        exe has no name. None for other exes.

        1. The exe's path gives its library and install folder:
           C:\\...\\steamapps\\common\\Hollow Knight\\hollow_knight.exe.
        2. Each appmanifest_<app id>.acf in that steamapps folder describes one
           installed game: "name" "Hollow Knight", "installdir" "Hollow Knight". The
           first one, by file name, whose installdir is the exe's folder gives the id
           and the name.

        See docs/apps.md, "Steam games".
        """
        match = STEAM_GAME_PATH.match(self.exe_path)
        if match is None:
            return None
        manifests = glob.glob(os.path.join(match["steamapps"], "appmanifest_*.acf"))
        try:
            for manifest in sorted(manifests):
                with open(manifest, encoding="utf-8") as file:
                    fields = dict(STEAM_MANIFEST_FIELD.findall(file.read()))
                if fields.get("installdir", "").lower() == match["installdir"].lower():
                    return fields.get("appid"), fields.get("name")
        except (OSError, UnicodeDecodeError) as error:
            logger.warning(
                f"Could not read the Steam manifests of {self.exe_path}: {error}"
            )
        return None

    def icon_png(self, max_size: int = ICON_SIZE) -> bytes | None:
        """
        The exe's first icon as a PNG, or None if it has none.

        An exe stores one image per size, but which sizes is up to its author: many
        stop at 32 or 48 px. Asked for a size the exe lacks, Windows scales the
        closest image without saying so. So the size is the largest one stored, up
        to max_size: never upscaled, the browser can do that as well.

        1. largest_icon_size: which size to ask for.
        2. _extract_icon: an icon handle at that size.
        3. _icon_to_image: its pixels, then Pillow encodes the PNG.
        """
        largest = self.largest_icon_size()
        size = min(max_size, largest) if largest else max_size
        hicon = self._extract_icon(size)
        if hicon is None:
            return None
        try:
            image = _icon_to_image(hicon)
        except (pywintypes.error, win32ui.error, ValueError) as error:
            logger.warning(f"Could not read the icon of {self.exe_path}: {error}")
            return None
        finally:
            win32gui.DestroyIcon(hicon)
        buffer = io.BytesIO()
        image.save(buffer, "PNG")
        return buffer.getvalue()

    def largest_icon_size(self) -> int | None:
        """
        The largest available icon size contained in this .exe, in px, or None if unreadable.

        Among all the resources contained in the .exe, there are multiple icons. The one
        displayed to represent the .exe on the UI is the first icon of this list. We iterate over
        the directory to list all sizes and retrieve the biggest one.

        1. LoadLibraryEx: map the exe file's resources into this process, as data.
        2. EnumResourceNames: list its icons (Chrome has 14). The first is the one
           Explorer shows.
        3. LoadResource: read that icon's directory, one entry per stored image.
           Each entry starts with the image's width, one byte, where 0 means 256.
           Byte layout: docs/apps.md.
        """
        try:

            module = win32api.LoadLibraryEx(self.exe_path, 0, LOAD_AS_RESOURCES)
        except pywintypes.error:
            return None
        try:
            icon_groups: list[Any] = win32api.EnumResourceNames(module, RT_GROUP_ICON)
            if not icon_groups:
                return None
            # The first icon of the icon groups is the main icon directory
            directory = cast(
                bytes, win32api.LoadResource(module, RT_GROUP_ICON, icon_groups[0], 0)
            )
            # Header: reserved (2 bytes), type (2), image count (2). Then one 14-byte
            # entry per image, starting with its width.
            count_offset = 4
            header_size = 6
            entry_size = 14
            (count,) = struct.unpack_from("<H", directory, count_offset)
            widths = [
                directory[header_size + entry_size * entry] or 256  # 0 means 256 here
                for entry in range(count)
            ]
            return max(widths, default=None)
        except (pywintypes.error, struct.error, IndexError):
            return None
        finally:
            win32api.FreeLibrary(module)

    def _extract_icon(self, size: int) -> int | None:
        """
        The exe's first icon at a given size, as an HICON the caller destroys.
        """
        hicon = wintypes.HICON()
        icon_id = wintypes.UINT()
        # Returns how many icons it extracted: 0 when the exe has none, 0xFFFFFFFF when
        # the file can't be read.
        count = _user32.PrivateExtractIconsW(
            self.exe_path,
            0,  # First icon index.
            size,  # Width.
            size,  # Height.
            ctypes.byref(hicon),  # Out: the icon handle.
            ctypes.byref(icon_id),  # Out: its resource id, unused.
            1,  # How many icons.
            0,  # Flags.
        )
        if count in (0, 0xFFFFFFFF) or not hicon.value:
            return None
        return hicon.value


def _icon_to_image(hicon) -> Image.Image:
    """
    An icon's pixels as an RGBA image.

    1. GetIconInfo: the icon's two bitmaps, as copies to delete: color, and a
       1-bit mask where 1 means transparent.
    2. CreateBitmapFromHandle, GetInfo, GetBitmapBits: the color bitmap's size and
       raw pixels, 4 bytes each in blue, green, red, alpha order.
    3. Icons from before Windows XP have no alpha (all 0): the mask gives it, with
       the same three calls.
    """
    # The first three values are for cursor icons (is an icon, click point x and y)
    _, _, _, mask_handle, color_handle = win32gui.GetIconInfo(hicon)
    try:
        # Create the image (colors only)
        if not color_handle:
            # Skipped because monochrome icons are encoded in a specific way
            raise ValueError("monochrome icon")
        color = win32ui.CreateBitmapFromHandle(int(color_handle))
        info = color.GetInfo()
        width, height = info["bmWidth"], info["bmHeight"]
        if info["bmBitsPixel"] != 32:
            raise ValueError(f"{info['bmBitsPixel']}-bit color bitmap")
        image = Image.frombuffer(
            "RGBA", (width, height), color.GetBitmapBits(True), "raw", "BGRA", 0, 1
        )
        # If no alpha channel was provided in the color_handle, create one from the mask_handle (old standard)
        if image.getchannel("A").getextrema() == (0, 0):
            mask = win32ui.CreateBitmapFromHandle(int(mask_handle))
            mask_info = mask.GetInfo()
            # Rows padded to bmWidthBytes. "1;I" inverts: mask 1 becomes alpha 0.
            alpha = Image.frombuffer(
                "1",
                (width, height),
                mask.GetBitmapBits(True),
                "raw",
                "1;I",
                mask_info["bmWidthBytes"],
                1,
            ).convert("L")
            image.putalpha(alpha)
        return image.copy()  # frombuffer shares the bytes: own them.
    finally:
        if mask_handle:
            win32gui.DeleteObject(mask_handle)
        if color_handle:
            win32gui.DeleteObject(color_handle)


@dataclass
class App:
    """
    An App is what a session tracks. Broader than an AppWindow: AppWindow are merged
    into Apps in apps_from_windows()
    """

    exe_name: str
    exe_path: str
    # In the foreground if any of its windows is.
    is_foreground: bool

    def __repr__(self):
        return self.exe_name + (" *" if self.is_foreground else "")


def apps_from_windows(windows: list[AppWindow]) -> dict[str, App]:
    """
    Deduplicate the windows by exe name, the app's identity (AppResolver.exe_name). A
    merged app is in the foreground if one of its windows is.

    This merges:
    - 2 instances of the same app (2 chrome windows),
    - 2 different exes with the same file name (2 windows running Launcher.exe)
    The latter is logged as a warning, that's a limitation of the model.
    """
    apps: dict[str, App] = {}
    for window in windows:
        exe_path = window.process.exe()
        exe_name = AppResolver(exe_path).exe_name
        app = apps.get(exe_name)
        if app is None:
            apps[exe_name] = App(
                exe_name=exe_name,
                exe_path=exe_path,
                is_foreground=window.is_foreground,
            )
            continue
        # app.exe_path is the first one seen: a different one is a collision.
        if exe_path != app.exe_path:
            logger.warning(
                "Exe name collision on %r: %s and %s count as one session",
                exe_name,
                app.exe_path,
                exe_path,
            )
        app.is_foreground |= window.is_foreground
    return apps
