<#
.SYNOPSIS
    Build the release bundle: the embeddable Python with the runtime requirements, the
    app's code and its built frontend, in one folder (docs/install.md, "What the user
    gets").

.DESCRIPTION
    Writes to -OutDir (default %TEMP%\game-tracker-build): the bundle in GameTracker\,
    replaced at each run, and the downloaded Python zip next to it, reused while its
    SHA-256 matches. With -Iscc (Inno Setup's compiler, ISCC.exe), also the installer
    made from the bundle (installer/game_tracker.iss): GameTrackerSetup-<version>.exe.

    Needs the dev venv: its pip, as the embeddable Python has none, and its Python
    version (3.13), for which pip picks the packages; not its packages. And
    frontend\node_modules, used as it is: after a change to package-lock.json, npm ci
    first.
#>
param(
    [string]$OutDir = (Join-Path $env:TEMP "game-tracker-build"),
    [string]$Iscc
)

$ErrorActionPreference = "Stop"
. (Join-Path $PSScriptRoot "invoke_native.ps1")

$PythonVersion = "3.13.17"
# The zip's SHA-256, taken at its first download (2026-12-24): another file fails the build.
$PythonZipSha256 = "9E35319BFFEDAB8B36AD44D8F377CB4F1733BCEC257A0B6D04D94F01486DDB38"
# What the release ships from the repo: the files git tracks there (the dev data folder
# is the project folder, so database\ also holds the dev DB), and the built frontend.
$AppFiles = "poller", "backend", "database", "installer/startup_tasks.ps1", "VERSION", "LICENSE"
$Frontend = "frontend\dist"

$ProjectRoot = Split-Path -Parent $PSScriptRoot
$VenvPython = Join-Path $ProjectRoot ".venv\Scripts\python.exe"
$Requirements = Join-Path $ProjectRoot "requirements.txt"
$Zip = Join-Path $OutDir "python-$PythonVersion-embed-amd64.zip"
$Bundle = Join-Path $OutDir "GameTracker"
$Python = Join-Path $Bundle "python"
$SitePackages = Join-Path $Python "Lib\site-packages"

New-Item -ItemType Directory -Force $OutDir | Out-Null
if (-not (Test-Path $Zip)) {
    Invoke-WebRequest -UseBasicParsing -OutFile $Zip `
        "https://www.python.org/ftp/python/$PythonVersion/python-$PythonVersion-embed-amd64.zip"
}
$ZipSha256 = (Get-FileHash $Zip -Algorithm SHA256).Hash
if ($ZipSha256 -ne $PythonZipSha256) { throw "$Zip has the SHA-256 $ZipSha256, not $PythonZipSha256" }

# The previous run's bundle, deleted only when this script made it, as its marker says:
# an -OutDir such as %LOCALAPPDATA% holds the data folder, GameTracker\ too. The marker
# sits next to the bundle, so that the installer doesn't ship it.
$Marker = "$Bundle.made-by-build-bundle"
if (Test-Path $Bundle) {
    if (-not (Test-Path $Marker)) { throw "$Bundle wasn't made by this script: choose another -OutDir" }
    Remove-Item -Recurse -Force $Bundle
}
New-Item -ItemType Directory $Bundle | Out-Null
New-Item -ItemType File -Force $Marker | Out-Null
Expand-Archive $Zip $Python

# The ._pth file is Python's whole path, read instead of the environment and the registry:
#   python313.zip and .: the standard library, as shipped;
#   ..: the bundle's root, where poller\, backend\ and database\ are;
#   import site: adds Lib\site-packages and runs its .pth files (pywin32's).
Set-Content -Encoding ascii (Join-Path $Python "python313._pth") "python313.zip", ".", "..", "import site"

Invoke-Native {
    & $VenvPython -m pip install --quiet --disable-pip-version-check --only-binary=:all: `
        --target $SitePackages -r $Requirements
}
# pip writes a launcher per command (bin\uvicorn.exe...), holding the path of the Python
# that ran pip: the venv's, absent on a user's PC. The tasks run -m instead.
Remove-Item -Recurse -Force (Join-Path $SitePackages "bin")

# requirements.txt pins every dependency: pip adding one means the list misses it.
function ConvertTo-PackageName([string]$Name) { ($Name -replace '[-_.]+', '-').ToLower() }
$Listed = Get-Content $Requirements | Where-Object { $_ -match '^[A-Za-z]' } |
    ForEach-Object { ConvertTo-PackageName ($_ -split '==')[0] }
$Installed = Get-ChildItem $SitePackages -Directory -Filter "*.dist-info" |
    ForEach-Object { ConvertTo-PackageName ($_.Name -replace '-[^-]+\.dist-info$', '') }
$Extra = $Installed | Where-Object { $_ -notin $Listed }
$Missing = $Listed | Where-Object { $_ -notin $Installed }
if ($Extra -or $Missing) { throw "requirements.txt and the installed packages differ: extra $Extra, missing $Missing" }

$Tracked = git -C $ProjectRoot ls-files -- $AppFiles
if ($LASTEXITCODE -ne 0 -or -not $Tracked) { throw "git ls-files found none of $AppFiles" }
foreach ($File in $Tracked) {
    $Target = Join-Path $Bundle $File
    New-Item -ItemType Directory -Force (Split-Path $Target) | Out-Null
    Copy-Item (Join-Path $ProjectRoot $File) $Target
}
# Built into the bundle: the checkout's own frontend\dist, which a dev server serves, stays.
Push-Location (Join-Path $ProjectRoot "frontend")
try { Invoke-Native { npm run build --silent -- --outDir (Join-Path $Bundle $Frontend) } } finally { Pop-Location }

# The app's bytecode, compiled now by the bundle's Python: the first start is as fast as
# the next ones, and Python writes nothing in the install folder, which the uninstaller
# then leaves empty.
Invoke-Native { & (Join-Path $Python "python.exe") -m compileall -q (Join-Path $Bundle "poller") (Join-Path $Bundle "backend") (Join-Path $Bundle "database") }

# The icon of the installer and of the uninstall entry: the tray's green disc, drawn by
# poller/tray.py, so that its colour is defined there only.
Invoke-Native {
    & (Join-Path $Python "python.exe") -c "import sys; from poller.tray import RUNNING_COLOUR, status_image; status_image(RUNNING_COLOUR).save(sys.argv[1], sizes=[(16, 16), (32, 32), (48, 48), (64, 64)])" `
        (Join-Path $Bundle "installer\game_tracker.ico")
}

$Version = Get-Content (Join-Path $Bundle "VERSION")
$Files = Get-ChildItem $Bundle -Recurse -File
"Built {0}: {1} files, {2:N1} MB, version {3}" -f $Bundle, $Files.Count,
    (($Files | Measure-Object Length -Sum).Sum / 1MB), $Version

if ($Iscc) {
    Invoke-Native {
        & $Iscc /Q "/DBundleDir=$Bundle" "/DAppVersion=$Version" "/DOutputDir=$OutDir" `
            (Join-Path $ProjectRoot "installer\game_tracker.iss")
    }
    $Installer = Get-Item (Join-Path $OutDir "GameTrackerSetup-$Version.exe")
    "Built {0}: {1:N1} MB" -f $Installer.FullName, ($Installer.Length / 1MB)
}
