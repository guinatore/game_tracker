<script setup lang="ts">
import { RouterLink, RouterView } from 'vue-router'
import PollerStatus from '@/components/ui/PollerStatus.vue'
</script>

<template>
  <div class="app">
    <!-- A column on the left, a bar on top on narrow screens. -->
    <aside class="sidebar">
      <div class="sidebar__header">
        <h1 class="sidebar__title">Game Tracker</h1>
        <PollerStatus />
      </div>

      <nav class="sidebar__nav">
        <RouterLink to="/" class="sidebar__link">Live</RouterLink>
        <RouterLink to="/dashboard" class="sidebar__link">Dashboard</RouterLink>
        <RouterLink to="/timeline" class="sidebar__link">Timeline</RouterLink>
        <RouterLink to="/apps" class="sidebar__link sidebar__link--end">Apps</RouterLink>
        <RouterLink to="/tags" class="sidebar__link">Tags</RouterLink>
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
  flex-direction: column;
  gap: var(--space-1);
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
