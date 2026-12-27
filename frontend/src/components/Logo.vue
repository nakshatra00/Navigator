<script setup>
import { ref } from 'vue'
// The name is drawn as shapes, so it needs no font. The simple version leaves out the compass marks for small sizes.
defineProps({ simple: Boolean })
// The needle swings once when the logo first shows and when it is pointed at, then rests.
const swing=ref('opening')
</script>
<template>
  <svg class="navigator-logo" :class="swing" @mouseenter="swing||='pointed'" @animationend="swing=''" viewBox="0 -2 789.5 104" role="img" aria-label="NAVigator">
    <g v-if="simple"><g transform="translate(0.00 0)"><path fill="currentColor" d="M0 0 L19 0 L19 100 L0 100Z"/><path fill="currentColor" d="M65 0 L84 0 L84 100 L65 100Z"/><path fill="currentColor" d="M0 0 L24.7 0 L84 100 L59.3 100Z"/></g>
    <g transform="translate(94.00 0)"><path fill="currentColor" d="M0 100 L21.28 100 L49.0 27.74 L76.72 100 L98 100 L59.64 0 L38.36 0Z"/><path fill="currentColor" d="M25.22 62 L72.78 62 L79.05 78.34 L18.95 78.34Z"/></g>
    <g transform="translate(180.00 0)"><path fill="currentColor" d="M0 0 L21.28 0 L49.0 72.26 L76.72 0 L98 0 L59.64 100 L38.36 100Z"/></g>
    <g transform="translate(291.00 0)"><path fill="currentColor" d="M0 0 L12.5 0 L12.5 100 L0 100Z"/></g>
    <g transform="translate(321.50 0)"><path fill="none" stroke="currentColor" stroke-width="12.5" d="M84.59 19.14 A45.25 45.25 0 1 0 96.75 50"/><path fill="currentColor" d="M55 50 L103.0 50 L102.0 61.5 L55 61.5Z"/></g>
    <g transform="translate(433.50 0)"><path fill="currentColor" d="M0 100 L14.0 100 L46.0 17.95 L78.0 100 L92 100 L53.0 0 L39.0 0Z"/><path fill="currentColor" d="M21.82 62 L70.18 62 L74.37 72.75 L17.63 72.75Z"/></g>
    <g transform="translate(521.50 0)"><path fill="currentColor" d="M0 0 L70 0 L70 11.75 L0 11.75Z"/><path fill="currentColor" d="M28.75 0 L41.25 0 L41.25 100 L28.75 100Z"/></g>
    <g transform="translate(598.50 0)"><circle fill="none" stroke="currentColor" stroke-width="12" cx="51.5" cy="50" r="45.5"/><g transform="translate(51.5 50) rotate(40)"><path class="needle" fill="var(--logo-gold,#f4b942)" d="M0 -31 21 24.18 0 12.4 -21 24.18Z"/></g></g>
    <g transform="translate(719.50 0)"><path fill="currentColor" d="M0 0 L12.5 0 L12.5 100 L0 100Z"/><path fill="none" stroke="currentColor" stroke-width="12.5" d="M6.25 6.25 H35.0 a22.75 22.75 0 0 1 0 45.5 H6.25"/><path fill="currentColor" d="M28 51.75 L43.62 51.75 L72 100 L56.38 100Z"/></g></g>
    <g v-else><g transform="translate(0.00 0)"><path fill="currentColor" d="M0 0 L19 0 L19 100 L0 100Z"/><path fill="currentColor" d="M65 0 L84 0 L84 100 L65 100Z"/><path fill="currentColor" d="M0 0 L24.7 0 L84 100 L59.3 100Z"/></g>
    <g transform="translate(94.00 0)"><path fill="currentColor" d="M0 100 L21.28 100 L49.0 27.74 L76.72 100 L98 100 L59.64 0 L38.36 0Z"/><path fill="currentColor" d="M25.22 62 L72.78 62 L79.05 78.34 L18.95 78.34Z"/></g>
    <g transform="translate(180.00 0)"><path fill="currentColor" d="M0 0 L21.28 0 L49.0 72.26 L76.72 0 L98 0 L59.64 100 L38.36 100Z"/></g>
    <g transform="translate(291.00 0)"><path fill="currentColor" d="M0 0 L12.5 0 L12.5 100 L0 100Z"/></g>
    <g transform="translate(321.50 0)"><path fill="none" stroke="currentColor" stroke-width="12.5" d="M84.59 19.14 A45.25 45.25 0 1 0 96.75 50"/><path fill="currentColor" d="M55 50 L103.0 50 L102.0 61.5 L55 61.5Z"/></g>
    <g transform="translate(433.50 0)"><path fill="currentColor" d="M0 100 L14.0 100 L46.0 17.95 L78.0 100 L92 100 L53.0 0 L39.0 0Z"/><path fill="currentColor" d="M21.82 62 L70.18 62 L74.37 72.75 L17.63 72.75Z"/></g>
    <g transform="translate(521.50 0)"><path fill="currentColor" d="M0 0 L70 0 L70 11.75 L0 11.75Z"/><path fill="currentColor" d="M28.75 0 L41.25 0 L41.25 100 L28.75 100Z"/></g>
    <g transform="translate(598.50 0)"><circle fill="none" stroke="currentColor" stroke-width="10" cx="51.5" cy="50" r="46.5"/><g transform="translate(51.5 50) rotate(0)"><path stroke="currentColor" stroke-width="5" d="M0 -42V-35.5"/></g>
    <g transform="translate(51.5 50) rotate(90)"><path stroke="currentColor" stroke-width="5" d="M0 -42V-35.5"/></g>
    <g transform="translate(51.5 50) rotate(180)"><path stroke="currentColor" stroke-width="5" d="M0 -42V-35.5"/></g>
    <g transform="translate(51.5 50) rotate(270)"><path stroke="currentColor" stroke-width="5" d="M0 -42V-35.5"/></g>
    <g transform="translate(51.5 50) rotate(40)"><path class="needle" fill="var(--logo-gold,#f4b942)" d="M0 -28 18.5 21.84 0 11.200000000000001 -18.5 21.84Z"/></g></g>
    <g transform="translate(719.50 0)"><path fill="currentColor" d="M0 0 L12.5 0 L12.5 100 L0 100Z"/><path fill="none" stroke="currentColor" stroke-width="12.5" d="M6.25 6.25 H35.0 a22.75 22.75 0 0 1 0 45.5 H6.25"/><path fill="currentColor" d="M28 51.75 L43.62 51.75 L72 100 L56.38 100Z"/></g></g>
  </svg>
</template>
<style scoped>
.navigator-logo { display:block; flex:none; height:1em; width:auto; aspect-ratio:789.5/104 }
.opening .needle, .pointed .needle { animation:settle 2.4s ease-in-out }
.opening .needle { animation-delay:.6s }
@keyframes settle { 16% { transform:rotate(-46deg) } 36% { transform:rotate(24deg) } 54% { transform:rotate(-12deg) } 70% { transform:rotate(6deg) } 84% { transform:rotate(-2.5deg) } }
:is(.still, .motion-paused) .needle { animation:none }
@media(prefers-reduced-motion:reduce) { .navigator-logo .needle { animation:none } }
</style>
