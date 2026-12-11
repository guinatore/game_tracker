import { createRouter, createWebHashHistory } from 'vue-router'
import DashboardView from '@/views/DashboardView.vue'
import LiveView from '@/views/LiveView.vue'
import SettingsView from '@/views/SettingsView.vue'
import ExperimentsView from '@/views/ExperimentsView.vue'

/*
 * Hash history on purpose: FastAPI serves this build through StaticFiles, which
 * 404s on unknown paths. Hash routes need no catch-all route on the backend,
 * and filters stay bookmarkable as #/dashboard?period=week.
 */
export const router = createRouter({
  history: createWebHashHistory(),
  routes: [
    { path: '/', name: 'live', component: LiveView, meta: { title: 'Live' } },
    { path: '/dashboard', name: 'dashboard', component: DashboardView, meta: { title: 'Dashboard' } },
    { path: '/experiments', name: 'experiments', component: ExperimentsView, meta: { title: 'Experiments' } },
    { path: '/settings', name: 'settings', component: SettingsView, meta: { title: 'Settings' } },
    { path: '/:pathMatch(.*)*', redirect: '/' },
  ],
})
