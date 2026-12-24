<script setup>
import { onMounted, onUnmounted, ref } from 'vue'
import Icon from './Icon.vue'
defineProps({ title: String, subtitle: String, wide: Boolean })
const emit = defineEmits(['close'])
const element = ref(null)
onMounted(() => element.value.showModal())
onUnmounted(() => element.value?.close())
</script>
<template>
  <dialog ref="element" :class="['modal', { wide }]" @cancel.prevent="emit('close')" @click="event => { if (event.target === element) emit('close') }" aria-labelledby="modal-title">
    <div class="modal-head"><div><h2 id="modal-title">{{ title }}</h2><p v-if="subtitle">{{ subtitle }}</p></div><button class="icon-button" aria-label="Close dialog" @click="emit('close')"><Icon name="close" /></button></div>
    <slot />
  </dialog>
</template>
