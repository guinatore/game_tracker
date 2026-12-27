"""
Read a packaged app: one installed as a Windows package (MSIX or AppX), a folder with a
manifest, AppxManifest.xml. Calculator, Settings and WinDbg are packaged; Chrome and
explorer.exe aren't. See docs/apps.md, "Windows packages".
"""

import functools
import logging
import os
import xml.etree.ElementTree as ElementTree

import pywintypes
from win32com.shell import shell

logger = logging.getLogger(__name__)

MANIFEST = "AppxManifest.xml"
# The apps of a package, in its manifest. {*}: in any XML namespace.
APPLICATIONS = "{*}Applications/{*}Application"
# System.AppUserModel.PackageInstallPath, missing from pywin32's pscon.
PKEY_PACKAGE_INSTALL_PATH = (
    pywintypes.IID("{9F4C2855-9F79-4B39-A8D0-E1D42DE1D5F3}"),
    15,
)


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
