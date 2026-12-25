<script setup lang="ts">
import ColorModePicker from '@/components/settings/ColorModePicker.vue'
import PalettePicker from '@/components/settings/PalettePicker.vue'

// A template only reads the component's own bindings, not globals.
const BUILD_COMMIT = __BUILD_COMMIT__
const BUILD_VERSION = __BUILD_VERSION__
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

    <p class="muted">Version {{ BUILD_VERSION }}, build {{ BUILD_COMMIT }}</p>
  </div>
</template>
