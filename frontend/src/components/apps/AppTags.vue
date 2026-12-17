<script setup lang="ts">
/*
An app's tags, as chips, or + when it has none. A click opens every tag to tick; each
tick saves the app's tags. A cell of AppRow.
*/
import { computed, ref, useId } from 'vue'
import { setAppTags } from '@/api/client'
import type { AppListItem, Tag } from '@/api/types'
import { useDropdown } from '@/composables/useDropdown'

const props = defineProps<{ app: AppListItem; tags: Tag[] }>()
const emit = defineEmits<{ changed: [] }>()

/* The same app is in both sections of the Apps page: each row needs its own popover id. */
const popoverId = useId()
const { button, position, place } = useDropdown()
const error = ref<string>()

const appTags = computed(() => props.tags.filter((tag) => props.app.tag_ids.includes(tag.tag_id)))

async function toggle(tagId: number): Promise<void> {
  const ids = props.app.tag_ids
  try {
    await setAppTags(
      props.app.app_id,
      ids.includes(tagId) ? ids.filter((id) => id !== tagId) : [...ids, tagId],
    )
    error.value = undefined
    emit('changed')
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : String(cause)
  }
}
</script>

<template>
  <button
    ref="button"
    type="button"
    class="app-tags"
    :popovertarget="popoverId"
    :aria-label="`Tags of ${app.name}`"
  >
    <span v-for="tag in appTags" :key="tag.tag_id" class="chip">{{ tag.name }}</span>
    <span v-if="appTags.length === 0" class="muted">+</span>
  </button>
  <div :id="popoverId" popover class="app-tags__list dropdown panel" :style="position" @toggle="place">
    <label v-for="tag in tags" :key="tag.tag_id" class="app-tags__option">
      <input
        type="checkbox"
        :checked="app.tag_ids.includes(tag.tag_id)"
        @change="toggle(tag.tag_id)"
      />
      <span class="chip">{{ tag.name }}</span>
    </label>
    <span v-if="error" class="app-tags__error">{{ error }}</span>
  </div>
</template>

<style scoped>
.app-tags {
  justify-self: start;
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-1);
  min-height: 28px;
  padding: var(--space-1);
  border: 1px solid transparent;
  border-radius: var(--radius-sm);
  background: transparent;
  color: var(--text-primary);
  font-size: 13px;
}

.app-tags:hover {
  border-color: var(--border);
}

.app-tags__option {
  display: flex;
  align-items: center;
  gap: var(--space-2);
  padding: var(--space-1) var(--space-2);
  border-radius: var(--radius-sm);
  font-size: 13px;
  cursor: pointer;
}

.app-tags__option:hover {
  background: var(--surface-hover);
}

.app-tags__error {
  color: var(--critical);
  font-size: 13px;
}
</style>
