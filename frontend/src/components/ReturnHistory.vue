<script setup>
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { api, formatDate, queryString } from '../api.js'
import { PRESETS } from '../anchorSelection.js'
import { downloadRows } from '../csv.js'
import { auditReturn } from '../returnAudit.js'
import { ownFundGaps, shortNames, thresholdBasis, thresholdValues } from '../insights.js'
import { sortFunds } from '../sorting.js'
import { useMenus } from '../menus.js'
import HistoryChart from './HistoryChart.vue'
import Modal from './Modal.vue'

const props=defineProps({peerId:Number,bootstrap:Object})
const emit=defineEmits(['managePeer'])
const today=props.bootstrap.today,latest=computed(()=>props.bootstrap.latest_nav_date||props.bootstrap.settings.end)
function shift(day,n){const d=new Date(`${day}T00:00:00Z`);d.setUTCDate(d.getUTCDate()+n);return d.toISOString().slice(0,10)}
const days=(from,to)=>Math.round((Date.parse(`${to}T00:00:00Z`)-Date.parse(`${from}T00:00:00Z`))/86400000)+1
const validDate=date=>/^(19|20)\d\d-/.test(date||'')

const root=ref(null)
useMenus(root)
const mode=ref('rolling'),basis=ref('gross')
const period=ref('1Y'),customDays=ref(30)
const start=ref('FYTD'),customStart=ref(''),saved=ref([])
const movingRange=ref('90'),sinceRange=ref('all'),from=ref(''),to=ref('')
const range=computed({get:()=>mode.value==='since'?sinceRange.value:movingRange.value,set:v=>{if(mode.value==='since')sinceRange.value=v;else movingRange.value=v}})
const ranges=[['30','Last 30 days'],['90','Last 90 days'],['182','Last 6 months'],['365','Last year'],['1095','Last 3 years'],['1825','Last 5 years']]
const membership=ref('today'),membershipDate=ref(today)
const result=ref(null),busy=ref(false),error=ref(''),progress=ref('')
const selected=ref([]),lines=ref(['q1']),zero=ref(false),focus=ref(null),amcs=ref({}),tableOpen=ref(false),inspection=ref(null)

const oneYear=computed(()=>result.value?.rolling_period==='1Y')
const daily=computed(()=>result.value?.mode==='daily')
// Annualising a few days gives very large numbers, so only Rolling opens on the annualised return.
const measureOf=ref({daily:'period',since:'period',rolling:'annual'})
const view=computed(()=>result.value?.mode||'rolling')
const measures=computed(()=>[
  ...(oneYear.value?[['annual','1-year return']]:daily.value?[['period','Daily change'],['annual','Annualised daily change']]:[['annual','Annualised return'],['period','Actual period return']]),
  ['rank','Rank'],...[['q1',1],['median',2],['q3',3],['q4',4]].map(([key,n])=>[key,`Gap to Q${n}${daily.value?' (annualised)':''}`]),['ter','Average TER']])
const measure=computed({
  get:()=>{const m=measureOf.value[view.value];return oneYear.value&&m==='period'?'annual':m},
  set:v=>{measureOf.value[view.value]=v},
})
const kind=computed(()=>measure.value==='rank'?'rank':/^(q\d|median)$/.test(measure.value)?'gap':'percent')
const field=computed(()=>{
  const gross=basis.value==='gross',m=measure.value
  if(m==='annual'&&!oneYear.value)return gross?'estimated_gross_return_pct':'annualised_return_pct'
  if(m==='annual'||m==='period')return gross?'estimated_gross_period_return_pct':'period_return_pct'
  if(m==='rank')return gross?'gross_rank':'rank'
  if(m==='ter')return 'average_ter_pct'
  return `${gross?'gross_':''}gap_to_${m}_pp`
})
const measureName=computed(()=>measures.value.find(m=>m[0]===measure.value)?.[1]||'')
function shown(v,k=kind.value){
  if(v==null||!Number.isFinite(v))return '—'
  if(k==='rank')return String(v)
  const n=Math.abs(v)<0.005?0:v
  return `${k==='gap'&&n>0?'+':''}${n.toFixed(2)}${k==='gap'?'':'%'}`
}
const tone=v=>v==null||Math.abs(v)<0.005?'':v>0?'up':'down'

const records=computed(()=>(result.value?.days||[]).map(d=>({...d,byId:Object.fromEntries(d.funds.map(f=>[f.fund_id,f]))})))
const dates=computed(()=>records.value.map(d=>d.date))
const last=computed(()=>records.value.at(-1))
const isOwn=fund=>fund.name.toLowerCase().includes('aditya birla')
const names=computed(()=>shortNames(result.value?.funds||[],amcs.value))
const latestValue=fund=>last.value?.byId[fund.id]?.[field.value]
const funds=computed(()=>sortFunds(sortFunds(result.value?.funds||[],f=>f.name),latestValue,kind.value==='rank'||measure.value==='ter'?'asc':'desc'))
const shownFunds=computed(()=>funds.value.filter(f=>selected.value.includes(f.id)))

// A fund keeps its colour while it is on the chart. Your fund is always wine.
// Past seven other funds the lines are grey, and pointing at a name picks its line out.
const palette=['#257de0','#f47230','#00b894','#f2a600','#ee7fac','#008a17','#6a4ce2'],spare='#a3abb8',slots=ref({})
watch(selected,ids=>{
  const next={}
  for(const id of ids)if(slots.value[id]!==undefined)next[id]=slots.value[id]
  for(const id of ids)if(next[id]===undefined&&!isOwn(result.value.funds.find(f=>f.id===id))){const free=palette.findIndex((_,i)=>!Object.values(next).includes(i));if(free>=0)next[id]=free}
  slots.value=next
},{flush:'sync'})
const color=fund=>isOwn(fund)?'#870e25':palette[slots.value[fund.id]]||spare
const all=computed({get:()=>selected.value.length===funds.value.length,set:on=>{selected.value=on?funds.value.map(f=>f.id):[]}})

const lineSource=computed(()=>thresholdBasis(field.value,oneYear.value))
const quartiles=[['q1','Q1','6 4'],['median','Q2','2 4'],['q3','Q3','9 3 2 3']]
const cutoffAt=(day,key)=>day?.[lineSource.value]?.[key]
const series=computed(()=>[
  ...shownFunds.value.map(f=>({id:f.id,name:names.value[f.id],color:color(f),own:isOwn(f),values:records.value.map(d=>d.byId[f.id]?.[field.value]??null)})),
  ...(lineSource.value&&shownFunds.value.length?quartiles.filter(([key])=>lines.value.includes(key)).map(([key,label,dash])=>({id:key,name:label,label,color:'#566174',dashed:dash,values:thresholdValues(records.value,lineSource.value,key)})):[]),
])

const own=computed(()=>{const mine=(result.value?.funds||[]).filter(isOwn);return mine.find(f=>last.value?.byId[f.id])||mine[0]})
const ownNow=computed(()=>own.value&&last.value?.byId[own.value.id])
// Daily gaps are annualised, so they would not match the change beside them.
const ownGaps=computed(()=>daily.value?[]:ownFundGaps(ownNow.value,basis.value))
const eligible=computed(()=>last.value?.[basis.value==='gross'?'gross_thresholds':'net_thresholds']?.eligible_funds)
const aboveQ1=computed(()=>{
  const gaps=records.value.map(d=>d.byId[own.value?.id]?.[`${basis.value==='gross'?'gross_':''}gap_to_q1_pp`]).filter(v=>v!=null)
  return gaps.length?{days:gaps.filter(v=>v>=0).length,of:gaps.length}:null
})
const ownReturn=computed(()=>{const gross=basis.value==='gross',r=ownNow.value;return oneYear.value||daily.value?r?.[gross?'estimated_gross_period_return_pct':'period_return_pct']:r?.[gross?'estimated_gross_return_pct':'annualised_return_pct']})
const viewName=computed(()=>{
  const r=result.value
  return !r?'':r.mode==='daily'?'Daily change':r.mode==='rolling'?`Rolling ${r.rolling_period==='CUSTOM'?`${r.rolling_days} days`:r.rolling_period}`:`Since ${formatDate(r.anchor_date)}`
})
const memberNote=computed(()=>{const r=result.value;return !r||r.membership_as_of===today?'':r.membership_as_of?`Peer set as of ${formatDate(r.membership_as_of)}`:'Peer set on each date'})
const emptyDays=computed(()=>records.value.map(d=>!d.funds.length))
const emptyCount=computed(()=>emptyDays.value.filter(Boolean).length)

const tableDays=computed(()=>[...records.value].reverse())
const inspect=computed(()=>{
  if(!inspection.value)return null
  const day=records.value.find(d=>d.date===inspection.value.date),fund=result.value.funds.find(f=>f.id===inspection.value.fundId)
  if(!day||!fund)return null
  const record=day.byId[fund.id]
  return {day,fund,record,check:auditReturn(record,{periodOnly:oneYear.value}),gap:gapWorking(day,record)}
})
const precise=v=>v==null||!Number.isFinite(v)?'—':`${v.toFixed(4)}%`
function gapWorking(day,record){
  if(kind.value!=='gap'||!record)return null
  const gross=basis.value==='gross',t=day[gross?'gross_thresholds':'net_thresholds'],key=measure.value
  const value=record[oneYear.value?(gross?'estimated_gross_period_return_pct':'period_return_pct'):(gross?'estimated_gross_return_pct':'annualised_return_pct')]
  const cut=t?.[key],rank=t?.cutoff_ranks?.[key]
  return value==null||cut==null?null:`${precise(value)} − ${key==='median'?'Q2':key.toUpperCase()} rank ${rank} (${precise(cut)}) = ${shown(record[field.value])} pp`
}
function cellTitle(r){
  if(!r)return 'Not in the peer set on this date.'
  return [`NAV ${formatDate(r.start_nav_date)} → ${formatDate(r.end_nav_date)}.`,r.unavailable_reason,r.ter_unavailable_reason,...(r.ter_warnings||[])].filter(Boolean).join(' ')
}
function exportCsv(){
  const moving=result.value.mode!=='since',cell=v=>`${shown(v)}${kind.value==='gap'&&v!=null?' pp':''}`
  const name={daily:'daily-returns',rolling:'rolling-returns',since:'returns-history'}[result.value.mode]
  downloadRows([['Date',...(moving?['Requested start']:[]),...shownFunds.value.map(f=>f.name)],
    ...records.value.map(d=>[formatDate(d.date),...(moving?[formatDate(d.requested_start_date)]:[]),...shownFunds.value.map(f=>cell(d.byId[f.id]?.[field.value]))])],`${name}-${field.value}.csv`)
}

// Everything that needs a new calculation. The rest only changes what is drawn.
const request=computed(()=>JSON.stringify([props.peerId,latest.value,mode.value,mode.value==='rolling'&&[period.value,period.value==='CUSTOM'&&customDays.value],mode.value==='since'&&[start.value,start.value==='CUSTOM'&&customStart.value],range.value,range.value==='custom'&&[from.value,to.value],membership.value,membership.value==='custom'&&membershipDate.value]))
let runRequest=0,timer,loadedPeer=null
// Results already worked out, so going back to a view is instant. New data clears them.
const done=new Map()
watch(()=>props.bootstrap,()=>{done.clear();clearTimeout(timer);timer=setTimeout(run,300)})
watch(range,value=>{if(value==='custom'&&result.value){from.value=result.value.start_date;to.value=result.value.end_date}},{flush:'sync'})
watch(request,()=>{clearTimeout(timer);timer=setTimeout(run,300)})
async function run(){
  const current=++runRequest,wanted=mode.value,moving=wanted!=='since'
  if(mode.value==='since'&&start.value==='CUSTOM'&&!validDate(customStart.value)||range.value==='custom'&&!(validDate(from.value)&&validDate(to.value))||membership.value==='custom'&&!validDate(membershipDate.value)){busy.value=false;return}
  error.value='';busy.value=true;progress.value=''
  try{
    const code=wanted==='daily'?'1D':period.value
    if(code==='CUSTOM'&&wanted==='rolling'&&(!Number.isInteger(Number(customDays.value))||customDays.value<1||customDays.value>36500))throw new Error('The rolling period must be between 1 and 36,500 days.')
    const end=range.value==='custom'?to.value:latest.value
    let anchor=null
    if(!moving){
      if(start.value==='CUSTOM')anchor=customStart.value
      else if(start.value.startsWith('saved:'))anchor=saved.value.find(a=>a.id===Number(start.value.slice(6)))?.anchor_date
      else anchor=(await api(`/returns/anchors?${queryString({end_date:end,periods:start.value})}`))[0].anchor_date
      if(!anchor)throw new Error('Choose a start date.')
    }
    let first=range.value==='custom'?from.value:range.value==='all'?shift(anchor,1):shift(end,1-Number(range.value))
    if(!moving&&first<=anchor)first=shift(anchor,1)
    if(first>end)throw new Error(moving||range.value==='custom'&&from.value>to.value?'The first date must be on or before the last date.':'The start date must be before the last date shown.')
    const total=days(first,end)
    if(total>10000)throw new Error('Choose at most 10,000 days.')
    const members=membership.value==='today'?today:membership.value==='custom'?membershipDate.value:''
    const key=JSON.stringify([props.peerId,wanted,code,code==='CUSTOM'&&customDays.value,anchor,first,end,members])
    let next=done.get(key)||null;const fundMap=new Map((next?.funds||[]).map(f=>[f.id,f]))
    for(let day=first;!done.has(key)&&day<=end;){
      const stop=shift(day,89)<end?shift(day,89):end
      const query=moving?{period:code,days:code==='CUSTOM'?customDays.value:''}:{anchor_date:anchor}
      const part=await api(`/peers/${props.peerId}/${moving?'rolling-returns':'returns-history'}?${queryString({...query,start_date:day,end_date:stop,membership_as_of:members})}`)
      if(current!==runRequest)return
      if(!next)next={...part,days:[]}
      next.days.push(...part.days);part.funds.forEach(f=>fundMap.set(f.id,f))
      if(total>90)progress.value=`${next.days.length} of ${total} days`
      day=shift(stop,1)
    }
    const newPeer=loadedPeer!==props.peerId
    if(newPeer)amcs.value=Object.fromEntries((await api(`/peers/${props.peerId}?as_of=${today}`)).memberships.map(m=>[m.fund_id,m.amc]))
    if(current!==runRequest)return
    Object.assign(next,{mode:wanted,start_date:first,end_date:end,funds:[...fundMap.values()]})
    done.set(key,next);if(done.size>8)done.delete(done.keys().next().value)
    inspection.value=null;focus.value=null
    const kept=newPeer?[]:selected.value.filter(id=>fundMap.has(id)),none=!newPeer&&result.value&&!selected.value.length
    result.value=next;loadedPeer=props.peerId
    selected.value=kept.length||none?kept:startingFunds()
  }catch(e){if(current===runRequest)error.value=e.message}finally{if(current===runRequest){busy.value=false;progress.value=''}}
}
// Your fund and the three that lead the peer set on the last date.
function startingFunds(){
  const rank=basis.value==='gross'?'gross_rank':'rank',day=last.value
  const leaders=sortFunds(result.value.funds.filter(f=>!isOwn(f)),f=>day?.byId[f.id]?.[rank])
  return [...(own.value?[own.value]:[]),...leaders.slice(0,3)].map(f=>f.id)
}
onMounted(async()=>{try{saved.value=(await api('/anchor-dates')).filter(a=>!a.archived)}catch(e){error.value=e.message}run()})
onUnmounted(()=>{clearTimeout(timer);runRequest++})
</script>

<template>
  <section ref="root" class="returns" aria-label="Returns history" :aria-busy="busy">
    <div class="headline">
      <slot />
      <span v-if="result" class="quiet">{{ result.funds.length }} funds</span>
      <span v-if="memberNote" class="note-pill">{{ memberNote }}</span>
      <div class="tools">
        <div class="switch" role="group" aria-label="Net or gross returns"><button v-for="b in ['net','gross']" :key="b" type="button" :aria-pressed="basis===b" @click="basis=b">{{ b==='net'?'Net':'Gross' }}</button></div>
        <select v-model="range" class="pick" aria-label="Dates to show"><option v-if="mode==='since'" value="all">All days since</option><option v-for="r in ranges" :key="r[0]" :value="r[0]">{{ r[1] }}</option><option value="custom">Choose dates</option></select>
        <template v-if="range==='custom'"><label class="as-of">From<input v-model="from" type="date" /></label><label class="as-of">To<input v-model="to" type="date" /></label></template>
        <details class="menu"><summary>More</summary><div>
          <label class="stack">Funds to compare<select v-model="membership"><option value="today">Today’s peer set</option><option value="historical">Peer set on each date</option><option value="custom">Peer set on another date</option></select></label>
          <label v-if="membership==='custom'" class="stack">Peer set date<input v-model="membershipDate" type="date" /></label>
          <fieldset><legend>Chart</legend><label><input v-model="zero" type="checkbox" :disabled="kind==='rank'" />Start the scale at zero</label></fieldset>
          <div class="menu-actions"><button type="button" :disabled="!shownFunds.length||busy" @click="exportCsv">Export CSV</button><button type="button" @click="emit('managePeer',peerId)">Manage funds</button></div>
        </div></details>
      </div>
    </div>
    <div class="periods">
      <div class="tabs" role="group" aria-label="View"><button v-for="[id,name] in [['rolling','Rolling'],['since','Since a date'],['daily','Daily change']]" :key="id" type="button" :aria-pressed="mode===id" @click="mode=id">{{ name }}</button></div>
      <div class="view-options">
        <template v-if="mode==='rolling'"><label>Period<select v-model="period" class="pick"><option v-for="p in PRESETS.slice(3)" :key="p" :value="p">{{ p }}</option><option value="CUSTOM">Custom</option></select></label><label v-if="period==='CUSTOM'"><input v-model.number="customDays" type="number" min="1" max="36500" aria-label="Rolling period in days" />days</label></template>
        <template v-if="mode==='since'"><label>Since<select v-model="start" class="pick"><option v-for="p in PRESETS" :key="p" :value="p">{{ p }}</option><option v-for="a in saved" :key="a.id" :value="`saved:${a.id}`">{{ a.name }} · {{ formatDate(a.anchor_date) }}</option><option value="CUSTOM">Choose a date</option></select></label><input v-if="start==='CUSTOM'" v-model="customStart" type="date" :max="latest" aria-label="Start date" /></template>
      </div>
    </div>
    <div v-if="error" class="sheet-error" role="alert">{{ error }}<template v-if="result"> The chart still shows the previous result.</template></div>
    <div v-if="busy&&!result" class="comparison-loader" role="status"><span>Calculating returns…</span><i v-for="row in 4" :key="row" aria-hidden="true"></i></div>
    <div v-if="result" class="results" :class="{busy}">
      <section v-if="own" class="own" aria-label="Your fund">
        <div><small>Your fund · {{ viewName }} · {{ formatDate(result.end_date) }}</small><strong>{{ own.name }}</strong><small v-if="ownNow?.unavailable_reason">{{ ownNow.unavailable_reason }}</small></div>
        <div><small>Rank</small><strong>{{ shown(ownNow?.[basis==='gross'?'gross_rank':'rank'],'rank') }} <em v-if="eligible">of {{ eligible }}</em></strong></div>
        <div><small>{{ basis==='gross'?'Gross':'Net' }} {{ oneYear?'return':daily?'change':'annualised' }}</small><strong>{{ shown(ownReturn,'percent') }}</strong></div>
        <div v-for="gap in ownGaps" :key="gap.key"><small>Gap to {{ gap.key.toUpperCase() }}</small><strong :class="tone(gap.value)">{{ shown(gap.value,'gap') }}<em v-if="gap.value!=null"> pp</em></strong></div>
        <div v-if="aboveQ1"><small>At or above Q1</small><strong>{{ aboveQ1.days }} <em>of {{ aboveQ1.of }} days</em></strong></div>
      </section>
      <p v-if="emptyCount" class="data-note">The peer set had no funds on {{ emptyCount }} of {{ records.length }} days. They are shaded on the chart.</p>
      <div class="card">
        <div class="graph">
          <div class="graph-head"><select v-model="measure" class="measure" aria-label="What to show"><option v-for="m in measures" :key="m[0]" :value="m[0]">{{ m[1] }}</option></select><span role="status">{{ busy?`Calculating… ${progress}`:`${daily?'':`${viewName} · `}${formatDate(result.start_date)} to ${formatDate(result.end_date)}` }}</span></div>
          <div class="graph-body"><HistoryChart :dates="dates" :series="series" :kind="kind" :zero="zero" :focus="focus" :shown="shown" :empty="emptyDays" :label="`${measureName}, ${viewName}`" /></div>
        </div>
        <aside aria-label="Funds on the chart">
          <div class="aside-head"><label><input v-model="all" type="checkbox" :indeterminate="selected.length>0&&!all" /><strong>Funds</strong></label><span>{{ formatDate(result.end_date,true) }}</span></div>
          <div class="fund-list" @pointerleave="focus=null"><label v-for="fund in funds" :key="fund.id" :class="{mine:isOwn(fund),off:!selected.includes(fund.id)}" :title="fund.name" @pointerenter="focus=selected.includes(fund.id)?fund.id:null"><input v-model="selected" type="checkbox" :value="fund.id" :style="{accentColor:color(fund)}" /><span>{{ names[fund.id] }}</span><b>{{ shown(latestValue(fund)) }}</b></label></div>
          <div v-if="lineSource" class="quartiles"><label v-for="[key,label,dash] in quartiles" :key="key"><input v-model="lines" type="checkbox" :value="key" /><span>{{ label }}</span><svg width="26" height="4" aria-hidden="true"><line x2="26" y1="2" y2="2" stroke="#566174" stroke-width="2" :stroke-dasharray="dash" /></svg><b>{{ shown(cutoffAt(last,key)) }}</b></label></div>
        </aside>
      </div>
      <details class="daily" :open="tableOpen" @toggle="tableOpen=$event.target.open"><summary>Daily table <span>{{ records.length }} days, newest first</span></summary>
        <div v-if="tableOpen&&shownFunds.length" class="daily-scroll" tabindex="0" role="region" aria-label="Daily table"><table>
          <thead><tr><th scope="col">Date</th><th v-if="result.mode==='rolling'" scope="col">Counted from</th><th v-for="fund in shownFunds" :key="fund.id" scope="col" :title="fund.name" :class="{mine:isOwn(fund)}">{{ names[fund.id] }}</th></tr></thead>
          <tbody><tr v-for="day in tableDays" :key="day.date"><th scope="row">{{ formatDate(day.date) }}</th><td v-if="result.mode==='rolling'" class="from">{{ formatDate(day.requested_start_date) }}</td><td v-for="fund in shownFunds" :key="fund.id" :class="[{mine:isOwn(fund)},kind==='gap'&&tone(day.byId[fund.id]?.[field])]" :title="cellTitle(day.byId[fund.id])"><button type="button" class="cell" :aria-label="`${fund.name}, ${formatDate(day.date)}: ${shown(day.byId[fund.id]?.[field])}`" @click="inspection={date:day.date,fundId:fund.id}">{{ shown(day.byId[fund.id]?.[field]) }}</button></td></tr></tbody>
        </table></div>
        <p v-else-if="tableOpen">Choose a fund to see its values.</p>
      </details>
      <details class="method"><summary>How this is calculated</summary><p>Direct plan, Growth option. Each day uses the latest NAV published in the seven days up to it, so weekends and holidays repeat the last value. Open the daily table and click any number to see its NAV dates and working.</p><p><b>Rolling</b> moves the start date with each day. <b>Since a date</b> keeps one start date. <b>Daily change</b> compares each fund’s last two published NAVs.</p><p>Rolling 1Y shows the actual return over the year, not annualised, and ranks funds on it. Every other view ranks funds on the simple annualised return: period return × 365 ÷ actual NAV days. Estimated gross return adds the calendar-weighted average TER.</p><p>Ranks and the Q1, Q2 and Q3 lines use every fund in the peer set, including those not on the chart. Funds are listed by their value on the last date. Missing data is shown as —.</p></details>
    </div>
    <Modal v-if="inspect" :title="inspect.fund.name" :subtitle="`${viewName} · ${formatDate(inspect.day.date)}`" @close="inspection=null"><div class="comparison-detail">
      <p><b>{{ measureName }}:</b> {{ shown(inspect.record?.[field]) }}{{ kind==='gap'?' pp':'' }}</p>
      <p><b>Requested period:</b> {{ formatDate(inspect.day.requested_start_date) }} → {{ formatDate(inspect.day.date) }}</p>
      <template v-if="inspect.check.status!=='unavailable'">
        <p><b>Actual NAVs:</b> {{ formatDate(inspect.record.start_nav_date) }} ({{ inspect.record.start_nav_value }}) → {{ formatDate(inspect.record.end_nav_date) }} ({{ inspect.record.end_nav_value }}) · {{ inspect.check.elapsed }} days</p>
        <p><b>Net period:</b> (end NAV ÷ start NAV − 1) × 100 = {{ precise(inspect.check.period) }}</p>
        <p v-if="!oneYear"><b>Net annualised:</b> {{ precise(inspect.check.period) }} × 365 ÷ {{ inspect.check.elapsed }} days = {{ precise(inspect.check.annualised) }}</p>
        <template v-if="inspect.check.grossStatus!=='unavailable'"><p><b>Calendar-weighted TER:</b> {{ precise(inspect.record.average_ter_pct) }}</p><p v-if="!oneYear"><b>Estimated gross annualised:</b> {{ precise(inspect.check.annualised) }} + {{ precise(inspect.record.average_ter_pct) }} = {{ precise(inspect.check.grossAnnual) }}</p><p><b>Estimated gross period:</b> {{ precise(inspect.check.period) }} + {{ precise(inspect.record.average_ter_pct) }} × {{ inspect.check.elapsed }} ÷ 365 = {{ precise(inspect.check.grossPeriod) }}</p></template>
        <p v-if="inspect.gap"><b>Quartile gap:</b> {{ inspect.gap }}</p>
        <p v-if="[inspect.check.status,inspect.check.grossStatus].includes('mismatch')" class="detail-warning">This working does not match the calculated result.</p>
      </template>
      <p v-for="warning in [inspect.check.reason,inspect.record?.ter_unavailable_reason,...(inspect.record?.ter_warnings||[])].filter(Boolean)" :key="warning" class="detail-warning">{{ warning }}</p>
      <p class="detail-note">Values are rounded for display.</p>
    </div></Modal>
  </section>
</template>
<style scoped src="./returns.css"></style>
<style scoped>
.top-layout .returns .pick { width:auto; min-height:36px; border-radius:7px; font-size:14px }
.view-options { display:flex; align-items:center; gap:10px; padding-bottom:6px }
.view-options label { display:flex; align-items:center; gap:8px; font-size:14px; color:var(--subtle) }
.top-layout .returns .view-options input { width:auto; min-height:36px; border-radius:7px }
.top-layout .returns .view-options input[type=number] { width:84px }
.results { transition:opacity .15s } .results.busy .graph-body { opacity:.45 }
.card { display:grid; grid-template-columns:minmax(0,1fr) 270px; background:white; border:1px solid var(--line); border-radius:10px }
.graph { display:flex; flex-direction:column; min-width:0; padding:12px 8px 8px 16px }
.graph-head { display:flex; align-items:center; flex-wrap:wrap; gap:4px 14px; margin-bottom:6px; font-size:14px; color:var(--subtle) }
.top-layout .returns .measure { field-sizing:content; width:auto; border:0; background-color:transparent; padding-left:4px; font-size:17px; font-weight:600; color:var(--ink); cursor:pointer }
.top-layout .returns .measure:hover { color:var(--wine) }
.measure option { font-size:15px; font-weight:400 }
.graph-body { flex:1; min-height:clamp(330px,46vh,560px) }
aside { border-left:1px solid var(--line); padding:12px 8px 10px; font-size:14px }
aside label { display:flex; align-items:center; gap:10px; min-height:30px; padding:0 10px; border-radius:6px; cursor:pointer }
aside label > span { min-width:0; overflow:hidden; text-overflow:ellipsis; white-space:nowrap }
aside b { margin-left:auto; font-weight:600; font-variant-numeric:tabular-nums }
aside input { flex:none; margin:0 }
.aside-head { display:flex; justify-content:space-between; align-items:center; padding-right:10px; color:var(--subtle); font-size:13px }
.aside-head strong { font-size:15px; color:var(--ink) }
.fund-list { max-height:460px; overflow-y:auto }
.fund-list label:hover { background:#f5f6f8 }
.fund-list .off :is(span,b) { color:var(--subtle); font-weight:400 }
.fund-list .mine { background:#fff7e6 } .fund-list .mine > span { font-weight:600 }
.quartiles { border-top:1px solid var(--line); margin-top:8px; padding-top:8px }
.quartiles svg { flex:none }
.daily { margin-top:14px; background:white; border:1px solid var(--line); border-radius:10px }
.daily > summary { padding:12px 18px; cursor:pointer; color:var(--wine); font-weight:600; font-size:15px }
.daily > summary span { margin-left:8px; font-weight:400; font-size:14px; color:var(--subtle) }
.daily > p { padding:0 18px 14px; color:var(--subtle) }
.daily-scroll { max-height:520px; overflow:auto; border-top:1px solid var(--line) }
.daily table { width:100%; border-collapse:separate; border-spacing:0; font-variant-numeric:tabular-nums }
.daily :is(td,th) { height:36px; padding:0 18px; text-align:right; border-bottom:1px solid #eef0f2; font-weight:400; font-size:14px; white-space:nowrap; color:var(--ink); background:white }
.daily thead th { position:sticky; top:0; z-index:1; font-size:13px; font-weight:600; color:var(--subtle); border-color:var(--line) }
.daily :is(td,th):first-child { position:sticky; left:0; text-align:left }
.daily thead th:first-child { z-index:2 }
.daily .from { color:var(--subtle) } .daily .mine { background:#fff7e6; font-weight:600 }

.cell { border:0; background:none; font:inherit; color:inherit; padding:5px 8px; margin-right:-8px; border-radius:5px }
.cell:hover { background:#f3e9eb; color:var(--wine) }
@media(max-width:900px) {
  .card { grid-template-columns:minmax(0,1fr) }
  aside { border-left:0; border-top:1px solid var(--line) }
  .graph-body { min-height:300px }
}
@media(max-width:600px) { .periods { flex-wrap:wrap } .tabs { flex-basis:100% } .graph { padding-left:4px } }
</style>
