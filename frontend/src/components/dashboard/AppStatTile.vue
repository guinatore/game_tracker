<script setup lang="ts">
/*
 An app's stat tile: its icon and name, a value, optional additionnal details.
*/
import AppIcon from '@/components/ui/AppIcon.vue'

withDefaults(
  defineProps<{
    appId: number
    label: string
    value: string
    color?: string
    detail?: string
    focused?: boolean  // True while the app is in the foreground right now.
    idle?: boolean  // In the foreground, with no input for 5 minutes. Shown over focused.
  }>(),
  { color: undefined, detail: undefined, focused: false, idle: false },
)
</script>

<template>
  <div class="stat-tile" :class="{ 'is-focused': focused && !idle, 'is-idle': idle }">
    <div class="stat-tile__label">
      <span v-if="color" class="stat-tile__dot" :style="{ background: color }" aria-hidden="true" />
      <AppIcon :app-id="appId" />
      <span class="stat-tile__name" :title="label">{{ label }}</span>
      <span v-if="idle" class="stat-tile__badge stat-tile__badge--idle"
        title="In the foreground, no input for 5 minutes">afk</span>
      <span v-else-if="focused" class="stat-tile__badge" title="In the foreground now">focused</span>
    </div>
    <div class="stat-tile__content">
        <div>
            <div class="stat-tile__value">{{ value }}</div>
            <div v-if="detail" class="stat-tile__detail">{{ detail }}</div>
        </div>
        <img v-if="focused" src="../../img/Scavputer.gif" width="62px">
    </div>
  </div>
</template>

<style scoped>
.stat-tile {
  background: var(--surface-2);
  border: 1px solid var(--border);
  border-radius: var(--radius-md);
  padding: var(--space-4);
  min-width: 0;
}

.stat-tile.is-focused {
  border-color: color-mix(in srgb, var(--good) 45%, transparent);
}

.stat-tile.is-idle {
  border-color: color-mix(in srgb, var(--warning) 45%, transparent);
}

.stat-tile__label {
  display: flex;
  align-items: center;
  gap: var(--space-2);
  min-width: 0;
}

.stat-tile__dot {
  width: 10px;
  height: 10px;
  border-radius: 50%;
  flex: none;
}

.stat-tile__name {
  color: var(--text-secondary);
  font-size: 13px;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.stat-tile__badge {
  margin-left: auto;
  flex: none;
  font-size: 10px;
  letter-spacing: 0.06em;
  text-transform: uppercase;
  color: var(--good);
}

.stat-tile__badge--idle {
  color: var(--warning);
}

.stat-tile__content {
  display: flex;
  justify-content: space-between;
}

.stat-tile__value {
  margin-top: var(--space-2);
  font-size: 28px;
  font-weight: 600;
  line-height: 1.15;
}

.stat-tile__detail {
  margin-top: var(--space-1);
  font-size: 12px;
  color: var(--text-muted);
}
</style>
