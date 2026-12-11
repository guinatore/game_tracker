# What the poller sees: lock, screen off, sleep, shutdown

Measured on 2026-11-10 on the dev machine (Windows 11, Modern Standby: S0 low-power idle,
no S3; Fast Startup on), with a dev poller at debug level, polling every 5 s, and a 60 s idle threshold, against
the System event log (Kernel-Power, Winlogon).

| Machine state | Polls | Foreground app counted as | Sessions |
|---|---|---|---|
| Locked (Win+L), screen on | Continue at every poll | Background: no app is in the foreground | Stay open |
| Screen off, then Modern Standby (no input for the display timeout) | Continue at every poll, standby included | Idle after the idle threshold, then background from the standby on | Stay open |
| Sleep (Start → Sleep: Modern Standby) | Stop: a gap as long as the sleep | Nothing during the gap | End at their last poll (poll-gap check) |
| Shut down (Fast Startup) | The poller is killed: the session logs off | Nothing | Last row written at the last poll; `reset_live_flags()` clears the live flags at the next start |

## Details

- **Lock.** The lock screen takes the foreground: a `Windows.UI.Core.CoreWindow` of
  `LockApp.exe`, in its own z-order band, which EnumWindows skips. It would pass
  `is_in_alt_tab()`: `get_alt_tab_windows()` only lets in a skipped foreground window
  that is a Store app frame (checked 2026-11-25). Every app counts as background from the
  first poll after the lock. No idle threshold is involved, and there is no poll gap.
- **Screen off.** With the display set to turn off after 1 min, Windows entered Modern
  Standby about 1 min later (Kernel-Power 506). The poller kept polling through it, run from
  a terminal (a poller under pythonw from the startup task was not tested). Until the
  standby, the foreground app counts as active, then idle once the idle threshold has
  passed; from the standby on, as background. With the prod threshold (5 min) and that
  display timeout, the first ~2 min without input count as active.
- **Sleep.** A 299 s Modern Standby (Kernel-Power 506 to 507) left a 299 s gap between two
  polls on both clocks: `Poll gap: 299 s wall clock, 299 s monotonic`. `time.monotonic()`
  is `QueryPerformanceCounter()` here, and it advances during sleep. Not tested: hibernate.
- **Shutdown.** With Fast Startup, "Shut down" logs off the user session (Winlogon 7002)
  and hibernates the kernel (Kernel-Power 42, `TargetState=6`), so `LastBootUpTime` does
  not change. The logoff kills the poller without running any of its code: no "Exiting" in
  poller.log. At the next logon (Winlogon 7001), the task's logon trigger starts a new one.
  Over a week of nightly shutdowns, prod saw no poll gap at all.
- **A new session counts nothing on its first poll.** The poll that registers a window only
  creates the session; time is counted from the next poll on. A window locked away less than
  a poll after it opens shows no activity.
