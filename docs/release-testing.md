# Testing before a release

Draft, 2026-12-14. Nothing here is built yet.

A release changes code that runs all day on the users' data. There are no tests, so
what can break goes unseen until someone looks at the dashboard. For example, a
migration can drop a column, an endpoint's response can change, the poller can fail on
an exe it has never seen, or the dashboard can stop rendering.

## What we ran by hand before deploying #89–#93 (2026-12-14)

1. Copy prod's DB with SQLite's backup API, opened read-only.
2. `scripts/schema_diff.py` (#99) on the copy: each pending migration changes only what
   it says.
3. Every GET endpoint, through the deployed commit on the unmigrated copy and through
   origin/main on the migrated copy: the sha256 of each JSON body, best of 10 times.
4. Main's poller for 20 s on the migrated copy: a session and a foreground interval
   written, no error in its log.
5. Main's backend on a spare port, then `npm run inspect` against it and
   `scripts/screenshot_diff.py` against prod.

It found one difference. `/timeline` lists the `open` sessions that share a
`started_at` in another order, because migration 15 changed the primary key. The
Timeline looks the same. Doing it by hand took about 15 min, of which 2 min was running.

## Options

### A. A release-check script

`scripts/release_check.py` runs steps 1 to 5. It checks the deployed commit and
origin/main out in two temporary worktrees, and prints one line per check.

- Catches: a migration that changes more than it says, an endpoint that changes on
  real data, a poller that fails to start or migrate, a JS error on a page.
- Misses: how the poller behaves in a situation the 20 s don't contain. It only sees
  the windows open on the machine at that moment.
- Cost: about 150 to 200 lines and 1 to 2 min per run. No new dependency: websockets,
  Pillow and Edge are already used.
- Step 3 is a diff, not a pass or fail. When a release changes an endpoint on purpose,
  the script shows the change and a person reads it.
- "Today" comes from each server's clock, so both runs of step 3 have to fall within
  the same minute, or the endpoints need a fixed "now".

### B. Poller scenarios with Windows mocked

The poll loop learns what Windows shows through two calls, `get_alt_tab_windows()` and
`get_seconds_since_input()`, plus `AppResolver` (name and icon, from the exe file) and
the clocks (`time.monotonic`, `time.time`, `time.sleep`). `unittest.mock.patch`
replaces each of them inside a test, without changing the poller's code.

A scenario is a list of polls. Each poll says which windows are open, which one is in
the foreground and how many seconds have passed since the last input. The test runs the
polls on a new DB in a temp folder, then checks the rows of `game_session` and
`game_session_foreground_interval`.

Situations worth a scenario:

- An app that opens and closes, or two windows of one exe.
- Two exes with the same file name in different folders ("Exe name collision").
- An exe with no version info: its name comes from the file name.
- Idle starting while the app is in the foreground, then input again.
- A sleep: a gap between two polls, then a pause and a resume from the tray.

Two more: a session across midnight, and a restart that finds live flags left by the
previous run.

- The loop is a `while True` with a sleep. A test can stop it with a patched sleep that
  raises after the last poll. The other way is to move the loop's body into a
  `poll_once()` function, a small refactor in its own MR.
- `unittest` is in the standard library. pytest reads better but is a new dependency
  (ask first).
- Cost: about 100 lines for the harness, then 20 to 40 lines per scenario.

### C. API snapshots on a generated DB

A committed script generates a DB from a seed: the simulated year used for the
measurements, whose generator only exists in a scratchpad today. Each endpoint's JSON
is compared with a committed snapshot.

- Works without prod data, on any machine.
- The snapshots have to be regenerated with every intended change to an endpoint.

## Recommendation

1. A first: it is what we did for #89–#93, and it runs on the real data of the users
   the release is for.
2. B next, one scenario at a time, starting with the situations that already caused
   bugs: the exe name collision, the sleep, idle.
3. C only if A's diff of real data turns out too noisy to read.

## Gotcha

A headless Edge leaves "Game Tracker" entries in Alt+Tab, until Explorer restarts,
unless the script:

- closes Edge with the DevTools `Browser.close` command, not by killing its process
  (#81);
- loads its pages in the tab Edge opens at start, not in new tabs opened with
  `/json/new` (#102).

`inspect.mjs` and `screenshot_diff.py` do both.

## Open questions

- Should `install_startup.ps1` run the check before deploying, or is it run by hand?
- Should the results go anywhere other than the terminal?
