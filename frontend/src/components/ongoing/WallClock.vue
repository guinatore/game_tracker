<script setup lang="ts">
/*
The time of day, to read at a glance from a second monitor. No seconds: nothing
moves while you play. useLiveClock's value is monotonic, not the time of day, so
it only gives the tick: each tick reads new Date().
*/
import { computed, ref, watch } from 'vue'
import { useLiveClock } from '@/composables/useLiveClock'
import { TIME_FORMAT } from '@/utils/datetime'

const now = ref(new Date())
watch(useLiveClock(), () => {
  now.value = new Date()
})

const time = computed(() => now.value.toLocaleTimeString(undefined, TIME_FORMAT))
const date = computed(() =>
  now.value.toLocaleDateString(undefined, { weekday: 'long', day: 'numeric', month: 'long' }),
)
</script>

<template>
  <section class="panel wall-clock">
    <span class="wall-clock__time">{{ time }}</span>
    <span class="muted">{{ date }}</span>
  </section>
</template>

<style scoped>
.wall-clock {
  display: flex;
  align-items: baseline;
  gap: var(--space-4);
}

.wall-clock__time {
  font-size: 48px;
  font-weight: 600;
  line-height: 1;
  letter-spacing: -0.02em;
  font-variant-numeric: tabular-nums;
}
</style>
