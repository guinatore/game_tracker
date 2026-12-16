<script setup lang="ts">
import ColorModePicker from '@/components/settings/ColorModePicker.vue'
import PalettePicker from '@/components/settings/PalettePicker.vue'

// A template only reads the component's own bindings, not globals.
const BUILD_COMMIT = __BUILD_COMMIT__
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

    <p class="muted">Build {{ BUILD_COMMIT }}</p>
  </div>
</template>
