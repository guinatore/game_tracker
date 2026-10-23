<script setup lang="ts">
import { PERIOD_OPTIONS, useFilters } from '@/composables/useFilters'

/* 
Unsupported periods stay visible but disabled rather than hidden: the layout
is already final, and enabling them is a flag flip in api/client.ts once
/api/summary exists. 
*/
const { period, setPeriod } = useFilters()
</script>

<template>
  <div class="period-selector" role="group" aria-label="Time period">
    <button v-for="option in PERIOD_OPTIONS" :key="option.key" type="button" class="period-selector__option"
      :class="{ 'is-selected': period === option.key }" :disabled="!option.supported"
      :aria-pressed="period === option.key"
      :title="option.supported ? undefined : 'Needs a range-aware /api/summary endpoint'"
      @click="setPeriod(option.key)">
      {{ option.label }}
    </button>
  </div>
</template>

<style scoped>
.period-selector {
  display: inline-flex;
  gap: 2px;
  padding: 2px;
  background: var(--surface-2);
  border: 1px solid var(--border);
  border-radius: var(--radius-md);
}

.period-selector__option {
  border: 0;
  background: transparent;
  color: var(--text-secondary);
  font-size: 13px;
  font-weight: 500;
  padding: var(--space-2) var(--space-3);
  border-radius: var(--radius-sm);
  white-space: nowrap;
}

.period-selector__option:hover:not(:disabled):not(.is-selected) {
  background: var(--surface-hover);
  color: var(--text-primary);
}

.period-selector__option.is-selected {
  background: var(--accent);
  color: #ffffff;
}

.period-selector__option:disabled {
  color: var(--text-muted);
  opacity: 0.45;
}
</style>
