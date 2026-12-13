<script setup lang="ts">
import { computed } from 'vue'
import { PALETTE_GROUPS, PALETTES, seriesColors } from '@/charts/palettes'
import type { Entry } from '@/charts/slices'
import DistributionPie from '@/components/dashboard/DistributionPie.vue'
import { usePalette } from '@/composables/usePalette'

const { palette, selectPalette, reversed, setReversed } = usePalette()

/*
Made-up totals for the preview, in the dashboard's donut: 9 apps, so the 7 that
get a colour (SERIES_COUNT) and "Other" all show.
*/
const PREVIEW_HOURS = [6, 4, 3, 2.2, 1.5, 1, 0.7, 0.4, 0.3]
const previewEntries: Entry[] = PREVIEW_HOURS.map((hours, index) => ({
  appId: index + 1,
  name: `App ${index + 1}`,
  seconds: hours * 3600,
}))

// Each group with its palettes, and the colours the charts would give their first apps.
const groups = computed(() =>
  PALETTE_GROUPS.map((group) => ({
    name: group,
    options: PALETTES.filter((option) => option.group === group).map((option) => ({
      ...option,
      preview: seriesColors(option, reversed.value),
    })),
  })),
)
</script>

<template>
  <fieldset class="palettes">
    <legend class="palettes__legend">Chart palette</legend>

    <section class="palettes__preview">
      <h3 class="palettes__group-name">Preview</h3>
      <DistributionPie :entries="previewEntries" />
    </section>

    <label class="palettes__reverse">
      <input
        type="checkbox"
        :checked="reversed"
        @change="setReversed(($event.target as HTMLInputElement).checked)"
      />
      Reverse the colour order
    </label>

    <div v-for="group in groups" :key="group.name" class="palettes__group">
      <h3 class="palettes__group-name">{{ group.name }}</h3>

      <div class="palettes__grid">
        <label
          v-for="option in group.options"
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
      </div>
    </div>
  </fieldset>
</template>

<style scoped>
.palettes {
  display: flex;
  flex-direction: column;
  gap: var(--space-5);
  margin: 0;
  padding: 0;
  border: 0;
}

.palettes__legend {
  margin-bottom: var(--space-4);
  padding: 0;
  font-size: 16px;
  font-weight: 600;
  color: var(--text-secondary);
}

.palettes__reverse {
  display: inline-flex;
  align-items: center;
  gap: var(--space-2);
  font-size: 14px;
  color: var(--text-secondary);
  cursor: pointer;
}

.palettes__preview {
  max-width: 560px;
  padding: var(--space-4);
  border: 1px solid var(--border);
  border-radius: var(--radius-md);
}

.palettes__group-name {
  margin-bottom: var(--space-2);
  font-size: 13px;
  font-weight: 500;
  color: var(--text-muted);
}

.palettes__grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(200px, 1fr));
  gap: var(--space-3);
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
