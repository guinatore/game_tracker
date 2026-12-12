<script setup lang="ts">
/*
A timeline of one day, what was in the foreground and in what order
(docs/hourly-activity.md). One lane per app: a faint bar while it was open, solid
while it was in the foreground and active, pale while idle. Foreground time comes in
buckets of a few minutes, so alt-tabs don't cut the bars into slivers.

Chart.js has no timeline chart type: these are floating bars ([start, end] instead of a
value) on a horizontal bar chart, with the datasets drawn over each other in
each lane rather than side by side.
*/
import { computed } from 'vue'
import { Bar } from 'vue-chartjs'
import type { ChartData, ChartOptions, TooltipItem } from 'chart.js'
import PanelState from '@/components/ui/PanelState.vue'
import { fetchTimeline } from '@/api/client'
import { withAlpha } from '@/charts/color'
import { registerChartJs } from '@/charts/register'
import { rankEntries } from '@/charts/slices'
import { chartTheme, seriesPalette } from '@/charts/theme'
import { usePolling } from '@/composables/usePolling'
import { formatShort } from '@/utils/format'

registerChartJs()

const props = defineProps<{ day: string }>()

const { data, error, initialLoading } = usePolling(
  () => fetchTimeline(props.day),
  {
    intervalMs: 30_000,
    watchSources: [() => props.day],
  },
)

/*
A bar: x is its [start, end] in hours, y its lane's label.

The lanes' labels are the app ids, as strings, and the axis shows the names. A y
that isn't exactly one label, or a label used twice (two apps can share a name),
makes Chart.js take the bar's position in its dataset as its lane instead.
*/
interface Span {
  x: [number, number]
  y: string
  color: string
}

/* Name and colour per app. Same ranking as the other charts, by active time. */
const lanes = computed(() => {
  const apps = data.value?.apps ?? []
  const { named } = rankEntries(
    apps.map((app) => ({ appId: app.app_id, name: app.name, seconds: app.duration })),
  )
  const colors = new Map(named.map((entry) => [entry.appId, entry.color]))
  return new Map(
    apps.map((app) => [app.app_id, { name: app.name, color: colors.get(app.app_id) ?? chartTheme().other }]),
  )
})

/* The legend's colour: the palette's first, the top lane's, just under it. */
const keyColor = computed(() => seriesPalette()[0] ?? chartTheme().other)

function toSpan(span: { app_id: number; start: number; end: number }, alpha: number): Span {
  const lane = lanes.value.get(span.app_id)!
  return { x: [span.start, span.end], y: String(span.app_id), color: withAlpha(lane.color, alpha) }
}

/* A lane's label, its app id, to the app's name. */
function laneName(label: string): string {
  return lanes.value.get(Number(label))?.name ?? label
}

const hasData = computed(() => (data.value?.apps.length ?? 0) > 0)

/* Zoom on the hours with something in them: on a whole day, 1 px is about 90 s. */
const hourRange = computed(() => {
  const spans = [...(data.value?.open ?? []), ...(data.value?.foreground ?? [])]
  if (spans.length === 0) return { min: 0, max: 24 }
  return {
    min: Math.floor(Math.min(...spans.map((s) => s.start))),
    max: Math.max(1, Math.ceil(Math.max(...spans.map((s) => s.end)))),
  }
})

const DATASETS = ['Open', 'Active', 'Idle'] as const

const chartData = computed<ChartData<'bar', Span[]>>(() => {
  const timeline = data.value
  const datasets = [
    // Drawn first, under the others: a higher order is drawn earlier.
    { label: DATASETS[0], data: timeline?.open.map((s) => toSpan(s, 0.22)) ?? [], order: 3, barPercentage: 0.9 },
    {
      label: DATASETS[1],
      data: timeline?.foreground.filter((s) => !s.is_idle).map((s) => toSpan(s, 1)) ?? [],
      order: 1,
      // 87% of the open bars (0.9): active time takes most of the lane, open time
      // still shows around it.
      barPercentage: 0.78,
    },
    {
      label: DATASETS[2],
      data: timeline?.foreground.filter((s) => s.is_idle).map((s) => toSpan(s, 0.5)) ?? [],
      order: 2,
      barPercentage: 0.78,
    },
  ]
  return {
    labels: timeline?.apps.map((app) => String(app.app_id)) ?? [],
    datasets: datasets.map((dataset) => ({
      ...dataset,
      // In the same lane, over each other.
      grouped: false,
      categoryPercentage: 1,
      backgroundColor: dataset.data.map((span) => span.color),
      // A sliver of a few seconds still shows.
      minBarLength: 1,
    })),
  }
})

/*
Chart.js reads {x, y} objects, but vue-chartjs's <Bar> only types the default
data points (numbers, [start, end] pairs). Same object, typed as <Bar> wants it.
*/
const barData = computed(() => chartData.value as unknown as ChartData<'bar'>)

const pad = (n: number) => String(n).padStart(2, '0')

/* 14.5 → "14:30". */
function clock(hours: number): string {
  const minutes = Math.round(hours * 60)
  return `${pad(Math.floor(minutes / 60) % 24)}:${pad(minutes % 60)}`
}

const chartOptions = computed<ChartOptions<'bar'>>(() => {
  const theme = chartTheme()
  return {
    indexAxis: 'y',
    responsive: true,
    maintainAspectRatio: false,
    animation: false,
    interaction: { mode: 'nearest', intersect: true },
    scales: {
      x: {
        type: 'linear',
        min: hourRange.value.min,
        max: hourRange.value.max,
        grid: { color: theme.grid },
        border: { color: theme.axis },
        ticks: { color: theme.textMuted, stepSize: 1, callback: (value) => `${pad(Number(value))}:00` },
      },
      y: {
        grid: { display: false },
        border: { color: theme.axis },
        ticks: {
          color: theme.textSecondary,
          // A category axis passes the label's index.
          callback: (_value, index) => laneName(String(data.value?.apps[index]?.app_id ?? '')),
        },
      },
    },
    plugins: {
      legend: { display: false },
      tooltip: {
        backgroundColor: theme.surface,
        borderColor: theme.axis,
        borderWidth: 1,
        titleColor: theme.textPrimary,
        bodyColor: theme.textSecondary,
        padding: 10,
        displayColors: false,
        callbacks: {
          title: (items: TooltipItem<'bar'>[]) => laneName(String(items[0]?.label ?? '')),
          label: (item: TooltipItem<'bar'>) => {
            const [start, end] = (item.raw as Span).x
            return `${item.dataset.label}: ${clock(start)} – ${clock(end)} (${formatShort((end - start) * 3600)})`
          },
        },
      },
    },
  }
})

/* Room for every lane: 28 px each, plus the time axis. */
const chartHeight = computed(() => `${(data.value?.apps.length ?? 0) * 28 + 40}px`)
</script>

<template>
  <section class="panel">
    <div class="section-title">
      <h2>Apps over the day</h2>
      <span class="timeline__key muted" :style="{ '--key-color': keyColor }">
        <span class="timeline__swatch timeline__swatch--open" /> open
        <span class="timeline__swatch" /> active
        <span class="timeline__swatch timeline__swatch--idle" /> idle
      </span>
    </div>

    <PanelState v-if="error" kind="error" message="Could not load the foreground intervals." :hint="error?.message" />
    <PanelState v-else-if="initialLoading" kind="loading" message="Loading…" />
    <PanelState v-else-if="!hasData" kind="empty" message="Nothing recorded this day." />
    <div v-else class="timeline__chart" :style="{ height: chartHeight }">
      <Bar :data="barData" :options="chartOptions" />
    </div>
  </section>
</template>

<style scoped>
.timeline__key {
  margin-left: auto;
  display: inline-flex;
  align-items: center;
  gap: var(--space-2);
  font-size: 12px;
}

.timeline__swatch {
  display: inline-block;
  width: 10px;
  height: 10px;
  border-radius: 2px;
  background: var(--key-color);
}

.timeline__swatch--open {
  opacity: 0.22;
}

.timeline__swatch--idle {
  opacity: 0.5;
}

.timeline__chart {
  position: relative;
}
</style>
