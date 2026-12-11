<script setup lang="ts">
import PalettePicker from '@/components/settings/PalettePicker.vue'
</script>

<template>
  <div class="stack">
    <h1>Settings</h1>

    <section class="panel">
      <PalettePicker />
      <p class="muted hint">Saved in this browser. The charts change right away.</p>
    </section>
  </div>
</template>

<style scoped>
.stack {
  display: flex;
  flex-direction: column;
  gap: var(--space-5);
}

.hint {
  margin: var(--space-4) 0 0;
  font-size: 13px;
}
</style>
