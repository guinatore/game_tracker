<script setup lang="ts">
/*
Every app, to rename and tag it. Fetched once, after each change and on Refresh, not
polled: a reload would reset a name being typed.
*/
import { computed, onMounted, ref, shallowRef } from 'vue'
import { fetchApps, fetchTags } from '@/api/client'
import type { AppList, Tag } from '@/api/types'
import AppRow from '@/components/apps/AppRow.vue'
import PanelState from '@/components/ui/PanelState.vue'

const apps = shallowRef<AppList>()
const tags = shallowRef<Tag[]>([])
const error = shallowRef<Error>()
const showSources = ref(false)

const sections = computed(() =>
  apps.value
    ? [
        { title: 'Recently opened', apps: apps.value.recently_opened },
        { title: 'All apps', apps: apps.value.all },
      ]
    : [],
)

async function load(): Promise<void> {
  try {
    const [appList, tagList] = await Promise.all([fetchApps(), fetchTags()])
    apps.value = appList
    tags.value = tagList
    error.value = undefined
  } catch (cause) {
    error.value = cause instanceof Error ? cause : new Error(String(cause))
  }
}

onMounted(load)
</script>

<template>
  <div class="stack">
    <div class="filters">
      <h1>Apps</h1>
      <div class="segmented apps__sources">
        <button
          type="button"
          class="segmented__option"
          :class="{ 'is-selected': showSources }"
          :aria-pressed="showSources"
          @click="showSources = !showSources"
        >
          Show sources
        </button>
      </div>
      <div class="segmented">
        <button type="button" class="segmented__option" @click="load">Refresh</button>
      </div>
    </div>

    <section class="panel">
      <PanelState v-if="error" kind="error" message="Could not load the apps." :hint="error.message" />
      <PanelState v-else-if="!apps" kind="loading" message="Loading…" />
      <div v-else class="apps__list" :class="{ 'apps__list--sources': showSources }">
        <template v-for="section in sections" :key="section.title">
          <div class="section-title apps__header">
            <h2>{{ section.title }}</h2>
            <span class="muted apps__column">Tags</span>
            <template v-if="showSources">
              <span class="muted apps__column">Name source</span>
              <span class="muted apps__column">Exe path</span>
            </template>
            <span class="muted apps__column apps__last-seen">Last seen</span>
          </div>
          <AppRow
            v-for="app in section.apps"
            :key="app.app_id"
            :app="app"
            :tags="tags"
            :show-sources="showSources"
            @changed="load"
          />
        </template>
      </div>
    </section>
  </div>
</template>

<style scoped>
.apps__sources {
  margin-left: auto;
}

/* One grid for both sections, so their columns line up: each header and AppRow is a
subgrid of it. Columns: the name, the tags, then the source and the path, then last
seen. On a narrow page the name shrinks before the path does, down to the path's
minimum. */
.apps__list {
  display: grid;
  grid-template-columns: minmax(0, max-content) 1fr auto;
  column-gap: var(--space-3);
}

.apps__list--sources {
  grid-template-columns: minmax(0, max-content) auto auto minmax(10em, 1fr) auto;
}

.apps__header {
  grid-column: 1 / -1;
  display: grid;
  grid-template-columns: subgrid;
}

.apps__header:not(:first-child) {
  margin-top: var(--space-5);
  padding-top: var(--space-5);
  border-top: 1px solid var(--border);
}

.apps__column {
  font-size: 13px;
  white-space: nowrap;
}

.apps__last-seen {
  justify-self: end;
}
</style>
