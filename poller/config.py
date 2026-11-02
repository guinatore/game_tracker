POLLING_INTERVAL_SECONDS = 5
IDLE_THRESHOLD_SECONDS = 1 * 30  # Low for testing, to be increased to 10min
assert IDLE_THRESHOLD_SECONDS > POLLING_INTERVAL_SECONDS
# A longer gap between two polls means the poller did not run (sleep, a frozen
# machine): tracking was interrupted, and the gap belongs to no session.
MAX_EXPECTED_POLLING_INTERVAL_SECONDS = 3 * POLLING_INTERVAL_SECONDS
