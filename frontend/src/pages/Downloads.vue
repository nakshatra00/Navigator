<script setup>
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { api, formatDate, queryString } from '../api.js'
import { historyRows, pointRows } from '../navDownload.js'
import { ANNUALISED, overOneYear } from '../returnAudit.js'
import { neighbour, peerKeys, useKeys } from '../keys.js'
import { day as dateCell, fileName, saveCsv, saveExcel } from '../xlsx.js'

const props=defineProps({bootstrap:Object,initialPeerId:Number})
const emit=defineEmits(['choose'])
const latest=props.bootstrap.latest_nav_date||props.bootstrap.today,PERIODS=['FYTD','1M','3M','6M','1Y','3Y','5Y'],PREVIEW=100
const mode=ref('point'),peers=ref([]),peerId=ref(''),funds=ref([]),on=ref([]),from=ref(''),to=ref(latest),quick=ref('FYTD')
const data=ref(null),busy=ref(false),saving=ref(false),error=ref(''),search=ref(''),found=ref(null),searching=ref(false)
const isOwn=name=>/aditya birla/i.test(name)
const validDate=date=>/^(19|20)\d\d-/.test(date||'')
const all=computed({get:()=>on.value.length>0&&on.value.length===funds.value.length,set:v=>{on.value=v?funds.value.map(f=>f.id):[]}})
const chosen=computed(()=>funds.value.filter(f=>on.value.includes(f.id)).map(f=>f.id))
const peerName=computed(()=>peers.value.find(p=>p.id===peerId.value)?.name)
const shownDays=computed(()=>data.value?.days?.slice(-PREVIEW).reverse()||[])
const pct=v=>v==null?'—':`${v.toFixed(2)}%`
const fail=e=>{error.value=e.message}

async function loadPeer(){
  emit('choose',peerId.value);error.value=''
  const wanted=peerId.value
  try{
    const list=(await api(`/peers/${wanted}?as_of=${props.bootstrap.today}`)).memberships.filter(m=>m.active).map(m=>({id:m.fund_id,name:m.fund_name,code:m.amfi_code}))
    if(wanted!==peerId.value)return
    funds.value=list.sort((a,b)=>isOwn(b.name)-isOwn(a.name)||a.name.localeCompare(b.name));on.value=funds.value.map(f=>f.id)
  }catch(e){fail(e)}
}
async function setQuick(period){
  quick.value=period
  if(!validDate(to.value))return
  try{const [a]=await api(`/returns/anchors?${queryString({end_date:to.value,periods:period})}`);if(quick.value===period)from.value=a.anchor_date}catch(e){fail(e)}
}
let request=0,timer,searchRequest=0,searchTimer
async function load(){
  const current=++request
  if(!chosen.value.length||!validDate(from.value)||!validDate(to.value)){data.value=null;busy.value=false;return}
  busy.value=true;error.value=''
  try{
    const kind=mode.value,next=await api(`/nav/${kind==='point'?'point-to-point':'history'}?${queryString({fund_ids:chosen.value.join(','),start:from.value,end:to.value})}`)
    if(current===request)data.value={...next,kind}
  }catch(e){if(current===request){data.value=null;fail(e)}}finally{if(current===request)busy.value=false}
}
watch([mode,chosen,from,to],()=>{clearTimeout(timer);request++;busy.value=true;timer=setTimeout(load,250)})
watch(search,text=>{
  clearTimeout(searchTimer);const current=++searchRequest,q=text.trim()
  if(q.length<2){found.value=null;searching.value=false;return}
  searching.value=true
  searchTimer=setTimeout(async()=>{try{const r=await api(`/funds?${queryString({q,limit:20})}`);if(current===searchRequest)found.value=r}catch(e){fail(e)}finally{if(current===searchRequest)searching.value=false}},250)
})
function add(item){
  if(!funds.value.some(f=>f.id===item.id))funds.value.push({id:item.id,name:item.name,code:''})
  if(!on.value.includes(item.id))on.value=[...on.value,item.id]
  search.value=''
}
// The search does not give codes, so a fund that was added gets its code from the result.
watch(data,d=>{for(const f of d?.funds||[]){const mine=funds.value.find(x=>x.id===f.fund_id);if(mine&&!mine.code)mine.code=f.amfi_code}})
async function save(kind){
  const d=data.value,point=d.kind==='point',rows=point?pointRows(d):historyRows(d)
  const name=fileName('NAV',point?'point to point':'history',peerName.value,d.start,'to',d.end)
  saving.value=true
  try{
    if(kind==='csv')saveCsv(rows,name)
    else await saveExcel([{name:point?'Point to point':'Daily history',rows,heads:point?1:3,left:1,filter:point},...(point?[{name:'Details',rows:[['NAV point to point',null],['Start date',dateCell(d.start)],['End date',dateCell(d.end)],['NAVs used','Latest published in the seven days up to each date'],['Annualised return',ANNUALISED]]}]:[])],name)
  }catch(e){fail(e)}finally{saving.value=false}
}
useKeys({...peerKeys(step=>{const next=neighbour(peers.value.map(p=>p.id),peerId.value,step);if(next&&next!==peerId.value){peerId.value=next;loadPeer()}}),e:()=>{if(data.value&&!busy.value&&!saving.value)save('xlsx')}})
onMounted(async()=>{
  try{
    peers.value=(await api(`/peers?as_of=${props.bootstrap.today}`)).filter(p=>!p.archived&&!p.category_archived&&!p.subcategory_archived)
    const wanted=props.initialPeerId||Number(props.bootstrap.settings.banking_comparison_peer_id)
    peerId.value=(peers.value.find(p=>p.id===wanted)||peers.value[0])?.id||''
    await setQuick('FYTD');if(peerId.value)await loadPeer()
  }catch(e){fail(e)}
})
onUnmounted(()=>{clearTimeout(timer);clearTimeout(searchTimer);request++;searchRequest++})
</script>
<template>
  <h1 class="sr-only">Download NAV</h1>
  <div class="head"><strong>Download NAV</strong><span>Direct plan, Growth option</span></div>
  <div class="tabs" role="group" aria-label="What to download"><button v-for="[id,name] in [['point','Point to point'],['history','Daily history']]" :key="id" type="button" :aria-pressed="mode===id" @click="mode=id">{{ name }}</button></div>
  <div v-if="error" class="error-banner" role="alert">{{ error }}</div>
  <div class="layout">
    <section class="box funds" aria-label="Funds">
      <label class="stack">Peer set<select v-model="peerId" data-peers @change="loadPeer"><option v-for="p in peers" :key="p.id" :value="p.id" :data-note="`${p.member_count} fund${p.member_count===1?'':'s'}`">{{ p.name }}</option></select></label>
      <div class="add"><input v-model="search" type="search" placeholder="Add any fund by name or AMFI code" aria-label="Add any fund by name or AMFI code" @keydown.esc="search=''" />
        <div v-if="search.trim().length>1" class="found"><p v-if="searching||!found">Searching…</p><p v-else-if="!found.items.length">No fund matches.</p><template v-else><button v-for="item in found.items" :key="item.id" type="button" @click="add(item)"><span>{{ item.name }}</span><small>{{ on.includes(item.id)?'Added':item.nav_date?`NAV to ${formatDate(item.nav_date)}`:'No NAV' }}</small></button><p v-if="found.total>found.items.length">{{ found.total-found.items.length }} more. Type more of the name.</p></template></div></div>
      <label class="fund every"><input v-model="all" type="checkbox" :indeterminate="on.length>0&&!all" /><strong>All funds</strong><small>{{ chosen.length }} of {{ funds.length }}</small></label>
      <div class="list"><label v-for="f in funds" :key="f.id" class="fund" :class="{mine:isOwn(f.name)}" :title="f.name"><input v-model="on" type="checkbox" :value="f.id" /><span>{{ f.name }}</span><small>{{ f.code }}</small></label></div>
    </section>
    <section class="box result" :aria-busy="busy"><div class="controls">
        <label class="stack">{{ mode==='point'?'Start date':'From' }}<input v-model="from" type="date" :max="to" @input="quick=''" /></label><label class="stack">{{ mode==='point'?'End date':'To' }}<input v-model="to" type="date" @change="quick&&setQuick(quick)" /></label>
        <span class="quick" role="group" aria-label="Period"><button v-for="q in PERIODS" :key="q" type="button" :aria-pressed="quick===q" @click="setQuick(q)">{{ q }}</button></span>
        <span class="go"><button type="button" class="button secondary" :disabled="busy||saving||!data" @click="save('csv')">CSV</button><button type="button" class="button primary" :disabled="busy||saving||!data" @click="save('xlsx')">{{ saving?'Preparing…':'Download Excel' }}</button></span></div>
      <div v-if="data" class="scroll" :class="{busy}" tabindex="0" role="region" aria-label="Preview">
        <table v-if="data.kind==='point'"><thead><tr><th>Fund</th><th>AMFI code</th><th class="isin">ISIN</th><th>Start NAV date</th><th class="n">Start NAV</th><th>End NAV date</th><th class="n">End NAV</th><th class="n">Return</th><th class="n">Annualised</th></tr></thead>
          <tbody><tr v-for="f in data.funds" :key="f.fund_id" :class="{mine:isOwn(f.fund_name)}"><td>{{ f.fund_name }}</td><td>{{ f.amfi_code||'—' }}</td><td class="isin">{{ f.isin||'—' }}</td><td>{{ formatDate(f.start_nav_date) }}</td><td class="n">{{ f.start_nav??'—' }}</td><td>{{ formatDate(f.end_nav_date) }}</td><td class="n">{{ f.end_nav??'—' }}</td><td class="n" :title="f.unavailable_reason">{{ pct(f.period_return_pct) }}</td><td class="n" :title="f.unavailable_reason">{{ pct(f.annualised_return_pct) }}</td></tr></tbody></table>
        <table v-else class="matrix"><thead><tr><th>Date</th><th v-for="f in data.funds" :key="f.fund_id" class="n" :title="f.fund_name"><span>{{ f.fund_name }}</span><small>{{ f.amfi_code||'—' }} · {{ f.isin||'No ISIN' }}</small></th></tr></thead>
          <tbody><tr v-for="[date,...values] in shownDays" :key="date"><td>{{ formatDate(date) }}</td><td v-for="(v,i) in values" :key="i" class="n" :class="{mine:isOwn(data.funds[i].fund_name)}">{{ v??'—' }}</td></tr></tbody></table>
      </div>
      <p v-else class="none">{{ busy?'Loading NAVs…':chosen.length?'Choose both dates.':'Tick at least one fund.' }}</p>
      <p v-if="data" class="note">{{ data.kind==='point'?'Each NAV is the latest published in the seven days up to the date you pick. '+(overOneYear(data.start,data.end)?'Annualised return is compounded, because the period is longer than one year.':'Annualised return is simple: return × 365 ÷ days between the two NAVs.'):`${data.days.length>PREVIEW?`Showing the latest ${PREVIEW} of ${data.days.length.toLocaleString('en-IN')} days. The file has every day, oldest first.`:`${data.days.length} days. The file starts with the oldest.`} Only published NAVs are listed.` }}</p></section>
  </div>
</template>
<style scoped>
.head { display:flex; align-items:baseline; gap:14px; color:#ffe1df; font-size:15px } .head strong { color:white; font-size:25px; font-weight:600; letter-spacing:-.4px }
.tabs { display:flex; border-bottom:1px solid #ffffff38; margin:12px 0 16px } .tabs button { border:0; border-bottom:3px solid transparent; background:none; padding:9px 14px 8px; font-size:15px; color:#ffe1df; border-radius:0 } .tabs button[aria-pressed=true] { color:white; font-weight:600; border-bottom-color:var(--gold) }
.layout { display:grid; grid-template-columns:350px minmax(0,1fr); gap:14px; align-items:start }
.box { background:white; border-radius:10px; padding:16px; min-width:0 } .funds { display:grid; gap:10px }
.stack { display:grid; gap:4px; font-size:13px; font-weight:600; color:var(--subtle) }
.add { position:relative } .add input { width:100% }
.found { position:absolute; z-index:5; top:calc(100% + 4px); left:0; width:min(520px,calc(100vw - 64px)); max-height:380px; overflow:auto; padding:6px; background:white; border:1px solid var(--line); border-radius:8px; box-shadow:0 10px 34px #1f101528 }
.found button { display:flex; gap:14px; align-items:baseline; width:100%; border:0; background:none; border-radius:6px; padding:8px 10px; text-align:left; font-size:14px } .found button:is(:hover,:focus-visible) { background:var(--ivory) } .found small { margin-left:auto; white-space:nowrap } .found p { margin:0; padding:8px 10px; font-size:13px; color:var(--subtle) }
.list { max-height:max(300px,calc(100vh - 470px)); overflow:auto }
.fund { display:flex; align-items:center; gap:10px; min-height:33px; font-size:14px; padding:0 8px; border-radius:6px; cursor:pointer } .fund:hover { background:#f5f6f8 } .fund span { overflow:hidden; text-overflow:ellipsis; white-space:nowrap } small { font-size:13px; color:var(--subtle) } .fund small { margin-left:auto } .fund input { margin:0; flex:none; accent-color:var(--wine) }
.every { border-bottom:1px solid var(--line); border-radius:0; margin-bottom:-6px } .mine,.fund.mine { background:#fff7e6; font-weight:600 }
.controls { display:flex; flex-wrap:wrap; align-items:end; gap:12px; margin-bottom:14px } .go { margin-left:auto; display:flex; gap:8px }
.quick button { border:0; background:none; padding:9px 10px; border-radius:6px; font-size:14px; color:var(--subtle) } .quick button:hover { background:#f5f6f8 } .quick button[aria-pressed=true] { background:var(--ivory); color:var(--wine); font-weight:600 }
.scroll { overflow:auto; max-height:max(360px,calc(100vh - 330px)); border:1px solid var(--line); border-radius:8px; transition:opacity .15s } .busy { opacity:.5 }
table { width:100%; border-collapse:separate; border-spacing:0; font-size:14px; font-variant-numeric:tabular-nums } :is(td,th) { height:38px; padding:0 14px; text-align:left; white-space:nowrap; border-bottom:1px solid #eef0f2 } th { position:sticky; top:0; z-index:1; background:white; font-size:13px; color:var(--subtle); font-weight:600 } .n { text-align:right } tr:last-child td { border-bottom:0 }
.matrix th { padding-block:8px } .matrix th span { display:block; max-width:210px; margin-left:auto; overflow:hidden; text-overflow:ellipsis } .matrix th small { font-weight:400; font-size:12px } .matrix :is(td,th):first-child { position:sticky; left:0; background:white } .matrix th:first-child { z-index:2 }
.note,.none { font-size:13px; color:var(--subtle); margin:12px 0 0 } .none { padding:60px 0; text-align:center; font-size:14px }
/* The preview drops the ISIN to keep the return in view. The file always has it. */
@media(max-width:1380px) { .layout { grid-template-columns:290px minmax(0,1fr) } .isin { display:none } :is(td,th) { padding:0 9px } td:first-child { white-space:normal } }
@media(max-width:960px) { .layout { grid-template-columns:minmax(0,1fr) } .list { max-height:260px } .go { margin-left:0 } }
</style>
