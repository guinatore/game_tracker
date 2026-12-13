<script setup lang="ts">
import { PERIOD_OPTIONS, useFilters } from '@/composables/useFilters'

const { period, setPeriod } = useFilters()
</script>

<template>
  <div class="segmented" role="group" aria-label="Time period">
    <button v-for="option in PERIOD_OPTIONS" :key="option.key" type="button" class="segmented__option"
      :class="{ 'is-selected': period === option.key }"
      :aria-pressed="period === option.key"
      @click="setPeriod(option.key)">
      {{ option.label }}
    </button>
  </div>
</template>
