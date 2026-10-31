<script setup lang="ts">
import type { BucketKey } from '@/api/types'

/* Grouping of the over-time chart. Same look as PeriodSelector. */
const bucket = defineModel<BucketKey>({ required: true })

const BUCKET_OPTIONS: { key: BucketKey; label: string }[] = [
  { key: 'day', label: 'Day' },
  { key: 'week', label: 'Week' },
  { key: 'month', label: 'Month' },
]
</script>

<template>
  <div class="bucket-selector" role="group" aria-label="Group by">
    <button v-for="option in BUCKET_OPTIONS" :key="option.key" type="button" class="bucket-selector__option"
      :class="{ 'is-selected': bucket === option.key }" :aria-pressed="bucket === option.key"
      @click="bucket = option.key">
      {{ option.label }}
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
