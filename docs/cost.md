# What the tracker costs

Measured on 2026-11-11 on the dev machine (Windows 11, Intel hybrid CPU, 20 cores / 28
threads, Python 3.13.2), to decide whether `POLLING_INTERVAL_SECONDS` (5 s) can go down.
227 top-level windows open, 4 of them in Alt+Tab, 4 apps.

**Outcome:** the poller now polls every 1 s, with the DB in WAL mode (see "The commit is the
lever"). The figures below were measured at 5 s on the rollback journal, unless stated.

Since 2026-12-12 a poll also writes the foreground interval of the app in front: one more update,
or an insert on a change (0.02 ms per poll, measured), and the DB grows by up to ~20 MB a
year (docs/hourly-activity.md).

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
| 5 s (as measured) | 0.23% | 1.6 GiB |
| 2 s | 0.6% | 4.0 GiB |
| 1 s | 1.2% | 8.1 GiB |

Written bytes are what the process hands to Windows, before NTFS and the SSD's own write
amplification.

### The commit is the lever

The same benchmark, with only the SQLite settings changed:

| Setting | DB commit | Whole poll (CPU) | Written per poll |
|---|---|---|---|
| `journal_mode=delete`, `synchronous=FULL` (before) | 1.49 ms | 0.88 ms | 24.5 KiB |
| `synchronous=OFF` | 0.45 ms | 0.66 ms | not measured |
| `journal_mode=WAL`, `synchronous=NORMAL` | 0.03 ms | 0.21 ms | 8.1 KiB |

WAL with `synchronous=NORMAL` makes the commit 50× faster and writes a third as much. Two
independent settings, each with its share:

- `journal_mode` decides where a commit goes. `delete` (the default) copies each page it
  changes to a rollback journal, created and deleted on every commit. `WAL` appends the new
  pages to a `-wal` file instead.
- `synchronous` decides when the disk is flushed. `FULL` (the default) flushes after every
  commit. In WAL mode, `NORMAL` only flushes around checkpoints: "no sync operations occur
  during most transactions" ([pragma docs](https://www.sqlite.org/pragma.html)).

#### Measured on real pollers

On 2026-11-14, two real pollers side by side, both polling every 1 s, each on its own copy
of the dev DB (backup API), sampled from outside over the same 2 minutes after a 10 s
warm-up: one on the rollback journal, one with WAL and `synchronous=NORMAL`.

| Poller, 1 s | CPU per poll | % of one core | Written per poll | Write calls (2 min) |
|---|---|---|---|---|
| `journal_mode=delete`, `synchronous=FULL` | 3.8 ms | 0.38% | 24.9 KiB | 1904 |
| `journal_mode=WAL`, `synchronous=NORMAL` | 1.6 ms | 0.16% | 8.4 KiB | 720 |

Same ratios as the benchmark: WAL writes a third as much, and the poller uses less than half
the CPU.

- **No checkpoint in the window.** The WAL reached 1.05 MiB in 2 minutes (119 polls × 8.4
  KiB), short of the 4 MiB that triggers one. A checkpoint copies each changed page once
  into the DB: at most the whole 92 KiB DB every ~8 minutes, a fraction of a KiB per poll.
- **Rows that sit together.** As with the second poller above, the new sessions' rows of a
  freshly started poller are next to each other. Prod's spread-out rows wrote 4× more per
  poll than the benchmark on the rollback journal. Not measured: prod with WAL. The rollback
  journal writes each changed page twice (journal, then DB), WAL once, so the third should
  hold: about 33 KiB per poll, 2.7 GiB per day at 1 s. A projection, to check on prod after
  the deploy.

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
- "The WAL journaling mode is persistent": set once, it stays in the DB file. `synchronous`
  does not: tested on SQLite 3.45.3, a second connection reads back FULL. The poller sets it
  on each of its connections (`get_database_connection()`). The server keeps FULL: it only
  writes when someone renames an app.

#### The WAL file stays bounded

From the [WAL docs](https://www.sqlite.org/wal.html):

- SQLite checkpoints (copies the logged pages back into the DB) "whenever a COMMIT occurs
  that causes the WAL file to be 1000 pages or more in size". With 4 KiB pages and the
  benchmark's 8 KiB per poll, about every 500 polls (40 min at 5 s, 8 min at 1 s). The
  measured writes include these checkpoints.
- After a checkpoint the file is reused from the start, not truncated, so it levels off
  around 4 MiB. `PRAGMA journal_size_limit` makes the checkpoint truncate it to that size,
  if 4 MiB is too much. Lowering `wal_autocheckpoint` would also keep it smaller, at the cost
  of more writes.
- "When the last connection to a database closes, that connection does one last checkpoint
  and then deletes the WAL". The poller keeps its connection open, so the WAL lives as long
  as the poller. A killed poller doesn't checkpoint: the WAL stays on disk until another
  connection opens and closes, which recovers it, checkpoints and deletes it. Seen on dev:
  after a kill, the dev server's next request removed the WAL, with the last poll in the DB.
- It only grows without bound "if there is always at least one active reader". The server
  opens a connection per request and closes it within milliseconds: there are gaps.

#### The DB comes with two more files

While a connection is open, and after a kill until the next connection closes,
`game_tracker.db` comes with:

- `game_tracker.db-wal`: the WAL itself, the commits not yet checkpointed into the DB.
- `game_tracker.db-shm`: shared memory between the connections, to coordinate them and find
  pages in the WAL without scanning it. The first connection rebuilds it from the WAL: "The
  shm file does not contain any database content and is not required to recover the
  database following a crash" ([WAL file format](https://www.sqlite.org/walformat.html)).
  A copy doesn't need it.

The `-wal` is the one that must stay with the DB: "If a database file is separated from its
WAL file, then transactions that were previously committed to the database might be lost, or
the database file might become corrupted."

- The poller is killed at every shutdown (docs/power-states.md) and by every update
  (`Stop-ScheduledTask`): in prod, a `-wal` is nearly always there. Copy the three files
  together, or use the backup API. Never delete the `-wal`.
- The todo's prod-to-dev copy uses SQLite's backup API, which handles the WAL.

### What else a shorter interval changes

These values depend on `POLLING_INTERVAL_SECONDS`:

- **Poll-gap check** (`MAX_EXPECTED_POLLING_INTERVAL_SECONDS`, 3 intervals): at 1 s, any
  3 s freeze of the poller would end the open sessions. Hence a 15 s floor: unchanged at
  5 s, and a freeze must last 15 s at 1 s.
- **Open-session cutoff** (`get_open_session_clause`, 2 intervals): timestamps stored to
  the second made `last_updated_at` and the cutoff each up to 1 s off, so at 1 s a row
  updated 1 s ago could already look closed, and sessions flickered on the live tab. They
  are now stored to the millisecond: a row is at most one poll (~1.01 s) old when read, well
  within 2 intervals.
- **SSE delay**: the dashboard learns of a focus change one poll later at most.
- **Accuracy**: a new session counts nothing on its first poll, so each one loses up to an
  interval.
- **Wake-ups**: one timer wake-up per poll, which keeps a laptop's CPU out of its deepest
  idle states more often. Not measured.

## The server

The prod server with no dashboard open, sampled from outside over 2 minutes: **0.08% of one
core, nothing written.** It reads the DB when a request comes, and writes only when someone
renames an app.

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
