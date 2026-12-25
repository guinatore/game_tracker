<script setup lang="ts">
import { computed } from 'vue'

/*
Temporary, for the style experiments (style.ts): a drawing of pixelArt.ts, in the text's
colour, each of its pixels `scale` CSS pixels wide. One SVG path, a square per pixel.
*/
const props = withDefaults(defineProps<{ rows: string[]; scale?: number }>(), { scale: 2 })

const path = computed(() =>
  props.rows
    .flatMap((row, y) => [...row].map((cell, x) => (cell === '#' ? `M${x} ${y}h1v1h-1z` : '')))
    .join(''),
)
</script>

<template>
  <svg
    :viewBox="`0 0 ${rows[0].length} ${rows.length}`"
    :width="rows[0].length * scale"
    :height="rows.length * scale"
    shape-rendering="crispEdges"
    aria-hidden="true"
  >
    <path :d="path" fill="currentColor" />
  </svg>
</template>
