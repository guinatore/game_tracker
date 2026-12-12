<script setup lang="ts">
/*
Charts on trial, side by side on one day: the one we keep moves to the
dashboard, the others are dropped with their commits (docs/hourly-activity.md).
*/
import { computed, ref } from 'vue'
import { addDays, startOfDay } from '@/utils/datetime'
import HourlyBars from '@/components/experiments/HourlyBars.vue'
// EXPERIMENT A
// EXPERIMENT B

/* The day shown, as the date input's "YYYY-MM-DD". */
function toDayString(date: Date): string {
  const pad = (n: number) => String(n).padStart(2, '0')
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`
}

const today = toDayString(new Date())
const day = ref(today)

function shiftDay(days: number): void {
  const [year, month, date] = day.value.split('-').map(Number)
  day.value = toDayString(addDays(startOfDay(new Date(year, month - 1, date)), days))
}

const isToday = computed(() => day.value === today)
</script>

<template>
  <div class="stack">
    <div class="filters">
      <h1>Experiments</h1>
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

    <p class="muted hint">Hourly activity, two ways of recording it. Pick one in a few days.</p>

    <HourlyBars :day="day" />

    <!-- EXPERIMENT A -->

    <!-- EXPERIMENT B -->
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

.hint {
  margin: 0;
  font-size: 13px;
}
</style>
