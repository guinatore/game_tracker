# 2026-12-20: migration 18 failed for a user

**What happened.** A user deployed the latest main. At every start, their poller failed
on migration 18 (`app.exe_stem NOT NULL`) with `NOT NULL constraint failed:
app_new.exe_stem`, then exited. The 5-minute task trigger started it again, and it
failed the same way. Nothing was tracked, and the dashboard's routes that read
`exe_stem` returned 500.

**What was lost.** No data. Each migration runs in a transaction: migration 18 rolled
back, and the DB stayed at migration 17. The log's last line before the traceback is
"Applied DB migration 17": 17 had succeeded, but no line named 18, so it read as if 17
had failed.

## Cause

**Migration 17 was checked on one DB's rows, not against the code that writes the `app`
rows.** It filled `exe_stem` from the app's sessions' name, so an app with no session got
NULL, and migration 18 rejects the NULL. Its "every app has sessions" held in prod on
2026-12-14 (55 apps, all with sessions), and the simulated year has no app without a
session either. Two sources hold the file name, and each misses a different set of apps:
- The sessions' name is missing for the apps that were open but never in the
  foreground. The poller adds an app for every window it sees, but writes a session
  only once the app has had foreground time (`has_been_active_once`, since
  2026-11-14). In our own DBs: `dwm.exe`, `charmap.exe`, `credentialuibroker.exe`.
- The file name in `exe_path` is missing for the apps migration 6 made from the
  sessions written before the `app` table, if they never ran again: 15 in prod
  (`GRIS`, `ktane`…). Their `exe_name` is lowercased, so it can't give the case.

The first set always has a path, which the poller writes when it adds the app. The
second always has sessions, since migration 6 made those apps from them. So
`coalesce()` of the two covers every app, and where both exist they agree (0 apps
differ in prod and dev, 2026-12-21).

## Found during the investigation

1. **The user had no dated backup.** The deploy script runs from the user's checkout, and
   it never updates that checkout: it only moves `%LOCALAPPDATA%\GameTracker\app` to
   `origin/main`. The user's checkout was at #44 (2026-11-22). The step that backs up
   before a deploy came the next day, in #55. So none of their deploys made a backup,
   and nothing told them.
2. **The start backups were pushed out.** Each failed start replaced `last_start.db` and
   moved the old one to `previous_start.db`. After 10 minutes, both were copies of the
   DB at 17, not of the DB from before the update.
3. **The server served a DB on another schema.** Nothing checks that the DB ran the
   server's migrations. Here, reads failed with 500 and nothing was stored. But a write
   can do damage. On a DB at 22, today's `POST /tags` accepts both "Racing" and
   "racing", and migration 23 (`tag_name_nocase`) then fails at every start. The same
   happens briefly at each deploy with a migration, while the poller migrates, and with
   a dev server on prod's data, which the README suggested. Even with the same
   migrations, that server's write routes are a branch's code, writing to prod.

## Actions

| Action | Status |
|---|---|
| The user fills the NULL `exe_stem` by hand (from `exe_path`: the apps with no session all have one), after a snapshot, then restarts the poller | Sent |
| Users `git pull` before running `install_startup.ps1` | Sent |
| The deploy runs main's copy of the script, whatever the user's checkout, and backs up the DB first, before a later step can fail | #188, merged |
| The server answers 503 while the DB hasn't run exactly its code's migrations (numbers and sha256s) | #189, merged |
| The README points a dev server to the simulated year or a copy of prod, not to prod's data | #191, merged |
| Users `git pull` before each deploy (README): the script's first part and the frontend's packages come from their checkout. A warning for a stale checkout (#190) was dropped: since #188, only the first part can be stale | #201, merged |
| `deploy.log` keeps each deploy's output (the checkout, the deployed commit, the backup, the error), and the poller logs the commit it runs | #201, merged |
| A failed migration's traceback ends with its number and description: the log's last line names the previous migration | #202, merged |
| The simulated year gets apps that were never in the foreground | Left for later |
| CLAUDE.md: a backfill checks each way its rows are made | With this postmortem |

Migration 17 can't be fixed: the DBs that ran it check its sha256. A user still on 16 or
earlier hits the same failure and needs the same fix by hand.

## Lesson

A backfill's source comes from the ways its rows are made: which code writes them, and
which columns it fills. One DB's counts only say what that DB holds.
