import { computed, ref } from 'vue'
import type { AppTag, BucketKey, DateRange, PeriodKey } from '@/api/types'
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
/*
The apps the Dashboard shows: those chosen by id and those of the chosen tags. Both
empty: every app. Not saved, like the period.
*/
const chosenAppIds = ref<number[]>([])
const chosenTagIds = ref<number[]>([])
/* Every tag with its apps, as the app picker last read them from /api/apps. */
const tags = ref<AppTag[]>([])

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

  /* The ids of the apps shown, when isFiltered. */
  const shownAppIds = computed(() => {
    const ofTags = tags.value.filter((tag) => chosenTagIds.value.includes(tag.tag_id))
    return new Set([...chosenAppIds.value, ...ofTags.flatMap((tag) => tag.app_ids)])
  })

  const isFiltered = computed(() => chosenAppIds.value.length + chosenTagIds.value.length > 0)

  function toggleTag(tagId: number): void {
    const ids = chosenTagIds.value
    chosenTagIds.value = ids.includes(tagId) ? ids.filter((id) => id !== tagId) : [...ids, tagId]
  }

  function toggleApp(appId: number): void {
    if (!shownAppIds.value.has(appId)) {
      chosenAppIds.value = [...chosenAppIds.value, appId]
      return
    }
    // Unticking an app of a chosen tag replaces the tag by its other apps.
    const replaced = tags.value.filter(
      (tag) => chosenTagIds.value.includes(tag.tag_id) && tag.app_ids.includes(appId),
    )
    chosenTagIds.value = chosenTagIds.value.filter(
      (id) => !replaced.some((tag) => tag.tag_id === id),
    )
    const kept = new Set([...chosenAppIds.value, ...replaced.flatMap((tag) => tag.app_ids)])
    kept.delete(appId)
    chosenAppIds.value = [...kept]
  }

  function clearApps(): void {
    chosenAppIds.value = []
    chosenTagIds.value = []
  }

  /* What a chart with no row says. */
  const emptyMessage = computed(() =>
    isFiltered.value
      ? 'Nothing for these apps in this period.'
      : 'Nothing tracked for this period yet.',
  )

  /* The rows of the chosen apps, before any ranking (docs/filters.md). */
  function keepChosenApps<T extends { app_id: number }>(rows: T[]): T[] {
    const ids = shownAppIds.value
    return isFiltered.value ? rows.filter((row) => ids.has(row.app_id)) : rows
  }

  return {
    period,
    range,
    activeOption,
    setPeriod,
    tags,
    chosenTagIds,
    shownAppIds,
    isFiltered,
    toggleTag,
    toggleApp,
    clearApps,
    keepChosenApps,
    emptyMessage,
  }
}
