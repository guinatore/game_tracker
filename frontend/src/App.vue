<script setup lang="ts">
import { RouterLink, RouterView } from 'vue-router'
</script>

<template>
  <div class="app">
    <header class="app__header">
      <h1 class="app__title">Game Tracker</h1>

      <nav class="app__nav">
        <RouterLink to="/" class="app__link">Live</RouterLink>
        <RouterLink to="/dashboard" class="app__link">Dashboard</RouterLink>
      </nav>
    </header>

    <main class="app__main">
      <RouterView />
    </main>
  </div>
</template>

<style scoped>
.app {
  max-width: 1100px;
  margin: 0 auto;
  padding: var(--space-6) var(--space-4) var(--space-7);
}

.app__header {
  display: flex;
  align-items: center;
  gap: var(--space-5);
  flex-wrap: wrap;
  margin-bottom: var(--space-5);
}

.app__title {
  font-size: 20px;
}

.app__nav {
  display: flex;
  gap: 2px;
  padding: 2px;
  background: var(--surface-1);
  border: 1px solid var(--border);
  border-radius: var(--radius-md);
}

.app__link {
  padding: var(--space-2) var(--space-4);
  border-radius: var(--radius-sm);
  color: var(--text-secondary);
  text-decoration: none;
  font-size: 13px;
  font-weight: 500;
}

.app__link:hover {
  background: var(--surface-hover);
  color: var(--text-primary);
}

.app__link.router-link-exact-active {
  background: var(--surface-hover);
  color: var(--text-primary);
}

.app__main {
  min-width: 0;
}
</style>
