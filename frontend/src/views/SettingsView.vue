<script setup lang="ts">
import ColorModePicker from '@/components/settings/ColorModePicker.vue'
import PalettePicker from '@/components/settings/PalettePicker.vue'
</script>

<template>
  <div class="stack">
    <h1>Settings</h1>

    <section class="panel">
      <ColorModePicker />
    </section>

    <section class="panel">
      <PalettePicker />
    </section>

    <p class="muted hint">Saved in this browser. Changes apply right away.</p>
  </div>
</template>

<style scoped>
.stack {
  display: flex;
  flex-direction: column;
  gap: var(--space-5);
}

.hint {
  margin: 0;
  font-size: 13px;
}
</style>
