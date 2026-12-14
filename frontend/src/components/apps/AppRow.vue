<script setup lang="ts">
/*
An app's name, as text to edit. Saved when the field changes: Enter, or leaving it.
A renamed app shows its default name beside, and × to go back to it. With the
sources shown, where the default name comes from, and the exe path.
*/
import { computed, ref } from 'vue'
import { setAppDisplayName } from '@/api/client'
import type { AppListItem } from '@/api/types'
import AppIcon from '@/components/ui/AppIcon.vue'
import { DAY_FORMAT, TIME_FORMAT, fromBackendTimestamp } from '@/utils/datetime'

const props = defineProps<{ app: AppListItem; showSources: boolean }>()

const NAME_SOURCES: Record<AppListItem['default_name_source'], string> = {
  steam: 'Steam',
  version_info: 'Exe details',
  stem: 'File name',
}
const emit = defineEmits<{ renamed: [] }>()

const error = ref<string>()

const lastSeen = computed(() =>
  props.app.last_seen_at === null
    ? ''
    : fromBackendTimestamp(props.app.last_seen_at).toLocaleString(undefined, { ...DAY_FORMAT, ...TIME_FORMAT }),
)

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
    <template v-if="showSources">
      <span class="muted app-row__source">{{ NAME_SOURCES[app.default_name_source] }}</span>
      <span class="muted app-row__path" :title="app.exe_path ?? undefined">{{ app.exe_path }}</span>
    </template>
    <span v-if="app.is_open" class="app-row__seen app-row__seen--open">open</span>
    <span v-else class="muted app-row__seen">{{ lastSeen }}</span>
  </div>
</template>

<style scoped>
.app-row {
  display: flex;
  align-items: center;
  gap: var(--space-3);
  /* The highlight overflows the content, which stays aligned with the section titles. */
  margin: 0 calc(-1 * var(--space-2));
  padding: var(--space-1) var(--space-2);
  border-radius: var(--radius-sm);
  font-size: 14px;
}

.app-row:hover {
  background: var(--surface-hover);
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

.app-row__source {
  flex: none;
  /* The longest source, "Exe details", so the paths after it line up. */
  width: 6em;
  font-size: 13px;
}

.app-row__path {
  flex: 1 1 0;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-size: 13px;
}

.app-row__seen {
  flex: none;
  margin-left: auto;
  font-size: 13px;
}

.app-row__seen--open {
  color: var(--good);
}
</style>
