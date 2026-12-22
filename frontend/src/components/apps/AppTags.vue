<script setup lang="ts">
/*
An app's tag in one group, as a chip, or + when it has none. A click opens the group's
tags to pick one, or none. A cell of AppRow, one per group.
*/
import { computed, useId } from 'vue'
import { addAppTag, removeAppTag } from '@/api/client'
import type { AppListItem, TagGroup } from '@/api/types'
import { useDropdown } from '@/composables/useDropdown'
import { useWrite } from '@/composables/useWrite'

const props = defineProps<{ app: AppListItem; group: TagGroup }>()
const emit = defineEmits<{ changed: [] }>()

/* The same app is in both sections of the Apps page: each cell needs its own popover id. */
const popoverId = useId()
const { onToggle } = useDropdown()
const { error, send } = useWrite(() => emit('changed'))

const appTag = computed(() => props.group.tags.find((tag) => props.app.tag_ids.includes(tag.tag_id)))

function removeTag(): void {
  if (appTag.value) send(removeAppTag(props.app.app_id, appTag.value.tag_id))
}
</script>

<template>
  <button
    type="button"
    class="app-tags"
    :popovertarget="popoverId"
    :aria-label="`${group.name} of ${app.name}`"
  >
    <span v-if="appTag" class="chip" :data-tag-color="appTag.color">{{ appTag.name }}</span>
    <span v-else class="chip chip--add"></span>
  </button>
  <div :id="popoverId" popover class="dropdown panel" @toggle="onToggle">
    <!-- A radio's change fires only when it becomes the checked one. -->
    <label class="dropdown__option">
      <input type="radio" :name="popoverId" :checked="!appTag" @change="removeTag" />
      <span class="muted">None</span>
    </label>
    <label v-for="tag in group.tags" :key="tag.tag_id" class="dropdown__option">
      <input
        type="radio"
        :name="popoverId"
        :checked="tag === appTag"
        @change="send(addAppTag(app.app_id, tag.tag_id))"
      />
      <span class="chip" :data-tag-color="tag.color">{{ tag.name }}</span>
    </label>
    <span v-if="error" class="error">{{ error }}</span>
  </div>
</template>

<style scoped>
.app-tags {
  justify-self: start;
  padding: 0;
  border: none;
  background: transparent;
}

/* The text's colour: grey on a chip with no colour, the tag's on the others. */
.app-tags:hover .chip {
  border-color: currentColor;
}
</style>
