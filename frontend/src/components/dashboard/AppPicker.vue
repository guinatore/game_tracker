<script setup lang="ts">
/*
 The Dashboard's app filter: a dropdown listing every app, ticked ones shown, none
 ticked shows all (docs/filters.md, "The picker"). The browser's popover closes it on
 a click outside or Esc.
*/
import { computed, ref } from 'vue'
import AppIcon from '@/components/ui/AppIcon.vue'
import PanelState from '@/components/ui/PanelState.vue'
import { fetchApps } from '@/api/client'
import type { AppListItem, AppTotal } from '@/api/types'
import type { Entry } from '@/charts/slices'
import { useFilters } from '@/composables/useFilters'
import { formatShort } from '@/utils/format'

const props = defineProps<{
  /** Every app's time in the period, unfiltered: the list's order. */
  totals: AppTotal[]
}>()

const { chosenAppIds, toggleApp, clearApps } = useFilters()

/* Every app, the ones with no time in the period too: read at each opening. */
const apps = ref<AppListItem[]>([])
const error = ref<Error>()

/* The most time first. Equal times keep /api/apps' order, by name: sort() is stable. */
const listed = computed<Entry[]>(() => {
  const seconds = new Map(props.totals.map((total) => [total.app_id, total.duration]))
  return apps.value
    .map((app) => ({ appId: app.app_id, name: app.name, seconds: seconds.get(app.app_id) ?? 0 }))
    .sort((a, b) => b.seconds - a.seconds)
})

const label = computed(() => {
  const count = chosenAppIds.value.length
  if (count === 0) return 'All apps'
  return count === 1 ? '1 app' : `${count} apps`
})

const button = ref<HTMLButtonElement>()
/* The popover opens in the browser's top layer, not under the button: placed there. */
const position = ref({ top: '0px', left: '0px' })

async function onToggle(event: ToggleEvent): Promise<void> {
  if (event.newState !== 'open' || !button.value) return
  const rect = button.value.getBoundingClientRect()
  position.value = { top: `${rect.bottom + 4}px`, left: `${rect.left}px` }
  try {
    apps.value = (await fetchApps()).all
    error.value = undefined
  } catch (caught) {
    error.value = caught as Error
  }
}
</script>

<template>
  <div class="segmented">
    <button
      ref="button"
      type="button"
      class="segmented__option"
      :class="{ 'is-selected': chosenAppIds.length > 0 }"
      popovertarget="app-picker"
    >
      {{ label }}
    </button>
  </div>
  <div id="app-picker" popover class="app-picker panel" :style="position" @toggle="onToggle">
    <PanelState
      v-if="error"
      kind="error"
      message="Could not load the apps."
      :hint="error.message"
    />
    <!-- Always there, so ticking the first app doesn't move the rows under the mouse. -->
    <button
      type="button"
      class="app-picker__clear"
      :disabled="chosenAppIds.length === 0"
      @click="clearApps"
    >
      All apps
    </button>
    <label
      v-for="app in listed"
      :key="app.appId"
      class="app-picker__app"
      :class="{ 'app-picker__app--no-time': app.seconds === 0 }"
    >
      <input
        type="checkbox"
        :checked="chosenAppIds.includes(app.appId)"
        @change="toggleApp(app.appId)"
      />
      <AppIcon :app-id="app.appId" />
      <span class="app-picker__name">{{ app.name }}</span>
      <span v-if="app.seconds > 0" class="muted">{{ formatShort(app.seconds) }}</span>
    </label>
  </div>
</template>

<style scoped>
.app-picker {
  inset: auto;
  margin: 0;
  max-height: 60vh;
  overflow-y: auto;
  padding: var(--space-2);
  color: var(--text-primary);
}

.app-picker__app {
  display: flex;
  align-items: center;
  gap: var(--space-2);
  padding: var(--space-1) var(--space-2);
  border-radius: var(--radius-sm);
  font-size: 13px;
  cursor: pointer;
}

.app-picker__app:hover {
  background: var(--surface-hover);
}

.app-picker__app--no-time {
  opacity: 0.5;
}

.app-picker__name {
  flex: 1;
  white-space: nowrap;
}

.app-picker__clear {
  width: 100%;
  text-align: left;
  border: 0;
  background: transparent;
  color: var(--accent);
  font-size: 13px;
  padding: var(--space-1) var(--space-2);
}

.app-picker__clear:disabled {
  color: var(--text-muted);
}
</style>
