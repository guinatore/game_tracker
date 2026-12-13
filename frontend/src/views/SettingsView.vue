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
  </div>
</template>
