# What the tracker costs

Measured on 2026-11-11 on the dev machine (Windows 11, Intel hybrid CPU, 20 cores / 28
threads, Python 3.13.2), to decide whether `POLLING_INTERVAL_SECONDS` (5 s) can go down.
227 top-level windows open, 4 of them in Alt+Tab, 4 apps.

## At a glance

| Part | CPU (% of one core) | Other |
|---|---|---|
| Poller, polling every 5 s | 0.23%: about 12 ms of CPU per poll | 98 KiB written per poll (overwrites: the DB stays at 120 KiB) |
| Server, no dashboard open | 0.08% | Writes nothing |
| Server, per dashboard tab | + about 0.01% | 0.6 to 2.7 ms of CPU per request, every 30 s and on each SSE event |
| Dashboard tab (headless Edge) | 0.8 to 0.9% above an empty page | 40 to 65 MiB above an empty page |

The browser tab costs the most, and only while a dashboard is open. With none open, the
tracker costs about 0.3% of one core. The poller runs at below-normal CPU priority and low
I/O priority (Task Scheduler's default), so normal-priority apps run first.

## The poller

Two sources:

- **A benchmark** running the steps of `poll_and_register_windows` with timers around
  each, against a copy of the prod DB (915 rows). Window enumeration and input reads are
  the real calls.
- **The prod poller**, sampled from outside (per-thread CPU time, cycle count, bytes
  written) while it ran normally. It writes 4 session rows per poll.

### Where the time goes

Benchmark, 2000 polls back to back, medians:

| Step | Wall clock |
|---|---|
| `get_alt_tab_windows()`: 227 windows enumerated | 0.22 ms |
| ↳ `is_in_alt_tab()` on every window | 0.05 ms |
| ↳ process lookup (psutil) on the 4 kept | 0.08 ms |
| ↳ the rest: pywin32 calling back into Python 227 times | ~0.09 ms |
| `apps_from_windows()`, `get_seconds_since_input()`, `live_state()` | < 0.01 ms each |
| **DB: upserts and commit** | **1.49 ms** |
| **Whole poll** | **1.73 ms** (0.88 ms of CPU) |

The commit takes 85% of a poll. SQLite runs in its default mode here (`journal_mode=delete`,
`synchronous=FULL`): each commit creates a journal file, flushes both files to disk, then
deletes the journal. Reading the windows is cheap in comparison.

### What prod actually pays

The benchmark understates it: a real poll comes after a 5 s sleep, with cold caches.

| Measure | CPU cycles per poll |
|---|---|
| Benchmark, polls back to back | 2.9 M |
| Benchmark, poll then sleep 5 s (prod's rhythm) | 17.5 M |
| Prod poller, same 2 minutes | 57 M |

The prod poller over 2 minutes:

- **CPU: about 12 ms per poll, 0.23% of one core.** 74% of it in the kernel, all on the
  poll thread. The tray thread used nothing.
- **Writes: 98 KiB per poll, 56 write calls.** The benchmark wrote 24.5 KiB per poll, for 1,
  4 or 10 rows alike: its rows sit next to each other in the table. Prod's 4 rows are spread
  across the table and its index, so each commit journals and rewrites more pages.
- Priority does not explain the gap: prod runs at below-normal priority, and the benchmark
  at that priority used the same CPU as at normal priority.

The remaining 3× between the benchmark at prod's rhythm and prod is most likely those
extra page writes. Not proven. A second, real poller started on a copy of the prod DB
(where its new sessions' rows sit together) used 47 ms of CPU over 2 minutes: about 2 ms
per poll, against prod's 12.

### Projection to shorter intervals

A poll costs about the same whatever the interval, so the cost is proportional to the
polling frequency. From the prod figures, while logged on:

| Interval | CPU (one core) | Written per day (24 h of polling) |
|---|---|---|
| 5 s (now) | 0.23% | 1.6 GiB |
| 2 s | 0.6% | 4.0 GiB |
| 1 s | 1.2% | 8.1 GiB |

Written bytes are what the process hands to Windows, before NTFS and the SSD's own write
amplification.

### The commit is the lever

The same benchmark, with only the SQLite settings changed:

| Setting | DB commit | Whole poll (CPU) | Written per poll |
|---|---|---|---|
| `journal_mode=delete`, `synchronous=FULL` (now) | 1.49 ms | 0.88 ms | 24.5 KiB |
| `synchronous=OFF` | 0.45 ms | 0.66 ms | not measured |
| `journal_mode=WAL`, `synchronous=NORMAL` | 0.03 ms | 0.21 ms | 8.1 KiB |

WAL with `synchronous=NORMAL` makes the commit 50× faster and writes a third as much: it
appends to a `-wal` file instead of creating and deleting a journal, and skips the flush on
most commits.

Not measured: prod with WAL. Its 4 spread-out rows would give a different count.

#### Turning the journal off is not an option

The rollback journal is what makes a commit all or nothing: SQLite copies each page to it
before changing it, and restores them if the process dies mid-commit. From the
[pragma docs](https://www.sqlite.org/pragma.html):

- `journal_mode=OFF`: "The ROLLBACK command no longer works; it behaves in an undefined
  way. [...] If the application crashes in the middle of a transaction [...] the database
  file will very likely go corrupt." `__transaction()` relies on that rollback, and a Fast
  Startup shutdown kills the poller at any point (docs/power-states.md).
- `journal_mode=MEMORY`: same corruption on a crash mid-transaction.

WAL is a journal too, appended to instead of created and deleted on each commit.

#### What WAL with synchronous=NORMAL guarantees

From the [pragma docs](https://www.sqlite.org/pragma.html):

- "WAL mode is always consistent with synchronous=NORMAL, but WAL mode does lose
  durability. A transaction committed in WAL mode with synchronous=NORMAL might roll back
  following a power loss or system crash." At worst, the last polls before a power cut.
- "Transactions are durable across application crashes regardless of the synchronous
  setting or journal mode." The poller killed at shutdown loses nothing.
- "The WAL journaling mode is persistent": set once, it stays in the DB file. The docs don't
  say whether `synchronous` persists: test it, or set it on every connection.

#### The WAL file stays bounded

From the [WAL docs](https://www.sqlite.org/wal.html):

- SQLite checkpoints (copies the logged pages back into the DB) "whenever a COMMIT occurs
  that causes the WAL file to be 1000 pages or more in size". With 4 KiB pages and the
  benchmark's 8 KiB per poll, about every 500 polls (40 min at 5 s). The measured writes
  include these checkpoints.
- After a checkpoint the file is reused from the start, not truncated, so it levels off
  around 4 MiB. `PRAGMA journal_size_limit` makes the checkpoint truncate it to that size,
  if 4 MiB is too much. Lowering `wal_autocheckpoint` would also keep it smaller, at the cost
  of more writes.
- "When the last connection to a database closes, that connection does one last checkpoint
  and then deletes the WAL". The poller keeps its connection open, so the WAL lives as long
  as the poller. After a kill it stays on disk, and the next connection recovers it.
- It only grows without bound "if there is always at least one active reader". The server
  opens a connection per request and closes it within milliseconds: there are gaps.

#### The DB becomes two files

"If a database file is separated from its WAL file, then transactions that were previously
committed to the database might be lost, or the database file might become corrupted."

- Copying `database\game_tracker.db` alone is only safe after the poller stopped cleanly.
  After a kill, the WAL is still there.
- The todo's prod-to-dev copy uses SQLite's backup API, which handles the WAL.

### What else a shorter interval changes

These values depend on `POLLING_INTERVAL_SECONDS`:

- **Poll-gap check** (`MAX_EXPECTED_POLLING_INTERVAL_SECONDS`, 3 intervals): at 1 s, any
  3 s freeze of the poller ends the open sessions.
- **Open-session cutoff** (`get_open_session_clause`, 2 intervals): timestamps are stored to
  the second, so `last_updated_at` and the cutoff are each up to 1 s off. At 1 s, a row
  updated 1 s ago can already look closed, and sessions would flicker on the live tab. Below
  about 3 s, the cutoff needs a margin that doesn't scale with the interval.
- **SSE delay**: the dashboard learns of a focus change one poll later at most.
- **Accuracy**: a new session counts nothing on its first poll, so each one loses up to an
  interval.
- **Wake-ups**: one timer wake-up per poll, which keeps a laptop's CPU out of its deepest
  idle states more often. Not measured.

## The server

The prod server with no dashboard open, sampled from outside over 2 minutes: **0.08% of one
core, nothing written.** It only reads the DB, when a request comes.

Per request, against a scratch server on a copy of the prod DB (200 requests each):

| Endpoint | Response | Time | Server CPU |
|---|---|---|---|
| `/api/ongoing` | 232 B | 0.61 ms | 0.70 ms |
| `/api/summary`, today | 350 B | 0.68 ms | 0.62 ms |
| `/api/timeseries`, 30 days by day | 10 KiB | 2.69 ms | 2.73 ms |

A tab fetches every 30 s, and on each `sessions-changed` event: the live tab calls
`/api/ongoing`, the dashboard `/api/summary` and `/api/timeseries`. That is about 3 ms of
CPU per 30 s for an open dashboard, 0.01% of one core, plus one request per SSE event. An
open SSE stream costs a keep-alive comment every 15 s.

## The dashboard tab

The most expensive part, and the least precise measure: it depends on the browser, and a
tab in your running browser shares that browser's own processes. Measured with Edge in
headless mode (no window, so no painting to the screen), on a scratch stack: server, poller
and Edge on a copy of the prod DB, port 8799.

| Page | CPU (% of one core) | Memory (all Edge processes) |
|---|---|---|
| `about:blank`, as a baseline | 0.13% | 372 MiB |
| Live tab (`/`) | 1.00% | 415 MiB |
| Dashboard (`/#/dashboard`) | 0.92% | 437 MiB |

So a tab costs about **0.8 to 0.9% of one core and 40 to 65 MiB** above an empty page.
Not measured: what drives it. The likely part is the 1 Hz tick (`useLiveClock`), which
re-renders every live duration each second, more than the fetches. A visible tab in a
normal browser also paints, which headless mode skips.

## Memory

Windows trims the working set of idle background processes: the prod poller showed 5.4 MiB
and the prod server 12.8 MiB. The same processes just started on the scratch stack showed
40 MiB (poller) and 55 MiB (server), each counting its `.venv` launcher process.
