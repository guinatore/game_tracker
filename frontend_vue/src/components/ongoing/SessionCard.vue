<script setup lang="ts">
import { computed } from 'vue'
import { secondsSince, useLiveClock } from '@/composables/useLiveClock'
import { formatDuration } from '@/utils/format'

const props = defineProps<{
  name: string
  /** Foreground seconds as of the last reconcile. */
  activitySeconds: number
  /** Wall-clock seconds since the session opened, as of the last reconcile. */
  openSinceSeconds: number
  isActiveWindow: boolean
  /** performance.now() of the last reconcile. */
  reconciledAt: number
}>()

const now = useLiveClock()
const elapsed = computed(() => secondsSince(props.reconciledAt, now.value))

/* Foreground time only advances while the window is actually in front;
 * "open since" advances regardless. */
const activity = computed(
  () => props.activitySeconds + (props.isActiveWindow ? elapsed.value : 0),
)
const openSince = computed(() => props.openSinceSeconds + elapsed.value)
</script>

<template>
  <article class="session-card" :class="{ 'is-active': isActiveWindow }">
    <header class="session-card__head">
      <h3 class="session-card__name" :title="name">{{ name }}</h3>
      <span v-if="isActiveWindow" class="session-card__badge">focused</span>
    </header>

    <p class="session-card__chrono">{{ formatDuration(activity) }}</p>
    <p class="session-card__open">Open for {{ formatDuration(openSince) }}</p>
  </article>
</template>

<style scoped>
.session-card {
  background: var(--surface-2);
  border: 1px solid var(--border);
  border-left: 3px solid var(--axis);
  border-radius: var(--radius-md);
  padding: var(--space-4);
  min-width: 200px;
}

.session-card.is-active {
  border-left-color: var(--good);
}

.session-card__head {
  display: flex;
  align-items: center;
  gap: var(--space-2);
  min-width: 0;
}

.session-card__name {
  font-size: 15px;
  font-weight: 600;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.session-card__badge {
  margin-left: auto;
  flex: none;
  font-size: 10px;
  letter-spacing: 0.06em;
  text-transform: uppercase;
  color: var(--good);
}

.session-card__chrono {
  margin: var(--space-3) 0 0;
  font-size: 26px;
  font-weight: 600;
  line-height: 1.1;
}

.session-card__open {
  margin: var(--space-1) 0 0;
  font-size: 12px;
  color: var(--text-muted);
}
</style>
