POLLING_INTERVAL_SECONDS = 5
# With no input for this long, the foreground app counts as idle (AFK).
IDLE_THRESHOLD_SECONDS = 5 * 60
assert IDLE_THRESHOLD_SECONDS > POLLING_INTERVAL_SECONDS
# A longer gap between two polls means the poller did not run (sleep, a frozen
# machine): tracking was interrupted, and the gap belongs to no session.
MAX_EXPECTED_POLLING_INTERVAL_SECONDS = 3 * POLLING_INTERVAL_SECONDS
