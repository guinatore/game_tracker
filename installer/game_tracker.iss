; The installer of a release (docs/install.md), made from the bundle by
; `installer/build_bundle.ps1 -Iscc <ISCC.exe>`, which defines BundleDir, AppVersion and
; OutputDir. Per user, no admin rights.

#ifndef BundleDir
  #error Build it with installer/build_bundle.ps1 -Iscc
#endif

; Must match INSTALLED_DATA_DIR in database/config.py.
#define DataDir "{localappdata}\GameTracker"
; The server's port is the first one from FirstServerPort that no program listens on,
; chosen at the first install and kept by the next ones (docs/install.md).
#define FirstServerPort "8765"
#define ServerPortCount "100"

[Setup]
; The installer's identity: installing a version replaces the install with the same AppId.
AppId={{9BE2AAE6-4D94-44F3-8275-9B34C9833BD8}
AppName=Game Tracker
AppVersion={#AppVersion}
; The installer's file version (its Properties, Details tab), empty otherwise: Inno
; fills only its product name and version, from AppName and AppVersion.
VersionInfoVersion={#AppVersion}
; The code only: the data folder stays out of it, so an update or an uninstall never
; touches the DB.
DefaultDirName={localappdata}\Programs\GameTracker
DisableDirPage=yes
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
; The bundled Python is 64-bit.
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir={#OutputDir}
; Must match INSTALLER_NAME in poller/update.py, which finds the installer by this name.
; Every installed version looks for it: renaming it breaks their update.
OutputBaseFilename=GameTrackerSetup-{#AppVersion}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
UninstallDisplayName=Game Tracker
; The tray's green disc, made by installer/build_bundle.ps1.
SetupIconFile={#BundleDir}\installer\game_tracker.ico
UninstallDisplayIcon={app}\installer\game_tracker.ico

[Files]
Source: "{#BundleDir}\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion

[Run]
Filename: "http://localhost:{code:ServerPort}"; Description: "Open the dashboard"; Flags: shellexec postinstall skipifsilent nowait

[Code]
var
  Port: String;

// {code:ServerPort} in [Run].
function ServerPort(Param: String): String;
begin
  Result := Port;
end;

// Runs a program, hidden. Returns '' when it exits with 0, else what went wrong.
function RunHidden(Filename, Parameters: String; var Output: TExecOutput): String;
var
  ResultCode: Integer;
begin
  Result := '';
  if not ExecAndCaptureOutput(Filename, Parameters, '', SW_HIDE, ewWaitUntilTerminated,
      ResultCode, Output) then
    Result := Filename + ' could not start: ' + SysErrorMessage(ResultCode)
  else if ResultCode <> 0 then
    Result := Filename + ' exited with code ' + IntToStr(ResultCode) + ':' + #13#10
      + StringJoin(#13#10, Output.StdOut) + #13#10 + StringJoin(#13#10, Output.StdErr);
end;

// Runs Windows PowerShell by its full path: the PATH can lack its folder, as on a user's
// PC (2026-12-24).
function RunPowerShell(Parameters: String; var Output: TExecOutput): String;
begin
  Result := RunHidden(ExpandConstant('{sys}\WindowsPowerShell\v1.0\powershell.exe'),
    '-NoProfile -NonInteractive ' + Parameters, Output);
end;

// Backs up the DB with the installed version's Python and database.snapshot, before the
// new code can migrate it. Returns '' when it succeeds.
function BackUpDatabase(): String;
var
  Output: TExecOutput;
begin
  Result := RunHidden(ExpandConstant('{app}\python\python.exe'),
    '-m database.snapshot --data-dir "' + ExpandConstant('{#DataDir}') + '"', Output);
  if Result <> '' then
    Result := 'The database could not be backed up, so nothing was changed. ' + Result;
end;

// The first port from FirstServerPort with no listener, on any address (docs/install.md,
// "The server's port"). Reads the listener table, ~140 ms.
function FreePort(): String;
var
  Output: TExecOutput;
  Error: String;
begin
  Error := RunPowerShell('-Command "'
    + '$used = [Net.NetworkInformation.IPGlobalProperties]::GetIPGlobalProperties().GetActiveTcpListeners().Port; '
    + 'for ($p = {#FirstServerPort}; $p -lt {#FirstServerPort} + {#ServerPortCount}; $p++) '
    + '{ if ($used -notcontains $p) { $p; exit 0 } }; '
    + 'Write-Output ''No free port from {#FirstServerPort} in the next {#ServerPortCount}''; exit 1"',
    Output);
  if Error <> '' then
    RaiseException('Choosing the server''s port failed. ' + Error);
  Result := Output.StdOut[0];
end;

// Saved with the install, for GetPreviousData at the next one.
procedure RegisterPreviousData(PreviousDataKey: Integer);
begin
  SetPreviousData(PreviousDataKey, 'ServerPort', Port);
end;

// Runs the install folder's installer\startup_tasks.ps1. Returns '' when it succeeds.
function RunStartupTasks(Parameters: String): String;
var
  Output: TExecOutput;
begin
  Result := RunPowerShell('-ExecutionPolicy Bypass -File "'
    + ExpandConstant('{app}\installer\startup_tasks.ps1') + '" ' + Parameters, Output);
  if Result <> '' then
    Result := 'installer\startup_tasks.ps1 failed. ' + Result;
end;

// Before the files are copied. An update: the DB is backed up; then, as the running
// tasks use the files about to be replaced, the installed version's script stops and
// removes them. A message returned here stops the install. A silent
// install, as the tray's update, shows no page: the message box shows it there, as
// /SUPPRESSMSGBOXES hides only Inno's own.
function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  Output: TExecOutput;
begin
  Result := '';
  if FileExists(ExpandConstant('{app}\installer\startup_tasks.ps1')) then begin
    Result := BackUpDatabase();
    if Result = '' then
      Result := RunStartupTasks('-Remove');
  end
  // Not installed, yet the tasks exist: they run a git checkout, set up by
  // scripts\install_startup.ps1 (v0.1.0 and before). Taking them over would choose
  // another port while that checkout's server holds its own. The task names must match
  // installer/startup_tasks.ps1. Temporary: removed by the todo.md item "the
  // installer's git-checkout guard".
  else
    Result := RunPowerShell('-Command "'
      + 'if (Get-ScheduledTask -TaskName GameTrackerPoller, GameTrackerServer -ErrorAction SilentlyContinue) '
      + '{ Write-Output ''Game Tracker already runs from a git checkout: in it, run '
      + 'git pull, then installer\startup_tasks.ps1 -Remove, then this installer '
      + 'again.''; exit 1 }"',
      Output);
  if (Result <> '') and WizardSilent then
    MsgBox('Game Tracker could not be updated. ' + Result, mbCriticalError, MB_OK);
end;

// Before the files are copied, the port: an update keeps it, so bookmarks still work.
// After, the tasks: registered on the new files, and started.
procedure CurStepChanged(CurStep: TSetupStep);
var
  Error: String;
begin
  if CurStep = ssInstall then begin
    Port := GetPreviousData('ServerPort', '');
    if Port = '' then
      Port := FreePort();
  end;
  if CurStep = ssPostInstall then begin
    Error := RunStartupTasks('-Pythonw "' + ExpandConstant('{app}\python\pythonw.exe')
      + '" -AppDir "' + ExpandConstant('{app}') + '" -DataDir "'
      + ExpandConstant('{#DataDir}') + '" -ServerPort ' + Port);
    // A message box, not an exception: after the files are copied, an exception lets the
    // install end as a success, silently in the tray's update (tested 2026-12-24).
    if Error <> '' then
      MsgBox('Game Tracker is installed, but it doesn''t run: its startup tasks could not '
        + 'be registered. Run the installer again. ' + Error, mbCriticalError, MB_OK);
  end;
end;

// Before the files are removed: the tasks go first, or they would start a missing
// Python every 5 minutes.
procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  Error: String;
begin
  if CurUninstallStep = usUninstall then begin
    Error := RunStartupTasks('-Remove');
    if Error <> '' then begin
      MsgBox(Error, mbError, MB_OK);
      Abort;
    end;
  end;
  // The data folder is outside the install folder, so the uninstall leaves it: say where.
  if (CurUninstallStep = usPostUninstall) and not UninstallSilent then
    MsgBox('Game Tracker''s database and logs stay in ' + ExpandConstant('{#DataDir}')
      + '. To remove them too, delete that folder.', mbInformation, MB_OK);
end;
