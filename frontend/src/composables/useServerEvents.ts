import { onScopeDispose } from 'vue'
import { openServerEvents } from '@/api/client'

/*
All subscribers share a single EventSource connection to /api/events. The first
subscriber opens it, and it closes when the last subscriber's component
unmounts (same pattern as useLiveClock's shared timer).

The backend sends `sessions-changed` when the poller sees the foreground app,
the idle state or the open sessions change. The event carries no data:
listeners refetch.

The backend only sends to streams open at that moment and keeps no history
(backend/events.py). While our stream is down (usually a backend restart) we
hear nothing, so our data may be stale: listeners also run every time the
stream reopens.
*/

type Listener = () => void

const STREAM_REOPEN_DELAY_MS = 5_000

/* The callbacks of every component currently subscribed. */
const listeners = new Set<Listener>()

/* Undefined when nobody is subscribed. */
let sharedEventStream: EventSource | undefined

/* Tell every subscriber to refetch. */
function notifyAll(): void {
  for (const listener of listeners) listener()
}

/* Open the stream and wire up its three events: open, sessions-changed, error. */
function connect(isReconnect: boolean): void {
  const eventStream = openServerEvents()
  sharedEventStream = eventStream

  // Not on the very first open (each subscriber already fetches during its
  // setup: usePolling's `immediate`), but on any later one: we heard nothing
  // while the stream was down, so something may have changed.
  let refetchOnOpen = isReconnect

  // Fires on the first open and again each time the browser reconnects by itself.
  eventStream.addEventListener('open', () => {
    if (refetchOnOpen) notifyAll()
    refetchOnOpen = true
  })

  // The normal case: the backend says something changed.
  eventStream.addEventListener('sessions-changed', notifyAll)

  // If the connection to the stream is lost, 
  // either let the browser reconnect or reconnect ourselves if it gave up. 
  eventStream.addEventListener('error', () => {
    switch (eventStream.readyState) {
      case EventSource.CONNECTING:
        return
      case EventSource.CLOSED:
        // HTTP error (e.g. 502 from the Vite proxy while FastAPI reloads): the
        // browser gave up for good, so we open a new stream after a delay.
        window.setTimeout(() => {
          // Skip if everyone unsubscribed (or a newer stream replaced this one) meanwhile.
          if (sharedEventStream === eventStream) connect(true)
        }, STREAM_REOPEN_DELAY_MS)
        return
    }
  })
}

/*
Call `listener` whenever the backend reports a change, until the calling
component unmounts. Opens the shared stream if it's the first subscriber.
*/
export function onSessionsChanged(listener: Listener): void {
  listeners.add(listener)
  if (sharedEventStream === undefined) connect(false)

  // On unmount: unsubscribe, and close the stream if we were the last one.
  onScopeDispose(() => {
    listeners.delete(listener)
    if (listeners.size === 0) {
      sharedEventStream?.close()
      sharedEventStream = undefined
    }
  })
}
