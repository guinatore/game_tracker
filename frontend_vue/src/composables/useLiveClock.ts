import { onScopeDispose, ref, type Ref } from 'vue'

/*
A single shared 1 Hz ticker.

Every live duration in the app is derived as
`value_from_backend + (now - reconciledAt)`, so components need a reactive
"now" but not their own timer. One interval is refcounted across all
consumers and stops when the last one unmounts.

Uses performance.now(): monotonic, so a system clock adjustment cannot make
a running chronometer jump backwards.
*/

const now = ref(performance.now())

let timer: number | undefined
let subscribers = 0

function start(): void {
  if (timer !== undefined) return
  timer = window.setInterval(() => {
    now.value = performance.now()
  }, 1000)
}

function stop(): void {
  if (timer === undefined) return
  window.clearInterval(timer)
  timer = undefined
}

export function useLiveClock(): Readonly<Ref<number>> {
  subscribers += 1
  start()

  onScopeDispose(() => {
    subscribers -= 1
    if (subscribers <= 0) {
      subscribers = 0
      stop()
    }
  })

  return now
}

/* Seconds elapsed since a performance.now() timestamp. */
export function secondsSince(mark: number, current: number): number {
  return Math.max(0, (current - mark) / 1000)
}
