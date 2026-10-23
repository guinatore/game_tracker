<script setup lang="ts">
import { APPS_ENDPOINT_AVAILABLE } from '@/api/client'
import { useFilters } from '@/composables/useFilters'

/* Placeholder tags. Once /api/apps serves the registry these come from the
 * backend and the disabled state goes away. */
const PLACEHOLDER_TAGS = ['game', 'productivity', 'web', 'social']

const { selectedTags, toggleTag } = useFilters()
</script>

<template>
  <div class="tag-filter" role="group" aria-label="Tags">
    <button v-for="tag in PLACEHOLDER_TAGS" :key="tag" type="button" class="tag-filter__chip"
      :class="{ 'is-selected': selectedTags.includes(tag) }" :disabled="!APPS_ENDPOINT_AVAILABLE"
      :aria-pressed="selectedTags.includes(tag)" title="Needs the app registry and /api/apps" @click="toggleTag(tag)">
      {{ tag }}
    </button>
  </div>
</template>

<style scoped>
.tag-filter {
  display: inline-flex;
  flex-wrap: wrap;
  gap: var(--space-2);
}

.tag-filter__chip {
  border: 1px solid var(--border);
  background: var(--surface-2);
  color: var(--text-secondary);
  font-size: 12px;
  padding: var(--space-1) var(--space-3);
  border-radius: 999px;
}

.tag-filter__chip:hover:not(:disabled) {
  background: var(--surface-hover);
  color: var(--text-primary);
}

.tag-filter__chip.is-selected {
  border-color: var(--accent);
  color: var(--text-primary);
}

.tag-filter__chip:disabled {
  opacity: 0.4;
}
</style>
