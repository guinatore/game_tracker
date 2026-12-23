<script setup lang="ts">
import { computed, ref } from 'vue'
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

/* "Other" is last when there is one: a click on its row lists the entries it sums. */
const other = computed(() => slices.value.at(-1)?.folded)
const otherIndex = computed(() => slices.value.length - 1)
const isOtherOpen = ref(false)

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
  <div class="distribution" :class="{ 'distribution--open': isOtherOpen && other }">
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
    <ul class="distribution__legend" @mouseleave="hoveredSlice = undefined">
      <li
        v-for="(slice, index) in slices"
        :key="slice.key ?? OTHER_LABEL"
        class="distribution__item"
        :class="{ 'distribution__item--hovered': hoveredSlice === index }"
        @mouseenter="hoveredSlice = index"
      >
        <span class="distribution__swatch" :style="{ background: slice.color }" aria-hidden="true" />
        <button
          v-if="slice.folded"
          type="button"
          class="distribution__name distribution__toggle"
          :aria-expanded="isOtherOpen"
          @click="isOtherOpen = !isOtherOpen"
        >
          {{ slice.name }}
        </button>
        <span v-else class="distribution__name" :title="slice.name">{{ slice.name }}</span>
        <span class="distribution__value">{{ formatShort(slice.seconds) }}</span>
        <span class="distribution__share">{{ share(slice.seconds) }}</span>
      </li>
      <!-- Part of the "Other" slice: hovering one highlights it. -->
      <template v-if="isOtherOpen">
        <li
          v-for="entry in other"
          :key="entry.key"
          class="distribution__item distribution__item--folded"
          @mouseenter="hoveredSlice = otherIndex"
        >
          <span />
          <span class="distribution__name" :title="entry.name">{{ entry.name }}</span>
          <span class="distribution__value">{{ formatShort(entry.seconds) }}</span>
          <span class="distribution__share">{{ share(entry.seconds) }}</span>
        </li>
      </template>
    </ul>
  </div>
</template>

<style scoped>
.distribution {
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
  height: 240px;
}

/* A long legend: the chart stays at its top and in sight while the page scrolls. */
.distribution--open {
  align-items: start;
}

.distribution--open .distribution__chart {
  position: sticky;
  top: var(--space-4);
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

.distribution__legend {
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

.distribution__toggle {
  padding: 0;
  border: 0;
  background: transparent;
  font: inherit;
  text-align: left;
  cursor: pointer;
}

/* Drawn here, out of the row's text: aria-expanded already says it. */
.distribution__toggle::after {
  content: ' ▸';
}

.distribution__toggle[aria-expanded='true']::after {
  content: ' ▾';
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
</style>
