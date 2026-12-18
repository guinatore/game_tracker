<script setup lang="ts">
import { ref } from 'vue'
import { RouterLink, RouterView } from 'vue-router'
import PollerStatus from '@/components/ui/PollerStatus.vue'
import { readStorage, writeStorage } from '@/utils/storage'

// Hidden, the sidebar is a rail with only its button. Kept in localStorage like the
// palette (utils/storage.ts).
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
        <!-- v-show, not v-if: PollerStatus also sets the tab's title and icon. -->
        <div v-show="!isSidebarHidden" class="sidebar__heading">
          <h1 class="sidebar__title">Game Tracker</h1>
          <PollerStatus />
        </div>
        <button
          type="button"
          class="sidebar__toggle"
          aria-label="Menu"
          :aria-expanded="!isSidebarHidden"
          @click="toggleSidebar"
        >
          ☰
        </button>
      </div>

      <nav v-show="!isSidebarHidden" class="sidebar__nav">
        <RouterLink to="/" class="sidebar__link">Live</RouterLink>
        <RouterLink to="/dashboard" class="sidebar__link">Dashboard</RouterLink>
        <RouterLink to="/timeline" class="sidebar__link">Timeline</RouterLink>
        <RouterLink to="/apps" class="sidebar__link sidebar__link--end">Apps</RouterLink>
        <RouterLink to="/settings" class="sidebar__link">Settings</RouterLink>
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

.app--sidebar-hidden {
  grid-template-columns: auto minmax(0, 1fr);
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
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
}

.sidebar__heading {
  display: flex;
  flex-direction: column;
  gap: var(--space-1);
}

.sidebar__toggle {
  border: 0;
  background: transparent;
  color: var(--text-secondary);
  font-size: 16px;
  line-height: 1;
  padding: var(--space-1) var(--space-2);
  border-radius: var(--radius-sm);
}

.sidebar__toggle:hover {
  background: var(--surface-hover);
  color: var(--text-primary);
}

.sidebar__title {
  font-size: 18px;
  padding: 0 var(--space-3);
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

@media (max-width: 720px) {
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
    padding: var(--space-3) var(--space-4);
    border-right: none;
    border-bottom: 1px solid var(--border);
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
