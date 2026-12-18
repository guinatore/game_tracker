<script setup lang="ts">
import { computed, watchEffect } from 'vue'
import { fetchPollerStatus } from '@/api/client'
import type { PollerStatus } from '@/api/types'
import { usePolling } from '@/composables/usePolling'

/*
The poller's status in the sidebar, the tab's title and its icon. The icons are
the tray's discs (poller/tray.py), red when no poller runs.
*/
const STATUSES: Record<PollerStatus['status'], { label: string; favicon: string }> = {
  tracking: { label: 'Tracking', favicon: '/favicon.svg' },
  paused: { label: 'Paused', favicon: '/favicon-paused.svg' },
  not_running: { label: 'Not running', favicon: '/favicon-not-running.svg' },
}
const APP_TITLE = 'Game Tracker'

// The poller notifies a pause and a resume; a stopped poller can't, so the
// interval polling shows it, within 30 s.
const { data } = usePolling(fetchPollerStatus)
const status = computed(() => data.value?.status)

const favicon = document.querySelector<HTMLLinkElement>('link[rel="icon"]')!

watchEffect(() => {
  if (status.value === undefined) return
  const { label, favicon: href } = STATUSES[status.value]
  // The status first: a narrow tab cuts the end of its title.
  document.title = status.value === 'tracking' ? APP_TITLE : `${label} · ${APP_TITLE}`
  favicon.href = href
})
</script>

<template>
  <p
    v-if="status"
    class="poller-status"
    :class="`poller-status--${status}`"
    :title="STATUSES[status].label"
  >
    <span class="poller-status__label">{{ STATUSES[status].label }}</span>
  </p>
</template>

<style scoped>
.poller-status {
  display: flex;
  align-items: center;
  gap: var(--space-2);
  margin: 0;
  padding: 0 var(--space-3);
  color: var(--text-secondary);
  font-size: 13px;
}

.poller-status::before {
  content: '';
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: var(--good);
}

.poller-status--paused::before {
  background: var(--text-muted);
}

.poller-status--not_running {
  color: var(--critical);
}

.poller-status--not_running::before {
  background: var(--critical);
}

/* The sidebar's top bar (App.vue): the disc alone, its label in the tooltip. */
@media (max-width: 720px) {
  .poller-status {
    padding: 0;
  }

  .poller-status__label {
    display: none;
  }
}
</style>
