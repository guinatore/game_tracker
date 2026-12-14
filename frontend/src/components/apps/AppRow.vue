<script setup lang="ts">
/*
An app's name, as text to edit. Saved when the field changes: Enter, or leaving it.
A renamed app shows its default name beside, and × to go back to it.
*/
import { ref } from 'vue'
import { setAppDisplayName } from '@/api/client'
import type { AppListItem } from '@/api/types'
import AppIcon from '@/components/ui/AppIcon.vue'

const props = defineProps<{ app: AppListItem }>()
const emit = defineEmits<{ renamed: [] }>()

const error = ref<string>()

async function save(displayName: string | null): Promise<void> {
  try {
    await setAppDisplayName(props.app.app_id, displayName)
    error.value = undefined
    emit('renamed')
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : String(cause)
  }
}
</script>

<template>
  <div class="app-row">
    <AppIcon :app-id="app.app_id" />
    <input
      class="app-row__name"
      :value="app.name"
      :aria-label="`Name of ${app.default_name}`"
      @change="save(($event.target as HTMLInputElement).value)"
    />
    <template v-if="app.display_name !== null">
      <button type="button" class="app-row__reset" :aria-label="`Back to ${app.default_name}`" @click="save(null)">
        ×
      </button>
      <span class="muted app-row__default">{{ app.default_name }}</span>
    </template>
    <span v-if="error" class="app-row__error">{{ error }}</span>
  </div>
</template>

<style scoped>
.app-row {
  display: flex;
  align-items: center;
  gap: var(--space-3);
  padding: var(--space-1) 0;
  font-size: 14px;
}

.app-row__name {
  flex: 0 1 320px;
  min-width: 0;
  font: inherit;
  color: var(--text-primary);
  background: var(--surface-2);
  border: 1px solid var(--border);
  border-radius: var(--radius-sm);
  padding: var(--space-1) var(--space-2);
}

.app-row__reset {
  border: 0;
  background: transparent;
  color: var(--text-muted);
  font-size: 18px;
  line-height: 1;
  padding: 0 var(--space-1);
}

.app-row__reset:hover {
  color: var(--text-primary);
}

.app-row__default {
  font-size: 13px;
}

.app-row__error {
  color: var(--critical);
  font-size: 13px;
}
</style>
