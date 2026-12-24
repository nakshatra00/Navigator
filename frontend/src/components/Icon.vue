<script setup>
defineProps({ name: String, size: { default: 20 } })
const paths = {
  grid: 'M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z',
  funds: 'M4 20V10m5 10V5m5 15v-8m5 8V3M2 20h20',
  returns: 'M3 17l6-6 4 4 8-9M16 6h5v5M3 21h18',
  peers: 'M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2M16 3a4 4 0 0 1 0 8m6 10v-2a4 4 0 0 0-3-3.87M9 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8Z',
  layers: 'm12 3 10 5-10 5L2 8zM2 12l10 5 10-5M2 16l10 5 10-5',
  shield: 'M12 22s8-4 8-11V5l-8-3-8 3v6c0 7 8 11 8 11Zm-4-10 3 3 5-6',
  search: 'M21 21l-5.2-5.2M18 10a8 8 0 1 0-16 0 8 8 0 0 0 16 0Z',
  plus: 'M12 5v14M5 12h14',
  close: 'm6 6 12 12M6 18 18 6',
  history: 'M3 11a9 9 0 1 1 2 7M3 5v6h6m3-4v5l3 2',
  rolling: 'M3 17 9 11l4 4 8-9M3 10l6-6 4 4M16 6h5v5',
  arrow: 'M3.5 12h17m-7-7 7 7-7 7',
  chevron: 'm9 6 6 6-6 6',
  edit: 'm16 3 5 5-12 12-6 1 1-6zM14 5l5 5',
  archive: 'M3 3h18v5H3zM5 8v13h14V8M9 12h6',
  download: 'M12 3v12m-5-5 5 5 5-5M4 16v5h16v-5',
  calendar: 'M8 2v4m8-4v4M3 10h18M3 4h18v18H3z',
  check: 'm5 12 4 4L19 6',
  info: 'M12 11v6m0-10v.01M22 12A10 10 0 1 1 2 12a10 10 0 0 1 20 0Z',
  refresh: 'M20 7v5h-5M4 17v-5h5M6 6a8 8 0 0 1 13 2M5 16a8 8 0 0 0 13 2',
  folder: 'M3 7V4h6l3 3h9v14H3z',
  database: 'M20 6c0 2-4 3-8 3S4 8 4 6s4-3 8-3 8 1 8 3ZM4 6v12c0 2 4 3 8 3s8-1 8-3V6M4 12c0 2 4 3 8 3s8-1 8-3',
}
</script>
<template><svg :width="size" :height="size" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.65" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path :d="paths[name] || paths.folder" /></svg></template>
