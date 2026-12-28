<script setup>
import Modal from './Modal.vue'
import { SHORTCUTS } from '../keys.js'
defineEmits(['close'])
</script>
<template>
  <Modal title="Keyboard controls" @close="$emit('close')">
    <section v-for="[title,rows] in SHORTCUTS" :key="title"><h3>{{ title }}</h3>
      <dl><div v-for="[keys,what] in rows" :key="what"><dt><template v-for="k in keys" :key="k"><span v-if="k==='to'"> to </span><kbd v-else>{{ k }}</kbd></template></dt><dd>{{ what }}</dd></div></dl>
    </section>
  </Modal>
</template>
<style scoped>
section { padding:0 24px 10px } section:first-of-type { padding-top:14px } section:last-of-type { padding-bottom:22px }
h3 { margin:8px 0 4px; font-size:13px; font-weight:600; color:var(--wine) }
dl { margin:0 } dl div { display:grid; grid-template-columns:120px 1fr; align-items:center; gap:14px; min-height:34px } dt { font-size:13px; color:var(--subtle) } dd { margin:0; font-size:14px; color:var(--ink) }
kbd { display:inline-block; min-width:24px; margin-right:4px; padding:2px 7px; border:1px solid var(--field-border); border-radius:5px; background:var(--surface); text-align:center; font:inherit; font-size:13px; color:var(--ink) }
</style>
