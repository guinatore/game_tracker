<script setup lang="ts">
/*
Every app, to rename it. Fetched once and after each rename, not polled: a
refresh would reset a name being typed.
*/
import { onMounted, shallowRef } from 'vue'
import { fetchApps } from '@/api/client'
import type { AppList } from '@/api/types'
import AppRow from '@/components/apps/AppRow.vue'
import PanelState from '@/components/ui/PanelState.vue'

const apps = shallowRef<AppList>()
const error = shallowRef<Error>()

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
    <h1>Apps</h1>

    <section class="panel">
      <PanelState v-if="error" kind="error" message="Could not load the apps." :hint="error.message" />
      <PanelState v-else-if="!apps" kind="loading" message="Loading…" />
      <template v-else>
        <h2 class="section-title">Recently opened</h2>
        <AppRow v-for="app in apps.recently_opened" :key="app.app_id" :app="app" @renamed="load" />

        <h2 class="section-title apps__all">All apps</h2>
        <AppRow v-for="app in apps.all" :key="app.app_id" :app="app" @renamed="load" />
      </template>
    </section>
  </div>
</template>

<style scoped>
.apps__all {
  margin-top: var(--space-5);
  padding-top: var(--space-5);
  border-top: 1px solid var(--border);
}
</style>
