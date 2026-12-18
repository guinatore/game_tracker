<script setup lang="ts">
/*
A tag's colour, as a round swatch. A click opens the colours, no colour first; choosing
one saves it and closes the list. A cell of TagRow.
*/
import { ref, useId } from 'vue'
import { setTagColor } from '@/api/client'
import { TAG_COLORS, type Tag, type TagColor } from '@/api/types'
import { useDropdown } from '@/composables/useDropdown'
import { toError } from '@/utils/error'

const props = defineProps<{ tag: Tag }>()
const emit = defineEmits<{ changed: [] }>()

const popoverId = useId()
const { onToggle } = useDropdown()
const error = ref<string>()

async function choose(color: TagColor | null): Promise<void> {
  try {
    await setTagColor(props.tag.tag_id, color)
    error.value = undefined
    emit('changed')
  } catch (cause) {
    error.value = toError(cause).message
  }
}
</script>

<template>
  <button
    type="button"
    class="tag-color"
    :data-tag-color="tag.color"
    :popovertarget="popoverId"
    :aria-label="`Colour of the tag ${tag.name}`"
  ></button>
  <div :id="popoverId" popover class="tag-color-picker dropdown panel" @toggle="onToggle">
    <button
      v-for="color in [null, ...TAG_COLORS]"
      :key="color ?? 'none'"
      type="button"
      class="tag-color"
      :class="{ 'is-selected': color === tag.color }"
      :data-tag-color="color"
      :aria-label="color ?? 'No colour'"
      :popovertarget="popoverId"
      popovertargetaction="hide"
      @click="choose(color)"
    ></button>
    <span v-if="error" class="error">{{ error }}</span>
  </div>
</template>

<style scoped>
/* No colour: an empty circle, like a chip with no colour. */
.tag-color {
  width: 16px;
  height: 16px;
  padding: 0;
  border: 1px solid var(--text-muted);
  border-radius: 50%;
  background: var(--surface-2);
}

.tag-color[data-tag-color] {
  border-color: var(--tag-color);
  background: var(--tag-color);
}

.tag-color:hover,
.tag-color.is-selected {
  outline: 2px solid var(--text-primary);
  outline-offset: 2px;
}

.tag-color-picker:popover-open {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-3);
  padding: var(--space-3);
}
</style>
