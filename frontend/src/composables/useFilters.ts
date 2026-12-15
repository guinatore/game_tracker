import { computed, ref } from 'vue'
import type { BucketKey, DateRange, PeriodKey } from '@/api/types'
import { addDays, startOfDay } from '@/utils/datetime'

export interface PeriodOption {
  key: PeriodKey
  label: string
  /* Default grouping of the over-time chart for this period; the panel can override it. */
  bucket: BucketKey
  /* The groupings offered. Hours only on a single day: 24 bars. */
  buckets: BucketKey[]
}

const DAY_BUCKETS: BucketKey[] = ['hour', 'day', 'week', 'month']
const RANGE_BUCKETS: BucketKey[] = ['day', 'week', 'month']


export const PERIOD_OPTIONS: PeriodOption[] = [
  { key: 'today', label: 'Today', bucket: 'hour', buckets: DAY_BUCKETS },
  { key: 'yesterday', label: 'Yesterday', bucket: 'hour', buckets: DAY_BUCKETS },
  { key: 'week', label: '7 days', bucket: 'day', buckets: RANGE_BUCKETS },
  { key: 'month', label: '30 days', bucket: 'day', buckets: RANGE_BUCKETS },
  { key: 'year', label: '12 months', bucket: 'month', buckets: RANGE_BUCKETS },
]

/*
Resolve a period key into concrete local-time bounds.

Ranges are rolling windows : "7 days" means the last seven days including today. 
Recomputed on every refresh, so the view rolls over at midnight instead of going blank.
*/
export function resolveRange(period: PeriodKey, now: Date = new Date()): DateRange {
  const today = startOfDay(now)
  const tomorrow = addDays(today, 1)

  switch (period) {
    case 'today':
      return { from: today, to: tomorrow, label: 'Today' }
    case 'yesterday':
      return { from: addDays(today, -1), to: today, label: 'Yesterday' }
    case 'week':
      return { from: addDays(today, -6), to: tomorrow, label: 'Last 7 days' }
    case 'month':
      return { from: addDays(today, -29), to: tomorrow, label: 'Last 30 days' }
    case 'year':
      return { from: addDays(today, -364), to: tomorrow, label: 'Last 12 months' }
  }
}

/* Module-scoped state: one filter object shared by every widget. */
const period = ref<PeriodKey>('today')
const selectedTags = ref<string[]>([])

/*
Ticks over when the local calendar day changes, so `range` recomputes and
every dependent query re-runs. Without this a dashboard left open across
midnight keeps querying yesterday. Assigned every minute: a ref only notifies
when its value changes, so the same day's string triggers nothing.
*/
const dayKey = ref(new Date().toDateString())

window.setInterval(() => {
  dayKey.value = new Date().toDateString()
}, 60_000)

export function useFilters() {
  const range = computed(() => {
    void dayKey.value
    return resolveRange(period.value)
  })

  const activeOption = computed(
    () => PERIOD_OPTIONS.find((option) => option.key === period.value) ?? PERIOD_OPTIONS[0],
  )

  function setPeriod(next: PeriodKey): void {
    period.value = next
  }

  function toggleTag(tag: string): void {
    const index = selectedTags.value.indexOf(tag)
    if (index === -1) selectedTags.value.push(tag)
    else selectedTags.value.splice(index, 1)
  }

  return { period, selectedTags, range, activeOption, setPeriod, toggleTag }
}
