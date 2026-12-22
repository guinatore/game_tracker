<script setup lang="ts">
import { computed } from 'vue'
import ActivityOverTime from '@/components/dashboard/ActivityOverTime.vue'
import AppPicker from '@/components/dashboard/AppPicker.vue'
import BreakdownSelector from '@/components/dashboard/BreakdownSelector.vue'
import DistributionPie from '@/components/dashboard/DistributionPie.vue'
import PeriodSelector from '@/components/dashboard/PeriodSelector.vue'
import PanelState from '@/components/ui/PanelState.vue'
import TopApps from '@/components/dashboard/TopApps.vue'
import { fetchAppTotals, fetchTagGroups } from '@/api/client'
import type { Entry } from '@/charts/slices'
import { useFilters } from '@/composables/useFilters'
import { usePolling } from '@/composables/usePolling'

const { range, keepChosenApps, emptyMessage, chosenBreakdownGroup, splitRows } = useFilters()

/* Refetch on the interval AND whenever the range changes. The groups split the charts. */
const { data, error, initialLoading, reconciledAt } = usePolling(
  () => Promise.all([fetchAppTotals(range.value), fetchTagGroups()]),
  { intervalMs: 30_000, watchSources: [range] },
)

const totals = computed(() => data.value?.[0] ?? [])
const groups = computed(() => data.value?.[1] ?? [])
const shownTotals = computed(() => keepChosenApps(totals.value))
const hasData = computed(() => shownTotals.value.length > 0)

const entries = computed<Entry[]>(() =>
  splitRows(shownTotals.value, groups.value).map((part) => ({
    key: part.key,
    name: part.name,
    seconds: part.rows.reduce((sum, total) => sum + total.duration, 0),
  })),
)
</script>

<template>
  <div class="stack">
    <!-- Filters sit in one row above every chart they drive. -->
    <div class="filters">
      <PeriodSelector />
      <AppPicker :totals="totals" :groups="groups" />
      <BreakdownSelector :groups="groups" />
      <span class="filters__range muted">{{ range.label }}</span>
    </div>

    <PanelState
      v-if="error"
      kind="error"
      message="Could not reach the backend."
      :hint="error?.message"
    />
    <PanelState v-else-if="initialLoading" kind="loading" message="Loading activity…" />
    <PanelState
      v-else-if="!hasData"
      kind="empty"
      :message="emptyMessage"
    />

    <template v-else>
      <TopApps :totals="shownTotals" :reconciled-at="reconciledAt" />

      <section class="panel">
        <div class="section-title">
          <h2>Time per {{ chosenBreakdownGroup(groups)?.name ?? 'app' }}</h2>
          <span class="muted">{{ range.label }}</span>
        </div>
        <DistributionPie :entries="entries" />
      </section>
    </template>

    <ActivityOverTime :groups="groups" />
  </div>
</template>

<style scoped>
.filters__range {
  margin-left: auto;
  font-size: 13px;
}
</style>
