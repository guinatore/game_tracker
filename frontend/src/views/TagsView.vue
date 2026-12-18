<script setup lang="ts">
/*
Every tag, to rename, delete and give apps to, then a field to create one. Fetched once,
after each change and on Refresh, like the Apps page. The most apps first.
*/
import { onMounted, ref, shallowRef } from 'vue'
import { createTag, fetchApps, fetchTags } from '@/api/client'
import type { AppList, AppListItem, Tag } from '@/api/types'
import TagRow from '@/components/tags/TagRow.vue'
import PanelState from '@/components/ui/PanelState.vue'

const tags = shallowRef<Tag[]>()
const apps = shallowRef<AppListItem[]>([])
const error = shallowRef<Error>()
const createError = ref<string>()

/* The most apps first; equal counts keep /api/tags' order, by name: sort() is stable. */
function byAppCount(list: Tag[]): Tag[] {
  return [...list].sort((a, b) => b.app_ids.length - a.app_ids.length)
}

/* The rows' current order, a new tag last: a tick doesn't move its row under the mouse. */
function inCurrentOrder(list: Tag[], current: Tag[]): Tag[] {
  const position = new Map(current.map((tag, index) => [tag.tag_id, index]))
  const last = current.length
  return [...list].sort((a, b) => (position.get(a.tag_id) ?? last) - (position.get(b.tag_id) ?? last))
}

/* The apps used in the last 30 days first, the most foreground time first, then the others
by name: a tag's line and its list start with the apps in use. */
function byRecentTime(list: AppList): AppListItem[] {
  const recent = new Set(list.recently_opened.map((app) => app.app_id))
  return [...list.recently_opened, ...list.all.filter((app) => !recent.has(app.app_id))]
}

/* Sorted by app count when the page opens and on Refresh, else kept in place. */
async function load(reorder = false): Promise<void> {
  try {
    const [tagList, appList] = await Promise.all([fetchTags(), fetchApps()])
    tags.value = reorder || !tags.value ? byAppCount(tagList) : inCurrentOrder(tagList, tags.value)
    apps.value = byRecentTime(appList)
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

onMounted(() => load())
</script>

<template>
  <div class="stack">
    <div class="filters">
      <h1>Tags</h1>
      <div class="segmented tags__refresh">
        <button type="button" class="segmented__option" @click="load(true)">Refresh</button>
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
colour, the name, the app count, the apps, the delete button. */
.tags__list {
  display: grid;
  grid-template-columns: auto 12em auto minmax(0, 1fr) auto;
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

.tags__new > .field {
  grid-column: 2;
}
</style>
