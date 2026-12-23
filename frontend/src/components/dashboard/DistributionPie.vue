<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { Doughnut } from 'vue-chartjs'
import type { ChartData, ChartOptions, TooltipItem } from 'chart.js'
import { FADED_ALPHA, withAlpha } from '@/charts/color'
import { chartTheme, tooltipTheme } from '@/charts/theme'
import { OTHER_LABEL, toSlices, type Entry } from '@/charts/slices'
import { registerChartJs } from '@/charts/register'
import { formatPercent, formatShort } from '@/utils/format'

const props = defineProps<{
  entries: Entry[]
}>()

registerChartJs()

const slices = computed(() => toSlices(props.entries))
const total = computed(() => slices.value.reduce((sum, slice) => sum + slice.seconds, 0))

/*
The slice under the mouse, on the chart or as a legend row: the other slices fade
and its row is highlighted.
*/
const hoveredSlice = ref<number>()

/*
The legend's rows: each slice, then the entries "Other" sums, under it with no colour.
Each row highlights its slice.
*/
const rows = computed(() =>
  slices.value.flatMap((slice, sliceIndex) => [
    { ...slice, sliceIndex, isFolded: false },
    ...(slice.folded ?? []).map((entry) => ({ ...entry, color: undefined, sliceIndex, isFolded: true })),
  ]),
)

/* The lines that fit beside the chart. With more rows, one of them is the pager. */
const LINES_PER_PAGE = 8
const rowsPerPage = computed(() =>
  rows.value.length <= LINES_PER_PAGE ? LINES_PER_PAGE : LINES_PER_PAGE - 1,
)
/* The rows of each page. A page that starts with folded rows repeats their slice on top. */
const pages = computed(() => {
  const pages: (typeof rows.value)[] = []
  let slice = rows.value[0]
  for (const row of rows.value) {
    if (!row.isFolded) slice = row
    if (pages.length === 0 || pages[pages.length - 1].length === rowsPerPage.value) {
      pages.push(row.isFolded ? [slice] : [])
    }
    pages[pages.length - 1].push(row)
  }
  return pages
})
const pageCount = computed(() => pages.value.length)
const page = ref(0)
const pageRows = computed(() => pages.value[page.value])

// Other entries (a period, a filter): back to the first page. Sorted, so a poll that
// only reorders them keeps the page.
watch(
  () => props.entries.map((entry) => entry.key).sort().join(),
  () => {
    page.value = 0
  },
)

const chartData = computed<ChartData<'doughnut'>>(() => ({
  labels: slices.value.map((slice) => slice.name),
  datasets: [
    {
      data: slices.value.map((slice) => slice.seconds),
      backgroundColor: slices.value.map((slice, index) =>
        hoveredSlice.value === undefined || hoveredSlice.value === index
          ? slice.color
          : withAlpha(slice.color, FADED_ALPHA),
      ),
      // A 2px ring in the surface colour separates adjacent slices without
      // adding a visible outline.
      borderColor: chartTheme().surface,
      borderWidth: 2,
      hoverOffset: 6,
    },
  ],
}))

const chartOptions = computed<ChartOptions<'doughnut'>>(() => {
  const theme = chartTheme()

  return {
    responsive: true,
    maintainAspectRatio: false,
    cutout: '62%',
    onHover: (_, elements) => {
      hoveredSlice.value = elements[0]?.index
    },
    plugins: {
      // Own legend below - it shows durations and shares, which the built-in
      // one cannot.
      legend: { display: false },
      tooltip: {
        ...tooltipTheme(theme),
        displayColors: true,
        // Manually reformat the tooltip, by default is the unformatted value.
        // We retrieve it with item.parsed.
        callbacks: {
          label: (item: TooltipItem<'doughnut'>) => ` ${formatShort(item.parsed)} · ${share(item.parsed)}`
        },
      },
    },
  }
})

function share(seconds: number): string {
  return total.value > 0 ? formatPercent(seconds / total.value) : '—'
}
</script>

<template>
  <div class="distribution">
    <div class="distribution__chart">
      <Doughnut :data="chartData" :options="chartOptions" />
      <div class="distribution__center">
        <span class="distribution__total">{{ formatShort(total) }}</span>
        <span class="distribution__total-label">tracked</span>
      </div>
    </div>

    <!-- Doubles as the table view: every slice carries its own value, so the
         chart never relies on color alone. -->
    <!-- Cleared on leaving the list, not a row: the gap between two rows keeps the last. -->
    <div class="distribution__legend" :class="{ 'distribution__legend--paged': pageCount > 1 }">
      <ul class="distribution__rows" @mouseleave="hoveredSlice = undefined">
        <li
          v-for="row in pageRows"
          :key="row.key ?? OTHER_LABEL"
          class="distribution__item"
          :class="{
            'distribution__item--hovered': hoveredSlice === row.sliceIndex && !row.isFolded,
            'distribution__item--folded': row.isFolded,
          }"
          @mouseenter="hoveredSlice = row.sliceIndex"
        >
          <span class="distribution__swatch" :style="{ background: row.color }" aria-hidden="true" />
          <span class="distribution__name" :title="row.name">{{ row.name }}</span>
          <span class="distribution__value">{{ formatShort(row.seconds) }}</span>
          <span class="distribution__share">{{ share(row.seconds) }}</span>
        </li>
      </ul>

      <div v-if="pageCount > 1" class="distribution__pager">
        <button type="button" class="icon-button" aria-label="Previous page" :disabled="page === 0" @click="page--">‹</button>
        {{ page + 1 }} / {{ pageCount }}
        <button
          type="button"
          class="icon-button"
          aria-label="Next page"
          :disabled="page === pageCount - 1"
          @click="page++"
        >
          ›
        </button>
      </div>
    </div>
  </div>
</template>

<style scoped>
.distribution {
  /* The chart's height, which the legend keeps: its rows go on pages instead. */
  --distribution-height: 240px;
  display: grid;
  grid-template-columns: minmax(200px, 260px) minmax(220px, 1fr);
  gap: var(--space-5);
  align-items: center;
}

@media (width <= 720px) {
  .distribution {
    grid-template-columns: 1fr;
  }
}

.distribution__chart {
  position: relative;
  height: var(--distribution-height);
}

.distribution__chart canvas {
  /* giving the canvas (root element of the chart) a position
   to be able to specify its z-index */
  position: relative;
  z-index: 1; /* above the center text */
}

.distribution__center {
  position: absolute;
  inset: 0;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  pointer-events: none;
}

.distribution__total {
  font-size: 24px;
  font-weight: 600;
}

.distribution__total-label {
  font-size: 11px;
  letter-spacing: 0.06em;
  text-transform: uppercase;
  color: var(--text-muted);
}

/* Paged, the legend keeps its height on the last page too: the pager stays put. */
.distribution__legend--paged {
  display: flex;
  flex-direction: column;
  height: var(--distribution-height);
}

.distribution__rows {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.distribution__item {
  display: grid;
  grid-template-columns: 10px minmax(0, 1fr) auto 44px;
  align-items: center;
  gap: var(--space-3);
  padding: var(--space-1) var(--space-2);
  border-radius: var(--radius-sm);
  font-size: 13px;
}

.distribution__item--hovered,
.distribution__item--folded:hover {
  background: var(--surface-hover);
}

.distribution__swatch {
  width: 10px;
  height: 10px;
  border-radius: 2px;
}

.distribution__name {
  color: var(--text-secondary);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.distribution__item--folded .distribution__name {
  padding-left: var(--space-3);
}

.distribution__value {
  font-variant-numeric: tabular-nums;
  color: var(--text-primary);
}

.distribution__share {
  font-variant-numeric: tabular-nums;
  color: var(--text-muted);
  text-align: right;
}

.distribution__pager {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: var(--space-2);
  margin-top: auto;
  font-size: 13px;
  font-variant-numeric: tabular-nums;
  color: var(--text-muted);
}

.distribution__pager .icon-button:disabled {
  opacity: 0.4;
}
</style>
