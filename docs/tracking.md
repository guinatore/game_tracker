# Tracking status: how the dashboard knows whether the poller tracks

Written on 2026-12-16, with the poller status stack (#123 to #126). Measured on the dev
machine (Windows 11, Python 3.13), with a poller and a server on a throwaway data folder.

## The three statuses

| Status | Meaning | Changed by |
|---|---|---|
| `tracking` | The poller runs and records sessions | Poller start, the tray's Resume |
| `paused` | The poller runs but records nothing: its sessions are closed | The tray's Pause |
| `not_running` | No poller writes to this data folder | Crash, kill, shutdown, a failed migration, not started yet |

The sidebar shows the status under the title ("Paused since 14:32"), the tab's title
starts with it ("Paused · Game Tracker"), and the tab's icon is the tray's disc: green,
grey when paused, red when no poller runs. Nobody can stop the poller from the dashboard,
on purpose. Pausing from the dashboard is planned (`todo.md`).

## How the status travels

```mermaid
flowchart LR
    tray["Tray: Pause / Resume"] -- "set / reset" --> event
    event["Named Windows event, one per data folder<br/>e.g. Local\game_tracker_poller_2a9a75d43c3381ba_tracking<br/>owned by the poller's process"]
    loop["Poll loop"] -- "waits on it while paused" --> event
    loop -- "pause(): close the sessions,<br/>insert a tracking_pause row<br/>resume(): set its ended_at" --> db[("SQLite<br/>tracking_pause")]
    loop -- "POST /api/events" --> server
    server["Server: GET /api/poller"] -- "OpenEvent, then<br/>is it set?" --> event
    server -- "while paused:<br/>the open pause's started_at" --> db
    server -- "sessions-changed (SSE),<br/>and polling every 30 s" --> front["Sidebar, title, favicon"]
```

1. **The poller owns the event.** It creates it at start (`TrackingEvent`,
   `poller/tracking.py`), after its backup and migrations, and sets it. The tray's Pause
   resets it, Resume sets it again: the same calls as the `threading.Event` it replaced.
2. **The poll loop reacts at its next poll.** Paused, it closes the open sessions, writes a
   `tracking_pause` row and notifies the server, then blocks on the event until Resume.
   On Resume, or at the next start if the poller died while paused, it ends the open row.
3. **The server reads the event, it doesn't keep a copy.** `read_tracking_status()` opens
   the event by name and checks whether it is set: set = `tracking`, reset = `paused`.
   If the event doesn't exist, no process holds it, so no poller runs: `not_running`.
   Windows deletes a named event when the last process holding it ends, crash and kill
   included.
4. **The dashboard refetches** on the poller's notification (a pause, a resume, a start)
   and every 30 s. A dead poller sends nothing, so the 30 s polling shows it.

Measured: a read of the event takes ~3 µs. A pause reached the dashboard 0.8 s after the
click (the loop notices it at its next poll), a resume at once, a killed poller 18 s
later (up to 30 s). The poller imports 1.6 ms more (`win32con`, `poller.tracking`).

## What lives where

**The event says what is true now; the DB keeps what happened, written when it changes.**

- The event: running or not, tracking or paused. Nothing else: it holds one bit, and its
  state disappears with the poller.
- `tracking_pause` (migration 21): one row per pause, `ended_at` NULL while it lasts.
  It gives "paused since", and later the Timeline can draw the pauses.
- More poller metadata goes in the DB or is read from `poller.log`, never in the event:
  "not running since" (`max(game_session.last_updated_at)`), the poller's code version,
  its last error (`todo.md`).

If the two disagree (a poller killed while paused leaves an open row), the event wins: the
dashboard only reads the row while the event says paused.

## Why an event, and not the other choices

The goal is to see whether tracking is paused. Seeing that no poller runs comes with it,
but it is not what the choice was made for: a broken poller has never been seen (below),
and a release is checked for one before it ships (`docs/release-testing.md`, step 4).

The criteria, most important first:

1. The server knows whether tracking is paused, and isn't wrong after a crash.
2. No "too old" threshold: what the dashboard shows is true now, not probably true.
3. A Pause button on the dashboard stays simple.
4. No schema change for a state that only matters now.
5. Second: a poller that doesn't run shows as not running.

| Choice | Paused known | Wrong after a crash | Threshold | Pause from the dashboard | Migration | Not running seen |
|---|---|---|---|---|---|---|
| **Named event** (chosen) | Yes | No: the event goes with the process | No | Yes: the server sets or resets it, the paused poller wakes up | No | At once |
| DB status row (paused, last poll) | Yes | Until the threshold | Yes | The paused poller reads the DB every second or so | Yes | After the threshold |
| State in the notify POST, kept by the server | Yes | Yes: a dead poller sends nothing | Only with heartbeat POSTs | No | No | Only with heartbeat POSTs |
| An HTTP listener in the poller | Yes | No | No | Yes | No | When a request fails |
| The single-instance mutex alone | No | No | No | No | No | At once |
| `game_session.last_updated_at` | No: a pause looks like no open app | Until the threshold | Yes | No | No | After the threshold |

- **A DB status row** was the first plan (`todo.md`), and it would work. After a crash the
  row keeps saying "tracking" or "paused" until the "too old" threshold passes. Its one
  strength: a heartbeat sees a poller that is alive but stuck.
- **The notify POST** only reaches a running server: a server started after the poller
  knows nothing until the next change, and a server restart forgets it.
- **A listener in the poller** adds a thread, a port, and a second channel from the server
  to the poller. CLAUDE.md keeps the poller and the server to the DB, the notify POST and
  this event.
- **The mutex** already tells whether a poller runs (`poller/lock.py`), but not whether it
  is paused. The event answers both, with the same mechanism.

The event and a DB row both work. The event is simpler: no threshold, no state left
behind by a crash, and a Pause button needs no polling.

## How often the poller breaks

From prod's `poller.log`, 2026-10-25 to 2026-12-16:

- 71 starts, no "Poller crashed" line, no error. Each run ended with a shutdown or a
  logoff, a deploy's restart or a test: a killed poller logs nothing
  (`docs/power-states.md`).
- Two "Poll gap" warnings, both sleeps: 297 s on 2026-11-10 (the test in
  `docs/power-states.md`), 105 s on 2026-11-14 (Modern Standby from 17:50:23 to 17:52:05
  in the System log). No stall.

The likely way to lose the poller is a release whose poller fails to start or migrate.

## Limits

- **A stuck poller shows "tracking".** Alive, it holds the event. None seen (above).
- **Same machine, same Windows session.** The event is in the `Local\` namespace, like the
  lock. A server running as a Windows service, or as another user, wouldn't see it.
- **Windows only**, like the rest of the poller.
- **A pause doesn't survive a poller restart.** The new poller starts tracking, as before.
- **"Not running" while the poller starts.** The event is created after the backup and the
  migrations, so a slow migration shows as not running until it ends.

## Testing it

- Toggle the status of a poller without its tray: open the event by its name
  (`_tracking_event_name(data_dir)`) with `EVENT_MODIFY_STATE`, call `ResetEvent` or
  `SetEvent`, then close the handle. Not with `TrackingEvent(data_dir)`: the test would
  hold the event too, and a killed poller would still show as paused.
- To kill a poller in a test, kill its whole process tree (`taskkill /F /T`): the venv's
  `python.exe` is a launcher that starts the real interpreter as a child. Killing the
  launcher alone leaves the interpreter running, and the event with it.
