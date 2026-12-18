<script setup lang="ts">
/*
 The Dashboard's app filter: a dropdown listing every app under each of its tags, ticked
 ones shown, none ticked shows all (docs/filters.md, "The picker"). The browser's popover
 closes it on a click outside or Esc, useDropdown on a scroll outside.
*/
import { computed, ref } from 'vue'
import AppIcon from '@/components/ui/AppIcon.vue'
import PanelState from '@/components/ui/PanelState.vue'
import { fetchApps, fetchTags } from '@/api/client'
import type { AppListItem, AppTotal, Tag } from '@/api/types'
import type { Entry } from '@/charts/slices'
import { useDropdown } from '@/composables/useDropdown'
import { useFilters } from '@/composables/useFilters'
import { formatShort } from '@/utils/format'

const props = defineProps<{
  /** Every app's time in the period, unfiltered: the list's order. */
  totals: AppTotal[]
}>()

const { chosenAppIds, toggleApps, clearApps } = useFilters()

/*
Every app, the ones with no time in the period too, and every tag: read at mount, for the
label, and at each opening.
*/
const apps = ref<AppListItem[]>([])
const tags = ref<Tag[]>([])
const error = ref<Error>()

/* The most time first. Equal times keep /api/apps' order, by name: sort() is stable. */
const listed = computed<Entry[]>(() => {
  const seconds = new Map(props.totals.map((total) => [total.app_id, total.duration]))
  return apps.value
    .map((app) => ({ appId: app.app_id, name: app.name, seconds: seconds.get(app.app_id) ?? 0 }))
    .sort((a, b) => b.seconds - a.seconds)
})

/*
A tag's apps, then the apps with no tag (tagId null), which is not a tag. chosen: how
many of the group's apps are ticked.
*/
const groups = computed(() => {
  const tagged = new Set(tags.value.flatMap((tag) => tag.app_ids))
  return [
    ...tags.value.map((tag) => ({
      tagId: tag.tag_id,
      name: tag.name,
      color: tag.color,
      apps: listed.value.filter((app) => tag.app_ids.includes(app.appId)),
    })),
    {
      tagId: null,
      name: 'No tag',
      color: null,
      apps: listed.value.filter((app) => !tagged.has(app.appId)),
    },
  ]
    .filter((group) => group.apps.length > 0)
    .map((group) => ({
      ...group,
      seconds: group.apps.reduce((sum, app) => sum + app.seconds, 0),
      chosen: group.apps.filter((app) => chosenAppIds.value.includes(app.appId)).length,
    }))
})

/* The choice: the tags whose apps are all ticked, as chips, then the other ticked apps. */
const chosenTags = computed(() =>
  groups.value.filter((group) => group.tagId !== null && group.chosen === group.apps.length),
)
const chosenApps = computed(() => {
  const inChosenTags = new Set(
    chosenTags.value.flatMap((group) => group.apps.map((app) => app.appId)),
  )
  return listed.value.filter(
    (app) => chosenAppIds.value.includes(app.appId) && !inChosenTags.has(app.appId),
  )
})

/* The choice in words, for the label's tooltip when it is cut. */
const label = computed(() =>
  [...chosenTags.value, ...chosenApps.value].map((item) => item.name).join(', '),
)

const dropdown = useDropdown()

async function loadAppsAndTags(): Promise<void> {
  try {
    const [appList, tagList] = await Promise.all([fetchApps(), fetchTags()])
    apps.value = appList.all
    tags.value = tagList
    error.value = undefined
  } catch (caught) {
    error.value = caught as Error
  }
}

loadAppsAndTags()

function onToggle(event: ToggleEvent): void {
  dropdown.onToggle(event)
  if (event.newState === 'open') loadAppsAndTags()
}
</script>

<template>
  <div class="segmented">
    <button
      type="button"
      class="segmented__option app-picker__label"
      :class="{ 'is-selected': chosenAppIds.length > 0 }"
      :title="label"
      popovertarget="app-picker"
    >
      <template v-if="chosenAppIds.length === 0">All apps</template>
      <span
        v-for="tag in chosenTags"
        :key="tag.name"
        class="chip"
        :data-tag-color="tag.color"
      >{{ tag.name }}</span>
      <span v-for="app in chosenApps" :key="app.appId" class="app-picker__chosen-app">
        <AppIcon :app-id="app.appId" :size="16" />
        {{ app.name }}
      </span>
    </button>
  </div>
  <div id="app-picker" popover class="app-picker dropdown panel" @toggle="onToggle">
    <PanelState
      v-if="error"
      class="app-picker__wide"
      kind="error"
      message="Could not load the apps."
      :hint="error.message"
    />
    <!-- Hidden but keeping its place, so ticking the first app doesn't move the rows under
    the mouse. -->
    <button
      type="button"
      class="app-picker__clear app-picker__wide"
      :class="{ 'app-picker__clear--hidden': chosenAppIds.length === 0 }"
      @click="clearApps"
    >
      × Reset filters
    </button>
    <template v-for="group in groups" :key="group.tagId ?? 'none'">
      <label class="app-picker__row app-picker__tag">
        <input
          type="checkbox"
          :checked="group.chosen === group.apps.length"
          :indeterminate="group.chosen > 0 && group.chosen < group.apps.length"
          @change="toggleApps(group.apps.map((app) => app.appId))"
        />
        <span class="app-picker__name">
          <span class="chip" :data-tag-color="group.color">{{ group.name }}</span>
          <span class="muted">({{ group.apps.length }})</span>
        </span>
        <span v-if="group.seconds > 0" class="app-picker__time muted">
          {{ formatShort(group.seconds) }}
        </span>
      </label>
      <label
        v-for="app in group.apps"
        :key="app.appId"
        class="app-picker__row"
        :class="{ 'app-picker__row--no-time': app.seconds === 0 }"
      >
        <input
          type="checkbox"
          :checked="chosenAppIds.includes(app.appId)"
          @change="toggleApps([app.appId])"
        />
        <AppIcon :app-id="app.appId" />
        <span class="app-picker__name">{{ app.name }}</span>
        <span v-if="app.seconds > 0" class="app-picker__time muted">
          {{ formatShort(app.seconds) }}
        </span>
      </label>
    </template>
  </div>
</template>

<style scoped>
/* Chips and icons are not text: the label is cut at its edge, not with an ellipsis. */
.app-picker__label {
  display: flex;
  align-items: center;
  gap: var(--space-2);
  max-width: 320px;
  overflow: hidden;
}

.app-picker__chosen-app {
  display: flex;
  align-items: center;
  gap: var(--space-1);
}

/* One grid, so the rows' columns line up: each row is a subgrid of it. Columns: a tag's
checkbox, an app's checkbox, the icon, the name, the time. An app is indented under its
tag: its checkbox starts where the tag's name does. */
.app-picker {
  grid-template-columns: auto auto auto 1fr auto;
  column-gap: var(--space-2);
}

.app-picker:popover-open {
  display: grid;
}

.app-picker__wide {
  grid-column: 1 / -1;
}

.app-picker__row {
  grid-column: 1 / -1;
  display: grid;
  grid-template-columns: subgrid;
  align-items: center;
  padding: var(--space-1) var(--space-2);
  border-radius: var(--radius-sm);
  font-size: 13px;
  cursor: pointer;
}

.app-picker__row:hover {
  background: var(--surface-hover);
}

/* No browser margin: the grid's gap is the only space between columns. */
.app-picker__row > input {
  margin: 0;
}

/* An app's checkbox: the indent. */
.app-picker__row:not(.app-picker__tag) > input {
  grid-column: 2;
}

.app-picker__row--no-time {
  opacity: 0.5;
}

.app-picker__name {
  white-space: nowrap;
}

.app-picker__time {
  justify-self: end;
}

.app-picker__tag {
  margin-top: var(--space-2);
}

.app-picker__tag .app-picker__name {
  grid-column: 2 / 5;
  display: flex;
  align-items: center;
  gap: var(--space-1);
}

.app-picker__clear {
  text-align: left;
  border: 0;
  background: transparent;
  color: var(--accent);
  font-size: 13px;
  padding: var(--space-1) var(--space-2);
}

.app-picker__clear--hidden {
  visibility: hidden;
}
</style>
