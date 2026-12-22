<script setup lang="ts">
/*
Every app, to rename it and give it a tag in each group, one column per group. Fetched once, after each change and on Refresh, not
polled: a reload would reset a name being typed.
*/
import { computed, onMounted, ref, shallowRef } from 'vue'
import { fetchApps, fetchTagGroups } from '@/api/client'
import type { AppList, TagGroup } from '@/api/types'
import AppRow from '@/components/apps/AppRow.vue'
import PanelState from '@/components/ui/PanelState.vue'
import { toError } from '@/utils/error'

const apps = shallowRef<AppList>()
const groups = shallowRef<TagGroup[]>([])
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
    const [appList, groupList] = await Promise.all([fetchApps(), fetchTagGroups()])
    apps.value = appList
    groups.value = groupList
    error.value = undefined
  } catch (cause) {
    error.value = toError(cause)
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
      <div
        v-else
        class="apps__list"
        :class="{ 'apps__list--sources': showSources }"
        :style="{ '--groups': groups.length }"
      >
        <template v-for="section in sections" :key="section.title">
          <div class="section-title apps__header">
            <h2>{{ section.title }}</h2>
            <span v-for="group in groups" :key="group.tag_group_id" class="muted apps__column">
              {{ group.name }}
            </span>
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
            :groups="groups"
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
subgrid of it. Columns: the name, one per tag group (--groups, set by the template),
then the source and the path, then last seen. On a narrow page the name shrinks before
the path does, down to the path's minimum. */
.apps__list {
  display: grid;
  grid-template-columns: minmax(0, max-content) repeat(var(--groups), max-content) 1fr;
  column-gap: var(--space-4);
}

.apps__list--sources {
  grid-template-columns:
    minmax(0, max-content) repeat(var(--groups), max-content) auto minmax(10em, 1fr)
    auto;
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
