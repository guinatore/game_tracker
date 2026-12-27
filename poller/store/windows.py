"""
Read a packaged app: one installed as a Windows package (MSIX or AppX), a folder with a
manifest, AppxManifest.xml. Calculator, Settings and WinDbg are packaged; Chrome and
explorer.exe aren't. See docs/apps.md, "Windows packages".

Everything about packages is here, for two steps: win_api.py finds the exe of a UWP app
(read_exe_path), app_resolver.py reads an exe's id, name and icon (read_app).
"""

import ctypes
import functools
import glob
import logging
import os
import pathlib
import xml.etree.ElementTree as ElementTree
from ctypes import wintypes

import pywintypes
from PIL import Image
from win32com.shell import shell, shellcon

from poller.store.store_app import StoreApp

logger = logging.getLogger(__name__)

# app.store of an app installed as a package.
STORE = "windows"
MANIFEST = "AppxManifest.xml"
# The apps of a package, in its manifest. {*}: in any XML namespace.
APPLICATIONS = "{*}Applications/{*}Application"
# System.AppUserModel.PackageInstallPath, missing from pywin32's pscon.
PKEY_PACKAGE_INSTALL_PATH = (
    pywintypes.IID("{9F4C2855-9F79-4B39-A8D0-E1D42DE1D5F3}"),
    15,
)


# The longest package family name, plus the final NUL (appmodel.h).
PACKAGE_FAMILY_NAME_LENGTH = 65


class _PackageId(ctypes.Structure):
    """PACKAGE_ID (appmodel.h): what names a package."""

    _fields_ = [
        ("reserved", wintypes.UINT),
        ("processorArchitecture", wintypes.UINT),
        ("version", ctypes.c_uint64),
        ("name", wintypes.LPCWSTR),
        ("publisher", wintypes.LPCWSTR),
        ("resourceId", wintypes.LPCWSTR),
        ("publisherId", wintypes.LPCWSTR),
    ]


def _apps_folder_item(aumid: str):
    """
    The app's entry in the Apps folder, Windows' list of the installed apps: an object to
    ask for its properties, such as the folder of its package. Raises com_error when the
    app isn't in the list.

    "Create" only makes this Python object: nothing changes in Windows.
    """
    return shell.SHCreateItemFromParsingName(
        rf"shell:AppsFolder\{aumid}", None, shell.IID_IShellItem2
    )


# Once per app and per run: 10 to 80 ms, and the poller asks at every poll.
@functools.cache
def read_exe_path(aumid: str) -> str | None:
    """
    The exe of a packaged app, from its AUMID, "<package family>!<app id>". None when
    its manifest names no exe, or can't be read.

    1. GetString(PackageInstallPath) on its Apps folder entry: the package's folder,
       C:\\Program Files\\WindowsApps\\Microsoft.ZuneVideo_10.26091.10011.0_x64__8wekyb3d8bbwe.
    2. Its manifest has one <Application> per app: Id="Microsoft.ZuneVideo",
       Executable="Video.UI.exe".
    """
    app_id = aumid.partition("!")[2]
    try:
        package = _apps_folder_item(aumid).GetString(PKEY_PACKAGE_INSTALL_PATH)
        manifest = ElementTree.parse(os.path.join(package, MANIFEST))
    except (pywintypes.com_error, OSError, ElementTree.ParseError) as error:
        logger.warning(f"Could not read the package of {aumid}: {error}")
        return None
    app = manifest.find(f"{APPLICATIONS}[@Id='{app_id}'][@Executable]")
    if app is None:
        return None
    return os.path.join(package, app.get("Executable"))


def _read_package(exe_path: str):
    """
    The package an exe belongs to: its folder, its manifest and its <Application>. None
    for an exe outside a package.

    The manifest sits in the exe's folder or in one above. An exe with no <Application>
    of its own gets the first one, as every exe in a Steam game's folder gets the game.
    """
    exe = pathlib.Path(exe_path)
    for folder in exe.parents:
        try:
            manifest = ElementTree.parse(folder / MANIFEST).getroot()
        except FileNotFoundError:
            continue
        except (OSError, ElementTree.ParseError) as error:
            logger.warning(f"Could not read the package of {exe_path}: {error}")
            return None
        apps = manifest.findall(APPLICATIONS)
        if not apps:
            return None
        for app in apps:
            executable = app.get("Executable")
            if executable and folder / executable == exe:
                return folder, manifest, app
        return folder, manifest, apps[0]
    return None


def read_app(exe_path: str) -> StoreApp | None:
    """
    The AUMID, the name and the icon of a packaged app, for its exe:
    "Microsoft.ZuneVideo_8wekyb3d8bbwe!Microsoft.ZuneVideo" and "Films et TV" for
    Video.UI.exe. None for other exes.

    1. PackageFamilyNameFromId: the package family, "Microsoft.ZuneVideo_8wekyb3d8bbwe",
       from the name and the publisher in the manifest.
    2. GetDisplayName on the app's Apps folder entry: its name in the Start menu, in the
       user's language. The manifest often has only a key, "ms-resource:AppName".
    3. _read_icon: a PNG file of the package.
    """
    package = _read_package(exe_path)
    if package is None:
        return None
    folder, manifest, app = package
    identity = manifest.find("{*}Identity")
    package_id = _PackageId(
        name=identity.get("Name"), publisher=identity.get("Publisher")
    )
    family = ctypes.create_unicode_buffer(PACKAGE_FAMILY_NAME_LENGTH)
    length = wintypes.UINT(PACKAGE_FAMILY_NAME_LENGTH)
    # Returns 0 when it succeeds, else an error code.
    error = ctypes.windll.kernel32.PackageFamilyNameFromId(
        ctypes.byref(package_id), ctypes.byref(length), family
    )
    if error:
        logger.warning(f"No package family for {exe_path}: error {error}")
        return None
    aumid = f"{family.value}!{app.get('Id')}"
    try:
        name = _apps_folder_item(aumid).GetDisplayName(shellcon.SIGDN_NORMALDISPLAY)
    except pywintypes.com_error as error:
        logger.warning(f"No Apps folder entry for {aumid}, {exe_path}: {error}")
        return None
    return StoreApp(
        store=STORE, app_id=aumid, name=name, icon_png=_read_icon(folder, app)
    )


def _read_icon(folder: pathlib.Path, app: ElementTree.Element) -> bytes | None:
    """
    The largest icon of an app in its package, a PNG file. None when it has none.

    The manifest gives a file name, "Assets/AppList.png", and the package has one file per
    size and variant: AppList.targetsize-256_altform-unplated.png. "unplated" is the one
    without a coloured tile behind it.
    """
    visuals = app.find("{*}VisualElements")
    if visuals is None:
        return None
    logo, _ = os.path.splitext(folder / visuals.get("Square44x44Logo", ""))
    # The high contrast variants are black or white only.
    files = [
        file
        for file in glob.glob(f"{glob.escape(logo)}*.png")
        if "contrast-" not in os.path.basename(file)
    ]
    # A package without variants has the file named by the manifest, or one per scale.
    files = [file for file in files if "altform-unplated" in file] or files
    if not files:
        logger.warning(f"No icon file in the package: {logo}")
        return None
    return pathlib.Path(max(files, key=_image_width)).read_bytes()


def _image_width(path: str) -> int:
    # Reads the file's header only.
    with Image.open(path) as image:
        return image.width
