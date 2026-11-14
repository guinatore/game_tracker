import { onScopeDispose, ref, shallowRef, watch, type Ref, type WatchSource } from 'vue'
import { onSessionsChanged } from './useServerEvents'

/*
How long a tab back from hidden waits for the poller's next event before
refetching anyway: a bit more than one poll (POLLING_INTERVAL_SECONDS in
poller/config.py, not known here).
*/
const RETURN_GRACE_MS = 1_500

export interface PollingOptions {
  /* Milliseconds between automatic refreshes. */
  intervalMs?: number
  /* Refetch whenever any of these change (e.g. the active filter range). */
  watchSources?: WatchSource[]
  /* Start fetching straight away. */
  immediate?: boolean
}

export interface Polling<T> {
  data: Ref<T | undefined>
  error: Ref<Error | undefined>
  /* True only during the very first load, so the UI can skip a spinner on refreshes. */
  initialLoading: Ref<boolean>
  /* performance.now() of the last successful response - the anchor live timers tick from. */
  reconciledAt: Ref<number>
  refresh: () => Promise<void>
}

/*
Fetch on an interval, reconciling local state with the backend.

Deliberately never runs two requests at once: a slow response cannot be
overtaken by the next tick and write a stale value.

Also refetches on every `sessions-changed` server-sent event (useServerEvents).
Components consume `data`/`reconciledAt` either way.

A hidden tab fetches nothing: back to visible, it catches up on what it
skipped (see onVisibilityChange).
*/
export function usePolling<T>(fetcher: () => Promise<T>, options: PollingOptions = {}): Polling<T> {
  const { intervalMs = 30_000, watchSources = [], immediate = true } = options

  const data = shallowRef<T>()
  const error = ref<Error>()
  const initialLoading = ref(true)
  const reconciledAt = ref(performance.now())

  let inFlight = false
  // A refresh asked for while one is in flight: that one may have read the DB
  // before the change, so another runs when it ends.
  let rerun = false

  async function refresh(): Promise<void> {
    if (inFlight) {
      rerun = true
      return
    }
    inFlight = true

    try {
      data.value = await fetcher()
      reconciledAt.value = performance.now()
      error.value = undefined
    } catch (cause) {
      error.value = cause instanceof Error ? cause : new Error(String(cause))
    } finally {
      inFlight = false
      initialLoading.value = false
      if (rerun) {
        rerun = false
        void refresh()
      }
    }
  }

  // Record what the tab skipped while not visible, for onVisibilityChange.
  let missedTick = false
  let missedEvent = false
  // Set while a tab back from hidden waits for the poller's next event.
  let graceTimer: number | undefined

  function cancelGraceRefresh(): void {
    window.clearTimeout(graceTimer)
    graceTimer = undefined
  }

  const timer = window.setInterval(() => {
    if (document.visibilityState === 'visible') void refresh()
    else missedTick = true
  }, intervalMs)

  // On top of the interval polling, refetch as soon as the poller reports a change.
  onSessionsChanged(() => {
    if (document.visibilityState !== 'visible') {
      missedEvent = true
      return
    }
    cancelGraceRefresh() // Cancel any planned additional refresh.
    void refresh()
  })

  function onVisibilityChange(): void {
    if (document.visibilityState !== 'visible') {
      // Hidden again before the grace ended: the refetch is still owed.
      if (graceTimer !== undefined) {
        cancelGraceRefresh()
        missedEvent = true
      }
      return
    }
    // The tab is currently visible
    if (missedEvent) {
      // The sessions changed while hidden. 
      // If we're coming from another window, the SSE will refresh anyway. The gracetimer prevents a double refresh.
      // If we're coming from another tab, there won't be any SSE. So we refresh manually after a delay.
      graceTimer = window.setTimeout(() => {
        graceTimer = undefined
        void refresh()
      }, RETURN_GRACE_MS)
    } else if (missedTick) {
      // Back from another tab with no change in the background: only the durations moved, refetch them.
      // We don't risk a double refresh here.
      void refresh()
    }
    // Neither: the DB still holds what we show, and live values ticked locally.
    missedEvent = false
    missedTick = false
  }
  document.addEventListener('visibilitychange', onVisibilityChange)

  for (const source of watchSources) {
    watch(source, () => void refresh())
  }

  if (immediate) void refresh()

  onScopeDispose(() => {
    window.clearInterval(timer)
    cancelGraceRefresh()
    document.removeEventListener('visibilitychange', onVisibilityChange)
  })

  return { data, error, initialLoading, reconciledAt, refresh }
}
