<#
.SYNOPSIS
    Test installer/startup_tasks.ps1 on dummy tasks: register, register again as an
    update does, then -Remove. The real tasks are never touched.

.DESCRIPTION
    Runs a copy of the script whose task names are GameTrackerTestPoller and
    GameTrackerTestServer. The tasks run the release bundle (scripts/build_release.ps1,
    run it first) on a temporary data folder and port. Checks:
    - after registering, the poller runs and the server answers;
    - registering again stops the old processes before it starts the new ones;
    - -Remove returns once no process is left, and removes the tasks.
    Exits with an error at the first check that fails. The dummy tasks, their processes,
    the copy and the data folder are removed at the end, whatever happens.

    Not stand-in functions over the real names: the ScheduledTasks module loads at its
    first use, and its commands then replace stand-ins defined before. A test did that
    on 2026-12-24 and stopped the real tasks.
#>
param(
    [string]$Bundle = (Join-Path $env:TEMP "game-tracker-build\GameTracker"),
    [int]$ServerPort = 8799
)

$ErrorActionPreference = "Stop"
$TestDir = Join-Path $env:TEMP "game-tracker-startup-tasks-test"
$DataDir = Join-Path $TestDir "data"
$Copy = Join-Path $TestDir "startup_tasks.ps1"
$Pythonw = Join-Path $Bundle "python\pythonw.exe"
# The server answers within 1 s of its start (docs/install.md, the bundle's measurements).
$ServerTimeoutSeconds = 10

if (-not (Test-Path $Pythonw)) { throw "No bundle in ${Bundle}: run scripts\build_release.ps1 first" }

function Get-TestProcess {
    # The bundle's processes started for this test: their command line names its data folder.
    @(Get-CimInstance Win32_Process -Filter "Name='pythonw.exe'" |
        Where-Object CommandLine -like "*$DataDir*")
}

function Wait-Server {
    $Deadline = (Get-Date).AddSeconds($ServerTimeoutSeconds)
    while ((Get-Date) -lt $Deadline) {
        try {
            return (Invoke-WebRequest -UseBasicParsing "http://127.0.0.1:$ServerPort/api/poller").Content
        } catch {
            Start-Sleep -Milliseconds 200
        }
    }
    throw "The server did not answer on port $ServerPort within $ServerTimeoutSeconds s"
}

function Get-RealTasks {
    # The real tasks' running instances and the ID of their process (EnginePID), e.g.
    # "GameTrackerPoller 12756": a restart would change it. Not the last run time: the
    # watchdog trigger sets it every 5 minutes, even while the task runs.
    $Service = New-Object -ComObject Schedule.Service
    $Service.Connect()
    @($Service.GetRunningTasks(0)) |
        Where-Object { $_.Name -in "GameTrackerPoller", "GameTrackerServer" } |
        ForEach-Object { "$($_.Name) $($_.EnginePID)" } | Sort-Object
}

function Register-TestTasks {
    & $Copy -Pythonw $Pythonw -AppDir $Bundle -DataDir $DataDir -ServerPort $ServerPort | Out-Null
}

New-Item -ItemType Directory -Force $TestDir | Out-Null
(Get-Content -Raw (Join-Path $PSScriptRoot "..\installer\startup_tasks.ps1")) `
    -replace '"GameTrackerPoller"', '"GameTrackerTestPoller"' `
    -replace '"GameTrackerServer"', '"GameTrackerTestServer"' |
    Set-Content -Encoding utf8 $Copy
# The copy must name no real task: a change to how the script names them fails here.
if ((Get-Content -Raw $Copy) -match '"GameTracker(Poller|Server)"') { throw "The copy still names a real task" }
if ((Get-Content -Raw $Copy) -notmatch '"GameTrackerTestPoller"') { throw "The copy names no test task" }

$RealTasks = Get-RealTasks
try {
    Register-TestTasks
    $Status = Wait-Server
    $First = (Get-TestProcess).ProcessId
    if ($First.Count -ne 2) { throw "Registered: $($First.Count) processes, not 2" }
    "OK registered: the poller and the server run, the server answers $Status"

    Register-TestTasks
    Wait-Server | Out-Null
    $Second = (Get-TestProcess).ProcessId
    $Left = @($First | Where-Object { $Second -contains $_ })
    if ($Left -or $Second.Count -ne 2) { throw "Registered again: processes $($First -join ',') -> $($Second -join ',')" }
    "OK registered again: new processes $($Second -join ', '), the old ones are gone"

    & $Copy -Remove | Out-Null
    $Remaining = Get-TestProcess
    if ($Remaining) { throw "-Remove returned with $($Remaining.Count) processes left" }
    if (Get-ScheduledTask -TaskName "GameTrackerTest*" -ErrorAction SilentlyContinue) { throw "-Remove left a task" }
    "OK removed: no process and no task left"

    if ("$(Get-RealTasks)" -ne "$RealTasks") { throw "The real tasks changed: $RealTasks -> $(Get-RealTasks)" }
    "OK the real tasks are as before: $($RealTasks -join '; ')"
} finally {
    Get-ScheduledTask -TaskName "GameTrackerTest*" -ErrorAction SilentlyContinue |
        Unregister-ScheduledTask -Confirm:$false
    Get-TestProcess | ForEach-Object {
        Stop-Process -Id $_.ProcessId -Force
        Wait-Process -Id $_.ProcessId -ErrorAction SilentlyContinue
    }
    # A folder this script made.
    Remove-Item -Recurse -Force $TestDir
}
