POLLING_INTERVAL_SECONDS = 1
# With no input for this long, the foreground app counts as idle.
IDLE_THRESHOLD_SECONDS = 5 * 60
assert IDLE_THRESHOLD_SECONDS > POLLING_INTERVAL_SECONDS
# The frontend waits a bit more than one poll for the poller's next event before refetching:
# keep RETURN_GRACE_MS (frontend/src/composables/usePolling.ts) at ~1.5x POLLING_INTERVAL_SECONDS.

# A longer gap between two polls means the poller did not run (sleep, a frozen
# machine): tracking was interrupted, and the gap belongs to no session.
# The floor keeps a short stall (busy disk, slow window enumeration) from splitting
# sessions when polling is fast.
MAX_EXPECTED_POLLING_INTERVAL_SECONDS = max(3 * POLLING_INTERVAL_SECONDS, 15)
