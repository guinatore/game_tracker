<script setup lang="ts">
/*
 An app's icon, or an empty square of the same size when it has none: names
 stay aligned whether their app has an icon or not.
*/
import { ref } from 'vue'
import { appIconUrl } from '@/api/client'

withDefaults(
  defineProps<{
    appId: number
    /** Width and height, in px. The PNG is up to 256 px: the browser shrinks it. */
    size?: number
  }>(),
  { size: 20 },
)

/*
 A failed load shows the empty square until the next mount: a 404 when the app has
 no icon, else the backend was unreachable.
*/
const failed = ref(false)
</script>

<template>
  <img
    v-if="!failed"
    class="app-icon"
    :src="appIconUrl(appId)"
    :width="size"
    :height="size"
    alt=""
    @error="failed = true"
  />
  <span
    v-else
    class="app-icon app-icon--empty"
    :style="{ width: `${size}px`, height: `${size}px` }"
    aria-hidden="true"
  />
</template>

<style scoped>
.app-icon {
  flex: none;
  object-fit: contain;
}

.app-icon--empty {
  display: inline-block;
  border-radius: var(--radius-sm);
  background: var(--border);
}
</style>
