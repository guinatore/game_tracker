<script setup lang="ts">
/*
A tag group: its name, as text to edit, saved when the field changes, like a tag's
(TagRow), and × to delete it with its tags, but for the default group. Then its tags,
and a field to create one in it.
A panel of TagsView.
*/
import { createTag, deleteTagGroup, renameTagGroup } from '@/api/client'
import type { AppListItem, TagGroup } from '@/api/types'
import TagRow from '@/components/tags/TagRow.vue'
import { useWrite } from '@/composables/useWrite'

const props = defineProps<{ group: TagGroup; apps: AppListItem[] }>()
const emit = defineEmits<{ changed: [] }>()

const { error, send } = useWrite(() => emit('changed'))

function rename(input: HTMLInputElement): void {
  // A group can't be nameless: the field shows its name again.
  if (input.value.trim() === '') {
    input.value = props.group.name
    return
  }
  send(renameTagGroup(props.group.tag_group_id, input.value))
}

function remove(): void {
  const tags = props.group.tags.length
  if (confirm(`Delete the group "${props.group.name}" and its ${tags} tags?`)) {
    send(deleteTagGroup(props.group.tag_group_id))
  }
}

async function create(input: HTMLInputElement): Promise<void> {
  // Emptying the field is no new tag.
  if (input.value.trim() === '') return
  await send(createTag(props.group.tag_group_id, input.value))
  if (!error.value) input.value = ''
}
</script>

<template>
  <section class="panel">
    <div class="section-title tag-group__title">
      <input
        class="field tag-group__name"
        :value="group.name"
        :aria-label="`Name of the group ${group.name}`"
        @change="rename($event.target as HTMLInputElement)"
        @keydown.enter="($event.target as HTMLInputElement).blur()"
      />
      <button
        v-if="!group.is_default"
        type="button"
        class="icon-button"
        :aria-label="`Delete the group ${group.name}`"
        @click="remove"
      >
        ×
      </button>
      <span v-if="error" class="error">{{ error }}</span>
    </div>
    <div class="tag-group__list">
      <TagRow v-for="tag in group.tags" :key="tag.tag_id" :tag="tag" :apps="apps" @changed="emit('changed')" />
      <div class="tag-group__new">
        <input
          class="field"
          placeholder="New tag"
          :aria-label="`New tag in ${group.name}`"
          @change="create($event.target as HTMLInputElement)"
        />
      </div>
    </div>
  </section>
</template>

<style scoped>
.tag-group__title {
  align-items: center;
}

/* The group's name reads as the panel's title. */
.tag-group__name {
  font-size: 16px;
  font-weight: 600;
}

/* One grid, so the rows' columns line up: each TagRow is a subgrid of it. Columns: the
colour, the name, the app count, the apps, the delete button. */
.tag-group__list {
  display: grid;
  grid-template-columns: auto 12em auto minmax(0, 1fr) auto;
  column-gap: var(--space-3);
  row-gap: var(--space-1);
}

.tag-group__new {
  grid-column: 1 / -1;
  display: grid;
  grid-template-columns: subgrid;
  align-items: center;
  margin-top: var(--space-3);
  font-size: 14px;
}

.tag-group__new > .field {
  grid-column: 2;
}
</style>
