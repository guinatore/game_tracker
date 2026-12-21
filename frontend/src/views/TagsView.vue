<script setup lang="ts">
/*
Every tag group with its tags, to rename, delete and give apps to, then a field to create
a group. Fetched when the page opens and after each change. In each group, the most
apps first.
*/
import { onMounted, ref, shallowRef } from 'vue'
import { createTagGroup, fetchApps, fetchTagGroups } from '@/api/client'
import type { AppList, AppListItem, Tag, TagGroup } from '@/api/types'
import TagGroupPanel from '@/components/tags/TagGroupPanel.vue'
import PanelState from '@/components/ui/PanelState.vue'
import { toError } from '@/utils/error'

const groups = shallowRef<TagGroup[]>()
const apps = shallowRef<AppListItem[]>([])
const error = shallowRef<Error>()
const createError = ref<string>()

/* The most apps first; equal counts keep /api/tag-groups' order, by name: sort() is stable. */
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

/* Sorted by app count when the page opens, else kept in place. */
async function load(): Promise<void> {
  try {
    const [groupList, appList] = await Promise.all([fetchTagGroups(), fetchApps()])
    const current = groups.value?.flatMap((group) => group.tags)
    groups.value = groupList.map((group) => ({
      ...group,
      tags: current ? inCurrentOrder(group.tags, current) : byAppCount(group.tags),
    }))
    apps.value = byRecentTime(appList)
    error.value = undefined
  } catch (cause) {
    error.value = toError(cause)
  }
}

async function create(input: HTMLInputElement): Promise<void> {
  // Emptying the field is no new group.
  if (input.value.trim() === '') return
  try {
    await createTagGroup(input.value)
    input.value = ''
    createError.value = undefined
    await load()
  } catch (cause) {
    createError.value = toError(cause).message
  }
}

onMounted(() => load())
</script>

<template>
  <div class="stack">
    <h1>Tags</h1>

    <PanelState v-if="error" kind="error" message="Could not load the tags." :hint="error.message" />
    <PanelState v-else-if="!groups" kind="loading" message="Loading…" />
    <template v-else>
      <TagGroupPanel
        v-for="group in groups"
        :key="group.tag_group_id"
        :group="group"
        :apps="apps"
        @changed="load"
      />
      <div class="tags__new">
        <input
          class="field"
          placeholder="New group"
          aria-label="New group"
          @change="create($event.target as HTMLInputElement)"
        />
        <span v-if="createError" class="error">{{ createError }}</span>
      </div>
    </template>
  </div>
</template>

<style scoped>
.tags__new {
  display: flex;
  align-items: center;
  gap: var(--space-3);
  font-size: 14px;
}
</style>
