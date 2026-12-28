<script setup>
import Icon from './Icon.vue'
import { difference } from '../difference.js'
defineProps({picks:Array})
defineEmits(['close'])
</script>
<template>
  <!-- Outside the page, so the menu bar cannot cover it. -->
  <Teleport to=".top-layout"><div v-if="picks.length" class="difference" role="status">
    <template v-for="(p,i) in picks" :key="p.id"><span v-if="i" class="sign" aria-hidden="true">−</span><div class="pick"><b>{{ p.text }}</b><span><small>{{ p.fund }}</small><small>{{ p.label }}</small></span></div></template>
    <p v-if="picks.length===1">Right-click another {{ {rank:'rank',gap:'gap'}[picks[0].kind]||'return' }} to see the difference</p>
    <div v-else class="answer"><small>Difference</small><strong>{{ difference(picks) }}</strong></div>
    <button type="button" aria-label="Close the difference" title="Close (Esc)" @click="$emit('close')"><Icon name="close" :size="16" /></button>
  </div></Teleport>
</template>
<style scoped>
.difference { position:fixed; z-index:200; left:50%; top:4px; transform:translateX(-50%); display:flex; align-items:center; gap:16px; max-width:calc(100vw - 24px); min-height:48px; box-sizing:border-box; padding:5px 8px 5px 18px; border-radius:8px; background:white; color:var(--ink); box-shadow:0 0 0 2px var(--gold-edge),0 10px 30px #1a000780; font-variant-numeric:tabular-nums }
.pick { display:flex; align-items:center; gap:10px; min-width:0 } .pick > span { min-width:0 } small { display:block; font-size:12px; line-height:17px; color:var(--subtle); white-space:nowrap; overflow:hidden; text-overflow:ellipsis; max-width:270px } b { font-size:17px; font-weight:600; white-space:nowrap }
.sign { font-size:20px; color:var(--subtle) } p { margin:0; font-size:14px; color:var(--subtle) }
.answer { flex:none; display:flex; align-items:baseline; gap:8px; padding-left:16px; border-left:1px solid var(--line) } strong { font-size:20px; font-weight:700; color:var(--wine); white-space:nowrap }
button { flex:none; display:grid; place-items:center; width:32px; height:32px; border:0; border-radius:6px; background:none; color:var(--subtle); cursor:pointer } button:hover { background:#f3e9eb; color:var(--wine) }
@media(max-width:700px) { .difference { gap:10px; flex-wrap:wrap; width:100% } small { max-width:180px } }
@media print { .difference { display:none } }
</style>
