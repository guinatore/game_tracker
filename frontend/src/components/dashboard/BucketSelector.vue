<script setup lang="ts">
import type { BucketKey } from '@/api/types'

/* Grouping of the over-time chart, among `options`. Same look as PeriodSelector. */
const bucket = defineModel<BucketKey>({ required: true })
const props = defineProps<{ options: BucketKey[] }>()

const LABELS: Record<BucketKey, string> = { hour: 'Hour', day: 'Day', week: 'Week', month: 'Month' }
</script>

<template>
  <div class="bucket-selector" role="group" aria-label="Group by">
    <button v-for="key in props.options" :key="key" type="button" class="bucket-selector__option"
      :class="{ 'is-selected': bucket === key }" :aria-pressed="bucket === key"
      @click="bucket = key">
      {{ LABELS[key] }}
    </button>
  </div>
</template>

<style scoped>
.bucket-selector {
  display: inline-flex;
  gap: 2px;
  padding: 2px;
  background: var(--surface-2);
  border: 1px solid var(--border);
  border-radius: var(--radius-md);
}

.bucket-selector__option {
  border: 0;
  background: transparent;
  color: var(--text-secondary);
  font-size: 13px;
  font-weight: 500;
  padding: var(--space-2) var(--space-3);
  border-radius: var(--radius-sm);
  white-space: nowrap;
}

.bucket-selector__option:hover:not(.is-selected) {
  background: var(--surface-hover);
  color: var(--text-primary);
}

.bucket-selector__option.is-selected {
  background: var(--accent);
  color: #ffffff;
}
</style>
