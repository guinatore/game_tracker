<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { Bar } from 'vue-chartjs'
import type { ChartData, ChartOptions, TooltipItem } from 'chart.js'
import BucketSelector from '@/components/dashboard/BucketSelector.vue'
import PanelState from '@/components/ui/PanelState.vue'
import type { BucketKey, TagGroup, TimeBucket } from '@/api/types'
import { fetchTimeseries } from '@/api/client'
import { FADED_ALPHA, withAlpha } from '@/charts/color'
import { chartTheme, tooltipTheme } from '@/charts/theme'
import { OTHER_LABEL, rankEntries } from '@/charts/slices'
import { registerChartJs } from '@/charts/register'
import { useFilters } from '@/composables/useFilters'
import { usePolling } from '@/composables/usePolling'
import { DAY_FORMAT, TIME_FORMAT, fromBackendTimestamp } from '@/utils/datetime'
import { formatShort } from '@/utils/format'

const props = defineProps<{ groups: TagGroup[] }>()

registerChartJs()

const { period, range, activeOption, keepChosenApps, emptyMessage, splitRows } = useFilters()

/*
The grouping is the period's default until the user picks another one, and
goes back to the default when the period changes. Cleared synchronously so
the refetch triggered by the new range already reads the new grouping.
*/
const chosenBucket = ref<BucketKey>()
watch(
  period,
  () => {
    chosenBucket.value = undefined
  },
  { flush: 'sync' },
)

const bucket = computed<BucketKey>({
  get: () => chosenBucket.value ?? activeOption.value.bucket,
  set: (next) => {
    chosenBucket.value = next
  },
})

const { data, error, initialLoading } = usePolling(
  () => fetchTimeseries(range.value, bucket.value),
  { intervalMs: 30_000, watchSources: [range, bucket] },
)

interface Series {
  name: string
  color: string
  durations: number[]
}

/*
Same ranking and colours as the doughnut, over the whole range: the top apps or tags
keep their own series, the rest is summed bucket by bucket into "Other". A tag's
durations are its apps', summed bucket by bucket.
*/
const series = computed<Series[]>(() => {
  const timeseries = data.value
  if (!timeseries) return []

  const parts = splitRows(keepChosenApps(timeseries.series), props.groups).map((part) => {
    const durations = timeseries.buckets.map((_, index) =>
      part.rows.reduce((sum, row) => sum + row.durations[index], 0),
    )
    const seconds = durations.reduce((sum, value) => sum + value, 0)
    return { key: part.key, name: part.name, seconds, durations }
  })
  const durationsByKey = new Map(parts.map((part) => [part.key, part.durations]))
  const { named, rest } = rankEntries(parts)

  const result: Series[] = named.map((slice) => ({
    name: slice.name,
    color: slice.color,
    durations: durationsByKey.get(slice.key) ?? [],
  }))

  if (rest.length > 0) {
    result.push({
      name: OTHER_LABEL,
      color: chartTheme().other,
      durations: timeseries.buckets.map((_, index) =>
        rest.reduce((sum, entry) => sum + (durationsByKey.get(entry.key)?.[index] ?? 0), 0),
      ),
    })
  }

  return result
})

const hasData = computed(() => series.value.length > 0)

/* The series whose legend entry is under the mouse: the others fade. */
const hoveredSeries = ref<number>()

/* Labels follow the bucket the data was fetched with, not the selector. */
function axisLabel(span: TimeBucket, key: BucketKey): string {
  const start = fromBackendTimestamp(span.start)
  if (key === 'hour') return start.toLocaleTimeString(undefined, TIME_FORMAT)
  if (key === 'month') return start.toLocaleDateString(undefined, { month: 'short', year: 'numeric' })
  return start.toLocaleDateString(undefined, { day: 'numeric', month: 'short' })
}

/*
Tooltip title: the days the bucket actually covers. A first or last bucket
clipped by the range shows its real span rather than the full week or month.
*/
function spanTitle(span: TimeBucket, key: BucketKey): string {
  const first = fromBackendTimestamp(span.start)
  if (key === 'hour') {
    const end = fromBackendTimestamp(span.end)
    return `${first.toLocaleDateString(undefined, { weekday: 'long', ...DAY_FORMAT })}, ${first.toLocaleTimeString(undefined, TIME_FORMAT)}–${end.toLocaleTimeString(undefined, TIME_FORMAT)}`
  }
  // `end` is exclusive: the last covered day is the one just before it.
  const last = new Date(fromBackendTimestamp(span.end).getTime() - 1)

  if (first.toDateString() === last.toDateString()) {
    return first.toLocaleDateString(undefined, { weekday: 'long', ...DAY_FORMAT })
  }
  return `${first.toLocaleDateString(undefined, DAY_FORMAT)} – ${last.toLocaleDateString(undefined, DAY_FORMAT)}`
}

/* Minutes for hours (0 to 60), hours otherwise, so the axis lands on round ticks. */
const inMinutes = computed(() => data.value?.bucket === 'hour')

const chartData = computed<ChartData<'bar'>>(() => {
  const timeseries = data.value
  const surface = chartTheme().surface
  const unit = inMinutes.value ? 60 : 3600

  return {
    labels: timeseries ? timeseries.buckets.map((b) => axisLabel(b, timeseries.bucket)) : [],
    datasets: series.value.map((s, index) => ({
      label: s.name,
      data: s.durations.map((seconds) => seconds / unit),
      backgroundColor:
        hoveredSeries.value === undefined || hoveredSeries.value === index
          ? s.color
          : withAlpha(s.color, FADED_ALPHA),
      // A 2px surface-coloured top edge separates stacked segments, like the
      // ring between doughnut slices.
      borderColor: surface,
      borderWidth: { top: 2 },
      maxBarThickness: 24,
    })),
  }
})

const chartOptions = computed<ChartOptions<'bar'>>(() => {
  const theme = chartTheme()

  return {
    responsive: true,
    maintainAspectRatio: false,
    interaction: { mode: 'segmentOrBar', intersect: false },
    scales: {
      x: {
        stacked: true,
        grid: { display: false },
        border: { color: theme.axis },
        ticks: { color: theme.textMuted, maxRotation: 0, autoSkip: true },
      },
      y: {
        stacked: true,
        beginAtZero: true,
        grid: { color: theme.grid },
        border: { display: false },
        // An hour holds 60 min of foreground at most, one app in front at a time:
        // suggested, not fixed, as backfilled days can overlap and go past it.
        suggestedMax: inMinutes.value ? 60 : undefined,
        ticks: {
          color: theme.textMuted,
          stepSize: inMinutes.value ? 15 : undefined,
          callback: (value) => (inMinutes.value ? `${value} min` : `${value} h`),
        },
      },
    },
    plugins: {
      legend: {
        position: 'bottom',
        labels: { color: theme.textSecondary, boxWidth: 10, boxHeight: 10, padding: 12 },
        // A hidden series has nothing to stand out: the others stay as they are.
        onHover: (_, item) => {
          hoveredSeries.value = item.hidden ? undefined : item.datasetIndex
        },
        onLeave: () => {
          hoveredSeries.value = undefined
        },
      },
      tooltip: {
        ...tooltipTheme(theme),
        displayColors: true,
        position: 'barMiddle',
        // Apps with nothing in this bucket would only add zero lines.
        filter: (item: TooltipItem<'bar'>) => (item.parsed.y ?? 0) > 0,
        // Read the exact seconds back rather than converting the plotted hours.
        callbacks: {
          // The filter leaves no items on a bucket with nothing tracked: the
          // hovered bucket is read from the tooltip (`this`) instead.
          title() {
            const index = this.getActiveElements()[0].index
            const timeseries = data.value
            return timeseries ? spanTitle(timeseries.buckets[index], timeseries.bucket) : ''
          },
          label: (item: TooltipItem<'bar'>) =>
            ` ${item.dataset.label}: ${formatShort(series.value[item.datasetIndex].durations[item.dataIndex])}`,
          // The whole bar's total, also on a single segment. Series hidden from
          // the legend are left out, like they are from the bar.
          footer() {
            const index = this.getActiveElements()[0].index
            const total = series.value.reduce(
              (sum, s, datasetIndex) =>
                this.chart.isDatasetVisible(datasetIndex) ? sum + s.durations[index] : sum,
              0,
            )
            return `Total: ${formatShort(total)}`
          },
        },
      },
    },
  }
})
</script>

<template>
  <section class="panel">
    <div class="section-title">
      <h2>Activity over time</h2>
      <BucketSelector v-model="bucket" :options="activeOption.buckets" class="activity__bucket" />
    </div>

    <PanelState
      v-if="error"
      kind="error"
      message="Could not load activity over time."
      :hint="error?.message"
    />
    <PanelState v-else-if="initialLoading" kind="loading" message="Loading activity…" />
    <PanelState v-else-if="!hasData" kind="empty" :message="emptyMessage" />

    <div v-else class="activity__chart">
      <Bar :data="chartData" :options="chartOptions" />
    </div>
  </section>
</template>

<style scoped>
.activity__bucket {
  margin-left: auto;
}

.activity__chart {
  position: relative;
  height: 280px;
}
</style>
