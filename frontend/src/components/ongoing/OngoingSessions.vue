<script setup lang="ts">
import { computed } from 'vue'
import SessionCard from './SessionCard.vue'
import PanelState from '@/components/ui/PanelState.vue'
import { fetchOngoing } from '@/api/client'
import { usePolling } from '@/composables/usePolling'

/* Reconcile with the backend every 30s; the cards tick locally in between. */
const { data, error, initialLoading, reconciledAt } = usePolling(fetchOngoing, {
  intervalMs: 30_000,
})

const sessions = computed(() =>
  [...(data.value ?? [])].sort(
    (a, b) => b.activity_duration_seconds - a.activity_duration_seconds,
  ),
)
</script>

<template>
  <section class="panel">
    <div class="section-title">
      <h2>Ongoing sessions</h2>
      <span class="muted">{{ sessions.length }} open</span>
    </div>

    <PanelState
      v-if="error"
      kind="error"
      message="Could not reach the backend."
      :hint="error?.message"
    />
    <PanelState v-else-if="initialLoading" kind="loading" message="Loading sessions…" />
    <PanelState
      v-else-if="sessions.length === 0"
      kind="empty"
      message="No sessions right now."
      hint="Start the poller with `python -m poller` and open an app."
    />

    <div v-else class="ongoing-grid">
      <SessionCard
        v-for="session in sessions"
        :key="`${session.app_id} ${session.started_at}`"
        :app-id="session.app_id"
        :name="session.name"
        :activity-seconds="session.activity_duration_seconds"
        :is-foreground-window="session.is_foreground_window"
        :is-idle="session.is_idle"
        :reconciled-at="reconciledAt"
      />
    </div>
  </section>
</template>

<style scoped>
.ongoing-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(210px, 1fr));
  gap: var(--space-3);
}
</style>
