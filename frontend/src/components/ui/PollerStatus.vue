<script setup lang="ts">
import { computed, watchEffect } from 'vue'
import { fetchPollerStatus } from '@/api/client'
import type { PollerStatus } from '@/api/types'
import { usePolling } from '@/composables/usePolling'
import { DAY_FORMAT, TIME_FORMAT, fromBackendTimestamp, startOfDay } from '@/utils/datetime'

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

// The time of day when the pause started today, else its day too.
const pausedSince = computed(() => {
  if (!data.value?.paused_at) return undefined
  const pausedAt = fromBackendTimestamp(data.value.paused_at)
  const format = pausedAt >= startOfDay(new Date()) ? TIME_FORMAT : { ...DAY_FORMAT, ...TIME_FORMAT }
  return pausedAt.toLocaleString(undefined, format)
})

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
  <p v-if="status" class="poller-status" :class="`poller-status--${status}`">
    {{ STATUSES[status].label }}
    <span v-if="pausedSince" class="poller-status__since">since {{ pausedSince }}</span>
  </p>
</template>

<style scoped>
.poller-status {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0 var(--space-2);
  margin: 0;
  padding: 0 var(--space-3);
  color: var(--text-secondary);
  font-size: 13px;
}

.poller-status::before {
  content: '';
  width: 8px;
  height: 8px;
  flex-shrink: 0;
  border-radius: 50%;
  background: var(--good);
}

.poller-status__since {
  color: var(--text-muted);
  white-space: nowrap;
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
</style>
