<script setup lang="ts">
/*
A tag's colour, then its name, as text to edit, saved when the field changes: Enter, or
leaving it. Then its app count, its apps, and × to delete it, for a tag a person created.
A row of TagsView's grid: one cell per column.
TagsView's grid: one cell per column.
*/
import { ref } from 'vue'
import { deleteTag, renameTag } from '@/api/client'
import type { AppListItem, Tag } from '@/api/types'
import TagApps from '@/components/tags/TagApps.vue'
import TagColorPicker from '@/components/tags/TagColorPicker.vue'

const props = defineProps<{ tag: Tag; apps: AppListItem[] }>()
const emit = defineEmits<{ changed: [] }>()

const error = ref<string>()

async function send(request: Promise<void>): Promise<void> {
  try {
    await request
    error.value = undefined
    emit('changed')
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : String(cause)
  }
}

function rename(input: HTMLInputElement): void {
  // A tag can't be nameless: the field shows its name again.
  if (input.value.trim() === '') {
    input.value = props.tag.name
    return
  }
  send(renameTag(props.tag.tag_id, input.value))
}

function remove(): void {
  if (confirm(`Delete the tag "${props.tag.name}"?`)) send(deleteTag(props.tag.tag_id))
}
</script>

<template>
  <div class="tag-row">
    <TagColorPicker :tag="tag" @changed="emit('changed')" />
    <input
      class="field"
      :value="tag.name"
      :aria-label="`Name of the tag ${tag.name}`"
      @change="rename($event.target as HTMLInputElement)"
    />
    <span class="muted tag-row__count">({{ tag.app_ids.length }})</span>
    <div class="tag-row__apps">
      <TagApps :tag="tag" :apps="apps" @changed="emit('changed')" />
      <span v-if="error" class="error">{{ error }}</span>
    </div>
    <button
      v-if="!tag.is_default"
      type="button"
      class="icon-button"
      :aria-label="`Delete the tag ${tag.name}`"
      @click="remove"
    >
      ×
    </button>
  </div>
</template>

<style scoped>
.tag-row {
  grid-column: 1 / -1;
  display: grid;
  grid-template-columns: subgrid;
  align-items: center;
  /* The highlight overflows the content, as on the Apps page. */
  margin: 0 calc(-1 * var(--space-2));
  padding: var(--space-1) var(--space-2);
  border-radius: var(--radius-sm);
  font-size: 14px;
}

.tag-row:hover {
  background: var(--surface-hover);
}

.tag-row__count {
  justify-self: end;
  font-size: 13px;
}

.tag-row__apps {
  display: flex;
  align-items: center;
  gap: var(--space-3);
  min-width: 0;
}
</style>
