# Apps: identity, name and icon

What makes two windows the same app, and where its name and icon come from.
Code: [poller/app_resolver.py](../poller/app_resolver.py). To see it on the apps open
right now: `python -m debug.resolve_apps --icons`.

## An app is its exe name

`AppResolver.exe_name` identifies an app by its exe file name, lowercased: `discord.exe`.
It is the `app` table's `exe_name` column.

The full path would be more precise, but it changes while the app stays the same:

- Updates: Discord runs from `%LOCALAPPDATA%\Discord\app-1.0.9268\Discord.exe`, and the
  `app-<version>` folder changes with every update.
- Moves: a Steam library moved to another drive moves every game in it.

Lowercased because Windows file names are case-insensitive. The `.exe` stays: the value is
the file name as Windows has it, not a name to display.

### Limitation: apps sharing an exe name are one app

Two different apps with the same exe name are one app: two games that both ship a
`Launcher.exe` count as one app, with one name, one icon and one play time.
Sessions already merge them the same way: `apps_from_windows()` logs an
"Exe name collision" warning when it happens.

If it becomes a problem, the full path can disambiguate later: keep the exe name, and
split an app only when two of its paths are open at the same time.

### The exe name is a lookup, not the primary key

The `app` table has `id INTEGER PRIMARY KEY`, and sessions point to the app with `app_id`.
`exe_name` is unique through a separate index, `app_exe_name`.

The poller keeps one open session per exe name, and `game_session`'s primary key is
`(started_at, app_id)` since migration 15. `game_session.name`, the exe file name without
`.exe`, is still written, and read by nothing.

What identifies an app can change: two apps with the same exe name may be split by path.
With the exe name as primary key, each change rewrites every session pointing to it. With
an id, it only changes the `app` table, and sessions keep their `app_id`. A separate index
can be dropped in one statement; a `UNIQUE` column constraint can't be dropped without
rebuilding the table.

No `AUTOINCREMENT`: `INTEGER PRIMARY KEY` already numbers rows. `AUTOINCREMENT` only
stops a deleted id from being reused, at the cost of an extra internal table.

## Name

An app's name has one column per source, and the first one set wins:

| Column | Source | Example |
| --- | --- | --- |
| `display_name` | The name a person chose on the Apps page | |
| `store_name` | The name in the store the app was installed from, `store` (below) | "Hollow Knight" |
| `exe_version_info_name` | The exe's version resource, read by the poller | "Visual Studio Code" |
| `exe_stem` | The exe file name without `.exe`, case kept. Never NULL | "Code" |

The backend picks it in SQL (`get_app_name_column()`): changing the order changes every
app at once, the uninstalled ones too, whose exe can't be read again. Each column keeps
its source's name, so where a name comes from stays known.

The poller writes `exe_stem` when it adds an app (`AppResolver.exe_stem`), then
`store`, `store_app_id` and `store_name`, and `exe_version_info_name`, once per run.
`AppResolver.exe_version_info_name()` reads `FileDescription`, else `ProductName`, else
`None`. A `None` keeps the stored name. Migrations 17 to 19 split them out of
`app.name`, which held the name read, else the file name (2026-12-14).

`exe_version_info_name()` reads the string tables the exe lists, then US English's
(`040904b0`) if it isn't listed: Notepad and Snipping Tool list a language-neutral
table, empty, and store their names under US English. A `FileDescription` that is only
the file name is skipped: Notepad's is "Notepad.exe", its `ProductName` "Notepad"
(checked 2026-12-14).

It isn't always a good name for a game:

- Geometry Dash has no version resource at all: `None`.
- Steam's window belongs to `steamwebhelper.exe`: "Steam Client WebHelper".
- League of Legends: the game, `League of Legends.exe`, is "League of Legends (TM) Client",
  and its launcher, `LeagueClientUx.exe`, is "League of Legends".

`display_name` is NULL until someone sets it (migration 16). The poller never writes it,
so a new exe version can't undo it.

Two apps can get the same name: until the League of Legends game was resolved, it showed
its session name, "League of Legends", the launcher's resolved name. The dashboard keys
apps by `app_id`, so they stay two entries, with the same label.

### Stores

An exe installed by a store, such as Steam, has `app.store` set (`'steam'`),
`app.store_app_id`, its id in that store (`'367520'`), and `app.store_name`, the name its
store page shows. The name comes before the exe's: a store's name is the one a publisher
chose, the exe's is often a build name. The id stays when the store renames the game, so
it says which store entry gave the name. An exe sits in one store's install folder at
most, so these three columns serve every store, and a new store needs no migration.
`store` has no `CHECK`: its values are the ones listed here. `store_app_id` is `TEXT`,
since other stores' ids aren't numbers, and not unique: every exe in a game's folder gets
the game's id.

| `store` | Read by |
| --- | --- |
| `'steam'` | `steam.read_app()` (`poller/store/steam.py`), below |
| `'epic'` | `epic.read_app()` (`poller/store/epic.py`), below |
| `'windows'` | `windows.read_app()` (`poller/store/windows.py`), "Windows packages" below |

#### Steam

For a game Steam installed, `steam.read_app()` reads the id and the name Steam has for
it.
Of the 7 Steam games the poller had seen, the exe named 2 (Celeste, and "DARK SOULS(TM):
REMASTERED"), and the others gave nothing: `hollow_knight`, `RainWorld`, `GeometryDash`,
`TheGame` (You Have to Win the Game). Steam names all 7 (2026-12-14).

Steam installs a game in `<library>\steamapps\common\<install folder>`, and describes it in
`<library>\steamapps\appmanifest_<app id>.acf`, a text file in Valve's `"key" "value"`
format:

```
"appid"       "367520"
"name"        "Hollow Knight"
"installdir"  "Hollow Knight"
```

The exe's path gives the library and the install folder, so no Steam setting is read,
and a library on another drive works the same. The id and the name are the manifest's
whose `installdir` is the exe's folder.

- Every exe in a game's folder gets the game's name: Celeste's mod loader,
  `EverestSplash.exe`, is "Celeste" too. Its display name can tell them apart.
- Several manifests can share a folder: *Little Hope* and its *Friend's Pass* both
  install in `The Dark Pictures Anthology - Little Hope`. The first manifest by file
  name wins, here the base game's (`appmanifest_1194630.acf`). The pass's manifest
  points to the base game in its `SharedDepots`, if this ever needs a rule.
- The desktop and Start menu shortcuts Steam makes are a copy of this name, without the
  characters a file name can't hold: `Hollow Knight Silksong.url` for "Hollow Knight:
  Silksong". And a game has one only if it was made at install.

Valve doesn't document this file, only the KeyValues format it is written in, informally
(searched 2026-12-15). Launchers and mod managers read the same three keys, so it is
unlikely to change, but Valve did change `libraryfolders.vdf` around 2021, from a flat
list to nested blocks. So `read_app()` is lenient where Steam may differ, and logs a
warning when it finds nothing:

- Keys match in any case: an old example on the web spells `"AppID"`. No real manifest
  was seen with it: the 25 manifests checked spell `appid`, `name` and `installdir`.
- A key's first line wins, the top-level one: a nested block could repeat `"name"`.
- An exe under `steamapps\common` that no manifest installs logs a warning. Either the
  game's files outlived its manifest, or the format changed.
- Not handled: KeyValues escapes `"` and `\` in values, so a name holding one would show
  `\"`. None of the 25 does.

#### Epic

The Epic launcher keeps one JSON file per installed game in
`%ProgramData%\Epic\EpicGamesLauncher\Data\Manifests\*.item`:

```
"AppName": "Fortnite"
"DisplayName": "Fortnite"
"InstallLocation": "C:\\Program Files\\Epic Games\\Fortnite"
"LaunchExecutable": "FortniteGame/Binaries/Win64/FortniteBootstrapper.exe"
```

`epic.read_app()` returns the id (`AppName`) and the name of the manifest whose
`InstallLocation` holds the exe. Not the one with its `LaunchExecutable`: the exe that
stays open is `FortniteClient-Win64-Shipping.exe`. As with Steam, every exe in the game's
folder gets the game's name. Fortnite's exe already says "Fortnite"; its anti-cheat's says
"Easy Anti-Cheat Bootstrapper (EOS)", and `FortniteLauncher.exe` has no name (2026-12-30).

An add-on has a manifest with the game's folder too, and is skipped: its `AppCategories`
has `addons`. An empty or broken manifest is skipped with a warning. Playnite, a game
library, does both (read 2026-12-27). Checked on one real manifest, Fortnite's.

## Icon

The icon given by the app's store comes first (`StoreApp.icon_png`): only `'windows'` gives
one ("Windows packages", below). Else `AppResolver.exe_icon_png()` returns the exe's first
icon as a PNG: its largest image, up to `ICON_SIZE` (256 px). An uninstalled app can't be
read again, so it keeps the best image, and the browser shrinks it.

Which sizes an exe holds is up to its author: of 295 exes with an icon in Windows and
Program Files, 218 go up to 256 px, the others stop between 16 and 166 px. Asked for a
size the exe lacks, Windows scales the closest image without saying so. So
`AppResolver.largest_icon_size()` reads the icon's directory first, and the icon is never upscaled.
On those 295 exes, the PNG has the same pixels as the image stored in the exe.

The directory lists the icon's images. Discord's, 62 bytes:

```
00 00 01 00 04 00                          header: reserved, type 1 (icon), 4 images
10 10 00 00 01 00 20 00 68 04 00 00 01 00  image 1: width 16, height 16, ...,
                                           32 bits a pixel, 1128 bytes, resource 1
...                                        images 2 to 4: width 32, 48, 0 (= 256)
```

| Size | 5 apps, total | Per app |
| --- | --- | --- |
| 32 px | 7.9 KB | 1.1 to 2.4 KB |
| 64 px | 24.0 KB | 2.2 to 7.2 KB |
| 256 px | 132.8 KB | 6.7 to 55.3 KB |

A browser can shrink a bigger icon. Shrinking the 256 px images of these 5 apps to 32 px
gave the same look as their own 32 px image.

It reads the icon's pixels instead of drawing it, since drawing onto a bitmap loses the
alpha channel. Icons older than Windows XP have no alpha: their 1-bit mask gives the
transparency instead.

No other source gives desktop apps a ready-made PNG:

- The window's icon, shown by the taskbar, has the same pixels as the exe's.
- Shortcuts store no image, only where to find one: an `.exe`, `.dll` or `.ico`
  (98 `.lnk` and 27 `.url` checked in the Start menu and on the desktop).

### The shell

The shell is the part of Windows behind Explorer, the Start menu and the taskbar. It gives
a name and an icon for any file or app, whatever they are read from: a package, an exe or a
shortcut. pywin32 calls it (`win32com.shell`):

```python
item = shell.SHCreateItemFromParsingName(r"shell:AppsFolder\Chrome", None, shell.IID_IShellItem2)
item.GetDisplayName(shellcon.SIGDN_NORMALDISPLAY)  # "Google Chrome"
```

`shell:AppsFolder` is its list of the installed apps, by AUMID: the packaged apps and the
Start menu's shortcuts. The poller asks it for the name of packaged apps only
(`poller/store/windows.py`). Why not for every app (checked 2026-12-28):

- **From an exe's path, the name is the file's**: "chrome.exe".
- **Few exes are in the list**: 11 of prod's 57 with a path. Steam's shortcuts open a URL
  and Discord's its updater, so neither names the app's exe.
- **An exe can have several shortcuts**: `RiotClientServices.exe` has three, "Riot Client",
  "League of Legends" and "VALORANT".
- **An icon is always the size asked for**: Celeste's comes tiny in an empty 256 px square,
  and an exe without an icon gets a generic one.
- It takes 25 to 50 ms for a packaged app's icon, against 2 ms for its PNG file, and pywin32
  lacks the call (`IShellItemImageFactory`).

### Where icons are stored

In the `app` table, as a BLOB: `icon_png`. The options compared:

| | BLOB column in the `app` table (recommended) | PNG files, `<data dir>/icons/<exe name>.png` |
| --- | --- | --- |
| Consistency | Same transaction as the name: both or neither | A crash can leave a file without its row, or a row without its file |
| Backup | One file: `games.db` | `games.db` and the icons folder |
| Size | 4 to 46 KB per app: about 5 MB for 200 apps | Same, on disk |
| Serving | A backend endpoint, like `GET /apps/{id}/icon` | Static files from the backend |

## Cost

Measured on 7 open apps (`debug.resolve_apps`):

| Step | Time |
| --- | --- |
| Name | 0.2 to 0.7 ms |
| Steam name, 25 manifests | 1 to 5 ms |
| Icon, up to 256 px | 0.5 to 15 ms |
| One poll's window scan, for comparison | 1.1 ms |

Resolving runs once per app and per poller run, so the poller can do it: at worst it
delays one poll by some milliseconds. Polls are 1 s apart, and only a gap of more than 15 s counts as an
interruption.

## Who registers and resolves an app

The poller, in two steps (`GameSessionRegistry` in `poller/session_handler.py`):

1. **Register**, in the poll's transaction: when a session starts, its app gets a row
   (exe name and path) if it has none, and the session gets its `app_id`. One query per app
   per run, nothing read from the exe.
2. **Resolve**, after the poll's commit and before the dashboard is notified: the apps
   registered in that poll get both read from their exe. A failure is logged and never
   stops tracking. A part that can't be read keeps its stored value. Notified after, the
   dashboard fetches a new app with its name and icon.

Every app is resolved again the first time a poller run sees it, so a better resolver or
an updated exe gets read. The exe path is updated at each registration, so it reads the
current exe, not one a Discord update deleted.

Measured at a first start with 4 apps open: 80 ms from the start of the first poll to
the last app resolved, once. With 3 apps already resolved (Chrome, VS Code, the volume
mixer), read again at start: 36 ms, 28 ms of it Chrome's icon (2026-12-14).
Importing the resolver adds about 50 ms to the poller's start and 3 MB of RAM.

### Sessions from before the `app` table

Migration 6 gives them an `app_id`. A session's name gives its exe name, the reverse of
`AppResolver.exe_stem`: `Discord` → `discord.exe`. VS Code's sessions were named
`VS Code` by a hand-written mapping, so `VS Code` → `code.exe` too. Migration 8 then
renamed them `Code`, the name the poller gives them since that mapping was removed.

Their path isn't stored anywhere, so these apps start with `exe_path` NULL (nullable since
migration 5), and no icon. Migration 13 names them after their sessions. The first time
one runs, registration sets its path and resolution reads it. An app that never runs
again, like an uninstalled game, keeps its session's name and no path.

## Serving apps to the dashboard

`backend/api/`. Every row of `/api/ongoing` and `/api/summary`, and every series of
`/api/timeseries`, has its app:

| Key | Value |
| --- | --- |
| `app_id` | The `app` row. The dashboard's key: two apps can share a name |
| `name` | `app.display_name`, else the default name: `app.store_name`, else `app.exe_version_info_name`, else `app.exe_stem`. Never `null` |

`GET /api/apps` lists the apps for the Apps page: `recently_opened`, the apps in the
foreground in the last 30 days, the most foreground time first, then `all`, by name. Each
has `app_id`, `name`, and the two names it comes from: `default_name`, the name without
`display_name`, and `display_name`. `default_name_source` says which column gave the
default name: the store (`'steam'`, `'epic'`, `'windows'`), `'version_info'` or `'stem'`. Its tags are in
`GET /api/tag-groups`: each tag lists its `app_ids`.

`PUT /api/apps/{app_id}/display-name` with `{"display_name": "..."}` sets the name,
trimmed by pydantic like a tag's name: tabs and non-breaking spaces go too, where SQLite's
`trim()` removes only spaces. `null`, a blank name or the default name removes it.
`PUT /api/apps/{app_id}/tags/{tag_id}` gives the app a tag, in place of the one it had in
the tag's group (`docs/tag-groups.md`), `DELETE` on the same path takes it off: each tick in the Apps page is one call, so two quick ticks can't undo each
other. Adding a tag the app has, or removing one it hasn't, changes nothing. All three
return no content (204), and 404 for an unknown app or tag. They and the tags' routes
(`docs/tags.md`) are the server's only writes: SQLite lets one connection write at a
time, so they wait for the poller's
transaction to end, up to the 5 s busy timeout of `sqlite3.connect()`.

`GET /api/apps/{app_id}/icon` returns the PNG, or 404. Browsers cache it for a day, so
dashboard refreshes don't fetch it again. A 404 isn't cached, so an app without an icon
costs one request per page load.

`/api/summary` and `/api/timeseries` have one row per app. Grouping by app relies on
every session having one:
`game_session.app_id` is `NOT NULL` since migration 7. Without it, sessions with a NULL
`app_id` would all add up in one row.

Measured when the app columns were added (#46), on a copy of the prod DB (1014 sessions,
43 apps), before and after, as the mean of 20 requests through FastAPI's `TestClient`:

| Endpoint | Size | Time |
| --- | --- | --- |
| `/api/ongoing` | 746 B → 886 B | 2.5 → 2.5 ms |
| `/api/summary`, 3 weeks | 2.2 KB → 3.4 KB | 2.7 → 2.8 ms |
| `/api/timeseries`, 30 days by day | 10.2 KB → 11.7 KB | 4.7 → 5.6 ms |

## Windows packages

A **packaged app** is an app installed as a Windows package (MSIX or AppX): a folder with
a manifest, `AppxManifest.xml`, which names the app and its exe.

| | Packaged | Not packaged |
| --- | --- | --- |
| Preinstalled | Calculator, Settings, Notepad | File Explorer (`explorer.exe`) |
| Installed later | WinDbg | Chrome, Steam |

A **UWP app** is a packaged app drawn by Windows in a window of
`ApplicationFrameHost.exe`, such as Calculator and Settings: the window's process isn't
the app's. The other packaged apps, such as Notepad, have a window of their own.

**The rule: an app is the exe that runs it.** For most windows, that is the window's
process. When that process is `ApplicationFrameHost.exe`, `get_exe_path()`
(`poller/win_api.py`) asks the window for its AppUserModelID (AUMID), the label used by the
taskbar to group windows. It leads to the app's manifest, which names the exe:

| Window | Process | Window AUMID | Exe |
| --- | --- | --- | --- |
| Films & TV | `ApplicationFrameHost.exe` | `Microsoft.ZuneVideo_8wekyb3d8bbwe!Microsoft.ZuneVideo` | `Video.UI.exe`, from the manifest |
| Settings | `ApplicationFrameHost.exe` | `windows.immersivecontrolpanel_cw5n1h2txyewy!microsoft.windows.immersivecontrolpanel` | `SystemSettings.exe`, from the manifest |
| Notepad, packaged, with a window of its own | `Notepad.exe` | none | the process |
| Chrome | `chrome.exe` | `Chrome` | the process |
| VS Code | `Code.exe` | none | the process |

- A package's AUMID is `<package family>!<app id>`, with no version in it. A desktop app
  can set one too, in free text (`Chrome`): it leads to no package.
- The process comes first: it is what runs, the manifest only says what Windows starts.
  The Xbox app runs as `XboxPcAppFT.exe`, its manifest names `XboxPcAppCE.exe`
  (2026-12-28).
- `poller/store/windows.py` goes from the AUMID to the package's folder, then its manifest
  names the exe: `<Application Id="Microsoft.ZuneVideo" Executable="Video.UI.exe">`.
- When the manifest names no exe, or can't be read, the exe is `ApplicationFrameHost.exe`.
- Not the frame's child window, owned by the app's own process: a minimised
  app is still open, but Windows suspends it and its child window leaves the frame. It
  becomes a cloaked top-level window, just like a closed app's. Seen on
  Calculator, 0.5 s after minimising it; the frame keeps its AUMID (2026-12-28).

`AppResolver` then reads the name and the icon from the exe's path, as for the other
stores. The manifest is in the exe's folder or in one above:

- `store` is `'windows'`, for the parts of Windows too, and `store_app_id` is the AUMID,
  made from the manifest's name and publisher. It isn't the app's identity: `exe_name` is.
- `store_name` is the name shown by the Start menu, in the user's language:
  "Calculatrice". The manifest often has only a key, `ms-resource:AppName`.
- The icon is a PNG file of the package, copied as is. The manifest names it
  (`Square44x44Logo`), and the package has one file per size and variant: the largest
  "unplated" one is read, without a coloured tile behind it. The other variants can be
  larger but padded: Teams' would look half the size.

Run on the 136 exes of the packages installed on one PC (2026-12-28): 135 get a name, 129
an icon too, and the others are Windows' own dialogs. It takes 11 ms (median), at most
45 ms, once per app and per run.

- Not tested: web apps installed from Edge, and Xbox games.

Measured on 2026-12-28: 10 to 80 ms the first time a run sees a UWP app, then 30 µs per
window. A poll's window scan with 7 windows open, Settings among them: 0.40 ms before,
0.33 ms after.
