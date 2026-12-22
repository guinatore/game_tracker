import { computed, ref } from 'vue'
import type { BucketKey, DateRange, PeriodKey, TagGroup } from '@/api/types'
import type { Entry } from '@/charts/slices'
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

/*
What the charts show the time of: each app, or each tag of one group, by its tag_group_id
(docs/tag-groups.md).
*/
export type Breakdown = 'app' | number

/* The apps with no tag in a group, in the picker and in the charts. */
export const NO_TAG_LABEL = 'No tag'

/*
The part of a group an app's time counts in: its tag in the group, or no tag. An app has
at most one tag per group, so the parts add up to the total. The only place that says
which part an app is in.
*/
function tagOf(appId: number, group: TagGroup): { key: Entry['key']; name: string } {
  const tag = group.tags.find((tag) => tag.app_ids.includes(appId))
  return tag ? { key: tag.tag_id, name: tag.name } : { key: NO_TAG_LABEL, name: NO_TAG_LABEL }
}

/* Module-scoped state: one filter object shared by every widget. */
const period = ref<PeriodKey>('today')
/* The apps shown on the Dashboard, by app_id. Empty: every app. Not saved, like the period. */
const chosenAppIds = ref<number[]>([])
/* Not saved either. */
const breakdown = ref<Breakdown>('app')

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

  /* Unticks the apps when all of them are ticked, else ticks them all: one app, or a tag's. */
  function toggleApps(appIds: number[]): void {
    const ids = chosenAppIds.value
    chosenAppIds.value = appIds.every((id) => ids.includes(id))
      ? ids.filter((id) => !appIds.includes(id))
      : [...new Set([...ids, ...appIds])]
  }

  function clearApps(): void {
    chosenAppIds.value = []
  }

  /* What a chart with no row says. */
  const emptyMessage = computed(() =>
    chosenAppIds.value.length > 0
      ? 'Nothing for these apps in this period.'
      : 'Nothing tracked for this period yet.',
  )

  /* The rows of the chosen apps, before any ranking (docs/filters.md). */
  function keepChosenApps<T extends { app_id: number }>(rows: T[]): T[] {
    const ids = chosenAppIds.value
    return ids.length === 0 ? rows : rows.filter((row) => ids.includes(row.app_id))
  }

  /* The group the charts are split by, undefined per app or when it was deleted. */
  function chosenBreakdownGroup(groups: TagGroup[]): TagGroup | undefined {
    return groups.find((group) => group.tag_group_id === breakdown.value)
  }

  /* The rows by what the charts show: one part per app, or per tag of the chosen group. */
  function splitRows<T extends { app_id: number; name: string }>(rows: T[], groups: TagGroup[]) {
    const group = chosenBreakdownGroup(groups)
    const parts = new Map<Entry['key'], { key: Entry['key']; name: string; rows: T[] }>()
    for (const row of rows) {
      const part = group ? tagOf(row.app_id, group) : { key: row.app_id, name: row.name }
      const known = parts.get(part.key)
      if (known) known.rows.push(row)
      else parts.set(part.key, { ...part, rows: [row] })
    }
    return [...parts.values()]
  }

  return {
    period,
    range,
    activeOption,
    setPeriod,
    chosenAppIds,
    toggleApps,
    clearApps,
    keepChosenApps,
    emptyMessage,
    breakdown,
    chosenBreakdownGroup,
    splitRows,
  }
}
