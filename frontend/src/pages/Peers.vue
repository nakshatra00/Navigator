<script setup>
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { api, formatDate, queryString } from '../api.js'
import TableExport from '../components/TableExport.vue'
import Icon from '../components/Icon.vue'
import Modal from '../components/Modal.vue'
import FundTable from '../components/FundTable.vue'
import Pagination from '../components/Pagination.vue'
import PeerComparison from '../components/PeerComparison.vue'
const props = defineProps({ bootstrap: Object, initialPeerId: Number })
const emit = defineEmits(['changed','notify','openFund','openReturns'])
const list = ref([]), selectedId = ref(props.initialPeerId || null), detail = ref(null), members = ref({items:[],total:0}), memberPage = ref(1), asOf = ref(props.bootstrap.today), search = ref(''), subFilter = ref(''), showArchived = ref(false), loading = ref(false), error = ref('')
const modal = ref(null), saving = ref(false), modalError = ref(''), form = ref({}), pickerSearch = ref(''), pickerAmc = ref(''), pickerPage = ref(1), picker = ref({items:[],total:0}), pickerLoading = ref(false), selection = ref(new Set())
const membershipRevision=ref(0)
const exportEnd=ref(props.bootstrap.latest_nav_date||props.bootstrap.today), exportStart=ref(''), exportMode=ref('fixed'), exportAsOf=ref(asOf.value)
function openNavExport(){
  exportEnd.value=props.bootstrap.latest_nav_date || props.bootstrap.today
  exportStart.value=props.bootstrap.nav_export_start
  exportAsOf.value=asOf.value
  exportMode.value='fixed'
  modal.value='nav-export'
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
    const [d,m]=await Promise.all([api(`/peers/${selectedId.value}?as_of=${asOf.value}`),api(`/funds?${queryString({peer_id:selectedId.value,as_of:asOf.value,page:memberPage.value})}`)])
    if(current===request){detail.value=d;members.value=m}
  } catch(e){if(current===request)error.value=e.message} finally{if(current===request)loading.value=false}
}
watch(selectedId,()=>{memberPage.value=1;detail.value=null;members.value={items:[],total:0};loadSelected()})
watch(asOf,()=>{memberPage.value=1;loadList();loadSelected()})
watch(memberPage,loadSelected)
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
    if(['add','membership','remove'].includes(modal.value))membershipRevision.value++
    modal.value=null
    if(created)selectedId.value=created.id
    await loadList();await loadSelected();emit('changed');emit('notify',message)
  }catch(e){modalError.value=e.message}finally{saving.value=false}
}
async function restore(){try{await api(`/peers/${selectedId.value}`,{method:'PATCH',body:{archived:false}});await loadList();emit('changed');emit('notify','Peer set restored.')}catch(e){error.value=e.message}}
onUnmounted(()=>{clearTimeout(timer);request++;pickerRequest++})
</script>
<template>
  <div class="page-title"><div><span class="eyebrow">YOUR COMPARISON COLLECTIONS</span><h1>Peer sets<span class="title-dot">.</span></h1><p>Choose the funds that belong together. A fund can be in more than one set.</p></div><button class="button primary" @click="open('create')"><Icon name="plus" :size="18" />New peer set</button></div>
  <div class="error-banner" v-if="error" role="alert">{{ error }}<button class="text-button" @click="loadList();loadSelected()">Retry</button></div>
  <div class="peers-layout"><aside class="panel collection-sidebar"><div class="collection-title"><h2>Collections</h2><span class="count-badge">{{ visible.length }}</span></div><label class="search-box compact-search"><Icon name="search" :size="17" /><input type="search" v-model="search" placeholder="Find a peer set" aria-label="Search peer sets" /></label><select v-model="subFilter" aria-label="Peer-set subcategory filter"><option value="">All subcategories</option><option v-for="s in bootstrap.subcategories" :key="s.id" :value="s.id">{{ s.category_name }} / {{ s.name }}</option></select><label class="checkbox-label archived-toggle"><input type="checkbox" v-model="showArchived" />Include archived</label><div class="collection-list"><button v-for="p in visible" :key="p.id" :class="['collection-item',{active:selectedId===p.id}]" @click="selectedId=p.id"><span class="collection-icon"><Icon name="folder" :size="18" /></span><span><strong>{{ p.name }}</strong><small>{{ p.subcategory }}</small><small>{{ p.archived ? 'Archived · ' : '' }}{{ p.member_count }} members</small></span><Icon name="chevron" :size="15" /></button><div v-if="!visible.length" class="collection-empty"><Icon name="folder" :size="30" /><p>No peer sets here yet.</p><small>Create one to start curating.</small></div></div><div class="sidebar-note"><Icon name="info" :size="16" /><p>Members can come from any official subcategory.</p></div></aside>
  <section v-if="selected" class="panel peer-workspace"><div class="peer-header"><div><div class="pill-row"><span class="pill green">{{ selected.category }}</span><span class="pill" v-if="selected.archived">Archived</span></div><h2>{{ selected.name }}</h2><p>{{ selected.description||'A manually curated comparison set.' }}</p><span class="small muted">{{ selected.subcategory }}</span></div><div class="header-actions"><button class="icon-button bordered" title="Edit peer set" aria-label="Edit peer set" @click="open('edit',selected)"><Icon name="edit" :size="18" /></button><button v-if="!selected.archived" class="icon-button bordered" title="Archive peer set" aria-label="Archive peer set" @click="open('archive')"><Icon name="archive" :size="18" /></button><button v-else class="button secondary" @click="restore">Restore</button></div></div>
    <div class="membership-toolbar"><div><strong>{{ members.total }} members</strong><label class="as-of">Membership as of<input type="date" v-model="asOf" aria-label="Membership as of" required /></label></div><div class="header-actions"><button class="button secondary" @click="emit('openReturns',selectedId)"><Icon name="returns" :size="17" />Returns</button><button class="button secondary" @click="openNavExport"><Icon name="download" :size="17" />Download NAV series</button><a class="button secondary" :href="`/api/export?${queryString({peer_id:selectedId,dataset:'expenses',start:bootstrap.settings.start,end:bootstrap.settings.end})}`">TER CSV</a><button class="button primary" :disabled="readOnly" @click="open('add')"><Icon name="plus" :size="17" />Add funds</button></div></div>
    <div v-if="readOnly" class="soft-notice margin-inline">This peer set or its parent is archived. Restore it in Classifications before adding funds.</div>
    <PeerComparison v-if="selected.id===Number(bootstrap.settings.banking_comparison_peer_id)" :key="selected.id" :peer-id="selected.id" :bootstrap="bootstrap" :membership-revision="membershipRevision" @notify="emit('notify',$event)" />
    <FundTable :items="members.items" :loading="loading" :as-of="asOf" :manage="!readOnly" @open="emit('openFund',$event)" @remove="removeFund" /><Pagination :page="memberPage" :total="members.total" @change="memberPage=$event" />
    <details class="history-section" :open="!members.total&&history.length>0"><summary>Membership dates & history <span class="count-badge">{{ history.length }}</span></summary><div class="table-scroll"><TableExport filename="membership-history.csv" /><table><thead><tr><th>Fund</th><th>From</th><th>Until (exclusive)</th><th>Status on {{ formatDate(asOf,true) }}</th><th>Manage</th></tr></thead><tbody><tr v-for="m in history" :key="m.id"><td><button class="fund-link" @click="emit('openFund',m.fund_id)">{{ m.fund_name }}</button></td><td>{{ formatDate(m.valid_from,true) }}</td><td>{{ m.valid_to ? formatDate(m.valid_to,true) : 'Ongoing' }}</td><td><span :class="['pill',m.active?'green':'']">{{ m.active?'Included':'Not included' }}</span></td><td><div class="row-actions"><button class="text-button" @click="open('membership',m)">Edit dates</button><button v-if="m.active" class="text-button danger-text" @click="open('remove',m)">End membership</button></div></td></tr><tr v-if="!history.length"><td colspan="5" class="table-empty">Add funds to begin the membership history.</td></tr></tbody></table></div></details>
    <div class="peer-footnote"><Icon name="info" :size="16" />TER CSV uses the pilot window and each fund's membership dates. NAV series downloads let you choose dates and membership.</div>
  </section>
  <section v-else class="panel empty-workspace"><span class="empty-illustration"><Icon name="peers" :size="48" /></span><span class="eyebrow">A PLACE FOR YOUR RESEARCH</span><h2>Build your first peer set.</h2><p>Start with a subcategory, give your collection a name, and select funds from the library. You can include the same fund in several sets.</p><button class="button primary" @click="open('create')"><Icon name="plus" :size="18" />Create a peer set</button><div class="empty-steps"><span><b>01</b> Choose a subcategory</span><span><b>02</b> Name your set</span><span><b>03</b> Select your funds</span></div></section></div>

  <Modal v-if="modal" :title="({create:'Create a peer set',edit:'Edit peer set',archive:'Archive this peer set?',add:'Select funds for your peer set',membership:'Edit membership dates',remove:'End this membership?', 'nav-export':'Download NAV time series'})[modal]" :subtitle="modal==='add'?'Select across fund houses and categories. Each fund is added once.':undefined" :wide="modal==='add'" @close="!saving&&(modal=null)">
    <form v-if="modal==='nav-export'" action="/api/export" method="get" class="modal-form">
      <input type="hidden" name="peer_id" :value="selectedId" /><input type="hidden" name="dataset" value="nav_matrix" />
      <div class="form-grid"><label class="field">From date<input v-model="exportStart" type="date" name="start" :max="exportEnd" required /></label><label class="field">To date<input v-model="exportEnd" type="date" name="end" :min="exportStart" required /></label></div>
      <label class="field">Funds to include<select v-model="exportMode" name="membership"><option value="fixed">Members on a chosen date, for the full period</option><option value="historical">Members active on each NAV date</option></select></label>
      <label v-if="exportMode==='fixed'" class="field">Membership date<input v-model="exportAsOf" type="date" name="as_of" required /></label>
      <p class="small muted">CSV has dates as rows, funds as columns, and ISIN and AMFI code headers. Missing NAVs are blank. Missing or conflicting ISINs are blank; funds without a selected Direct Growth series have no NAV values.</p>
      <div class="modal-actions"><button type="button" class="button secondary" @click="modal=null">Cancel</button><button class="button primary" type="submit">Download CSV</button></div>
    </form>
    <form v-else @submit.prevent="save" class="modal-form"><div class="error-banner" v-if="modalError" role="alert">{{ modalError }}</div>
      <template v-if="modal==='create'||modal==='edit'"><label class="field">Peer-set name<input v-model="form.name" maxlength="200" required placeholder="e.g. Core equity shortlist" autofocus /></label><label class="field">Subcategory<select v-model="form.subcategory_id" required><option value="" disabled>Select a subcategory</option><option v-for="s in activeSubs" :key="s.id" :value="s.id">{{ s.category_name }} / {{ s.name }}</option></select></label><label class="field">Description <span class="optional">optional</span><textarea v-model="form.description" maxlength="2000" rows="3" placeholder="What makes these funds comparable?" /></label><div class="soft-notice">Funds do not need to share this official subcategory to join the peer set.</div></template>
      <template v-if="modal==='archive'"><p>Archive <strong>{{ selected.name }}</strong>? It will leave your active collections. The membership history and all fund data remain available, and you can restore it later.</p></template>
      <template v-if="modal==='add'"><div class="filter-bar picker-filters"><label class="search-box"><Icon name="search" :size="18" /><input v-model="pickerSearch" @keydown.enter.prevent type="search" placeholder="Search fund name or AMFI code" aria-label="Search funds to add" /></label><select v-model="pickerAmc" aria-label="Fund house for selection"><option value="">All fund houses</option><option v-for="a in bootstrap.amcs" :key="a.id" :value="a.id">{{ a.name }}</option></select></div><div class="selection-summary"><strong>{{ selection.size }} funds selected</strong><span v-if="pickerLoading" role="status" class="small muted">Searching…</span><button type="button" class="text-button" :disabled="!selection.size" @click="selection=new Set()">Clear selection</button></div><div class="picker-table"><FundTable :items="picker.items" :loading="pickerLoading" :as-of="asOf" selectable compact :selected="selection" :disabled="activeIds" @toggle="toggle" @open="emit('openFund',$event)" /></div><Pagination :page="pickerPage" :total="picker.total" @change="pickerPage=$event" /><div class="form-grid"><label class="field">Membership starts<input v-model="form.valid_from" type="date" required /></label><label class="field">Membership ends <span class="optional">optional, exclusive</span><input v-model="form.valid_to" type="date" :min="form.valid_from" /></label></div><label class="field">Reason <span class="optional">optional</span><input v-model="form.reason" maxlength="1000" placeholder="e.g. Initial research universe" /></label></template>
      <template v-if="modal==='membership'"><div class="form-grid"><label class="field">Membership starts<input v-model="form.valid_from" type="date" required /></label><label class="field">Membership ends <span class="optional">exclusive</span><input v-model="form.valid_to" type="date" :min="form.valid_from" /></label></div><label class="field">Reason<input v-model="form.reason" maxlength="1000" /></label><p class="small muted">Clear the end date for an ongoing membership. Intervals for the same fund may not overlap.</p></template>
      <template v-if="modal==='remove'"><p><strong>{{ form.fund_name }}</strong> will remain in historical membership records.</p><label class="field">First date excluded from this peer set<input v-model="form.on" type="date" required /></label><p class="small muted">The end date must be after the membership's start date. Earlier dates retain the fund.</p></template>
      <div class="modal-actions"><button type="button" class="button secondary" :disabled="saving" @click="modal=null">Cancel</button><button class="button primary" :disabled="saving||(modal==='add'&&!selection.size)">{{ saving?'Saving…':modal==='add'?`Add ${selection.size} selected funds`:modal==='archive'?'Archive peer set':modal==='remove'?'End membership':'Save peer set' }}</button></div>
    </form>
  </Modal>
</template>

