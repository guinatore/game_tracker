import { onScopeDispose, ref, shallowRef, watch, type Ref, type WatchSource } from 'vue'
import { onSessionsChanged } from './useServerEvents'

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

  const timer = window.setInterval(() => {
    if (document.visibilityState === 'visible') void refresh()
  }, intervalMs)

  // Pause while the tab is hidden - no point polling a dashboard nobody is
  // looking at - and reconcile immediately when it comes back.
  function onVisibilityChange(): void {
    if (document.visibilityState === 'visible') void refresh()
  }
  document.addEventListener('visibilitychange', onVisibilityChange)

  // On top of the interval: refetch as soon as the poller reports a change.
  // A hidden tab skips it, onVisibilityChange catches up.
  onSessionsChanged(() => {
    if (document.visibilityState === 'visible') void refresh()
  })

  for (const source of watchSources) {
    watch(source, () => void refresh())
  }

  if (immediate) void refresh()

  onScopeDispose(() => {
    window.clearInterval(timer)
    document.removeEventListener('visibilitychange', onVisibilityChange)
  })

  return { data, error, initialLoading, reconciledAt, refresh }
}
