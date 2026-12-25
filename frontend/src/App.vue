<script setup lang="ts">
import { ref } from 'vue'
import { RouterLink, RouterView } from 'vue-router'
import PollerStatus from '@/components/ui/PollerStatus.vue'
import PixelArt from '@/experiments/PixelArt.vue'
import { ICONS, pixelText } from '@/experiments/pixelArt'
import { readStorage, writeStorage } from '@/utils/storage'

// Hidden, the sidebar is a rail with only its button; narrow screens always show it.
// Kept in localStorage like the palette (utils/storage.ts).
const STORAGE_KEY = 'game-tracker.sidebar-hidden'
const isSidebarHidden = ref(readStorage(STORAGE_KEY) === 'true')

function toggleSidebar(): void {
  isSidebarHidden.value = !isSidebarHidden.value
  writeStorage(STORAGE_KEY, String(isSidebarHidden.value))
}
</script>

<template>
  <div class="app" :class="{ 'app--sidebar-hidden': isSidebarHidden }">
    <!-- A column on the left, a bar on top on narrow screens. -->
    <aside class="sidebar">
      <div class="sidebar__header">
        <h1 class="sidebar__title">
          <PixelArt class="sidebar__logo" :rows="pixelText('Game Tracker')" />
          <span class="sidebar__title-text">Game Tracker</span>
        </h1>
        <PollerStatus class="sidebar__status" />
        <button
          type="button"
          class="sidebar__toggle"
          aria-label="Menu"
          :aria-expanded="!isSidebarHidden"
          @click="toggleSidebar"
        >
          <template v-if="isSidebarHidden">☰</template>
          <svg v-else viewBox="0 0 16 16" width="16" height="16" aria-hidden="true">
            <path d="M10 3 5 8l5 5" fill="none" stroke="currentColor" stroke-width="1.5" />
          </svg>
        </button>
      </div>

      <nav class="sidebar__nav">
        <RouterLink to="/" class="sidebar__link">
          <PixelArt class="sidebar__icon" :rows="ICONS.live" />
          Live
        </RouterLink>
        <RouterLink to="/dashboard" class="sidebar__link">
          <PixelArt class="sidebar__icon" :rows="ICONS.dashboard" />
          Dashboard
        </RouterLink>
        <RouterLink to="/timeline" class="sidebar__link">
          <PixelArt class="sidebar__icon" :rows="ICONS.timeline" />
          Timeline
        </RouterLink>
        <RouterLink to="/apps" class="sidebar__link sidebar__link--end">
          <PixelArt class="sidebar__icon" :rows="ICONS.apps" />
          Apps
        </RouterLink>
        <RouterLink to="/tags" class="sidebar__link">
          <PixelArt class="sidebar__icon" :rows="ICONS.tags" />
          Tags
        </RouterLink>
        <RouterLink to="/settings" class="sidebar__link">
          <PixelArt class="sidebar__icon" :rows="ICONS.settings" />
          Settings
        </RouterLink>
      </nav>
    </aside>

    <main class="app__main">
      <RouterView />
    </main>
  </div>
</template>

<style scoped>
.app {
  display: grid;
  grid-template-columns: 200px minmax(0, 1fr);
  min-height: 100vh;
}

.sidebar {
  position: sticky;
  top: 0;
  height: 100vh;
  display: flex;
  flex-direction: column;
  gap: var(--space-5);
  padding: var(--space-6) var(--space-3);
  background: var(--surface-1);
  border-right: 1px solid var(--border);
}

.sidebar__header {
  display: grid;
  grid-template-areas:
    'title toggle'
    'status status';
  grid-template-columns: 1fr auto;
  align-items: baseline;
  row-gap: var(--space-1);
}

.sidebar__title {
  grid-area: title;
  font-size: 18px;
  padding: 0 var(--space-3);
}

.sidebar__status {
  grid-area: status;
}

.sidebar__toggle {
  grid-area: toggle;
  border: 0;
  background: transparent;
  color: var(--text-secondary);
  /* The title's size: the chevron's middle is at half its x-height, the centre of
     the lowercase letters. */
  font-size: 18px;
  line-height: 1;
  padding: var(--space-1) var(--space-2);
  border-radius: var(--radius-sm);
}

.sidebar__toggle svg {
  vertical-align: middle;
}

.sidebar__toggle:hover {
  background: var(--surface-hover);
  color: var(--text-primary);
}

.sidebar__nav {
  flex: 1;
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.sidebar__link {
  padding: var(--space-2) var(--space-3);
  border-radius: var(--radius-sm);
  color: var(--text-secondary);
  text-decoration: none;
  font-size: 14px;
  font-weight: 500;
}

/* Apps and Settings sit apart from the pages, at the bottom. */
.sidebar__link--end {
  margin-top: auto;
}

.sidebar__link:hover,
.sidebar__link.router-link-exact-active {
  background: var(--surface-hover);
  color: var(--text-primary);
}

.app__main {
  width: 100%;
  max-width: 1100px;
  margin: 0 auto;
  padding: var(--space-6) var(--space-5) var(--space-7);
}

@media (width > 720px) {
  .app--sidebar-hidden {
    grid-template-columns: auto minmax(0, 1fr);
  }

  .app--sidebar-hidden :is(.sidebar__title, .sidebar__status, .sidebar__nav) {
    display: none;
  }
}

@media (width <= 720px) {
  .app {
    grid-template-columns: minmax(0, 1fr);
  }

  .sidebar {
    position: static;
    height: auto;
    flex-direction: row;
    align-items: center;
    flex-wrap: wrap;
    gap: var(--space-3);
    padding: var(--space-2) var(--space-4);
    border-right: none;
    border-bottom: 1px solid var(--border);
  }

  .sidebar__header {
    grid-template-areas: 'status title';
    grid-template-columns: auto auto;
  }

  .sidebar__status {
    align-self: center;
  }

  .sidebar__toggle {
    display: none;
  }

  .sidebar__nav {
    flex-direction: row;
  }

  .sidebar__link--end {
    margin-top: 0;
  }

  .app__main {
    padding: var(--space-5) var(--space-4) var(--space-7);
  }
}
</style>
