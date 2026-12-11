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

    <div class="color-mode__options">
      <label
        v-for="mode in MODES"
        :key="mode.value"
        class="color-mode__option"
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

/* The same segmented look as the period selector. */
.color-mode__options {
  display: inline-flex;
  gap: 2px;
  padding: 2px;
  background: var(--surface-2);
  border: 1px solid var(--border);
  border-radius: var(--radius-md);
}

.color-mode__option {
  position: relative;
  padding: var(--space-2) var(--space-4);
  border-radius: var(--radius-sm);
  color: var(--text-secondary);
  font-size: 13px;
  font-weight: 500;
  cursor: pointer;
}

.color-mode__option:hover:not(.is-selected) {
  background: var(--surface-hover);
  color: var(--text-primary);
}

.color-mode__option.is-selected {
  background: var(--accent);
  color: #ffffff;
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
