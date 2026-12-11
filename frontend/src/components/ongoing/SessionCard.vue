<script setup lang="ts">
import { computed } from 'vue'
import AppIcon from '@/components/ui/AppIcon.vue'
import { secondsSince, useLiveClock } from '@/composables/useLiveClock'
import { formatDuration } from '@/utils/format'

const props = defineProps<{
  appId: number
  name: string
  /** Active seconds (foreground, with recent input) as of the last reconcile. */
  activitySeconds: number
  isForegroundWindow: boolean
  /** In the foreground, with no input for 5 minutes. */
  isIdle: boolean
  /** performance.now() of the last reconcile. */
  reconciledAt: number
}>()

const now = useLiveClock()
const elapsed = computed(() => secondsSince(props.reconciledAt, now.value))

/* Active time only advances while the window is in front and not idle. */
const activity = computed(
  () => props.activitySeconds + (props.isForegroundWindow && !props.isIdle ? elapsed.value : 0),
)
</script>

<template>
  <article class="session-card" :class="{ 'is-foreground': isForegroundWindow, 'is-idle': isIdle }">
    <header class="session-card__head">
      <AppIcon :app-id="appId" />
      <h3 class="session-card__name" :title="name">{{ name }}</h3>
      <span v-if="isIdle" class="session-card__badge session-card__badge--idle">afk</span>
      <span v-else-if="isForegroundWindow" class="session-card__badge">focused</span>
    </header>

    <div class="session-card__content">
        <p class="session-card__chrono">{{ formatDuration(activity) }}</p>
        <img v-if="isForegroundWindow" src="../../img/Scavputer.gif" width="40px">
    </div>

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

.session-card.is-foreground {
  border-left-color: var(--good);
}

.session-card.is-idle {
  border-left-color: var(--warning);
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

.session-card__badge--idle {
  color: var(--warning);
}

.session-card__content {
  display: flex;
  justify-content: space-between;
}

.session-card__chrono {
  margin: var(--space-3) 0 0;
  font-size: 26px;
  font-weight: 600;
  line-height: 1.1;
}
</style>
