<script setup lang="ts">
import { PALETTES, seriesColors } from '@/charts/palettes'
import { usePalette } from '@/composables/usePalette'

const { palette, selectPalette } = usePalette()

// Each palette with the colours the charts would give its first apps.
const options = PALETTES.map((option) => ({ ...option, preview: seriesColors(option) }))
</script>

<template>
  <fieldset class="palettes">
    <legend class="palettes__legend">Chart palette</legend>

    <label
      v-for="option in options"
      :key="option.id"
      class="palette"
      :class="{ 'is-selected': option.id === palette.id }"
    >
      <input
        type="radio"
        name="palette"
        class="palette__radio"
        :value="option.id"
        :checked="option.id === palette.id"
        @change="selectPalette(option.id)"
      />
      <span class="palette__name">{{ option.name }}</span>
      <!-- The colours of the 1st to 7th app, as the charts give them. -->
      <span class="palette__swatches" aria-hidden="true">
        <span
          v-for="(color, index) in option.preview"
          :key="index"
          class="palette__swatch"
          :style="{ background: color }"
        />
      </span>
    </label>
  </fieldset>
</template>

<style scoped>
.palettes {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(220px, 1fr));
  gap: var(--space-3);
  margin: 0;
  padding: 0;
  border: 0;
}

.palettes__legend {
  margin-bottom: var(--space-3);
  padding: 0;
  font-size: 16px;
  font-weight: 600;
  color: var(--text-secondary);
}

.palette {
  position: relative;
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
  padding: var(--space-3);
  background: var(--surface-2);
  border: 1px solid var(--border);
  border-radius: var(--radius-md);
  cursor: pointer;
}

.palette:hover {
  background: var(--surface-hover);
}

.palette.is-selected {
  border-color: var(--accent);
  box-shadow: 0 0 0 1px var(--accent);
}

/* Hidden but focusable: the card shows the choice. */
.palette__radio {
  position: absolute;
  opacity: 0;
  pointer-events: none;
}

.palette:has(.palette__radio:focus-visible) {
  outline: 2px solid var(--accent);
  outline-offset: 2px;
}

.palette__name {
  font-size: 14px;
  font-weight: 500;
}

.palette__swatches {
  display: flex;
  gap: 2px;
  height: 20px;
}

.palette__swatch {
  flex: 1;
  border-radius: 3px;
}
</style>
