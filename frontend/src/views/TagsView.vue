<script setup lang="ts">
/*
Every tag, to rename, delete and give apps to, then a field to create one. Fetched once,
after each change and on Refresh, like the Apps page.
*/
import { onMounted, ref, shallowRef } from 'vue'
import { createTag, fetchApps, fetchTags } from '@/api/client'
import type { AppListItem, Tag } from '@/api/types'
import TagRow from '@/components/tags/TagRow.vue'
import PanelState from '@/components/ui/PanelState.vue'

const tags = shallowRef<Tag[]>()
const apps = shallowRef<AppListItem[]>([])
const error = shallowRef<Error>()
const createError = ref<string>()

async function load(): Promise<void> {
  try {
    const [tagList, appList] = await Promise.all([fetchTags(), fetchApps()])
    tags.value = tagList
    apps.value = appList.all
    error.value = undefined
  } catch (cause) {
    error.value = cause instanceof Error ? cause : new Error(String(cause))
  }
}

async function create(input: HTMLInputElement): Promise<void> {
  // Emptying the field is no new tag.
  if (input.value.trim() === '') return
  try {
    await createTag(input.value)
    input.value = ''
    createError.value = undefined
    await load()
  } catch (cause) {
    createError.value = cause instanceof Error ? cause.message : String(cause)
  }
}

onMounted(load)
</script>

<template>
  <div class="stack">
    <div class="filters">
      <h1>Tags</h1>
      <div class="segmented tags__refresh">
        <button type="button" class="segmented__option" @click="load">Refresh</button>
      </div>
    </div>

    <section class="panel">
      <PanelState v-if="error" kind="error" message="Could not load the tags." :hint="error.message" />
      <PanelState v-else-if="!tags" kind="loading" message="Loading…" />
      <div v-else class="tags__list">
        <TagRow v-for="tag in tags" :key="tag.tag_id" :tag="tag" :apps="apps" @changed="load" />
        <div class="tags__new">
          <input
            class="field"
            placeholder="New tag"
            aria-label="New tag"
            @change="create($event.target as HTMLInputElement)"
          />
          <span v-if="createError" class="error">{{ createError }}</span>
        </div>
      </div>
    </section>
  </div>
</template>

<style scoped>
.tags__refresh {
  margin-left: auto;
}

/* One grid, so the rows' columns line up: each TagRow is a subgrid of it. Columns: the
name, the apps, the delete button. */
.tags__list {
  display: grid;
  grid-template-columns: 12em 1fr auto;
  column-gap: var(--space-3);
  row-gap: var(--space-1);
}

.tags__new {
  grid-column: 1 / -1;
  display: grid;
  grid-template-columns: subgrid;
  align-items: center;
  margin-top: var(--space-3);
  font-size: 14px;
}
</style>
