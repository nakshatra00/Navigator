<script setup>
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from 'vue'
import { api, formatDate, queryString } from '../api.js'
import { PRESETS, loadSelection, saveSelection, savedKey, anchorLabel } from '../anchorSelection.js'
import TableExport from './TableExport.vue'
import AnchorDates from './AnchorDates.vue'
import Icon from './Icon.vue'
import { code as amfi, day, fileName, nav, percent, points, saveExcel } from '../xlsx.js'
import Modal from './Modal.vue'
import { difference, pickNumber } from '../difference.js'
import { freshness, ownFundGaps, quartile } from '../insights.js'
import { ANNUALISED, GROSS, overOneYear } from '../returnAudit.js'
import { sortFunds } from '../sorting.js'
import { useMenus } from '../menus.js'
import { useKeys } from '../keys.js'

const props=defineProps({peerId:Number,bootstrap:Object,chooseDates:Boolean,keep:{type:Object,default:()=>({})}})
const emit=defineEmits(['notify','managePeer','openFund','datesOpened'])
const today=props.bootstrap.today, latest=()=>props.bootstrap.latest_nav_date||props.bootstrap.settings.end
const endDate=ref(props.keep.date||latest()),membershipMode=ref('today'),membershipDate=ref(today)
const selection=ref(loadSelection()),savedAnchors=ref([]),customDate=ref('')
const result=ref(null),viewMode=ref(props.keep.mode||'single'),viewIndex=ref(0),basis=ref(props.keep.basis||'gross')
const snapshots=ref([]),selectedSnapshot=ref(''),error=ref(''),busy=ref(false),stale=ref(false)
const freshnessData=ref({}),freshnessError=ref(false),inspection=ref(null),sorting=ref(null),root=ref(null)
const closeMenus=useMenus(root)
let freshnessRequest=0,runRequest=0,timer
const currentVersion='compounded-over-one-year-daily-ter-gross-ranked-quartiles-v7',addedVersion='compounded-over-one-year-ter-gross-ranked-quartiles-v6',simpleVersion='simple-annualised-ter-gross-ranked-quartiles-v5'
const historical=computed(()=>result.value && result.value.calculation_version!==currentVersion)
// Snapshots of the last two methods can still show their working. They added TER, and the older one was simple for every period.
const explained=computed(()=>[currentVersion,addedVersion,simpleVersion].includes(result.value?.calculation_version))
const compounded=anchor=>result.value.calculation_version!==simpleVersion&&overOneYear(anchor.anchor_date,result.value.end_date)
const isGap=key=>/^q[1-4]$/.test(key),isRank=key=>/rank$/i.test(key)

// Measures follow the Net/Gross switch. "other" ones show the basis that is switched off.
const measures=computed(()=>{
  const on=basis.value,off=on==='gross'?'net':'gross',name=off==='net'?'Net':'Gross'
  return [
    {key:'annual',source:`${on}Annual`,label:'Annualised'},{key:'period',source:`${on}Period`,label:'Actual period'},
    {key:'rank',source:`${on}Rank`,label:'Rank'},
    ...[1,2,3,4].map(n=>({key:`q${n}`,source:`q${n}`,label:`vs Q${n}`})),
    {key:'otherAnnual',source:`${off}Annual`,label:`${name} annualised`},{key:'otherPeriod',source:`${off}Period`,label:`${name} actual period`},
    {key:'otherRank',source:`${off}Rank`,label:`${name} rank`},
  ]
})
const measureKey='navigator.returnColumns'
const shown=ref({single:['annual','period','q1','q2','q3'],all:['annual']})
try{const saved=JSON.parse(localStorage.getItem(measureKey));for(const mode of ['single','all'])if(Array.isArray(saved?.[mode])&&saved[mode].length)shown.value[mode]=saved[mode]}catch{/* Use the standard columns. */}
watch(shown,value=>{try{localStorage.setItem(measureKey,JSON.stringify(value))}catch{/* Keep this session's choice. */}},{deep:true})
// One period always starts with Rank, so it is not offered as an extra column there.
const choices=computed(()=>measures.value.filter(m=>viewMode.value==='all'||m.key!=='rank'))
const visibleGroups=computed(()=>choices.value.filter(m=>shown.value[viewMode.value].includes(m.key)))
const rankGroup=computed(()=>measures.value.find(m=>m.key==='rank'))
const visibleAnchors=computed(()=>{const all=(result.value?.anchors||[]).map((anchor,index)=>({anchor,index}));return viewMode.value==='single'?[all[viewIndex.value]||all[0]].filter(Boolean):all})
const columns=computed(()=>visibleGroups.value.flatMap(group=>visibleAnchors.value.map(({anchor,index},position)=>({group,anchor,index,position,key:`${group.key}-${index}`}))))
const isOwn=fund=>fund.fund_name.toLowerCase().includes('aditya birla')
const rankCol=computed(()=>({group:rankGroup.value,anchor:result.value?.anchors[viewIndex.value],index:viewIndex.value,key:'rank-single'}))
const funds=computed(()=>{
  const list=result.value?.funds||[],sort=sorting.value
  if(sort&&sort.key!=='fund'){const group=measures.value.find(m=>m.key===sort.key);return sortFunds(list,f=>cellValue(f,{group,index:sort.index}),sort.direction)}
  const byName=sortFunds(list,f=>f.fund_name,sort?.direction||'asc')
  if(sort)return byName
  return viewMode.value==='single'?sortFunds(byName,f=>cellValue(f,rankCol.value)):byName.sort((a,b)=>isOwn(b)-isOwn(a))
})
const anchor=computed(()=>result.value?.anchors[viewIndex.value])
const ownFund=computed(()=>(result.value?.funds||[]).find(isOwn))
const ownPeriod=computed(()=>ownFund.value?.periods[viewIndex.value])
const ownGaps=computed(()=>ownFundGaps(ownPeriod.value,basis.value))
const eligible=computed(()=>(basis.value==='gross'?result.value?.gross_thresholds:result.value?.thresholds)?.[viewIndex.value]?.eligible_funds)
const memberNote=computed(()=>{const r=result.value;return !r||r.membership_as_of===today?'':r.membership_as_of?`Peer set as of ${formatDate(r.membership_as_of)}`:'Peer set on the return date'})
const inspect=computed(()=>{
  if(!inspection.value)return null
  const fund=funds.value.find(f=>f.fund_id===inspection.value.fundId),col=[rankCol.value,...columns.value].find(c=>c.key===inspection.value.colKey)
  return fund&&col?{fund,col,period:fund.periods[col.index]}:null
})
async function loadFreshness(comparison){
  const current=++freshnessRequest;freshnessData.value={};freshnessError.value=false
  if(!comparison?.funds.length||selectedSnapshot.value)return
  try{const data=await api(`/freshness?${queryString({fund_ids:comparison.funds.map(f=>f.fund_id).join(','),as_of:comparison.end_date})}`);if(current===freshnessRequest)freshnessData.value=Object.fromEntries(data.funds.map(f=>[f.fund_id,f]))}
  catch{if(current===freshnessRequest)freshnessError.value=true}
}
watch(result,comparison=>{inspection.value=null;loadFreshness(comparison)})
watch([viewMode,shown],()=>{sorting.value=null;inspection.value=null},{deep:true})
watch(viewIndex,index=>{inspection.value=null;if(sorting.value&&sorting.value.key!=='fund')sorting.value={...sorting.value,index}})
function sortBy(key,index=0){
  const previous=sorting.value,same=previous?.key===key&&(key==='fund'||previous.index===index)
  sorting.value={key,index,direction:same?(previous.direction==='asc'?'desc':'asc'):(key==='fund'||key.toLowerCase().endsWith('rank')?'asc':'desc')}
}
function ariaSort(key,index=0){
  const s=sorting.value
  if(!s)return viewMode.value==='single'&&key==='rank'?'ascending':undefined
  return s.key===key&&(key==='fund'||s.index===index)?`${s.direction}ending`:undefined
}
function elapsed(period){return period?.start_nav&&period?.end_nav ? Math.round((Date.parse(`${period.end_nav.valuation_date}T00:00:00Z`)-Date.parse(`${period.start_nav.valuation_date}T00:00:00Z`))/86400000) : null}
function navGap(fund,col){
  const days=elapsed(fund.periods[col.index])
  return col.anchor.key==='1D'&&['netPeriod','netAnnual','grossPeriod','grossAnnual'].includes(col.group.source)&&days>1?days:null
}
function actual(period){
  if(period.period_return_pct!=null)return period.period_return_pct
  const a=period.start_nav?.nav_scaled,b=period.end_nav?.nav_scaled
  return period.annualised_return_pct!=null&&a>0&&b>0?(b/a-1)*100:null
}
function cellValue(fund,col){
  const p=fund.periods[col.index],key=col.group.source
  if(!p)return null
  if(key==='netAnnual')return p.annualised_return_pct
  if(key==='netPeriod')return actual(p)
  if(key==='grossAnnual')return p.estimated_gross_return_pct
  if(key==='grossPeriod'){
    if(p.estimated_gross_period_return_pct!=null)return p.estimated_gross_period_return_pct
    const days=elapsed(p),net=actual(p)
    return result.value?.calculation_version?.startsWith('simple-annualised')&&p.average_ter_pct!=null&&net!=null&&days>0 ? net+p.average_ter_pct*days/365 : null
  }
  if(key==='netRank'||key==='grossRank')return p[key==='grossRank'?'gross_rank':'rank']
  const suffix=key==='q2'?'median':key
  return p[`${basis.value==='gross'?'gross_':''}gap_to_${suffix}_pp`]
}
function cutoff(col){
  if(!isGap(col.group.key))return null
  const t=(basis.value==='gross'?result.value?.gross_thresholds:result.value?.thresholds)?.[col.index]
  return t?.[col.group.key==='q2'?'median':col.group.key] ?? null
}
function value(v,key){if(v==null)return '—';if(isRank(key))return String(v);const shown=Math.abs(v)<0.005?0:v;return `${isGap(key)&&shown>0?'+':''}${shown.toFixed(2)}${isGap(key)?'':'%'}`}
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
  if(!isGap(col.group.key))return null
  const t=(basis.value==='gross'?result.value?.gross_thresholds:result.value?.thresholds)?.[col.index],key=col.group.key==='q2'?'median':col.group.key
  const val=p?.[basis.value==='gross'?'estimated_gross_return_pct':'annualised_return_pct'],cut=t?.[key],rank=t?.cutoff_ranks?.[key]
  return val==null||cut==null?null:`${fmtPct(val)} − ${col.group.key.toUpperCase()} rank ${rank??'—'} (${fmtPct(cut)}) = ${value(val-cut,col.group.key)} pp`
}
// Only problems are shown in the table. The dates themselves are in the tooltip and the fund's profile.
function dataProblems(fund){
  const data=freshnessData.value[fund.fund_id]
  if(!data)return []
  return ['nav','ter'].map(kind=>[kind.toUpperCase(),checkFresh(fund,kind)]).filter(([,f])=>f.state!=='current').map(([kind,f])=>`${kind} ${f.label.toLowerCase()}`)
}
function fundTitle(fund){
  const data=freshnessData.value[fund.fund_id]
  return [`AMFI code ${fund.amfi_code||'unavailable'}`,data&&`NAV ${data.nav_date?formatDate(data.nav_date):'unavailable'}`,data&&`TER ${data.ter_date?formatDate(data.ter_date):'unavailable'}`].filter(Boolean).join(' · ')
}
const endDates=computed(()=>[...new Set((result.value?.funds||[]).map(f=>f.periods[0]?.end_nav?.valuation_date).filter(Boolean))].sort())
// Shades follow the rank on the Net/Gross switch: the whole row for one period, each cell when all periods are shown.
const shadeOf=(fund,index)=>{const q=quartile(fund.periods[index],basis.value);return q?`in-q${q}`:null}
const rowShade=fund=>viewMode.value==='single'?shadeOf(fund,viewIndex.value):null
const cellShade=(fund,col)=>viewMode.value==='all'&&!col.group.key.startsWith('other')?shadeOf(fund,col.index):null
// Right-clicking two numbers shows the difference. A pick keeps its value, so it can be compared with another period, or net with gross.
const picks=ref([])
function pickCell(fund,col){
  const key=col.group.key,v=cellValue(fund,col)
  if(v==null)return
  const name=col.anchor.key==='CUSTOM'?`Since ${formatDate(col.anchor.anchor_date)}`:anchorLabel(col.anchor.key),on=basis.value==='gross'?'Gross':'Net'
  const measure=isGap(key)?`${on.toLowerCase()} gap to ${key.toUpperCase()}`:key.startsWith('other')?col.group.label.toLowerCase():`${on.toLowerCase()} ${col.group.label.toLowerCase()}`
  picks.value=pickNumber(picks.value,{id:pickId(fund,col),kind:isGap(key)?'gap':isRank(key)?'rank':'percent',value:v,text:`${value(v,key)}${isGap(key)?' pp':''}`,fund:fund.fund_name,label:`${name}, ${measure}`})
}
const pickId=(fund,col)=>`${fund.fund_id}-${col.index}-${isGap(col.group.key)?basis.value:''}${col.group.source}`
const pickNote=computed(()=>{
  const say=p=>`${p.text} (${p.fund}, ${p.label})`,[a,b]=picks.value
  return b?`${say(a)} − ${say(b)} = ${difference(picks.value)}`:a?`${say(a)}. Right-click another to see the difference.`:''
})
// The answer sits beside the second number.
function pickMarks(fund,col){
  const at=picks.value.findIndex(p=>p.id===pickId(fund,col))
  return at<0?{}:{class:'picked',title:pickNote.value,'data-difference':at===1?difference(picks.value):null}
}
watch(result,()=>{picks.value=[]})
const tone=v=>v==null||Math.abs(v)<0.005?'':v>0?'up':'down'
function csvLabel(col){
  const {key,label}=col.group,basisName=isGap(key)?` ${basis.value.toUpperCase()} (pp)`:key.startsWith('other')?'':` ${basis.value.toUpperCase()}`
  return `${label}${basisName} · ${anchorLabel(col.anchor.key)} ${col.anchor.anchor_date}${cutoff(col)!=null?` Cutoff ${cutoff(col).toFixed(2)}%`:''}`
}
// The table as shown, with codes, NAV dates and unrounded values, and a second sheet with the dates and cutoffs.
const exporting=ref(false)
async function exportExcel(){
  const r=result.value,single=viewMode.value==='single',i=viewIndex.value,gross=basis.value==='gross'
  const cell=(fund,col)=>{const v=cellValue(fund,col),key=col.group.key;return isGap(key)?points(v):key.toLowerCase().endsWith('rank')?v:percent(v)}
  const name=a=>a.key==='CUSTOM'?`Since ${formatDate(a.anchor_date)}`:anchorLabel(a.key),shownCols=[...(single?[rankCol.value]:[]),...columns.value]
  const heading=col=>`${single?'':`${name(col.anchor)} · `}${col.group.label}${isGap(col.group.key)?' (pp)':''}${col.group.key.startsWith('other')?'':gross?' · gross':' · net'}`
  const rows=[['Fund','AMFI code',...shownCols.map(heading),...(single?['Start NAV date','Start NAV','End NAV date','End NAV','Average TER']:[])],
    ...funds.value.map(f=>{const p=f.periods[i];return [f.fund_name,amfi(f.amfi_code),...shownCols.map(col=>cell(f,col)),...(single?[day(p?.start_nav?.valuation_date),nav(p?.start_nav?.raw_value),day(p?.end_nav?.valuation_date),nav(p?.end_nav?.raw_value),percent(p?.average_ter_pct)]:[])]})]
  const cuts=(gross?r.gross_thresholds:r.thresholds)||[],peer=r.peer_set?.name
  const about=[['Period','From','To','Funds ranked','Q1 cutoff','Q2 cutoff','Q3 cutoff'],...visibleAnchors.value.map(({anchor:a,index})=>{const t=cuts[index]||{};return [name(a),day(a.anchor_date),day(r.end_date),t.eligible_funds,percent(t.q1),percent(t.median),percent(t.q3)]}),[],
    ['Peer set',peer],...(selectedSnapshot.value?[['Snapshot',`#${selectedSnapshot.value}`]]:[]),['Basis',gross?'Estimated gross: net return plus the average TER over the period':'Net'],
    ...(explained.value?[['Annualised',historical.value?'Simple for every period: period return × 365 ÷ days':ANNUALISED]]:[]),['Gaps','In percentage points of annualised return']]
  exporting.value=true;error.value=''
  try{await saveExcel([{name:'Returns',rows,left:2,filter:true},{name:'Details',rows:about}],fileName(peer,'returns',single?name(anchor.value):'all periods',r.end_date))}
  catch(e){error.value=e.message}finally{exporting.value=false}
}
// Left and right change the period, up and down move through the funds. Enter then opens the fund.
let cursor=null
function focusFund(id){cursor=id;nextTick(()=>root.value?.querySelector(`tr[data-fund="${id}"] .fund .cell`)?.focus({preventScroll:false}))}
function keys(event){
  const step={ArrowLeft:-1,ArrowRight:1,ArrowUp:-1,ArrowDown:1}[event.key]
  if(!step||event.defaultPrevented||event.altKey||event.ctrlKey||event.metaKey||event.shiftKey||!result.value)return
  if(event.target.closest?.('input,select,textarea,details.menu,[role=slider],[role=dialog],dialog,.masthead')||document.querySelector('[role=dialog],dialog[open]'))return
  const row=event.target.closest?.('tr[data-fund]'),id=row?Number(row.dataset.fund):null
  if(event.key==='ArrowUp'||event.key==='ArrowDown'){
    const list=funds.value.map(f=>f.fund_id),at=id!=null?list.indexOf(id):cursor!=null&&list.includes(cursor)?list.indexOf(cursor)-step:step>0?-1:list.length
    event.preventDefault();focusFund(list[Math.max(0,Math.min(list.length-1,at+step))]);return
  }
  // The wide table of all periods scrolls sideways with the same keys.
  if(viewMode.value==='all'&&event.target.closest?.('.sheet'))return
  const count=result.value.anchors.length,now=viewMode.value==='all'?count:viewIndex.value,next=Math.max(0,Math.min(count,now+step))
  event.preventDefault();if(next===count)viewMode.value='all';else pick(next)
  nextTick(()=>root.value?.querySelector('.periods .tabs [aria-pressed=true]')?.scrollIntoView({block:'nearest',inline:'nearest'}))
  if(id!=null)focusFund(id)
}
onMounted(()=>document.addEventListener('keydown',keys))
onUnmounted(()=>document.removeEventListener('keydown',keys))
watch([result,viewMode,viewIndex,basis,endDate],()=>{
  if(!result.value||selectedSnapshot.value)return
  Object.assign(props.keep,{period:result.value.anchors[viewIndex.value]?.key,mode:viewMode.value,basis:basis.value,date:endDate.value===latest()?'':endDate.value})
})
useKeys({g:()=>{if(result.value?.gross_thresholds)basis.value=basis.value==='gross'?'net':'gross'},e:()=>{if(result.value&&!busy.value&&!exporting.value)exportExcel()},Escape:()=>{if(!picks.value.length)return false;picks.value=[]}})
function pick(index){viewMode.value='single';viewIndex.value=index}
function toggleSaved(id){
  const list=selection.value.saved,i=list.indexOf(id)
  if(i>=0)list.splice(i,1);else list.push(id)
  saveSelection(selection.value);const added=savedAnchors.value.find(a=>i<0&&a.id===id);run(added&&savedKey(added))
}
const validDate=date=>/^20\d\d-/.test(date||'')
// Date boxes report each part as it is typed, so wait for a whole date.
function changed(show){clearTimeout(timer);timer=setTimeout(()=>{if(validDate(endDate.value)&&(membershipMode.value!=='custom'||validDate(membershipDate.value))&&(!customDate.value||validDate(customDate.value)))run(show)},500)}
async function loadSnapshots(){try{snapshots.value=await api(`/peers/${props.peerId}/comparisons`)}catch(e){error.value=e.message}}
async function run(show){
  const current=++runRequest,wanted=typeof show==='string'?show:result.value?.anchors[viewIndex.value]?.key||props.keep.period
  const saved=savedAnchors.value.filter(a=>selection.value.saved.includes(a.id))
  const periods=PRESETS.filter(p=>selection.value.presets.includes(p))
  if(!periods.length&&!saved.length&&!customDate.value)periods.push(...PRESETS)
  if(periods.length+saved.length+(customDate.value?1:0)>20){error.value='Choose at most 20 periods and dates.';return}
  busy.value=true;error.value=''
  try{
    if(customDate.value)periods.push('CUSTOM')
    const presets=periods.length?await api(`/returns/anchors?${queryString({end_date:endDate.value,periods:periods.join(','),custom:customDate.value})}`):[]
    const anchors=[...presets,...saved.map(a=>({key:savedKey(a),anchor_date:a.anchor_date}))]
    const membership=membershipMode.value==='today'?today:membershipMode.value==='custom'?membershipDate.value:null
    const next=await api(`/peers/${props.peerId}/comparisons/calculate`,{method:'POST',body:{end_date:endDate.value,anchors,membership_as_of:membership}})
    if(current!==runRequest)return
    selectedSnapshot.value='';result.value=next;stale.value=false
    viewIndex.value=Math.max(0,next.anchors.findIndex(a=>a.key===wanted))
    if(typeof show==='string')viewMode.value='single'
  }catch(e){if(current===runRequest){error.value=e.message;stale.value=Boolean(result.value)}}finally{if(current===runRequest)busy.value=false}
}
async function save(){
  if(!result.value||busy.value||stale.value||selectedSnapshot.value)return
  busy.value=true;error.value=''
  try{await api(`/peers/${props.peerId}/comparisons`,{method:'POST',body:{end_date:result.value.end_date,anchors:result.value.anchors,membership_as_of:result.value.membership_as_of||null,expected_signature:result.value.signature}});await loadSnapshots();emit('notify','Snapshot saved.')}
  catch(e){error.value=e.message}finally{busy.value=false}
}
async function openSnapshot(event){
  const id=event.target.value;event.target.value=''
  if(!id)return
  clearTimeout(timer);const current=++runRequest;busy.value=true;error.value=''
  try{
    const saved=await api(`/peers/${props.peerId}/comparisons/${id}`)
    if(current!==runRequest)return
    selectedSnapshot.value=String(saved.id);viewIndex.value=0;result.value=saved.result;stale.value=false
    if(!saved.result.gross_thresholds)basis.value='net'
    closeMenus()
  }catch(e){if(current===runRequest)error.value=e.message}finally{if(current===runRequest)busy.value=false}
}
function snapshotMethod(version){return version===currentVersion?'Q1–Q4':version===simpleVersion?'Simple annualised · earlier':version?.includes('ranked')?'Ranked · earlier':version?.startsWith('annualised-actual')?'Compounded · earlier':'Earlier method'}
watch(()=>props.bootstrap.latest_nav_date,(next,previous)=>{
  if(next&&next!==previous&&!selectedSnapshot.value&&endDate.value===(previous||props.bootstrap.settings.end)){endDate.value=next;run()}
})
onMounted(async()=>{
  try{savedAnchors.value=await api('/anchor-dates');loadSnapshots();await run()}catch(e){error.value=e.message}
})
onUnmounted(()=>clearTimeout(timer))
// The old Anchor dates page. An old link to it opens this too.
const choosingDates=ref(false)
watch(()=>props.chooseDates,wanted=>{if(wanted){choosingDates.value=true;emit('datesOpened')}},{immediate:true})
async function datesChosen(){
  choosingDates.value=false;selection.value=loadSelection()
  try{savedAnchors.value=await api('/anchor-dates')}catch(e){error.value=e.message}
  changed()
}
</script>

<template>
  <section ref="root" class="returns" aria-label="Peer return comparison" data-csv-scope :aria-busy="busy">
    <div class="headline">
      <slot />
      <span v-if="result" class="quiet">{{ result.funds.length }} funds · Direct, Growth</span>
      <span v-if="memberNote" class="note-pill">{{ memberNote }}</span>
      <div class="tools">
        <button type="button" class="excel" title="The funds, period and columns shown" :disabled="!result||busy||exporting" @click="exportExcel"><Icon name="download" :size="15" />Export to Excel</button>
        <div class="switch" role="group" aria-label="Net or gross returns"><button type="button" :aria-pressed="basis==='net'" @click="basis='net'">Net</button><button type="button" :aria-pressed="basis==='gross'" :disabled="Boolean(result)&&!result.gross_thresholds" @click="basis='gross'">Gross</button></div>
        <label v-if="!selectedSnapshot" class="as-of">As of<input v-model="endDate" type="date" required @change="changed()" /></label>
        <details class="menu"><summary>More</summary><div>
          <fieldset><legend>Columns</legend><label v-for="m in choices" :key="m.key"><input v-model="shown[viewMode]" type="checkbox" :value="m.key" :disabled="shown[viewMode].length===1&&shown[viewMode].includes(m.key)" />{{ m.label }}</label></fieldset>
          <label v-if="!selectedSnapshot" class="stack">Funds to compare<select v-model="membershipMode" @change="changed()"><option value="today">Today’s peer set</option><option value="historical">Peer set on the return date</option><option value="custom">Peer set on another date</option></select></label>
          <label v-if="!selectedSnapshot&&membershipMode==='custom'" class="stack">Peer set date<input v-model="membershipDate" type="date" @change="changed()" /></label>
          <label class="stack">Snapshots<select aria-label="Open a saved snapshot" :disabled="!snapshots.length" @change="openSnapshot"><option value="">{{ snapshots.length?'Open a snapshot…':'None saved yet' }}</option><option v-for="s in snapshots" :key="s.id" :value="String(s.id)">#{{ s.id }} · {{ formatDate(s.end_date) }} · {{ snapshotMethod(s.calculation_version) }}</option></select></label>
          <div class="menu-actions"><button type="button" :disabled="!result||busy||stale||Boolean(selectedSnapshot)" @click="save">Save snapshot</button><TableExport filename="returns-comparison.csv" scoped /><button type="button" @click="emit('managePeer',peerId)">Manage funds</button></div>
        </div></details>
      </div>
    </div>
    <div v-if="error" class="sheet-error" role="alert">{{ error }}<template v-if="stale"> The table still shows the previous result.</template></div>
    <div v-if="selectedSnapshot" class="snapshot-note" role="status"><span><b>Snapshot #{{ selectedSnapshot }}</b> as of {{ formatDate(result.end_date) }}<template v-if="historical">, calculated with an earlier method</template></span><button type="button" @click="run()">Back to current returns</button></div>
    <div v-if="busy&&!result" class="comparison-loader" role="status"><span>Calculating returns…</span><i v-for="row in 4" :key="row" aria-hidden="true"></i></div>
    <template v-if="result">
      <div class="periods">
        <div class="tabs" role="group" aria-label="Period"><button v-for="(a,i) in result.anchors" :key="a.key" type="button" :aria-pressed="viewMode==='single'&&viewIndex===i" :title="`From ${formatDate(a.anchor_date)}`" @click="pick(i)">{{ a.key==='CUSTOM'?formatDate(a.anchor_date):anchorLabel(a.key) }}</button><button type="button" :aria-pressed="viewMode==='all'" @click="viewMode='all'">All periods</button></div>
        <details v-if="!selectedSnapshot" class="menu date-menu"><summary>+ Date</summary><div>
          <label class="stack">Returns since<input v-model="customDate" type="date" :max="endDate" @change="changed('CUSTOM')" /></label>
          <fieldset v-if="savedAnchors.length"><legend>Saved dates</legend><label v-for="a in savedAnchors" :key="a.id"><input type="checkbox" :checked="selection.saved.includes(a.id)" @change="toggleSaved(a.id)" />{{ a.name }}<small>{{ formatDate(a.anchor_date) }}</small></label></fieldset>
          <button type="button" class="link" @click="closeMenus();choosingDates=true">Choose periods and saved dates</button>
        </div></details>
      </div>
      <section v-if="viewMode==='single'&&ownFund&&ownPeriod" class="own" aria-label="Your fund">
        <div><small>Your fund · {{ formatDate(ownPeriod.start_nav?.valuation_date||anchor.anchor_date) }} to {{ formatDate(ownPeriod.end_nav?.valuation_date||result.end_date) }}</small><strong>{{ ownFund.fund_name }}</strong><small v-if="ownPeriod.unavailable_reason">{{ ownPeriod.unavailable_reason }}</small></div>
        <div><small>Rank</small><strong>{{ value(cellValue(ownFund,rankCol),'rank') }} <em v-if="eligible">of {{ eligible }}</em></strong></div>
        <div><small>{{ basis==='gross'?'Gross':'Net' }} annualised</small><strong>{{ value(ownPeriod[basis==='gross'?'estimated_gross_return_pct':'annualised_return_pct'],'annual') }}</strong></div>
        <div v-for="gap in ownGaps" :key="gap.key"><small>Gap to {{ gap.key.toUpperCase() }}</small><strong :class="tone(gap.value)">{{ value(gap.value,gap.key) }}<em v-if="gap.value!=null"> pp</em></strong></div>
      </section>
      <p v-else-if="viewMode==='single'" class="range">{{ formatDate(anchor?.anchor_date) }} to {{ formatDate(result.end_date) }}</p>
      <p v-if="endDates.length>1" class="data-note"><b>Different end dates:</b> the latest NAVs run from {{ formatDate(endDates[0]) }} to {{ formatDate(endDates.at(-1)) }}. For a like-for-like comparison, set the date to {{ formatDate(endDates[0]) }} or earlier.</p>
      <p v-if="freshnessError" class="data-note">The NAV and TER dates could not be checked.</p>
      <div class="sheet" tabindex="0" role="region" aria-label="Returns table" :class="{busy}">
        <table :class="viewMode">
          <thead v-if="viewMode==='single'"><tr>
            <th class="rank" :aria-sort="ariaSort('rank',viewIndex)" :data-csv-label="`Rank ${basis.toUpperCase()}`"><button type="button" class="sort" @click="sortBy('rank',viewIndex)">Rank</button></th>
            <th class="fund" :aria-sort="ariaSort('fund')" data-csv-label="Fund"><button type="button" class="sort" @click="sortBy('fund')">Fund</button></th>
            <th v-for="col in columns" :key="col.key" :aria-sort="ariaSort(col.group.key,col.index)" :data-csv-label="csvLabel(col)"><button type="button" class="sort" @click="sortBy(col.group.key,col.index)">{{ col.group.label }}<span v-if="cutoff(col)!=null">{{ cutoff(col).toFixed(2) }}%</span></button></th>
          </tr></thead>
          <thead v-else><tr><th rowspan="2" class="fund" :aria-sort="ariaSort('fund')" data-csv-label="Fund"><button type="button" class="sort" @click="sortBy('fund')">Fund</button></th><th v-for="group in visibleGroups" :key="group.key" :colspan="visibleAnchors.length" class="measure" data-csv-label="">{{ group.label }}</th></tr>
            <tr><th v-for="col in columns" :key="col.key" :class="{first:col.position===0}" :aria-sort="ariaSort(col.group.key,col.index)" :data-csv-label="csvLabel(col)" :title="`From ${formatDate(col.anchor.anchor_date)}${cutoff(col)!=null?` · cutoff ${cutoff(col).toFixed(2)}%`:''}`"><button type="button" class="sort" @click="sortBy(col.group.key,col.index)">{{ col.anchor.key==='CUSTOM'?formatDate(col.anchor.anchor_date,true):anchorLabel(col.anchor.key) }}</button></th></tr></thead>
          <tbody><tr v-for="fund in funds" :key="fund.fund_id" :data-fund="fund.fund_id" :class="[rowShade(fund),{mine:isOwn(fund)}]">
            <td v-if="viewMode==='single'" class="rank"><button type="button" class="cell" v-bind="pickMarks(fund,rankCol)" @contextmenu.prevent="pickCell(fund,rankCol)" @click="inspection={fundId:fund.fund_id,colKey:rankCol.key}">{{ value(cellValue(fund,rankCol),'rank') }}</button></td>
            <th scope="row" class="fund" :data-csv-value="`${fund.fund_name}${fund.amfi_code?` (${fund.amfi_code})`:''}`"><button type="button" class="cell" :title="fundTitle(fund)" @click="emit('openFund',fund.fund_id)">{{ fund.fund_name }}</button><small v-for="problem in dataProblems(fund)" :key="problem">{{ problem }}</small></th>
            <td v-for="col in columns" :key="col.key" :class="[isGap(col.group.key)&&tone(cellValue(fund,col)),cellShade(fund,col),{main:col.group.key==='annual'&&viewMode==='single',first:col.position===0}]" :title="cellTitle(fund,col)"><button type="button" class="cell" v-bind="pickMarks(fund,col)" @contextmenu.prevent="pickCell(fund,col)" :data-days="navGap(fund,col)?`${navGap(fund,col)}d`:null" :aria-label="`${fund.fund_name}, ${col.group.label}, ${anchorLabel(col.anchor.key)}: ${value(cellValue(fund,col),col.group.key)}`" @click="inspection={fundId:fund.fund_id,colKey:col.key}">{{ value(cellValue(fund,col),col.group.key) }}</button></td>
          </tr></tbody>
        </table>
      </div>
      <p class="keys"><span class="tip">Right-click two numbers for the difference</span><kbd>←</kbd><kbd>→</kbd> period <kbd>↑</kbd><kbd>↓</kbd> fund <kbd>Enter</kbd> open fund <kbd>Shift</kbd><kbd>↑</kbd><kbd>↓</kbd> peer set <kbd>?</kbd> all keys</p>
      <details class="method"><summary>How this is calculated</summary><p>Direct plan, Growth option. Click any number to see its NAV dates and working, or a fund to see its profile. Right-click two numbers to see the difference: the first minus the second, from unrounded figures. Ranks use annualised returns. The shades show each fund’s quartile, from green for the first to red for the last.</p><p v-if="visibleAnchors.some(a=>a.anchor.key==='1D')">1D compares each fund’s last two published NAVs. A small day count marks NAVs that are more than one day apart.</p><p>NAV and TER dates are the latest saved on or before the chosen date. A fund is marked when they are more than 7 days old.</p><p>Net period return is NAV change. </p><p v-if="!historical"><b>Annualised return.</b> {{ ANNUALISED }}</p><p><template v-if="!historical"><b>Estimated gross.</b> {{ GROSS }}</template> Missing TER stays unavailable. Hover over a cell for the actual NAV dates and data warnings.</p><p>Q1–Q3 use ranked cutoff positions rounded to the nearest rank, with halves rounded up. Q4 is the lowest eligible return. Gaps are fund return minus cutoff in percentage points. Ties share a rank. At least two funds are required for cutoff values.</p><p v-if="historical">Earlier snapshots preserve their original annualisation and quartile methods. Q4 and other values not stored in those snapshots remain unavailable; period returns may be derived from their stored NAVs and TER.</p></details>
      <Modal v-if="inspect" :title="inspect.fund.fund_name" :subtitle="`${inspect.col.group.label} · ${anchorLabel(inspect.col.anchor.key)}`" @close="inspection=null"><div class="comparison-detail"><p><b>Displayed:</b> {{ value(cellValue(inspect.fund,inspect.col),inspect.col.group.key) }}{{ isGap(inspect.col.group.key)?' pp':'' }}</p><p><b>Requested period:</b> {{ formatDate(inspect.col.anchor.anchor_date) }} → {{ formatDate(result.end_date) }}</p><p><b>Actual NAVs:</b> {{ formatDate(inspect.period?.start_nav?.valuation_date) }} ({{ inspect.period?.start_nav?.raw_value??'—' }}) → {{ formatDate(inspect.period?.end_nav?.valuation_date) }} ({{ inspect.period?.end_nav?.raw_value??'—' }}) · {{ elapsed(inspect.period)??'—' }} days</p><template v-if="inspect.period?.period_return_pct!=null"><p><b>Net period:</b> (end NAV ÷ start NAV − 1) × 100 = {{ fmtPct(inspect.period.period_return_pct) }}</p><p v-if="explained"><b>Net annualised:</b> <template v-if="compounded(inspect.col.anchor)">((end NAV ÷ start NAV) ^ (365 ÷ {{ elapsed(inspect.period) }} days) − 1) × 100</template><template v-else>{{ fmtPct(inspect.period.period_return_pct) }} × 365 ÷ {{ elapsed(inspect.period) }} days</template> = {{ fmtPct(inspect.period.annualised_return_pct) }}</p></template><p v-if="inspect.period?.average_ter_pct!=null"><b>Calendar-weighted TER:</b> {{ fmtPct(inspect.period.average_ter_pct) }} · last used disclosure {{ formatDate(inspect.period.ter_coverage?.last_disclosure_date) }}</p><p v-if="explained&&inspect.period?.estimated_gross_return_pct!=null"><b>Estimated gross annualised:</b> <template v-if="historical">{{ fmtPct(inspect.period.annualised_return_pct) }} + {{ fmtPct(inspect.period.average_ter_pct) }}</template><template v-else>the same way as net, with TER compounded back</template> = {{ fmtPct(inspect.period.estimated_gross_return_pct) }}</p><p v-if="explained&&inspect.period?.estimated_gross_period_return_pct!=null"><b>Estimated gross period:</b> <template v-if="historical">{{ fmtPct(inspect.period.period_return_pct) }} + {{ fmtPct(inspect.period.average_ter_pct) }} × {{ elapsed(inspect.period) }} ÷ 365</template><template v-else>(end NAV ÷ start NAV × e ^ ({{ fmtPct(inspect.period.average_ter_pct) }} × {{ elapsed(inspect.period) }} ÷ 365) − 1) × 100</template> = {{ fmtPct(inspect.period.estimated_gross_period_return_pct) }}</p><p v-if="gapExplanation(inspect.period,inspect.col)"><b>Quartile gap:</b> {{ gapExplanation(inspect.period,inspect.col) }}</p><p v-for="warning in [inspect.period?.unavailable_reason,inspect.period?.ter_unavailable_reason,...(inspect.period?.ter_coverage?.warnings||[])].filter(Boolean)" :key="warning" class="detail-warning">{{ warning }}</p><p v-if="historical" class="detail-warning">This snapshot uses an earlier calculation method; displayed values are the stored results.</p><p class="detail-note">Values are rounded for display. Select a different cell to inspect another fund or period.</p></div></Modal>
    </template>
    <p class="sr-only" role="status">{{ pickNote }}</p>
    <Modal v-if="choosingDates" title="Periods and saved dates" subtitle="Tick what you want as tabs on Returns." wide @close="datesChosen"><AnchorDates @notify="emit('notify',$event)" /></Modal>
  </section>
</template>
<style scoped src="./returns.css"></style>
<style scoped>
.sheet { background:white; border:1px solid var(--line); border-radius:10px; overflow-x:auto; transition:opacity .15s }
.sheet.busy { opacity:.55 }
table { width:100%; border-collapse:separate; border-spacing:0; font-variant-numeric:tabular-nums }
:is(td,th) { height:38px; padding:0 10px; text-align:right; border-bottom:1px solid #eef0f2; font-weight:400; font-size:15px; white-space:nowrap; color:var(--ink); background:var(--shade,white) }
tbody tr:last-child > * { border-bottom:0 }
thead th { font-size:13px; color:var(--subtle); border-color:var(--line) }
:is(td,th):last-child { padding-right:16px }
.rank { width:92px; text-align:left; padding-left:16px }
.fund { text-align:left }
.all .fund { position:sticky; left:0; z-index:1; background:white; padding-left:16px; border-right:1px solid var(--line) }
.all .first { border-left:1px solid var(--line) }
.measure { text-align:center; border-left:1px solid var(--line) }
.sort,.cell { border:0; background:none; font:inherit; color:inherit; padding:6px 8px; border-radius:5px; text-align:inherit }
.sort { font-weight:600 }
.sort span { font-weight:400; margin-left:6px }
.sort::after { content:"↑"; margin-left:4px; opacity:0 }
:is(th:not(.fund,.rank)) > .sort { padding-right:0 }
.sort:hover::after { opacity:.35 }
[aria-sort] > .sort { color:var(--wine) }
[aria-sort] > .sort::after { opacity:1 }
[aria-sort=descending] > .sort::after { content:"↓" }
td:not(.rank) .cell { padding-right:14px }
.cell { position:relative }
.cell:hover { background:#f3e9eb; color:var(--wine) }
.cell.picked { box-shadow:inset 0 0 0 1px #870e2580 }
.cell[data-difference]::after { content:attr(data-difference); position:absolute; z-index:2; top:50%; right:calc(100% + 3px); transform:translateY(-50%); padding:2px 7px; border:1px solid var(--line); border-radius:5px; background:white; color:var(--ink); font-size:12px; font-weight:600; line-height:18px; white-space:nowrap; box-shadow:0 2px 6px #1a00071f; pointer-events:none }
.rank .cell[data-difference]::after { right:auto; left:calc(100% + 3px) }
.cell[data-days]::before { content:attr(data-days); font-size:11px; color:var(--bronze); margin-right:6px }
.fund small { color:#994109; background:var(--ivory); border-radius:4px; padding:2px 7px; margin-left:6px; font-size:12px }
.main { font-weight:600 }
tr:has(.fund .cell:focus-visible) > * { background:#f3e9eb }
.keys { float:right; margin:12px 0 0; font-size:13px; color:#ffe1df } .keys kbd { display:inline-block; min-width:20px; margin:0 2px 0 0; padding:1px 5px; border:1px solid #ffffff52; border-radius:4px; text-align:center; font:inherit; font-size:12px } .keys kbd:is(:nth-of-type(3),:nth-of-type(5),:nth-of-type(6),:nth-of-type(9)) { margin-left:12px }
.keys .tip { margin-right:16px }
@media(max-width:1180px) { .keys .tip { display:none } }
@media(hover:none) { .keys { display:none } }

.in-q1 { --shade:#eff9f2; --deep:#cfeed9 }
.in-q2 { --shade:#f8fcf1; --deep:#e6f3cf }
.in-q3 { --shade:#fffaf0; --deep:#fdebc8 }
.in-q4 { --shade:#fef5f4; --deep:#fbd9d6 }
/* Our fund has a gold outline and keeps its quartile's shade, so its highlight cannot be taken for a quartile. */
.mine > *,.mine:last-child > * { border-block:2px solid var(--gold-edge); font-weight:700 }
.mine > :not(.up,.down) { color:var(--wine) }
.mine > :first-child { box-shadow:inset 4px 0 var(--gold-edge) }
.mine > :last-child { border-right:2px solid var(--gold-edge) }
tbody tr:not(.mine,[class*=in-q]):hover > * { background:var(--shade,#fafafb) }
tr[class*=in-q]:not(.mine):hover > * { background:color-mix(in srgb,var(--shade),var(--deep) 45%) }
@media(max-width:600px) {
  .single .fund { white-space:normal; min-width:170px }
  .rank { width:64px }
}
</style>
