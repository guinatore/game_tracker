<script setup lang="ts">
/*
 The Dashboard's app filter: a dropdown listing every app under its tag in one group,
 ticked ones shown, none ticked shows all (docs/filters.md, "The picker"). A dropdown in
 it shows another group. The browser's popover closes each on a click outside or Esc,
 useDropdown on a scroll outside.
*/
import { computed, ref } from 'vue'
import AppIcon from '@/components/ui/AppIcon.vue'
import PanelState from '@/components/ui/PanelState.vue'
import { fetchApps } from '@/api/client'
import type { AppListItem, AppTotal, TagGroup } from '@/api/types'
import { useDropdown } from '@/composables/useDropdown'
import { NO_TAG_LABEL, useFilters, type Breakdown } from '@/composables/useFilters'
import { formatShort } from '@/utils/format'

const props = defineProps<{
  /** Every app's time in the period, unfiltered: the list's order. */
  totals: AppTotal[]
  groups: TagGroup[]
}>()

const { chosenAppIds, toggleApps, clearApps, chosenBreakdownGroup } = useFilters()

/* Every app, the ones with no time in the period too: read at mount, for the label, and
at each opening. */
const apps = ref<AppListItem[]>([])
const error = ref<Error>()

const ALL_APPS_LABEL = 'All apps'

/*
The group whose tags the list shows: the one picked here, else the Dashboard's grouping,
else the default group, which /api/tag-groups lists first. 'app' is no group: the apps
alone.
*/
const shownGroupId = ref<Breakdown>()
const shownGroup = computed(() =>
  shownGroupId.value === 'app'
    ? undefined
    : (props.groups.find((group) => group.tag_group_id === shownGroupId.value) ??
      chosenBreakdownGroup(props.groups) ??
      props.groups[0]),
)

/* The most time first. Equal times keep /api/apps' order, by name: sort() is stable. */
const listed = computed<{ appId: number; name: string; seconds: number }[]>(() => {
  const seconds = new Map(props.totals.map((total) => [total.app_id, total.duration]))
  return apps.value
    .map((app) => ({ appId: app.app_id, name: app.name, seconds: seconds.get(app.app_id) ?? 0 }))
    .sort((a, b) => b.seconds - a.seconds)
})

/*
Each tag of the shown group with its apps, then the apps with no tag in it (tagId null),
which is not a tag: every app when no group is shown. chosen: how many of the section's
apps are ticked.
*/
const sections = computed(() => {
  const tags = shownGroup.value?.tags ?? []
  const tagged = new Set(tags.flatMap((tag) => tag.app_ids))
  return [
    ...tags.map((tag) => ({
      tagId: tag.tag_id,
      name: tag.name,
      color: tag.color,
      apps: listed.value.filter((app) => tag.app_ids.includes(app.appId)),
    })),
    {
      tagId: null,
      name: shownGroup.value ? NO_TAG_LABEL : ALL_APPS_LABEL,
      color: null,
      apps: listed.value.filter((app) => !tagged.has(app.appId)),
    },
  ]
    .filter((section) => section.apps.length > 0)
    .map((section) => ({
      ...section,
      seconds: section.apps.reduce((sum, app) => sum + app.seconds, 0),
      chosen: section.apps.filter((app) => chosenAppIds.value.includes(app.appId)).length,
    }))
})

/*
The choice: the shown group's tags whose apps are all ticked, as chips, then the other
ticked apps. Another group shown keeps the ticked apps and redraws this.
*/
const chosenTags = computed(() =>
  sections.value.filter((section) => section.tagId !== null && section.chosen === section.apps.length),
)
const chosenApps = computed(() => {
  const inChosenTags = new Set(
    chosenTags.value.flatMap((section) => section.apps.map((app) => app.appId)),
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
const groupDropdown = useDropdown()

async function loadApps(): Promise<void> {
  try {
    apps.value = (await fetchApps()).all
    error.value = undefined
  } catch (caught) {
    error.value = caught as Error
  }
}

loadApps()

function onToggle(event: ToggleEvent): void {
  dropdown.onToggle(event)
  if (event.newState === 'open') loadApps()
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
      <template v-if="chosenAppIds.length === 0">{{ ALL_APPS_LABEL }}</template>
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
    <template v-if="groups.length > 0">
      <div class="segmented app-picker__wide app-picker__groups">
        <button type="button" class="segmented__option" popovertarget="app-picker-groups">
          {{ shownGroup?.name ?? 'No grouping' }}
        </button>
      </div>
      <!-- Inside the picker, so a click in it doesn't close the picker. -->
      <div id="app-picker-groups" popover class="dropdown panel" @toggle="groupDropdown.onToggle">
        <label class="dropdown__option">
          <input
            type="radio"
            name="app-picker-groups"
            :checked="!shownGroup"
            @change="shownGroupId = 'app'"
          />
          No grouping
        </label>
        <label v-for="group in groups" :key="group.tag_group_id" class="dropdown__option">
          <input
            type="radio"
            name="app-picker-groups"
            :checked="group === shownGroup"
            @change="shownGroupId = group.tag_group_id"
          />
          {{ group.name }}
        </label>
      </div>
    </template>
    <template v-for="section in sections" :key="section.tagId ?? 'none'">
      <label class="app-picker__row app-picker__tag">
        <input
          type="checkbox"
          :checked="section.chosen === section.apps.length"
          :indeterminate="section.chosen > 0 && section.chosen < section.apps.length"
          @change="toggleApps(section.apps.map((app) => app.appId))"
        />
        <span class="app-picker__name">
          <span class="chip" :data-tag-color="section.color">{{ section.name }}</span>
          <span class="muted">({{ section.apps.length }})</span>
        </span>
        <span v-if="section.seconds > 0" class="app-picker__time muted">
          {{ formatShort(section.seconds) }}
        </span>
      </label>
      <label
        v-for="app in section.apps"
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
.app-picker__groups {
  justify-self: start;
  margin-bottom: var(--space-1);
}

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
