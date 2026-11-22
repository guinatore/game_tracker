<script setup lang="ts">
import { computed } from 'vue'
import ActivityOverTime from '@/components/dashboard/ActivityOverTime.vue'
import DistributionPie from '@/components/dashboard/DistributionPie.vue'
import PeriodSelector from '@/components/dashboard/PeriodSelector.vue'
import PanelState from '@/components/ui/PanelState.vue'
import TagFilter from '@/components/dashboard/TagFilter.vue'
import TopApps from '@/components/dashboard/TopApps.vue'
import { fetchAppTotals } from '@/api/client'
import type { Entry } from '@/charts/slices'
import { useFilters } from '@/composables/useFilters'
import { usePolling } from '@/composables/usePolling'

const { range } = useFilters()

/* Refetch on the interval AND whenever the range changes. */
const { data, error, initialLoading, reconciledAt } = usePolling(
  () => fetchAppTotals(range.value),
  { intervalMs: 30_000, watchSources: [range] },
)

const totals = computed(() => data.value ?? [])
const hasData = computed(() => totals.value.length > 0)

const entries = computed<Entry[]>(() =>
  totals.value.map((total) => ({
    appId: total.app_id,
    name: total.name,
    seconds: total.duration,
  })),
)
</script>

<template>
  <div class="stack">
    <!-- Filters sit in one row above every chart they drive. -->
    <div class="filters">
      <PeriodSelector />
      <TagFilter />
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
      message="Nothing tracked for this period yet."
    />

    <template v-else>
      <TopApps :totals="totals" :reconciled-at="reconciledAt" />

      <section class="panel">
        <div class="section-title">
          <h2>Time per app</h2>
          <span class="muted">{{ range.label }}</span>
        </div>
        <DistributionPie :entries="entries" />
      </section>
    </template>

    <ActivityOverTime />
  </div>
</template>

<style scoped>
.stack {
  display: flex;
  flex-direction: column;
  gap: var(--space-5);
}

.filters {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: var(--space-4);
}

.filters__range {
  margin-left: auto;
  font-size: 13px;
}
</style>
