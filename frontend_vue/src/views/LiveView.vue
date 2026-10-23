<script setup lang="ts">
import OngoingSessions from '@/components/ongoing/OngoingSessions.vue'
</script>

<template>
  <div class="stack">
    <OngoingSessions />
  </div>
</template>

<style scoped>
.stack {
  display: flex;
  flex-direction: column;
  gap: var(--space-5);
}
</style>
