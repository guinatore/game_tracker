<script setup lang="ts">
/*
One day, what was in the foreground and in what order. The dashboard's Activity
over time has when, per hour.
*/
import { computed, ref } from 'vue'
import { addDays, fromDayString, toDayString } from '@/utils/datetime'
import TimelineChart from '@/components/timeline/TimelineChart.vue'

const today = toDayString(new Date())
/* The day shown, as the date input's "YYYY-MM-DD". */
const day = ref(today)

function shiftDay(days: number): void {
  day.value = toDayString(addDays(fromDayString(day.value), days))
}

const isToday = computed(() => day.value === today)
</script>

<template>
  <div class="stack">
    <div class="filters">
      <h1>Timeline</h1>
      <div class="day-picker">
        <button type="button" class="day-picker__step" aria-label="Previous day" @click="shiftDay(-1)">‹</button>
        <input v-model="day" type="date" class="day-picker__input" :max="today" required />
        <button
          type="button"
          class="day-picker__step"
          aria-label="Next day"
          :disabled="isToday"
          @click="shiftDay(1)"
        >
          ›
        </button>
      </div>
    </div>

    <TimelineChart :day="day" />
  </div>
</template>

<style scoped>
.stack {
  display: flex;
  flex-direction: column;
  gap: var(--space-5);
}

.filters {
  display: flex;
  align-items: center;
  gap: var(--space-4);
}

.day-picker {
  display: inline-flex;
  align-items: center;
  gap: 2px;
  margin-left: auto;
  padding: 2px;
  background: var(--surface-2);
  border: 1px solid var(--border);
  border-radius: var(--radius-md);
}

.day-picker__step,
.day-picker__input {
  border: 0;
  background: transparent;
  color: var(--text-secondary);
  font: inherit;
  font-size: 13px;
  padding: var(--space-2) var(--space-3);
  border-radius: var(--radius-sm);
}

.day-picker__step:hover:not(:disabled) {
  background: var(--surface-hover);
  color: var(--text-primary);
}

.day-picker__step:disabled {
  opacity: 0.4;
}
</style>
