<script setup lang="ts">
/** Shared empty / error / loading body for a panel. Keeps every panel's
 *  non-data states looking the same instead of each inventing its own. */
defineProps<{
  kind: 'loading' | 'empty' | 'error' | 'pending'
  message: string
  hint?: string
}>()
</script>

<template>
  <div class="panel-state" :class="`panel-state--${kind}`">
    <p class="panel-state__message">{{ message }}</p>
    <p v-if="hint" class="panel-state__hint">{{ hint }}</p>
  </div>
</template>

<style scoped>
.panel-state {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: var(--space-1);
  padding: var(--space-6) var(--space-4);
  text-align: center;
  min-height: 120px;
}

.panel-state__message {
  margin: 0;
  color: var(--text-secondary);
  font-size: 14px;
}

.panel-state--error .panel-state__message {
  color: var(--critical);
}

.panel-state--pending .panel-state__message {
  color: var(--text-muted);
}

.panel-state__hint {
  margin: 0;
  color: var(--text-muted);
  font-size: 12px;
  max-width: 42ch;
}
</style>
