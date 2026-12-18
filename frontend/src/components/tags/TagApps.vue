<script setup lang="ts">
/*
A tag's apps on one line, cut with … when they don't fit, or + when it has none. A click opens every app to tick; each tick adds the
tag to that one app or takes it off. AppTags the other way round. A cell of TagRow.
*/
import { computed, ref, useId } from 'vue'
import { addAppTag, removeAppTag } from '@/api/client'
import type { AppListItem, Tag } from '@/api/types'
import AppIcon from '@/components/ui/AppIcon.vue'
import { useDropdown } from '@/composables/useDropdown'
import { toError } from '@/utils/error'

const props = defineProps<{ tag: Tag; apps: AppListItem[] }>()
const emit = defineEmits<{ changed: [] }>()

const popoverId = useId()
const dropdown = useDropdown()
const error = ref<string>()
/* The list is drawn only while open: every app's row, for each tag, is many icons. */
const isOpen = ref(false)

const tagApps = computed(() => props.apps.filter((app) => props.tag.app_ids.includes(app.app_id)))

function onToggle(event: ToggleEvent): void {
  dropdown.onToggle(event)
  isOpen.value = event.newState === 'open'
}

async function toggle(appId: number, checked: boolean): Promise<void> {
  try {
    await (checked ? addAppTag : removeAppTag)(appId, props.tag.tag_id)
    error.value = undefined
    emit('changed')
  } catch (cause) {
    error.value = toError(cause).message
  }
}
</script>

<template>
  <button type="button" class="tag-apps" :popovertarget="popoverId" :aria-label="`Apps tagged ${tag.name}`">
    <span v-for="app in tagApps" :key="app.app_id" class="tag-apps__app">
      <AppIcon :app-id="app.app_id" :size="16" />
      {{ app.name }}
    </span>
    <span v-if="tagApps.length === 0" class="chip chip--add"></span>
  </button>
  <div :id="popoverId" popover class="dropdown panel" @toggle="onToggle">
    <template v-if="isOpen">
      <label v-for="app in apps" :key="app.app_id" class="dropdown__option">
        <input
          type="checkbox"
          :checked="tag.app_ids.includes(app.app_id)"
          @change="toggle(app.app_id, ($event.target as HTMLInputElement).checked)"
        />
        <AppIcon :app-id="app.app_id" :size="16" />
        {{ app.name }}
      </label>
    </template>
    <span v-if="error" class="error">{{ error }}</span>
  </div>
</template>

<style scoped>
/* One line: the apps that don't fit end in "…". min-width: 0 lets the button shrink
below its content in TagRow's flex cell. */
.tag-apps {
  min-width: 0;
  overflow: hidden;
  white-space: nowrap;
  text-overflow: ellipsis;
  padding: 0;
  border: none;
  background: transparent;
  text-align: left;
}

.tag-apps__app {
  display: inline-flex;
  align-items: center;
  gap: var(--space-1);
  margin-right: var(--space-3);
  vertical-align: middle;
  color: var(--text-secondary);
  font-size: 13px;
  white-space: nowrap;
}

.tag-apps:hover .tag-apps__app {
  color: var(--text-primary);
}

.tag-apps:hover .chip {
  border-color: var(--text-muted);
}
</style>
