<script setup>
defineProps({ page: Number, total: Number, limit: { default: 30 } })
const emit = defineEmits(['change'])
</script>
<template><div class="pagination"><span>{{ total ? (page - 1) * limit + 1 : 0 }}–{{ Math.min(page * limit, total || 0) }} of {{ (total || 0).toLocaleString('en-IN') }}</span><div><button type="button" class="button small-button secondary" :disabled="page <= 1" @click="emit('change', page - 1)">Previous</button><button type="button" class="button small-button secondary" :disabled="page * limit >= total" @click="emit('change', page + 1)">Next</button></div></div></template>
