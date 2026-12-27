<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { api, formatDate, queryString } from '../api.js'
import { PRESETS, loadSelection, saveSelection, savedKey, anchorLabel } from '../anchorSelection.js'
import TableExport from './TableExport.vue'
import Modal from './Modal.vue'
import { freshness } from '../insights.js'
import { sortFunds } from '../sorting.js'

const props=defineProps({peerId:Number,bootstrap:Object,membershipRevision:{type:Number,default:0}})
const emit=defineEmits(['notify'])
const endDate=ref(props.bootstrap.latest_nav_date || props.bootstrap.settings.end)
const membershipMode=ref('today'),membershipDate=ref(props.bootstrap.today)
const effectiveMembershipDate=computed(()=>membershipMode.value==='today'?props.bootstrap.today:membershipMode.value==='custom'?membershipDate.value:null)
const initialSelection=loadSelection()
const chosen=ref(initialSelection.presets), selectedSaved=ref(initialSelection.saved), savedAnchors=ref([]), customDate=ref(''), result=ref(null), viewMode=ref('single'),viewIndex=ref(0)
const snapshots=ref([]),selectedSnapshot=ref(''),error=ref(''),busy=ref(false),dirty=ref(false),savedLabel=ref(''),basis=ref('gross')
const freshnessData=ref({}),freshnessError=ref(false),inspection=ref(null)
const sorting=ref(null)
let freshnessRequest=0
const options=[...PRESETS,'CUSTOM']
const currentVersion='simple-annualised-ter-gross-ranked-quartiles-v5'
const historical=computed(()=>result.value && result.value.calculation_version!==currentVersion)
const groups=[
  {key:'netPeriod',label:'Net · actual period',tone:'net'},
  {key:'netAnnual',label:'Net · annualised',tone:'net'},
  {key:'grossPeriod',label:'Gross · actual period',tone:'gross'},
  {key:'grossAnnual',label:'Gross · annualised',tone:'gross'},
  {key:'rank',label:'Rank',tone:'rank'},
  {key:'q1',label:'Distance to Q1',tone:'gap'},
  {key:'q2',label:'Distance to Q2',tone:'gap'},
  {key:'q3',label:'Distance to Q3',tone:'gap'},
  {key:'q4',label:'Distance to Q4',tone:'gap'},
]
const allGroups=[...groups.slice(0,4),{key:'netRank',label:'Net rank',tone:'rank'},{key:'grossRank',label:'Gross rank',tone:'rank'},...groups.slice(5)]
const selectedMetrics=ref(allGroups.map(g=>g.key))
const visibleAnchors=computed(()=>{const all=(result.value?.anchors||[]).map((anchor,index)=>({anchor,index}));return viewMode.value==='single'?[all[viewIndex.value]||all[0]].filter(Boolean):all})
const visibleGroups=computed(()=>viewMode.value==='single'?groups:allGroups.filter(g=>selectedMetrics.value.includes(g.key)))
const columns=computed(()=>visibleGroups.value.flatMap(group=>visibleAnchors.value.map(({anchor,index},position)=>({group,anchor,index,position,key:`${group.key}-${index}`}))))
const funds=computed(()=>{
  const list=result.value?.funds||[],sort=sorting.value
  if(!sort)return [...list].sort((a,b)=>Number(b.fund_name.toLowerCase().includes('aditya birla'))-Number(a.fund_name.toLowerCase().includes('aditya birla')))
  if(sort.key==='fund')return sortFunds(list,f=>f.fund_name,sort.direction)
  const group=visibleGroups.value.find(g=>g.key===sort.key)
  return group?sortFunds(list,f=>cellValue(f,{group,index:sort.index}),sort.direction):[...list]
})
const ownFund=computed(()=>(result.value?.funds||[]).find(f=>f.fund_name.toLowerCase().includes('aditya birla')))
const ownIndex=computed(()=>Math.min(viewIndex.value,Math.max(0,(result.value?.anchors.length||1)-1)))
const ownPeriod=computed(()=>ownFund.value?.periods[ownIndex.value])
const inspect=computed(()=>{if(!inspection.value)return null;const fund=funds.value.find(f=>f.fund_id===inspection.value.fundId),col=columns.value.find(c=>c.key===inspection.value.colKey);return fund&&col?{fund,col,period:fund.periods[col.index]}:null})
async function loadFreshness(comparison){
  const current=++freshnessRequest;freshnessData.value={};freshnessError.value=false
  if(!comparison?.funds.length||selectedSnapshot.value)return
  try{const data=await api(`/freshness?${queryString({fund_ids:comparison.funds.map(f=>f.fund_id).join(','),as_of:comparison.end_date})}`);if(current===freshnessRequest)freshnessData.value=Object.fromEntries(data.funds.map(f=>[f.fund_id,f]))}
  catch{if(current===freshnessRequest)freshnessError.value=true}
}
watch(result,comparison=>{inspection.value=null;sorting.value=null;loadFreshness(comparison)})
watch(viewIndex,index=>{if(viewMode.value==='single'&&sorting.value&&sorting.value.key!=='fund')sorting.value={...sorting.value,index}})
watch(viewMode,()=>{sorting.value=null;inspection.value=null})
watch(selectedMetrics,()=>{sorting.value=null;inspection.value=null})
watch(basis,()=>{if(sorting.value&&['rank','q1','q2','q3','q4'].includes(sorting.value.key))sorting.value=null})
function sortBy(key,index=0){
  const previous=sorting.value,same=previous?.key===key&&(key==='fund'||previous.index===index)
  sorting.value={key,index,direction:same?(previous.direction==='asc'?'desc':'asc'):(key==='fund'||['rank','netRank','grossRank'].includes(key)?'asc':'desc')}
}
function sorted(key,index=0){return sorting.value?.key===key&&(key==='fund'||sorting.value.index===index)}
function sortMark(key,index=0){return sorted(key,index)?(sorting.value.direction==='asc'?'↑':'↓'):'↕'}
function ariaSort(key,index=0){return sorted(key,index)?(sorting.value.direction==='asc'?'ascending':'descending'):undefined}
function elapsed(period){return period?.start_nav&&period?.end_nav ? Math.round((Date.parse(`${period.end_nav.valuation_date}T00:00:00Z`)-Date.parse(`${period.start_nav.valuation_date}T00:00:00Z`))/86400000) : null}
function navGap(fund,col){
  const days=elapsed(fund.periods[col.index])
  return col.anchor.key==='1D'&&['netPeriod','netAnnual','grossPeriod','grossAnnual'].includes(col.group.key)&&days>1?days:null
}
function actual(period){
  if(period.period_return_pct!=null)return period.period_return_pct
  const a=period.start_nav?.nav_scaled,b=period.end_nav?.nav_scaled
  return period.annualised_return_pct!=null&&a>0&&b>0?(b/a-1)*100:null
}
function cellValue(fund,col){
  const p=fund.periods[col.index],key=col.group.key
  if(!p)return null
  if(key==='netAnnual')return p.annualised_return_pct
  if(key==='netPeriod')return actual(p)
  if(key==='grossAnnual')return p.estimated_gross_return_pct
  if(key==='grossPeriod'){
    if(p.estimated_gross_period_return_pct!=null)return p.estimated_gross_period_return_pct
    const days=elapsed(p),net=actual(p)
    return result.value?.calculation_version?.startsWith('simple-annualised')&&p.average_ter_pct!=null&&net!=null&&days>0 ? net+p.average_ter_pct*days/365 : null
  }
  if(key==='rank'||key==='netRank'||key==='grossRank')return p[key==='grossRank'||(key==='rank'&&basis.value==='gross')?'gross_rank':'rank']
  const suffix=key==='q2'?'median':key
  return p[`${basis.value==='gross'?'gross_':''}gap_to_${suffix}_pp`]
}
function cutoff(col){
  if(!col.group.key.startsWith('q'))return null
  const t=(basis.value==='gross'?result.value?.gross_thresholds:result.value?.thresholds)?.[col.index]
  return t?.[col.group.key==='q2'?'median':col.group.key] ?? null
}
function value(v,key){if(v==null)return '—';if(['rank','netRank','grossRank'].includes(key))return String(v);const shown=Math.abs(v)<0.005?0:v;return `${key.startsWith('q')&&shown>0?'+':''}${shown.toFixed(2)}${key.startsWith('q')?' pp':'%'}`}
function heat(fund,col){
  const v=cellValue(fund,col),key=col.group.key
  if(v==null)return 'empty'
  if(key.startsWith('q'))return Math.abs(v)<0.005?'neutral':v>0?'good':'poor'
  const values=funds.value.map(f=>cellValue(f,col)).filter(x=>x!=null)
  if(values.length<2)return 'neutral'
  const lo=Math.min(...values),hi=Math.max(...values)
  if(hi===lo)return 'neutral'
  const relative=['rank','netRank','grossRank'].includes(key)?(hi-v)/(hi-lo):(v-lo)/(hi-lo)
  return relative>=2/3?'good':relative<=1/3?'poor':'neutral'
}
const endDates=computed(()=>[...new Set((result.value?.funds||[]).map(f=>f.periods[0]?.end_nav?.valuation_date).filter(Boolean))].sort())
function cellTitle(fund,col){
  const p=fund.periods[col.index]
  if(!p)return ''
  const dates=p.start_nav&&p.end_nav?`NAV ${formatDate(p.start_nav.valuation_date)} (${p.start_nav.raw_value}) → ${formatDate(p.end_nav.valuation_date)} (${p.end_nav.raw_value}); ${elapsed(p)} days.`:''
  const ter=p.average_ter_pct!=null?` Average TER ${p.average_ter_pct.toFixed(4)}%.`:''
  return [dates,ter,p.unavailable_reason,p.ter_unavailable_reason,...(p.ter_coverage?.warnings||[])].filter(Boolean).join(' ')
}
function checkFresh(fund,kind){const data=freshnessData.value[fund.fund_id];if(kind==='ter'&&data?.ter_conflict)return {state:'missing',label:'Conflicting disclosures'};return freshness(data?.[`${kind}_date`],result.value.end_date)}
function fmtPct(v){return v==null?'—':`${v.toFixed(4)}%`}
function gapExplanation(p,col){
  if(!col.group.key.startsWith('q'))return null
  const t=(basis.value==='gross'?result.value?.gross_thresholds:result.value?.thresholds)?.[col.index],key=col.group.key==='q2'?'median':col.group.key
  const val=p?.[basis.value==='gross'?'estimated_gross_return_pct':'annualised_return_pct'],cut=t?.[key],rank=t?.cutoff_ranks?.[key]
  return val==null||cut==null?null:`${fmtPct(val)} − ${col.group.key.toUpperCase()} rank ${rank??'—'} (${fmtPct(cut)}) = ${value(val-cut,col.group.key)}`
}
function persistSelection(){saveSelection({presets:chosen.value.filter(p=>p!=='CUSTOM'),saved:selectedSaved.value})}
function toggle(period){const i=chosen.value.indexOf(period);if(i>=0)chosen.value.splice(i,1);else chosen.value.push(period);dirty.value=true;persistSelection()}
function toggleSaved(id){const i=selectedSaved.value.indexOf(id);if(i>=0)selectedSaved.value.splice(i,1);else selectedSaved.value.push(id);dirty.value=true;persistSelection()}
async function loadAnchors(){savedAnchors.value=await api('/anchor-dates')}
watch([endDate,customDate,membershipMode,membershipDate],()=>{if(result.value)dirty.value=true})
watch(()=>props.bootstrap.latest_nav_date,(next,previous)=>{
  if(next&&next!==previous&&!selectedSnapshot.value&&endDate.value===(previous||props.bootstrap.settings.end)){endDate.value=next;run()}
})
async function loadSnapshots(){try{snapshots.value=await api(`/peers/${props.peerId}/comparisons`)}catch(e){error.value=e.message}}
async function run(){
  const selected=savedAnchors.value.filter(a=>selectedSaved.value.includes(a.id))
  if(!chosen.value.length&&!selected.length){error.value='Choose at least one anchor period or saved date.';return}
  if(chosen.value.length+selected.length>20){error.value='Choose at most 20 anchor dates.';return}
  if(chosen.value.includes('CUSTOM')&&!customDate.value){error.value='Choose a custom anchor date.';return}
  if(membershipMode.value==='custom'&&!membershipDate.value){error.value='Choose a date for the peer group.';return}
  busy.value=true;error.value=''
  try{
    const ordered=options.filter(p=>chosen.value.includes(p))
    const presets=ordered.length?await api(`/returns/anchors?${queryString({end_date:endDate.value,periods:ordered.join(','),custom:ordered.includes('CUSTOM')?customDate.value:''})}`):[]
    const anchors=[...presets,...selected.map(a=>({key:savedKey(a),anchor_date:a.anchor_date}))]
    result.value=await api(`/peers/${props.peerId}/comparisons/calculate`,{method:'POST',body:{end_date:endDate.value,anchors,membership_as_of:effectiveMembershipDate.value}})
    viewIndex.value=0;dirty.value=false;savedLabel.value='';selectedSnapshot.value=''
  }catch(e){error.value=e.message}finally{busy.value=false}
}
async function save(){
  if(!result.value||dirty.value||historical.value)return
  busy.value=true;error.value=''
  try{const saved=await api(`/peers/${props.peerId}/comparisons`,{method:'POST',body:{end_date:result.value.end_date,anchors:result.value.anchors,membership_as_of:result.value.membership_as_of||null,expected_signature:result.value.signature}});selectedSnapshot.value=String(saved.id);savedLabel.value=`Snapshot #${saved.id}`;await loadSnapshots();emit('notify','Comparison saved.')}
  catch(e){error.value=e.message}finally{busy.value=false}
}
async function openSnapshot(){
  if(!selectedSnapshot.value)return
  busy.value=true;error.value=''
  try{
    const saved=await api(`/peers/${props.peerId}/comparisons/${selectedSnapshot.value}`)
    endDate.value=saved.result.end_date;membershipMode.value=saved.result.membership_as_of?(saved.result.membership_as_of===props.bootstrap.today?'today':'custom'):'historical';membershipDate.value=saved.result.membership_as_of||props.bootstrap.today;chosen.value=saved.result.anchors.map(a=>a.key).filter(k=>options.includes(k));selectedSaved.value=saved.result.anchors.map(a=>/^@(\d+):/.exec(a.key)).filter(Boolean).map(m=>Number(m[1]));customDate.value=saved.result.anchors.find(a=>a.key==='CUSTOM')?.anchor_date||'';viewIndex.value=0
    result.value=saved.result;if(!saved.result.gross_thresholds)basis.value='net';savedLabel.value=`Snapshot #${saved.id}`;await Promise.resolve();dirty.value=false
  }catch(e){error.value=e.message}finally{busy.value=false}
}
function snapshotMethod(version){return version===currentVersion?'Q1–Q4':version?.includes('ranked')?'Ranked · earlier':version?.startsWith('annualised-actual')?'Compounded · earlier':'Earlier method'}
onMounted(async()=>{try{await loadAnchors();loadSnapshots();await run()}catch(e){error.value=e.message}})
watch(()=>props.peerId,()=>{result.value=null;selectedSnapshot.value='';loadSnapshots();run()})
watch(()=>props.membershipRevision,()=>{if(selectedSnapshot.value)return;if(dirty.value){dirty.value=true;return}run()})
</script>

<template>
  <section class="sheet-comparison" aria-label="Peer return comparison" data-csv-scope>
    <div class="sheet-controls">
      <label>Returns as of<input v-model="endDate" type="date" /></label>
      <div class="anchor-picker"><span>Compare from <a href="#anchors">Manage dates</a></span><div class="anchor-buttons"><button v-for="period in options" :key="period" type="button" :class="{active:chosen.includes(period)}" :aria-pressed="chosen.includes(period)" @click="toggle(period)">{{ period==='CUSTOM'?'Custom':period }}</button><button v-for="anchor in savedAnchors" :key="anchor.id" type="button" :class="{active:selectedSaved.includes(anchor.id)}" :aria-pressed="selectedSaved.includes(anchor.id)" @click="toggleSaved(anchor.id)">{{ anchor.name }}</button></div></div>
      <label v-if="chosen.includes('CUSTOM')">Compare from date<input v-model="customDate" type="date" :max="endDate" /></label>
      <button class="sheet-primary" :aria-busy="busy" :disabled="busy||!endDate" @click="run">{{ busy?'Calculating…':'Calculate' }}</button>
    </div>
    <div class="comparison-context">
      <details class="peer-settings"><summary>Peer group settings · {{ membershipMode==='today'?'today’s group':membershipMode==='historical'?'group on return date':`group as of ${formatDate(membershipDate)}` }}</summary><div class="peer-settings-content"><label>Which funds should be compared?<select v-model="membershipMode" aria-label="Peer group selection"><option value="today">Use today’s peer group for all dates</option><option value="historical">Use the peer group on the return date</option><option value="custom">Use the peer group from a specific date</option></select></label><label v-if="membershipMode==='custom'">Use members as of<input v-model="membershipDate" type="date" aria-label="Use members as of" /></label><p>This selects the funds to compare; it does not change the return dates.</p></div></details>
      <p v-if="result" class="comparison-membership">{{ viewMode==='single'&&result.anchors[viewIndex]?(result.anchors[viewIndex].key==='1D'?`1D returns to ${formatDate(result.end_date)} · using each fund’s last two published NAVs`:`Returns from ${formatDate(result.anchors[viewIndex].anchor_date)} to ${formatDate(result.end_date)}`):`Returns to ${formatDate(result.end_date)} from the selected dates` }} · {{ result.membership_as_of?`using peer-group members as of ${formatDate(result.membership_as_of)}`:'using peer-group members on the return date' }} · {{ result.memberships?.length||result.funds.length }} funds</p>
    </div>
    <div v-if="busy && !result" class="comparison-loader" role="status">
      <span>Calculating returns&#8230;</span>
      <i v-for="row in 4" :key="row" aria-hidden="true"></i>
    </div>
    <div v-if="error" class="sheet-error" role="alert">{{ error }}</div>
    <template v-if="result">
      <div class="sheet-toolbar"><div class="sheet-toolbar-left"><strong>{{ savedLabel||'Current comparison' }}</strong><span>as of {{ formatDate(result.end_date) }}</span><span v-if="dirty" class="sheet-dirty">Recalculate after changes</span><span v-else-if="historical" class="sheet-dirty">Earlier snapshot · original method</span></div><div class="sheet-toolbar-right"><div class="basis-toggle" aria-label="Comparison view"><button :aria-pressed="viewMode==='single'" :class="{active:viewMode==='single'}" @click="viewMode='single'">One anchor</button><button :aria-pressed="viewMode==='all'" :class="{active:viewMode==='all'}" @click="viewMode='all'">All anchors</button></div><details v-if="viewMode==='all'" class="metric-picker"><summary>Metrics <span>{{ selectedMetrics.length }} selected</span></summary><div class="metric-menu"><div class="metric-menu-head"><strong>Choose measures</strong><button type="button" @click="selectedMetrics=allGroups.map(g=>g.key)">Select all</button></div><label v-for="group in allGroups" :key="group.key"><input v-model="selectedMetrics" type="checkbox" :value="group.key" :disabled="selectedMetrics.length===1 && selectedMetrics.includes(group.key)" />{{ group.label }}<small v-if="group.tone==='gap'">{{ basis }}</small></label><p>Quartile distances use the selected Net or Gross basis.</p></div></details><select v-if="viewMode==='single'" v-model.number="viewIndex" aria-label="Choose displayed anchor"><option v-for="(anchor,i) in result.anchors" :key="i" :value="i">{{ anchorLabel(anchor.key) }} · {{ formatDate(anchor.anchor_date) }}</option></select><div class="basis-toggle" aria-label="Rank and gap basis"><button :aria-pressed="basis==='net'" :class="{active:basis==='net'}" @click="basis='net'">Net</button><button :aria-pressed="basis==='gross'" :class="{active:basis==='gross'}" :disabled="!result.gross_thresholds" @click="basis='gross'">Gross</button></div><TableExport filename="returns-comparison.csv" scoped /><details class="snapshot-options"><summary>Snapshots</summary><div><label>Open saved comparison<select v-model="selectedSnapshot" aria-label="Saved comparisons" @change="openSnapshot"><option value="">Saved comparisons</option><option v-for="s in snapshots" :key="s.id" :value="String(s.id)">#{{ s.id }} · {{ formatDate(s.end_date) }} · {{ snapshotMethod(s.calculation_version) }}</option></select></label><button class="sheet-save" :disabled="busy||dirty||historical" @click="save">Save snapshot</button></div></details></div></div>
      <section v-if="ownFund&&ownPeriod" class="peer-insights" aria-label="Aditya Birla comparison summary"><div class="insights-intro"><small>YOUR FUND · {{ anchorLabel(result.anchors[ownIndex].key) }} · {{ basis.toUpperCase() }}</small><strong>{{ ownFund.fund_name }}</strong><span v-if="result.anchors[ownIndex].key==='1D' && ownPeriod.start_nav && ownPeriod.end_nav">Actual NAVs: {{ formatDate(ownPeriod.start_nav.valuation_date) }} – {{ formatDate(ownPeriod.end_nav.valuation_date) }} · {{ elapsed(ownPeriod) }} days</span><span v-else>{{ formatDate(result.anchors[ownIndex].anchor_date) }} – {{ formatDate(result.end_date) }}</span></div><div><small>Annualised return</small><strong>{{ value(ownPeriod[basis==='gross'?'estimated_gross_return_pct':'annualised_return_pct'],'netAnnual') }}</strong></div><div><small>Rank</small><strong>{{ value(ownPeriod[basis==='gross'?'gross_rank':'rank'],'rank') }} <em>of {{ (basis==='gross'?result.gross_thresholds:result.thresholds)?.[ownIndex]?.eligible_funds??'—' }} eligible</em></strong></div><div><small>Distance to Q1</small><strong>{{ value(ownPeriod[basis==='gross'?'gross_gap_to_q1_pp':'gap_to_q1_pp'],'q1') }}</strong></div></section>
      <p class="freshness-note" v-if="!selectedSnapshot">NAV and TER dates are the latest saved disclosures on or before the return date. Values more than 7 calendar days old are flagged; a flag does not establish a missing publication. <span v-if="freshnessError">Freshness details could not be loaded.</span></p><p class="freshness-note" v-else>Saved snapshot: open a value to inspect the data recorded at the time.</p>
      <p v-if="endDates.length>1" class="nav-gap-note"><strong>Different end dates:</strong> These funds' latest NAVs run from {{ formatDate(endDates[0]) }} to {{ formatDate(endDates.at(-1)) }}. For a like-for-like comparison, set the end date to {{ formatDate(endDates[0]) }} or earlier.</p>
      <p v-if="visibleAnchors.some(({anchor})=>anchor.key==='1D')" class="nav-gap-note"><strong>1D returns:</strong> The previous published NAV may be several calendar days earlier. The day badge shows the actual gap; annualised return = full-period return × 365 ÷ actual days. Select a value for its NAV dates.</p><div class="sheet-scroll" tabindex="0" role="region" aria-label="Returns spreadsheet, scroll horizontally for all metrics">
        <table class="returns-grid"><thead><tr><th rowspan="2" class="fund-column fund-head" :aria-sort="ariaSort('fund')" data-csv-label="Fund"><button type="button" class="sort-header fund-sort" :aria-label="`Sort by fund name ${sorted('fund')?sorting.direction:''}`" @click="sortBy('fund')">Fund <span aria-hidden="true">{{ sortMark('fund') }}</span></button><small>{{ result.funds.length }} funds</small></th><th v-for="group in visibleGroups" :key="group.key" :colspan="visibleAnchors.length" :class="['group-heading',group.tone]" :aria-sort="viewMode==='single'?ariaSort(group.key,visibleAnchors[0]?.index):undefined" :data-csv-label="`${group.label}${group.key==='rank'||group.tone==='gap'?' '+basis.toUpperCase():''}`"><button v-if="viewMode==='single'" type="button" class="sort-header" :aria-label="`Sort ${group.label}, ${anchorLabel(visibleAnchors[0]?.anchor.key)}, ${sorted(group.key,visibleAnchors[0]?.index)?sorting.direction:'unsorted'}`" @click="sortBy(group.key,visibleAnchors[0].index)">{{ group.label }} <span aria-hidden="true">{{ sortMark(group.key,visibleAnchors[0]?.index) }}</span></button><template v-else>{{ group.label }}</template><small v-if="group.key==='rank'||group.tone==='gap'">{{ basis }}</small></th></tr><tr><th v-for="col in columns" :key="col.key" :class="['period-heading',col.group.tone]" :aria-sort="viewMode==='all'?ariaSort(col.group.key,col.index):undefined" :title="`Anchor ${col.anchor.anchor_date}`" :data-csv-label="`${anchorLabel(col.anchor.key)} ${col.anchor.anchor_date}${cutoff(col)!=null?` Cutoff ${cutoff(col).toFixed(2)}%`:``}`"><button v-if="viewMode==='all'" type="button" class="sort-header" :aria-label="`Sort ${col.group.label}, ${anchorLabel(col.anchor.key)}, ${sorted(col.group.key,col.index)?sorting.direction:'unsorted'}`" @click="sortBy(col.group.key,col.index)">{{ anchorLabel(col.anchor.key) }} <span aria-hidden="true">{{ sortMark(col.group.key,col.index) }}</span></button><small v-if="cutoff(col)!=null">Cutoff {{ cutoff(col).toFixed(2) }}%</small><small v-else-if="viewMode==='all'">{{ formatDate(col.anchor.anchor_date,true) }}</small></th></tr></thead><tbody><tr v-for="fund in funds" :key="fund.fund_id" :class="{'own-row':fund.fund_name.toLowerCase().includes('aditya birla')}"><th scope="row" class="fund-column fund-name"><span>{{ fund.fund_name }}</span><small>{{ fund.amfi_code||'No Direct Growth series' }} <b v-if="fund.fund_name.toLowerCase().includes('aditya birla')">YOUR FUND</b></small><small v-if="!selectedSnapshot&&freshnessData[fund.fund_id]" class="fund-freshness"><span :class="checkFresh(fund,'nav').state">NAV {{ freshnessData[fund.fund_id].nav_date?formatDate(freshnessData[fund.fund_id].nav_date,true):'unavailable' }}<template v-if="checkFresh(fund,'nav').state==='stale'"> · {{ checkFresh(fund,'nav').label }}</template></span><span :class="checkFresh(fund,'ter').state">TER {{ freshnessData[fund.fund_id].ter_date?formatDate(freshnessData[fund.fund_id].ter_date,true):'unavailable' }}<template v-if="checkFresh(fund,'ter').state==='stale'||freshnessData[fund.fund_id].ter_conflict"> · {{ checkFresh(fund,'ter').label }}</template></span></small></th><td v-for="col in columns" :key="col.key" :class="['data-cell',heat(fund,col),{'group-start':col.position===0}]" :title="cellTitle(fund,col)" :data-nav-gap="navGap(fund,col)?`${navGap(fund,col)}d`:null"><button type="button" class="comparison-value" :aria-label="`Inspect ${fund.fund_name}: ${col.group.label}, ${anchorLabel(col.anchor.key)}, ${value(cellValue(fund,col),col.group.key)}${navGap(fund,col)?`, ${navGap(fund,col)} calendar days between NAVs`:``}`" @click="inspection={fundId:fund.fund_id,colKey:col.key}">{{ value(cellValue(fund,col),col.group.key) }}</button></td></tr></tbody></table>
      </div>
      <Modal v-if="inspect" :title="inspect.fund.fund_name" :subtitle="`${inspect.col.group.label} · ${anchorLabel(inspect.col.anchor.key)}`" @close="inspection=null"><div class="comparison-detail"><p><b>Displayed:</b> {{ value(cellValue(inspect.fund,inspect.col),inspect.col.group.key) }}</p><p><b>Requested period:</b> {{ formatDate(inspect.col.anchor.anchor_date) }} → {{ formatDate(result.end_date) }}</p><p><b>Actual NAVs:</b> {{ formatDate(inspect.period?.start_nav?.valuation_date) }} ({{ inspect.period?.start_nav?.raw_value??'—' }}) → {{ formatDate(inspect.period?.end_nav?.valuation_date) }} ({{ inspect.period?.end_nav?.raw_value??'—' }}) · {{ elapsed(inspect.period)??'—' }} days</p><template v-if="inspect.period?.period_return_pct!=null"><p><b>Net period:</b> (end NAV ÷ start NAV − 1) × 100 = {{ fmtPct(inspect.period.period_return_pct) }}</p><p v-if="!historical"><b>Net annualised:</b> {{ fmtPct(inspect.period.period_return_pct) }} × 365 ÷ {{ elapsed(inspect.period) }} days = {{ fmtPct(inspect.period.annualised_return_pct) }}</p></template><p v-if="inspect.period?.average_ter_pct!=null"><b>Calendar-weighted TER:</b> {{ fmtPct(inspect.period.average_ter_pct) }} · last used disclosure {{ formatDate(inspect.period.ter_coverage?.last_disclosure_date) }}</p><p v-if="!historical&&inspect.period?.estimated_gross_return_pct!=null"><b>Estimated gross annualised:</b> {{ fmtPct(inspect.period.annualised_return_pct) }} + {{ fmtPct(inspect.period.average_ter_pct) }} = {{ fmtPct(inspect.period.estimated_gross_return_pct) }}</p><p v-if="!historical&&inspect.period?.estimated_gross_period_return_pct!=null"><b>Estimated gross period:</b> {{ fmtPct(inspect.period.period_return_pct) }} + {{ fmtPct(inspect.period.average_ter_pct) }} × {{ elapsed(inspect.period) }} ÷ 365 = {{ fmtPct(inspect.period.estimated_gross_period_return_pct) }}</p><p v-if="gapExplanation(inspect.period,inspect.col)"><b>Quartile gap:</b> {{ gapExplanation(inspect.period,inspect.col) }}</p><p v-for="warning in [inspect.period?.unavailable_reason,inspect.period?.ter_unavailable_reason,...(inspect.period?.ter_coverage?.warnings||[])].filter(Boolean)" :key="warning" class="detail-warning">{{ warning }}</p><p v-if="historical" class="detail-warning">This snapshot uses an earlier calculation method; displayed values are the stored results.</p><p class="detail-note">Values are rounded for display. Select a different cell to inspect another fund or period.</p></div></Modal>
      <div class="sheet-footer"><span>Click a column heading to sort · Scroll horizontally to see all measures</span><span>Ranks use annualised returns; quartile gaps use {{ basis }}. Q4 is the lowest eligible return.</span></div>
      <details class="sheet-method"><summary>Calculation details and data gaps</summary><p>Net period return is NAV change. Annualised return uses simple annualisation: period return × 365 ÷ actual NAV days. Estimated gross annualised return adds the calendar-weighted average TER; gross period return adds TER × days ÷ 365. Missing TER stays unavailable. Hover over a cell for the actual NAV dates and data warnings.</p><p>Q1–Q3 use ranked cutoff positions rounded to the nearest rank, with halves rounded up. Q4 is the lowest eligible return. Gaps are fund return minus cutoff in percentage points. Ties share a rank. At least two funds are required for cutoff values.</p><p v-if="historical">Earlier snapshots preserve their original annualisation and quartile methods. Q4 and other values not stored in those snapshots remain unavailable; period returns may be derived from their stored NAVs and TER.</p></details>
    </template>
  </section>
</template>
