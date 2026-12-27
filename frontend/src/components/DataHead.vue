<script setup>
defineProps({ page: String })
const tabs = [['updates', 'Update'], ['quality', 'Data quality'], ['taxonomy', 'Classifications']]
</script>
<template>
  <div class="page-heading"><div><h1>Data</h1></div><slot /></div>
  <nav class="page-tabs" aria-label="Data pages"><a v-for="[id, name] in tabs" :key="id" :href="'#' + id" :aria-current="page === id ? 'page' : undefined">{{ name }}</a></nav>
</template>
