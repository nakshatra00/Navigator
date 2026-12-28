<script setup>
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { api, formatDate, queryString } from '../api.js'
import Icon from '../components/Icon.vue'
import Modal from '../components/Modal.vue'
import FundTable from '../components/FundTable.vue'
import Pagination from '../components/Pagination.vue'
import { fundRows, isOwn, ownFirst } from '../fundList.js'
import { useMenus } from '../menus.js'
import { neighbour, peerKeys, useKeys } from '../keys.js'
import { code, day, fileName, saveCsv, saveExcel } from '../xlsx.js'
const props = defineProps({ bootstrap: Object, initialPeerId: Number })
const emit = defineEmits(['changed','notify','openFund','openReturns','choose'])
const LIMIT=100
const list = ref([]), selectedId = ref(props.initialPeerId || null), detail = ref(null), members = ref({items:[],total:0}), memberPage = ref(1), asOf = ref(props.bootstrap.today), search = ref(''), subFilter = ref(''), showArchived = ref(false), loading = ref(false), error = ref('')
const modal = ref(null), saving = ref(false), modalError = ref(''), form = ref({}), pickerSearch = ref(''), pickerAmc = ref(''), pickerPage = ref(1), picker = ref({items:[],total:0}), pickerLoading = ref(false), selection = ref(new Set())
const exportEnd=ref(props.bootstrap.latest_nav_date||props.bootstrap.today), exportStart=ref(''), exportMode=ref('fixed'), exportAsOf=ref(asOf.value)
const tab=ref('funds'),root=ref(null),closeMenus=useMenus(root),dataset=ref('nav')
function openHistory(kind){
  dataset.value=kind
  exportEnd.value=props.bootstrap.latest_nav_date || props.bootstrap.today
  exportStart.value=props.bootstrap.nav_export_start
  exportAsOf.value=asOf.value
  exportMode.value='fixed'
  modal.value='nav-export'
  closeMenus()
}
let request = 0, pickerRequest = 0, timer
const activeSubs = computed(() => props.bootstrap.subcategories.filter(s=>!s.archived&&!s.parent_archived))
const visible = computed(() => list.value.filter(p => (showArchived.value || !p.archived&&!p.category_archived&&!p.subcategory_archived) && (!subFilter.value||p.subcategory_id===Number(subFilter.value)) && p.name.toLowerCase().includes(search.value.toLowerCase())))
const selected = computed(() => list.value.find(p=>p.id===selectedId.value))
const readOnly = computed(() => selected.value?.archived || selected.value?.category_archived || selected.value?.subcategory_archived)
const activeIds = computed(() => new Set(detail.value?.memberships.filter(m=>m.active).map(m=>m.fund_id)||[]))
const history = computed(() => detail.value?.memberships || [])
async function loadList() {
  try { list.value=await api(`/peers?as_of=${asOf.value}`); if (!selectedId.value&&visible.value.length) selectedId.value=visible.value[0].id }
  catch(e){error.value=e.message}
}
async function loadSelected() {
  const current=++request
  if (!selectedId.value) return
  loading.value=true; error.value=''
  try {
    const [d,m]=await Promise.all([api(`/peers/${selectedId.value}?as_of=${asOf.value}`),api(`/funds?${queryString({peer_id:selectedId.value,as_of:asOf.value,page:memberPage.value,limit:LIMIT})}`)])
    if(current===request){detail.value=d;members.value={...m,items:ownFirst(m.items)}}
  } catch(e){if(current===request)error.value=e.message} finally{if(current===request)loading.value=false}
}
watch(selectedId,()=>{memberPage.value=1;if(!readOnly.value)emit('choose',selectedId.value);detail.value=null;members.value={items:[],total:0};loadSelected()})
watch(asOf,()=>{memberPage.value=1;loadList();loadSelected()})
watch(memberPage,loadSelected)
useKeys(peerKeys(step=>{const next=neighbour(visible.value.map(p=>p.id),selectedId.value,step);if(next)selectedId.value=next}))
onMounted(async()=>{await loadList();if(props.initialPeerId)await loadSelected()})
watch(()=>props.bootstrap,()=>{loadList();loadSelected()})
function open(kind,item={}) {
  modalError.value='';modal.value=kind
  if(kind==='create'||kind==='edit') form.value={name:item.name||'',description:item.description||'',subcategory_id:item.subcategory_id||Number(subFilter.value)||activeSubs.value[0]?.id||''}
  if(kind==='add'){form.value={valid_from:props.bootstrap.settings.start,valid_to:'',reason:''};selection.value=new Set();pickerPage.value=1;pickerSearch.value='';pickerAmc.value='';loadPicker()}
  if(kind==='membership')form.value={id:item.id,valid_from:item.valid_from,valid_to:item.valid_to||'',reason:item.reason}
  if(kind==='remove')form.value={id:item.id,fund_name:item.fund_name,on:asOf.value}
}
async function loadPicker() {
  const current=++pickerRequest;pickerLoading.value=true
  try{const result=await api(`/funds?${queryString({q:pickerSearch.value,amc_id:pickerAmc.value,page:pickerPage.value,as_of:asOf.value})}`);if(current===pickerRequest&&modal.value==='add'){picker.value=result;modalError.value=''}}
  catch(e){if(current===pickerRequest&&modal.value==='add')modalError.value=e.message}finally{if(current===pickerRequest)pickerLoading.value=false}
}
watch([pickerSearch,pickerAmc],()=>{if(modal.value!=='add')return;pickerRequest++;pickerLoading.value=true;pickerPage.value=1;clearTimeout(timer);timer=setTimeout(loadPicker,180)},{flush:'sync'})
watch(pickerPage,()=>{if(modal.value==='add'){clearTimeout(timer);loadPicker()}})
watch(modal,value=>{if(value!=='add'){clearTimeout(timer);pickerRequest++;pickerLoading.value=false}})
function toggle(id){if(selection.value.has(id))selection.value.delete(id);else selection.value.add(id)}
function removeFund(id){const member=history.value.find(m=>m.fund_id===id&&m.active);if(member)open('remove',member)}
async function save() {
  if(saving.value)return
  saving.value=true;modalError.value=''
  try{
    let message='Peer set saved.', created
    if(modal.value==='create')created=await api('/peers',{method:'POST',body:{...form.value,subcategory_id:Number(form.value.subcategory_id)}})
    if(modal.value==='edit')await api(`/peers/${selectedId.value}`,{method:'PATCH',body:{...form.value,subcategory_id:Number(form.value.subcategory_id)}})
    if(modal.value==='archive'){await api(`/peers/${selectedId.value}`,{method:'DELETE',body:{}});message='Peer set archived. Its membership history is preserved.';showArchived.value=true}
    if(modal.value==='add'){const result=await api('/memberships',{method:'POST',body:{...form.value,peer_set_id:selectedId.value,fund_ids:[...selection.value]}});message=`${result.added} fund${result.added===1?'':'s'} added to the peer set.`}
    if(modal.value==='membership') {await api(`/memberships/${form.value.id}`,{method:'PATCH',body:form.value});message='Membership dates saved.'}
    if(modal.value==='remove'){await api(`/memberships/${form.value.id}`,{method:'DELETE',body:{on:form.value.on}});message='Membership ended. Historical dates remain available.'}
    modal.value=null
    if(created)selectedId.value=created.id
    await loadList();await loadSelected();emit('changed');emit('notify',message)
  }catch(e){modalError.value=e.message}finally{saving.value=false}
}
async function restore(){try{await api(`/peers/${selectedId.value}`,{method:'PATCH',body:{archived:false}});await loadList();emit('changed');emit('notify','Peer set restored.')}catch(e){error.value=e.message}}
const filtered=computed(()=>Boolean(subFilter.value||showArchived.value))
const about=computed(()=>{const p=selected.value;return p?[p.category,p.subcategory,...(p.description&&![p.name,p.subcategory].includes(p.description)?[p.description]:[])].join(' · '):''})
// Saves the tab on screen, with every fund in it.
async function saveList(kind){
  closeMenus();error.value=''
  const set=selected.value,on=asOf.value,wanted=tab.value
  try{
    let rows
    if(wanted==='funds'){
      const items=[]
      for(let page=1,total=1;(page-1)*LIMIT<total;page++){const r=await api(`/funds?${queryString({peer_id:set.id,as_of:on,page,limit:LIMIT})}`);items.push(...r.items);total=r.total}
      rows=fundRows(ownFirst(items))
    }else rows=[['Fund','AMFI code','From','Until (first day out)',`In the set on ${formatDate(on)}`],...history.value.map(m=>[m.fund_name,code(m.amfi_code),day(m.valid_from),day(m.valid_to),m.active?'Yes':'No'])]
    const name=fileName(set.name,wanted==='funds'?'funds':'membership dates',on)
    if(kind==='csv')saveCsv(rows,name);else await saveExcel([{name:wanted==='funds'?'Funds':'Membership dates',rows,left:1,filter:true}],name)
  }catch(e){error.value=e.message}
}
onUnmounted(()=>{clearTimeout(timer);request++;pickerRequest++})
</script>
<template>
  <div ref="root">
  <div class="page-heading"><div><h1>Peer sets</h1></div><button class="button primary" @click="open('create')"><Icon name="plus" :size="18" />New peer set</button></div>
  <div class="error-banner" v-if="error" role="alert">{{ error }}<button class="text-button" @click="loadList();loadSelected()">Retry</button></div>
  <div class="two-pane">
    <aside class="sheet-card pick-list" aria-label="Your peer sets">
      <div class="pick-tools"><input type="search" v-model="search" placeholder="Find a peer set" aria-label="Search peer sets" />
        <details class="menu"><summary :class="{on:filtered}">Filter</summary><div>
          <label class="field">Subcategory<select v-model="subFilter" aria-label="Peer-set subcategory filter"><option value="">All subcategories</option><option v-for="s in bootstrap.subcategories" :key="s.id" :value="s.id">{{ s.category_name }} / {{ s.name }}</option></select></label>
          <label class="tick"><input type="checkbox" v-model="showArchived" />Include archived</label></div></details></div>
      <button v-for="p in visible" :key="p.id" type="button" class="pick-item" :aria-pressed="selectedId===p.id" :title="p.subcategory" @click="selectedId=p.id"><span>{{ p.name }}<em v-if="p.archived"> · Archived</em></span><small>{{ p.member_count }}</small></button>
      <p v-if="!visible.length" class="nothing">{{ list.length?'No peer set matches.':'No peer sets yet.' }}</p>
    </aside>
    <section v-if="selected" class="sheet-card">
      <div class="card-head"><div><h2>{{ selected.name }}<span v-if="selected.archived" class="pill">Archived</span></h2><p>{{ about }}</p></div>
        <div class="card-actions">
          <button v-if="!readOnly" class="button secondary" @click="emit('openReturns',selectedId)"><Icon name="returns" :size="16" />Returns</button>
          <details class="menu"><summary>Download</summary><div class="menu-list">
            <button type="button" @click="saveList('xlsx')"><b>{{ tab==='funds'?'Fund list':'Membership dates' }}, Excel</b><small>{{ tab==='funds'?'With AMFI codes, latest NAV and TER':'When each fund joined and left' }}</small></button>
            <button type="button" @click="saveList('csv')"><b>{{ tab==='funds'?'Fund list':'Membership dates' }}, CSV</b></button>
            <button type="button" @click="openHistory('nav')"><b>NAV history, CSV</b><small>You choose the dates</small></button>
            <button type="button" @click="openHistory('ter')"><b>TER history, CSV</b><small>You choose the dates</small></button></div></details>
          <details v-if="!selected.archived" class="menu"><summary>More</summary><div class="menu-list">
            <button type="button" @click="closeMenus();open('edit',selected)"><b>Edit name and details</b></button>
            <button type="button" @click="closeMenus();open('archive')"><b>Archive this peer set</b><small>You can restore it later</small></button></div></details>
          <button v-else class="button secondary" @click="restore">Restore</button>
          <button class="button primary" :disabled="readOnly" @click="open('add')"><Icon name="plus" :size="16" />Add funds</button></div></div>
      <div class="card-tabs"><button type="button" :aria-pressed="tab==='funds'" @click="tab='funds'">Funds<small>{{ members.total }}</small></button><button type="button" :aria-pressed="tab==='dates'" @click="tab='dates'">Membership dates<small>{{ history.length }}</small></button>
        <label>As of<input type="date" v-model="asOf" aria-label="Membership as of" required /></label></div>
      <p v-if="readOnly" class="line-note">This peer set or its category is archived. Restore it before adding funds.</p>
      <template v-if="tab==='funds'"><FundTable :items="members.items" :loading="loading&&!members.items.length" :as-of="asOf" :manage="!readOnly" :empty="history.length?'No funds were in this set on that date.':'No funds yet. Choose Add funds to start.'" @open="emit('openFund',$event)" @remove="removeFund" /><Pagination v-if="members.total>LIMIT" :limit="LIMIT" :page="memberPage" :total="members.total" @change="memberPage=$event" /></template>
      <div v-else class="grid-scroll"><table class="grid"><thead><tr><th>Fund</th><th>From</th><th>Until (first day out)</th><th>On {{ formatDate(asOf) }}</th><th><span class="sr-only">Change</span></th></tr></thead><tbody>
        <tr v-for="m in history" :key="m.id" :class="{mine:isOwn(m.fund_name)}"><td><button class="name" @click="emit('openFund',m.fund_id)">{{ m.fund_name }}</button></td><td>{{ formatDate(m.valid_from) }}</td><td>{{ m.valid_to ? formatDate(m.valid_to) : 'Ongoing' }}</td><td>{{ m.active?'In the set':'Not in the set' }}</td><td class="n"><button class="row-action" @click="open('membership',m)">Edit dates</button><button v-if="m.active" class="row-action" @click="open('remove',m)">End</button></td></tr>
        <tr v-if="!history.length"><td colspan="5" class="nothing">No funds yet. Choose Add funds to start.</td></tr></tbody></table></div>
    </section>
    <section v-else class="sheet-card nothing"><p>{{ list.length?'Choose a peer set.':'Create your first peer set, then add funds from any category.' }}</p><button v-if="!list.length" class="button primary" @click="open('create')">New peer set</button></section>
  </div>

  <Modal v-if="modal" :title="({create:'New peer set',edit:'Edit peer set',archive:'Archive this peer set?',add:`Add funds to ${selected?.name}`,membership:'Edit membership dates',remove:'Remove this fund?', 'nav-export':dataset==='nav'?'Download NAV history':'Download TER history'})[modal]" :subtitle="modal==='nav-export'?selected?.name:undefined" :wide="modal==='add'" @close="!saving&&(modal=null)">
    <form v-if="modal==='nav-export'" action="/api/export" method="get" class="modal-form">
      <input type="hidden" name="peer_id" :value="selectedId" /><input type="hidden" name="dataset" :value="dataset==='nav'?'nav_matrix':'expenses'" />
      <div class="form-grid"><label class="field">From date<input v-model="exportStart" type="date" name="start" :max="exportEnd" required /></label><label class="field">To date<input v-model="exportEnd" type="date" name="end" :min="exportStart" required /></label></div>
      <template v-if="dataset==='nav'"><label class="field">Funds to include<select v-model="exportMode" name="membership"><option value="fixed">Members on a chosen date, for the full period</option><option value="historical">Members active on each NAV date</option></select></label>
      <label v-if="exportMode==='fixed'" class="field">Membership date<input v-model="exportAsOf" type="date" name="as_of" required /></label>
      <p class="small muted">One row per date and one column per fund, with ISIN and AMFI code at the top. Missing NAVs are blank. For Excel, or to pick single funds, use Download NAV in the top bar.</p></template>
      <p v-else class="small muted">One row per fund and date, for the days each fund was in the set.</p>
      <div class="modal-actions"><button type="button" class="button secondary" @click="modal=null">Cancel</button><button class="button primary" type="submit">Download CSV</button></div>
    </form>
    <form v-else @submit.prevent="save" class="modal-form"><div class="error-banner" v-if="modalError" role="alert">{{ modalError }}</div>
      <template v-if="modal==='create'||modal==='edit'"><label class="field">Peer-set name<input v-model="form.name" maxlength="200" required placeholder="e.g. Core equity shortlist" autofocus /></label><label class="field">Subcategory<select v-model="form.subcategory_id" required><option value="" disabled>Select a subcategory</option><option v-for="s in activeSubs" :key="s.id" :value="s.id">{{ s.category_name }} / {{ s.name }}</option></select></label><label class="field"><span>Description <span class="optional">optional</span></span><textarea v-model="form.description" maxlength="2000" rows="3" placeholder="What makes these funds comparable?" /></label><div class="soft-notice">Funds do not need to share this official subcategory to join the peer set.</div></template>
      <template v-if="modal==='archive'"><p>Archive <strong>{{ selected.name }}</strong>? It leaves your list, and nothing is deleted. To restore it, tick Include archived under Filter.</p></template>
      <template v-if="modal==='add'"><div class="filter-bar picker-filters"><label class="search-box"><Icon name="search" :size="18" /><input v-model="pickerSearch" @keydown.enter.prevent type="search" placeholder="Search fund name or AMFI code" aria-label="Search funds to add" /></label><select v-model="pickerAmc" aria-label="Fund house for selection"><option value="">All fund houses</option><option v-for="a in bootstrap.amcs" :key="a.id" :value="a.id">{{ a.name }}</option></select></div><div class="selection-summary"><strong>{{ selection.size }} funds selected</strong><span class="small muted">Returns use each fund’s Direct plan, Growth option</span><span v-if="pickerLoading" role="status" class="small muted">Searching…</span><button type="button" class="text-button" :disabled="!selection.size" @click="selection=new Set()">Clear selection</button></div><div class="picker-table"><FundTable :items="picker.items" :loading="pickerLoading" :as-of="asOf" selectable compact :selected="selection" :disabled="activeIds" empty="No fund matches. Try fewer words." @toggle="toggle" @open="emit('openFund',$event)" /></div><Pagination :page="pickerPage" :total="picker.total" @change="pickerPage=$event" /><div class="form-grid"><label class="field">Membership starts<input v-model="form.valid_from" type="date" required /></label><label class="field"><span>Membership ends <span class="optional">optional, exclusive</span></span><input v-model="form.valid_to" type="date" :min="form.valid_from" /></label></div><label class="field"><span>Reason <span class="optional">optional</span></span><input v-model="form.reason" maxlength="1000" placeholder="e.g. Initial research universe" /></label></template>
      <template v-if="modal==='membership'"><div class="form-grid"><label class="field">Membership starts<input v-model="form.valid_from" type="date" required /></label><label class="field"><span>Membership ends <span class="optional">exclusive</span></span><input v-model="form.valid_to" type="date" :min="form.valid_from" /></label></div><label class="field">Reason<input v-model="form.reason" maxlength="1000" /></label><p class="small muted">Clear the end date for an ongoing membership. Intervals for the same fund may not overlap.</p></template>
      <template v-if="modal==='remove'"><p><strong>{{ form.fund_name }}</strong> stays in the set for earlier dates.</p><label class="field">First day it is no longer in this peer set<input v-model="form.on" type="date" required /></label><p class="small muted">This must be after the day it joined.</p></template>
      <div class="modal-actions"><button type="button" class="button secondary" :disabled="saving" @click="modal=null">Cancel</button><button class="button primary" :disabled="saving||(modal==='add'&&!selection.size)">{{ saving?'Saving…':modal==='add'?`Add ${selection.size} fund${selection.size===1?'':'s'}`:modal==='archive'?'Archive peer set':modal==='remove'?'Remove fund':'Save peer set' }}</button></div>
    </form>
  </Modal>
  </div>
</template>

