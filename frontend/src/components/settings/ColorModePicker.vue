<script setup lang="ts">
import { colorMode, setColorMode, type ColorMode } from '@/composables/useColorMode'

const MODES: { value: ColorMode; label: string }[] = [
  { value: 'dark', label: 'Dark' },
  { value: 'light', label: 'Light' },
]
</script>

<template>
  <fieldset class="color-mode">
    <legend class="color-mode__legend">Mode</legend>

    <div class="segmented">
      <label
        v-for="mode in MODES"
        :key="mode.value"
        class="segmented__option color-mode__option"
        :class="{ 'is-selected': colorMode === mode.value }"
      >
        <input
          type="radio"
          name="color-mode"
          class="color-mode__radio"
          :value="mode.value"
          :checked="colorMode === mode.value"
          @change="setColorMode(mode.value)"
        />
        {{ mode.label }}
      </label>
    </div>
  </fieldset>
</template>

<style scoped>
.color-mode {
  margin: 0;
  padding: 0;
  border: 0;
}

.color-mode__legend {
  margin-bottom: var(--space-4);
  padding: 0;
  font-size: 16px;
  font-weight: 600;
  color: var(--text-secondary);
}

/* A label around a hidden radio, so wider than the selectors' buttons. */
.color-mode__option {
  position: relative;
  padding: var(--space-2) var(--space-4);
  cursor: pointer;
}

/* Hidden but focusable: the highlighted option shows the choice. */
.color-mode__radio {
  position: absolute;
  opacity: 0;
  pointer-events: none;
}

.color-mode__option:has(.color-mode__radio:focus-visible) {
  outline: 2px solid var(--accent);
  outline-offset: 2px;
}
</style>
