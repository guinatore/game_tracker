<script setup lang="ts">
import PanelState from '@/components/ui/PanelState.vue'
import { TIMESERIES_ENDPOINT_AVAILABLE } from '@/api/client'
import { useFilters } from '@/composables/useFilters'

/*
 * Placeholder for the over-time bar chart.
 *
 * Deliberately renders an explanatory state rather than invented data: the
 * backend has no endpoint that can split activity into time buckets yet.
 */
const { activeOption } = useFilters()
</script>

<template>
  <section class="panel">
    <div class="section-title">
      <h2>Activity over time</h2>
      <span class="muted">by {{ activeOption.bucket }}</span>
    </div>

    <PanelState
      v-if="!TIMESERIES_ENDPOINT_AVAILABLE"
      kind="pending"
      message="Waiting on /api/timeseries."
      hint="Needs a backend endpoint that groups activity into buckets."
    />
  </section>
</template>
