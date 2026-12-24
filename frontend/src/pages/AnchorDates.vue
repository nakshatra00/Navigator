<script setup>
import { computed, onMounted, ref } from 'vue'
import { api, formatDate } from '../api.js'
import { PRESETS, loadSelection, saveSelection } from '../anchorSelection.js'
const emit=defineEmits(['navigate','notify'])
const names={FYTD:'Financial year to date',QTD:'Quarter to date','1D':'1 trading-day change','1W':'1 week','2W':'2 weeks','1M':'1 month','2M':'2 months','3M':'3 months','6M':'6 months','1Y':'1 year','3Y':'3 years','5Y':'5 years'}
const selection=ref(loadSelection()), anchors=ref([]),showArchived=ref(false),error=ref(''),busy=ref(false)
const editing=ref(null),form=ref({name:'',anchor_date:''})
const visible=computed(()=>anchors.value.filter(a=>showArchived.value||!a.archived))
const count=computed(()=>selection.value.presets.length+selection.value.saved.filter(id=>anchors.value.some(a=>a.id===id&&!a.archived)).length)
function persist(){saveSelection(selection.value)}
function togglePreset(key){const i=selection.value.presets.indexOf(key);if(i<0)selection.value.presets.push(key);else selection.value.presets.splice(i,1);persist()}
function toggleSaved(id){const i=selection.value.saved.indexOf(id);if(i<0)selection.value.saved.push(id);else selection.value.saved.splice(i,1);persist()}
async function load(){try{anchors.value=await api('/anchor-dates?include_archived=true')}catch(e){error.value=e.message}}
function edit(anchor){editing.value=anchor.id;form.value={name:anchor.name,anchor_date:anchor.anchor_date}}
function clear(){editing.value=null;form.value={name:'',anchor_date:''}}
async function submit(){
  error.value='';busy.value=true
  try{
    const payload={name:form.value.name,anchor_date:form.value.anchor_date,archived:false}
    const saved=await api(editing.value?`/anchor-dates/${editing.value}`:'/anchor-dates',{method:editing.value?'PATCH':'POST',body:payload})
    if(!editing.value&&!selection.value.saved.includes(saved.id)){selection.value.saved.push(saved.id);persist()}
    clear();await load();emit('notify','Anchor date saved.')
  }catch(e){error.value=e.message}finally{busy.value=false}
}
async function archive(anchor){
  error.value='';busy.value=true
  try{
    await api(`/anchor-dates/${anchor.id}`,{method:'PATCH',body:{name:anchor.name,anchor_date:anchor.anchor_date,archived:!anchor.archived}})
    if(!anchor.archived){selection.value.saved=selection.value.saved.filter(id=>id!==anchor.id);persist()}
    if(editing.value===anchor.id)clear()
    await load()
  }catch(e){error.value=e.message}finally{busy.value=false}
}
onMounted(load)
</script>
<template>
  <div class="returns-title"><div><p class="section-kicker">COMPARISON SETTINGS</p><h1>Anchor dates</h1><p>Choose the periods and fixed dates to use in Returns.</p></div><button class="sheet-primary" @click="emit('navigate','returns')">View returns →</button></div>
  <div v-if="error" class="sheet-error" role="alert">{{ error }}</div>
  <section class="anchor-page">
    <div class="anchor-section-head"><div><h2>Standard periods</h2><p>These dates move with the comparison end date.</p></div><span>{{ count }} selected</span></div>
    <div class="anchor-card-grid"><label v-for="p in PRESETS" :key="p" class="anchor-card" :class="{selected:selection.presets.includes(p)}"><input type="checkbox" :checked="selection.presets.includes(p)" @change="togglePreset(p)" /><span><strong>{{ p }}</strong><small>{{ names[p] }}</small></span></label></div>
    <div class="anchor-section-head fixed-head"><div><h2>Fixed dates</h2><p>Save dates for launches, reviews or any other comparison.</p></div><label class="anchor-archived"><input v-model="showArchived" type="checkbox" /> Show archived</label></div>
    <form class="anchor-form" @submit.prevent="submit"><label>Name<input v-model="form.name" maxlength="80" placeholder="e.g. Fund launch" required /></label><label>Anchor date<input v-model="form.anchor_date" type="date" required /></label><button class="sheet-primary" :disabled="busy">{{ editing?'Save changes':'Add date' }}</button><button v-if="editing" type="button" class="sheet-save" @click="clear">Cancel</button></form>
    <div v-if="visible.length" class="fixed-list"><div v-for="anchor in visible" :key="anchor.id" class="fixed-row"><label><input type="checkbox" :disabled="!!anchor.archived" :checked="selection.saved.includes(anchor.id)&&!anchor.archived" @change="toggleSaved(anchor.id)" /><span><strong>{{ anchor.name }}</strong><small>{{ formatDate(anchor.anchor_date) }}<template v-if="anchor.archived"> · Archived</template></small></span></label><div><button v-if="!anchor.archived" class="sheet-link" @click="edit(anchor)">Edit</button><button class="sheet-link" :disabled="busy" @click="archive(anchor)">{{ anchor.archived?'Restore':'Archive' }}</button></div></div></div>
    <p v-else class="anchor-empty">No fixed dates yet. Add one above.</p>
    <div class="anchor-page-footer">Your named dates are saved in the database. Your selection is saved in this browser.</div>
  </section>
</template>
