<script setup lang="ts">
import { computed } from 'vue'
import AppStatTile from '@/components/dashboard/AppStatTile.vue'
import type { AppTotal } from '@/api/types'
import { rankEntries } from '@/charts/slices'
import { chartTheme } from '@/charts/theme'
import { secondsSince, useLiveClock } from '@/composables/useLiveClock'
import { formatPercent, formatShort } from '@/utils/format'

const props = defineProps<{
  totals: AppTotal[]
  /** performance.now() of the last reconcile, so tiles tick between fetches. */
  reconciledAt: number
  count?: number
}>()

const now = useLiveClock()
const elapsed = computed(() => secondsSince(props.reconciledAt, now.value))

const ranked = computed(() =>
  [...props.totals].sort((a, b) => b.duration - a.duration),
)

/* Colour follows the entity's rank in the *full* list, matching the pie, so an
 * app keeps its colour between the tiles and the chart. */
const colors = computed(() => {
  const { named } = rankEntries(
    props.totals.map((total) => ({ key: total.app_id, name: total.name, seconds: total.duration })),
  )
  return new Map(named.map((entry) => [entry.key, entry.color]))
})

const grandTotal = computed(() =>
  ranked.value.reduce((sum, entry) => sum + entry.duration, 0),
)

const top = computed(() =>
  ranked.value.slice(0, props.count ?? 3).map((entry) => {
    // Active time only advances while the app is in front and not idle, as on the Live page.
    const seconds =
      entry.duration + (entry.is_foreground_window && !entry.is_idle ? elapsed.value : 0)

    return {
      appId: entry.app_id,
      name: entry.name,
      color: colors.value.get(entry.app_id) ?? chartTheme().other,
      focused: entry.is_foreground_window,
      idle: entry.is_idle,
      value: formatShort(seconds),
      detail:
        grandTotal.value > 0
          ? `${formatPercent(entry.duration / grandTotal.value)} of tracked time`
          : undefined,
    }
  }),
)
</script>

<template>
  <div class="top-apps">
    <AppStatTile
      v-for="app in top"
      :key="app.appId"
      :app-id="app.appId"
      :label="app.name"
      :value="app.value"
      :color="app.color"
      :detail="app.detail"
      :focused="app.focused"
      :idle="app.idle"
    />
  </div>
</template>

<style scoped>
.top-apps {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
  gap: var(--space-3);
}
</style>
