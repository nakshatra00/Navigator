<script setup>
import { useId } from 'vue'
const id=useId()
</script>
<template>
  <!-- Use the original artwork as a luminance mask for its two text regions. -->
  <svg class="amc" viewBox="24 23 710 286" role="img" aria-label="Aditya Birla Capital Asset Management">
    <defs>
      <filter :id="id+'white-type'" color-interpolation-filters="sRGB">
        <feColorMatrix values="0 0 0 0 1  0 0 0 0 1  0 0 0 0 1  0 -1.32 0 0 1.23"/>
      </filter>
      <clipPath :id="id+'lettering'"><path d="M301 23H735V200H301Z M24 242H734V310H24Z"/></clipPath>
      <clipPath :id="id+'emblem'"><path d="M27 27H283V189H27Z M27 218H728V227H27Z"/></clipPath>
    </defs>
    <image href="/aditya-birla-asset-management.png" width="780" height="330" :clip-path="`url(#${id}emblem)`"/>
    <image href="/aditya-birla-asset-management.png" width="780" height="330" :clip-path="`url(#${id}lettering)`" :filter="`url(#${id}white-type)`"/>
  </svg>
</template>
