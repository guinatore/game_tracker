<script setup lang="ts">
/*
An app's name, as text to edit. Saved when the field changes: Enter, or leaving it.
Enter also leaves it, to show the edit is done. A renamed app shows × in the field, to
go back to its default name. Then its tag in each group. With the sources shown, where
the default name comes from, and the exe path. A row of AppsView's grid: one cell per
column.
*/
import { computed } from 'vue'
import { setAppDisplayName } from '@/api/client'
import type { AppListItem, TagGroup } from '@/api/types'
import AppTags from '@/components/apps/AppTags.vue'
import AppIcon from '@/components/ui/AppIcon.vue'
import { useWrite } from '@/composables/useWrite'
import { DAY_FORMAT, TIME_FORMAT, fromBackendTimestamp } from '@/utils/datetime'

const props = defineProps<{ app: AppListItem; groups: TagGroup[]; showSources: boolean }>()

const NAME_SOURCES: Record<AppListItem['default_name_source'], string> = {
  steam: 'Steam',
  epic: 'Epic Games',
  windows: 'Windows',
  version_info: 'Exe details',
  stem: 'File name',
}
const emit = defineEmits<{ changed: [] }>()

const { error, send } = useWrite(() => emit('changed'))

const lastSeen = computed(() =>
  props.app.last_seen_at === null
    ? ''
    : fromBackendTimestamp(props.app.last_seen_at).toLocaleString(undefined, { ...DAY_FORMAT, ...TIME_FORMAT }),
)

function save(displayName: string | null): void {
  send(setAppDisplayName(props.app.app_id, displayName))
}
</script>

<template>
  <div class="app-row">
    <div class="app-row__names">
      <AppIcon :app-id="app.app_id" />
      <div class="app-row__name">
        <input
          class="field"
          :value="app.name"
          :aria-label="`Name of ${app.default_name}`"
          @change="save(($event.target as HTMLInputElement).value)"
          @keydown.enter="($event.target as HTMLInputElement).blur()"
        />
        <button
          v-if="app.display_name !== null"
          type="button"
          class="icon-button"
          :title="`Back to ${app.default_name}`"
          :aria-label="`Back to ${app.default_name}`"
          @click="save(null)"
        >
          ×
        </button>
      </div>
      <span v-if="error" class="error">{{ error }}</span>
    </div>
    <AppTags
      v-for="group in groups"
      :key="group.tag_group_id"
      :app="app"
      :group="group"
      @changed="emit('changed')"
    />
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
  grid-column: 1 / -1;
  display: grid;
  grid-template-columns: subgrid;
  align-items: center;
  /* The highlight overflows the content, which stays aligned with the section titles. */
  margin: 0 calc(-1 * var(--space-2));
  padding: var(--space-1) var(--space-2);
  border-radius: var(--radius-sm);
  font-size: 14px;
}

.app-row:hover {
  background: var(--surface-hover);
}

.app-row__names {
  display: flex;
  align-items: center;
  gap: var(--space-3);
  min-width: 0;
}

/* The field and its × share one cell: the × sits over the field's right end. */
.app-row__name {
  display: grid;
  align-items: center;
  width: 320px;
}

.app-row__name > * {
  grid-area: 1 / 1;
}

.app-row__name .field {
  padding-right: var(--space-5);
}

.app-row__name .icon-button {
  justify-self: end;
}

.app-row__source {
  font-size: 13px;
}

.app-row__path {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-size: 13px;
}

.app-row__seen {
  justify-self: end;
  font-size: 13px;
}

.app-row__seen--open {
  color: var(--good);
}
</style>
