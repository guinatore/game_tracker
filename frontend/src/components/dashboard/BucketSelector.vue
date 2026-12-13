<script setup lang="ts">
import type { BucketKey } from '@/api/types'

/* Grouping of the over-time chart, among `options`. Same look as PeriodSelector. */
const bucket = defineModel<BucketKey>({ required: true })
const props = defineProps<{ options: BucketKey[] }>()

const LABELS: Record<BucketKey, string> = { hour: 'Hour', day: 'Day', week: 'Week', month: 'Month' }
</script>

<template>
  <div class="segmented" role="group" aria-label="Group by">
    <button v-for="key in props.options" :key="key" type="button" class="segmented__option"
      :class="{ 'is-selected': bucket === key }" :aria-pressed="bucket === key"
      @click="bucket = key">
      {{ LABELS[key] }}
    </button>
  </div>
</template>
