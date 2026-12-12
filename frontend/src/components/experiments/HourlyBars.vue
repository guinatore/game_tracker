<script setup lang="ts">
/*
Stacked bars per hour of one day, from /api/experiments/hourly, which A and B
each serve from their own table (docs/hourly-activity.md). Each bar is at most
60 min: one foreground app at a time.
*/
import { computed, toRef } from 'vue'
import { Bar } from 'vue-chartjs'
import type { ChartData, ChartOptions, TooltipItem } from 'chart.js'
import PanelState from '@/components/ui/PanelState.vue'
import { getJson } from '@/api/client'
import type { AppRef } from '@/api/types'
import { withAlpha } from '@/charts/color'
import { registerChartJs } from '@/charts/register'
import { OTHER_LABEL, rankEntries } from '@/charts/slices'
import { chartTheme } from '@/charts/theme'
import { usePolling } from '@/composables/usePolling'
import { formatShort } from '@/utils/format'

registerChartJs()

const props = defineProps<{ day: string }>()
const day = toRef(props, 'day')

/* GET /api/experiments/hourly: seconds per app for each hour of the day, 24 values, hour 0 first. */
interface HourlyActivity {
  day: string
  series: (AppRef & { active: number[]; idle: number[] })[]
}

const { data, error, initialLoading } = usePolling(
  () => getJson<HourlyActivity>('/experiments/hourly', { day: day.value }),
  {
    intervalMs: 30_000,
    watchSources: [day],
  },
)

const HOURS = Array.from({ length: 24 }, (_, hour) => hour)
const pad = (n: number) => String(n).padStart(2, '0')

interface Series {
  name: string
  color: string
  seconds: number[]
}

/*
The top apps by active time, then "Other", then idle time of all apps: idle
stacks on top of active, so a bar's height is the time anything was in the
foreground.
*/
const series = computed<Series[]>(() => {
  if (!data.value) return []
  const theme = chartTheme()
  const byApp = new Map(data.value.series.map((s) => [s.app_id, s]))
  const { named, rest } = rankEntries(
    data.value.series.map((s) => ({
      appId: s.app_id,
      name: s.name,
      seconds: s.active.reduce((sum, value) => sum + value, 0),
    })),
  )

  const result: Series[] = named.map((entry) => ({
    name: entry.name,
    color: entry.color,
    seconds: byApp.get(entry.appId)?.active ?? [],
  }))
  if (rest.length > 0) {
    result.push({
      name: OTHER_LABEL,
      color: theme.other,
      seconds: HOURS.map((hour) =>
        rest.reduce((sum, entry) => sum + (byApp.get(entry.appId)?.active[hour] ?? 0), 0),
      ),
    })
  }
  result.push({
    name: 'Idle',
    color: withAlpha(theme.textMuted, 0.35),
    seconds: HOURS.map((hour) => data.value!.series.reduce((sum, s) => sum + s.idle[hour], 0)),
  })
  return result
})

const hasData = computed(() => series.value.some((s) => s.seconds.some((value) => value > 0)))

const chartData = computed<ChartData<'bar'>>(() => ({
  labels: HOURS.map((hour) => `${pad(hour)}:00`),
  datasets: series.value.map((s) => ({
    label: s.name,
    // Minutes, so the axis ends at 60.
    data: s.seconds.map((seconds) => seconds / 60),
    backgroundColor: s.color,
    borderColor: chartTheme().surface,
    borderWidth: { top: 1 },
  })),
}))

const chartOptions = computed<ChartOptions<'bar'>>(() => {
  const theme = chartTheme()
  return {
    responsive: true,
    maintainAspectRatio: false,
    interaction: { mode: 'index', intersect: false },
    scales: {
      x: {
        stacked: true,
        grid: { display: false },
        border: { color: theme.axis },
        ticks: { color: theme.textMuted, maxRotation: 0, autoSkip: true },
      },
      y: {
        stacked: true,
        min: 0,
        max: 60,
        grid: { color: theme.grid },
        border: { display: false },
        ticks: { color: theme.textMuted, stepSize: 15, callback: (value) => `${value} min` },
      },
    },
    plugins: {
      legend: {
        position: 'bottom',
        labels: { color: theme.textSecondary, boxWidth: 10, boxHeight: 10, padding: 12 },
      },
      tooltip: {
        backgroundColor: theme.surface,
        borderColor: theme.axis,
        borderWidth: 1,
        titleColor: theme.textPrimary,
        bodyColor: theme.textSecondary,
        footerColor: theme.textPrimary,
        padding: 10,
        filter: (item: TooltipItem<'bar'>) => (item.parsed.y ?? 0) > 0,
        callbacks: {
          title: (items: TooltipItem<'bar'>[]) => {
            const hour = items[0]?.dataIndex ?? 0
            return `${pad(hour)}:00 – ${pad((hour + 1) % 24)}:00`
          },
          label: (item: TooltipItem<'bar'>) =>
            ` ${item.dataset.label}: ${formatShort(series.value[item.datasetIndex].seconds[item.dataIndex])}`,
          footer: (items: TooltipItem<'bar'>[]) => {
            const total = items.reduce(
              (sum, item) => sum + series.value[item.datasetIndex].seconds[item.dataIndex],
              0,
            )
            return `In the foreground: ${formatShort(total)}`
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
      <h2>Hourly activity</h2>
    </div>

    <PanelState v-if="error" kind="error" message="Could not load the hourly counters." :hint="error?.message" />
    <PanelState v-else-if="initialLoading" kind="loading" message="Loading…" />
    <PanelState
      v-else-if="!hasData"
      kind="empty"
      message="Nothing recorded this day."
      hint="Counted from the deploy of this experiment on: older days are empty."
    />
    <div v-else class="hourly__chart">
      <Bar :data="chartData" :options="chartOptions" />
    </div>
  </section>
</template>

<style scoped>
.hourly__chart {
  position: relative;
  height: 280px;
}
</style>
