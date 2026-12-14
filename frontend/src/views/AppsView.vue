<script setup lang="ts">
/*
Every app, to rename it. Fetched once, after each rename and on Refresh, not
polled: a reload would reset a name being typed.
*/
import { onMounted, ref, shallowRef } from 'vue'
import { fetchApps } from '@/api/client'
import type { AppList } from '@/api/types'
import AppRow from '@/components/apps/AppRow.vue'
import PanelState from '@/components/ui/PanelState.vue'

const apps = shallowRef<AppList>()
const error = shallowRef<Error>()
const showExePaths = ref(false)

async function load(): Promise<void> {
  try {
    apps.value = await fetchApps()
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
      <div class="segmented apps__exe-paths">
        <button
          type="button"
          class="segmented__option"
          :class="{ 'is-selected': showExePaths }"
          :aria-pressed="showExePaths"
          @click="showExePaths = !showExePaths"
        >
          Show exe path
        </button>
      </div>
      <div class="segmented">
        <button type="button" class="segmented__option" @click="load">Refresh</button>
      </div>
    </div>

    <section class="panel">
      <PanelState v-if="error" kind="error" message="Could not load the apps." :hint="error.message" />
      <PanelState v-else-if="!apps" kind="loading" message="Loading…" />
      <template v-else>
        <div class="section-title">
          <h2>Recently opened</h2>
          <span class="muted apps__last-seen">Last seen</span>
        </div>
        <AppRow
          v-for="app in apps.recently_opened"
          :key="app.app_id"
          :app="app"
          :show-exe-path="showExePaths"
          @renamed="load"
        />

        <div class="section-title apps__all">
          <h2>All apps</h2>
          <span class="muted apps__last-seen">Last seen</span>
        </div>
        <AppRow v-for="app in apps.all" :key="app.app_id" :app="app" :show-exe-path="showExePaths" @renamed="load" />
      </template>
    </section>
  </div>
</template>

<style scoped>
.apps__exe-paths {
  margin-left: auto;
}

.apps__last-seen {
  margin-left: auto;
  font-size: 13px;
}

.apps__all {
  margin-top: var(--space-5);
  padding-top: var(--space-5);
  border-top: 1px solid var(--border);
}
</style>
