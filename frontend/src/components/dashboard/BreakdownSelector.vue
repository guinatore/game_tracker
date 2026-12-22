<script setup lang="ts">
/*
Per app, or per tag of one group: a dropdown, as a person can have many groups. × goes
back to per app.
*/
import { computed } from 'vue'
import type { TagGroup } from '@/api/types'
import { useDropdown } from '@/composables/useDropdown'
import { useFilters } from '@/composables/useFilters'

const props = defineProps<{ groups: TagGroup[] }>()

const { breakdown, chosenBreakdownGroup } = useFilters()
const { onToggle } = useDropdown()
const group = computed(() => chosenBreakdownGroup(props.groups))
</script>

<template>
  <div class="segmented">
    <button
      type="button"
      class="segmented__option"
      :class="{ 'is-selected': group }"
      popovertarget="breakdown"
    >
      {{ group ? `Per ${group.name}` : 'No grouping' }}
    </button>
    <button
      v-if="group"
      type="button"
      class="segmented__option"
      aria-label="No grouping"
      @click="breakdown = 'app'"
    >
      ×
    </button>
  </div>
  <div id="breakdown" popover class="dropdown panel" @toggle="onToggle">
    <label class="dropdown__option">
      <input type="radio" name="breakdown" :checked="!group" @change="breakdown = 'app'" />
      No grouping
    </label>
    <label v-for="option in groups" :key="option.tag_group_id" class="dropdown__option">
      <input
        type="radio"
        name="breakdown"
        :checked="option === group"
        @change="breakdown = option.tag_group_id"
      />
      Per {{ option.name }}
    </label>
  </div>
</template>
