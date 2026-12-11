import { createApp } from 'vue'
import App from './App.vue'
import { router } from '@/router'
import '@/styles/base.css'
// Sets dark or light on <html> when imported, before the app mounts.
import '@/composables/useColorMode'

createApp(App).use(router).mount('#app')
