<script setup>
import Icon from './Icon.vue'
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import { api, formatDate, queryString } from '../api.js'
import TableExport from './TableExport.vue'
import { historyIndex } from '../chartHistory.js'
import { auditReturn } from '../returnAudit.js'
import { thresholdBasis, thresholdValues } from '../insights.js'
import { PRESETS } from '../anchorSelection.js'

const props=defineProps({peerId:Number,bootstrap:Object,mode:{type:String,default:'anchor'}})
const daily=props.mode==='daily'
const rolling=props.mode==='rolling'||daily
const presets=PRESETS
const metrics=[
  ['annualised_return_pct','Net return · annualised'],['period_return_pct','Net return · actual period'],
  ['estimated_gross_return_pct','Gross return · annualised'],['estimated_gross_period_return_pct','Gross return · actual period'],
  ['average_ter_pct','Average TER'],['rank','Net rank'],['gross_rank','Gross rank'],
  ...['q1','median','q3','q4'].map(q=>[`gap_to_${q}_pp`,`Net gap to ${q==='median'?'Q2':q.toUpperCase()}`]),
  ...['q1','median','q3','q4'].map(q=>[`gross_gap_to_${q}_pp`,`Gross gap to ${q==='median'?'Q2':q.toUpperCase()}`]),
]
const end=ref(props.bootstrap.latest_nav_date||props.bootstrap.settings.end)
function shift(day,n){const d=new Date(`${day}T00:00:00Z`);d.setUTCDate(d.getUTCDate()+n);return d.toISOString().slice(0,10)}
const start=ref(shift(end.value,rolling?-89:-29)),anchor=ref('FYTD'),custom=ref(''),saved=ref([]),metric=ref(rolling?'period_return_pct':'annualised_return_pct'),fromAnchor=ref(!rolling),membership=ref('selected'),membershipDate=ref(props.bootstrap.today),rollingPeriod=ref(daily?'1D':'1Y'),rollingDays=ref(30)
const result=ref(null),selected=ref([]),busy=ref(false),error=ref(''),dirty=ref(false),progress=ref(''),fullStart=ref(''),chartScale=ref('zero')
const hoverIndex=ref(null)
const validation=ref(null)
const references=ref([])
const colors=['#a5142a','#e35560','#75294e','#c16a38','#b73963','#8c523d','#cf7d87','#7d2332','#d34829','#9c537d','#b45d50','#ce8c50']
const activeFunds=computed(()=>(result.value?.funds||[]).filter(f=>selected.value.includes(f.id)))
const records=computed(()=>result.value?.days.map(d=>({...d,byId:Object.fromEntries(d.funds.map(f=>[f.fund_id,f]))}))||[])
const oneYear=computed(()=>rolling&&result.value?.rolling_period==='1Y')
const availableMetrics=computed(()=>oneYear.value?metrics.filter(m=>!['annualised_return_pct','estimated_gross_return_pct'].includes(m[0])).map(m=>m[0]==='period_return_pct'?[m[0],'Net return · 1Y (not annualised)']:m[0]==='estimated_gross_period_return_pct'?[m[0],'Gross return · 1Y (not annualised)']:m):metrics)
const selectedMetric=computed(()=>availableMetrics.value.find(m=>m[0]===metric.value)?.[1]||'')
const referenceSource=computed(()=>thresholdBasis(metric.value,oneYear.value))
const referenceSeries=computed(()=>referenceSource.value?references.value.map(key=>({key,values:thresholdValues(records.value,referenceSource.value,key)})):[])
const points=computed(()=>activeFunds.value.flatMap(f=>records.value.map((d,i)=>({fund:f.id,i,value:d.byId[f.id]?.[metric.value]}))).filter(p=>p.value!=null&&Number.isFinite(p.value)))
const bounds=computed(()=>{const values=[...points.value.map(p=>p.value),...referenceSeries.value.flatMap(s=>s.values.filter(v=>v!=null&&Number.isFinite(v)))];if(!values.length)return null;let min=values.reduce((a,b)=>Math.min(a,b),Infinity),max=values.reduce((a,b)=>Math.max(a,b),-Infinity);if(chartScale.value==='zero'&&!metric.value.endsWith('rank')){min=Math.min(0,min);max=Math.max(0,max)}if(min===max){if(metric.value.endsWith('rank')){min=Math.max(1,min-1);max=min+2}else{min-=1;max+=1}}return {min,max}})
const noMemberDays=computed(()=>records.value.filter(day=>!day.funds.length).length)
const missingBands=computed(()=>{const days=records.value,bands=[];let first=null;for(let i=0;i<=days.length;i++){const empty=i<days.length&&!days[i].funds.length;if(empty&&first===null)first=i;if(!empty&&first!==null){const step=760/Math.max(1,days.length-1),left=Math.max(20,20+(first-.5)*step),right=Math.min(780,20+(i-.5)*step);bands.push({left,width:Math.max(0,right-left)});first=null}}return bands})
const midpointDate=computed(()=>records.value[Math.floor((records.value.length-1)/2)]?.date)
const audit=computed(()=>{
  if(!validation.value)return null
  const day=records.value.find(d=>d.date===validation.value.date),fund=activeFunds.value.find(f=>f.id===validation.value.fundId)
  if(!day||!fund)return null
  const record=day.byId[fund.id]
  return {day,fund,record,check:auditReturn(record,{periodOnly:oneYear.value})}
})
const inspected=computed(()=>hoverIndex.value===null?null:records.value[hoverIndex.value]||null)
const inspectedX=computed(()=>20+(hoverIndex.value??0)/Math.max(1,records.value.length-1)*760)
function position(value,index){const b=bounds.value;let ratio=(value-b.min)/(b.max-b.min);if(metric.value.endsWith('rank'))ratio=1-ratio;return `${20+index/Math.max(1,records.value.length-1)*760},${180-ratio*160}`}
function paths(fund){const paths=[];let path=[];records.value.forEach((d,i)=>{const v=d.byId[fund.id]?.[metric.value];if(v==null||!Number.isFinite(v)){if(path.length)paths.push(path.join(' '));path=[]}else path.push(position(v,i))});if(path.length)paths.push(path.join(' '));return paths}
function referencePaths(series){const paths=[];let path=[];series.values.forEach((v,i)=>{if(v==null||!Number.isFinite(v)){if(path.length)paths.push(path.join(' '));path=[]}else path.push(position(v,i))});if(path.length)paths.push(path.join(' '));return paths}
function color(id){return colors[(result.value?.funds.findIndex(f=>f.id===id)||0)%colors.length]}
function shown(v){if(v==null)return '—';if(metric.value.endsWith('rank'))return String(v);return `${Math.abs(v)<0.005?'0.00':v.toFixed(2)}${metric.value.includes('gap_')?' pp':'%'}`}
function detail(r){if(!r)return 'Fund was not an active peer on this date.';return [rolling&&r.requested_start_date?`Requested start: ${r.requested_start_date}.`:'',`NAV dates: ${r.start_nav_date||'unavailable'} → ${r.end_nav_date||'unavailable'}.`,r.unavailable_reason,r.ter_unavailable_reason,...r.ter_warnings].filter(Boolean).join(' ')}
function heat(r){const v=r?.[metric.value];if(v==null)return 'empty';if(metric.value.includes('gap_'))return Math.abs(v)<0.005?'neutral':v>0?'good':'poor';return 'neutral'}
function inspectPointer(event){const rect=event.currentTarget.getBoundingClientRect();hoverIndex.value=historyIndex(event.clientX,rect.left,rect.width,records.value.length)}
function inspectKey(event){let index=hoverIndex.value??records.value.length-1;if(event.key==='ArrowLeft')index--;else if(event.key==='ArrowRight')index++;else if(event.key==='Home')index=0;else if(event.key==='End')index=records.value.length-1;else return;event.preventDefault();hoverIndex.value=Math.max(0,Math.min(records.value.length-1,index))}
function cutoffInfo(day,record){
  const match=/^(gross_)?gap_to_(q1|median|q3|q4)_pp$/.exec(metric.value)
  if(!match||!record)return null
  const thresholds=match[1]?day.gross_thresholds:day.net_thresholds,key=match[2]
  const value=match[1]?(oneYear.value?record.estimated_gross_period_return_pct:record.estimated_gross_return_pct):(oneYear.value?record.period_return_pct:record.annualised_return_pct)
  const cutoff=thresholds?.[key],rank=thresholds?.cutoff_ranks?.[key]
  if(value==null||cutoff==null||rank==null)return null
  return `${value.toFixed(2)}% − ${key==='median'?'Q2':key.toUpperCase()} rank ${rank} (${cutoff.toFixed(2)}%)`
}
function hoverValue(record){return shown(record?.[metric.value])}
function useFixedMembership(){membership.value='selected';run(false)}
async function inspectReturn(day,fund){validation.value=validation.value?.date===day.date&&validation.value?.fundId===fund.id?null:{date:day.date,fundId:fund.id};if(validation.value){await nextTick();document.getElementById('rolling-return-audit')?.scrollIntoView({block:'nearest'})}}
function precise(value){return value==null||!Number.isFinite(value)?'—':`${value.toFixed(6)}%`}
watch([metric,selected,result],()=>{hoverIndex.value=null;validation.value=null})
watch([start,end,anchor,custom,fromAnchor,membership,membershipDate,rollingPeriod,rollingDays],()=>{if(result.value)dirty.value=true})
watch([anchor,end,custom],()=>{fullStart.value=''})
async function run(initial=false){
  error.value='';busy.value=true
  try{
    let anchorDate
    if(!rolling){
      if(anchor.value==='CUSTOM')anchorDate=custom.value
      else if(anchor.value.startsWith('saved:'))anchorDate=saved.value.find(a=>a.id===Number(anchor.value.slice(6)))?.anchor_date
      else anchorDate=(await api(`/returns/anchors?${queryString({end_date:end.value,periods:anchor.value})}`))[0].anchor_date
      if(!anchorDate)throw new Error('Choose an anchor date.')
      fullStart.value=shift(anchorDate,1)
    }
    if(membership.value==='selected'&&!membershipDate.value)throw new Error('Choose a peer membership date.')
    if(rolling&&rollingPeriod.value==='CUSTOM'&&(!Number.isInteger(Number(rollingDays.value))||Number(rollingDays.value)<1||Number(rollingDays.value)>36500))throw new Error('Custom period must be between 1 and 36,500 days.')
    const from=!rolling&&fromAnchor.value?fullStart.value:start.value, to=end.value
    if(from>to)throw new Error('History start must be on or before the end date.')
    if(!rolling&&!fromAnchor.value&&from<=anchorDate)throw new Error('The first history date must be after the anchor date.')
    const total=Math.round((Date.parse(`${to}T00:00:00Z`)-Date.parse(`${from}T00:00:00Z`))/86400000)+1
    if(!Number.isFinite(total)||total>10000)throw new Error('Choose a history range of at most 10,000 calendar days.')
    let current=from,combined=null,done=0;const fundMap=new Map()
    while(current<=to){
      const chunkEnd=shift(current,89)<to?shift(current,89):to
      progress.value=`Calculating ${done} of ${total} days…`
      const path=rolling?'rolling-returns':'returns-history'
      const part=await api(`/peers/${props.peerId}/${path}?${queryString({anchor_date:rolling?'':anchorDate,period:rolling?rollingPeriod.value:'',days:rolling&&rollingPeriod.value==='CUSTOM'?rollingDays.value:'',start_date:current,end_date:chunkEnd,membership_as_of:membership.value==='selected'?(rolling?membershipDate.value:to):''})}`)
      if(!combined)combined={...part,days:[]}
      combined.days.push(...part.days);part.funds.forEach(f=>fundMap.set(f.id,f))
      done+=part.days.length;progress.value=`Calculated ${done} of ${total} days…`;current=shift(chunkEnd,1)
    }
    combined.start_date=from;combined.end_date=to;combined.funds=[...fundMap.values()]
    const prior=selected.value.filter(id=>fundMap.has(id))
    if(rolling&&(!result.value||(result.value.rolling_period==='1Y')!==(combined.rolling_period==='1Y'))&&!(daily&&!result.value)){
      const map=combined.rolling_period==='1Y'?{annualised_return_pct:'period_return_pct',estimated_gross_return_pct:'estimated_gross_period_return_pct'}:{period_return_pct:'annualised_return_pct',estimated_gross_period_return_pct:'estimated_gross_return_pct'}
      metric.value=map[metric.value]||metric.value
    }
    result.value=combined
    const own=combined.funds.find(f=>f.name.toLowerCase().includes('aditya birla'));selected.value=prior.length?prior:[...new Set([own?.id,...combined.funds.map(f=>f.id)].filter(Boolean))].slice(0,4);dirty.value=false
  }catch(e){error.value=e.message}finally{busy.value=false;progress.value=''}
}
onMounted(async()=>{try{saved.value=await api('/anchor-dates');await run(true)}catch(e){error.value=e.message}})
</script>
<template>
  <section class="history-panel" aria-label="Daily returns history" data-csv-scope>
    <div class="history-intro"><div><h2>Choose your analysis</h2><p>{{ daily?'See each day’s change between the latest two published NAVs.':rolling?'Pick a rolling period and end-date range, then select a metric and funds.':'Pick a fixed start date and date range, then select a metric and funds below.' }}</p></div><a v-if="!rolling" href="#anchors">Manage anchor dates<Icon class="next-icon" name="arrow" :size="16" /></a></div>
    <form @submit.prevent="run(false)"><fieldset class="history-controls" :disabled="busy">
      <label v-if="rolling&&!daily">Rolling period<select v-model="rollingPeriod" aria-label="Rolling period"><option v-for="p in ['1D','1W','2W','1M','2M','3M','6M','1Y','3Y','5Y']" :key="p" :value="p">{{ p }}</option><option value="CUSTOM">Custom days</option></select></label>
      <label v-if="rolling&&rollingPeriod==='CUSTOM'">Number of days<input v-model.number="rollingDays" type="number" min="1" max="36500" required /></label>
      <label v-if="!rolling">Start date<select v-model="anchor" aria-label="Start date"><option v-for="p in presets" :key="p" :value="p">{{ p }}</option><option v-for="a in saved" :key="a.id" :value="`saved:${a.id}`">{{ a.name }} · {{ formatDate(a.anchor_date) }}</option><option value="CUSTOM">Custom date</option></select></label>
      <label v-if="!rolling&&anchor==='CUSTOM'">Anchor date<input v-model="custom" type="date" required /></label>
      <label>History from<input :value="!rolling&&fromAnchor?fullStart:start" @input="start=$event.target.value" type="date" :disabled="!rolling&&fromAnchor" :required="rolling||!fromAnchor" /></label><label>History to<input v-model="end" type="date" required /></label>
      <label>Peer membership<select v-model="membership"><option value="selected">{{ rolling?'Use members at chosen date':'Members at history end · use for all dates' }}</option><option value="historical">Members active on each date</option></select></label>
      <label v-if="rolling&&membership==='selected'">Membership date<input v-model="membershipDate" type="date" required /></label>
      <button class="sheet-primary" :disabled="busy">{{ busy?'Calculating…':'Show history' }}</button>
    </fieldset><label v-if="!rolling" class="history-from-anchor"><input v-model="fromAnchor" type="checkbox" :disabled="busy" /> Show all dates from the start date</label></form>
    <p class="history-hint">{{ daily?'Weekends and holidays repeat the latest available NAV change; no new NAV is invented.':rolling?'Each day uses its own rolling start date.':'Standard start dates are fixed using the history end date.' }} Results are loaded in batches; long histories take longer.</p>
    <div v-if="error" class="sheet-error" role="alert">{{ error }} <span v-if="error.includes('404')">Restart the local NAV server to load the latest application.</span></div>
    <p v-if="busy" class="history-hint" role="status">{{ progress||'Preparing history…' }}</p>
    <template v-if="result">
      <div class="history-result-head"><div><strong>{{ daily?'Daily NAV change (1D)':rolling?`Rolling ${result.rolling_period==='CUSTOM'?`${result.rolling_days} days`:result.rolling_period}`:`Start date: ${formatDate(result.anchor_date)}` }}</strong><span> · {{ formatDate(result.start_date) }} – {{ formatDate(result.end_date) }} · {{ result.days.length }} days</span><small class="history-cohort">{{ result.membership_as_of?`Peer members as of ${formatDate(result.membership_as_of)}, applied to all dates`:'Peer membership active on each date' }}</small><span v-if="dirty" class="sheet-dirty"> · Run again after changes</span></div><label>Metric<select v-model="metric" aria-label="History metric"><option v-for="m in availableMetrics" :key="m[0]" :value="m[0]">{{ m[1] }}</option></select></label><TableExport :filename="`${daily?'daily-returns':rolling?'rolling-returns':'returns-history'}-${metric}.csv`" scoped /></div>
      <div v-if="noMemberDays" class="history-gap-notice"><span>No peer members were active on {{ noMemberDays }} of {{ records.length }} dates. Shaded areas have no comparison.</span><button v-if="rolling&&!result.membership_as_of" type="button" :disabled="busy" @click="useFixedMembership">Use members as of {{ formatDate(membershipDate) }}<Icon class="next-icon" name="arrow" :size="16" /></button></div>
      <div v-if="result.funds.length" class="history-fund-heading"><strong>Funds on graph</strong><span>{{ selected.length }} selected</span><button type="button" @click="selected=result.funds.map(f=>f.id)">Select all</button><button type="button" @click="selected=[]">Clear</button></div>
      <div v-if="result.funds.length" class="history-funds" aria-label="Funds to display"><label v-for="fund in result.funds" :key="fund.id"><input v-model="selected" type="checkbox" :value="fund.id" /><span :style="{background:color(fund.id)}"></span>{{ fund.name }}</label></div>
      <div class="reference-picker"><strong>Quartile reference lines</strong><template v-if="referenceSource"><label><input v-model="references" type="checkbox" value="q1" /> Q1</label><label><input v-model="references" type="checkbox" value="median" /> Q2 cutoff</label><small>Calculated from all eligible peer funds.</small></template><small v-else>Available for {{ oneYear?'1Y period':'annualised' }} net or gross returns.</small></div>
      <section v-if="bounds&&activeFunds.length" class="history-chart" :aria-label="`${selectedMetric} over time for selected funds`">
        <div class="history-chart-header"><div class="history-chart-label">{{ selectedMetric }} <span v-if="metric.endsWith('rank')">· rank 1 is highest</span></div><label v-if="!metric.endsWith('rank')">Vertical scale <select v-model="chartScale" aria-label="Chart vertical scale"><option value="zero">Include zero</option><option value="auto">Fit data</option></select></label></div>
        <div class="history-plot"><div class="history-y-axis"><span>{{ shown(metric.endsWith('rank')?bounds.min:bounds.max) }}</span><span>{{ shown((bounds.min+bounds.max)/2) }}</span><span>{{ shown(metric.endsWith('rank')?bounds.max:bounds.min) }}</span></div>
          <svg viewBox="0 0 800 200" preserveAspectRatio="none" tabindex="0" role="slider" aria-label="Inspect chart by date" :aria-valuemin="0" :aria-valuemax="Math.max(0,records.length-1)" :aria-valuenow="hoverIndex??0" :aria-valuetext="inspected?formatDate(inspected.date):'Use arrow keys to inspect dates'" @pointermove="inspectPointer" @pointerdown="inspectPointer" @pointerleave="e=>{if(e.pointerType==='mouse')hoverIndex=null}" @keydown="inspectKey" @blur="hoverIndex=null">
            <rect v-for="(band,i) in missingBands" :key="`gap-${i}`" :x="band.left" y="20" :width="band.width" height="160" class="history-gap-band"/><line x1="20" y1="20" x2="780" y2="20"/><line x1="20" y1="100" x2="780" y2="100"/><line x1="20" y1="180" x2="780" y2="180"/>
            <template v-for="series in referenceSeries" :key="series.key"><template v-for="(path,i) in referencePaths(series)" :key="i"><polyline v-if="path.includes(' ')" :points="path" :class="['reference-line',series.key]"/><circle v-else :cx="path.split(',')[0]" :cy="path.split(',')[1]" r="3" :class="['reference-point',series.key]"/></template></template>
            <template v-for="fund in activeFunds" :key="fund.id"><template v-for="(path,i) in paths(fund)" :key="i"><polyline v-if="path.includes(' ')" :points="path" :stroke="color(fund.id)"/><circle v-else :cx="path.split(',')[0]" :cy="path.split(',')[1]" r="3" :fill="color(fund.id)"/></template></template>
            <template v-if="inspected"><line class="history-crosshair" :x1="inspectedX" y1="20" :x2="inspectedX" y2="180"/><template v-for="fund in activeFunds" :key="`point-${fund.id}`"><circle v-if="inspected.byId[fund.id]?.[metric]!=null" :cx="inspectedX" :cy="position(inspected.byId[fund.id][metric],hoverIndex).split(',')[1]" r="4" :fill="color(fund.id)" stroke="white" stroke-width="1.5" vector-effect="non-scaling-stroke"/></template></template>
          </svg>
        </div>
        <div class="history-chart-axis"><span>{{ formatDate(result.start_date) }}</span><span v-if="records.length>2">{{ formatDate(midpointDate) }}</span><span>{{ formatDate(result.end_date) }}</span></div>
        <p class="history-chart-help"><span v-if="referenceSeries.length">Dashed lines: {{ referenceSeries.map(s=>s.key==='q1'?'Q1':'Q2 cutoff').join(' · ') }}. </span>Hover or tap the graph to inspect a date. Keyboard: focus the graph and use arrow keys.</p>
        <div v-if="inspected&&referenceSeries.length" class="reference-values" aria-label="Quartile thresholds on selected date"><span v-for="series in referenceSeries" :key="series.key">{{ series.key==='q1'?'Q1':'Q2 cutoff' }}: {{ shown(series.values[hoverIndex]) }}</span></div>
        <div v-if="inspected" class="history-tooltip"><strong>{{ formatDate(inspected.date) }}</strong><span class="history-tooltip-metric">{{ selectedMetric }}<template v-if="rolling&&inspected.requested_start_date"> · requested start {{ formatDate(inspected.requested_start_date) }}</template></span><div v-for="fund in activeFunds" :key="fund.id" class="history-tooltip-row"><span class="history-tooltip-dot" :style="{background:color(fund.id)}"></span><div><span>{{ fund.name }}</span><small v-if="cutoffInfo(inspected,inspected.byId[fund.id])">{{ cutoffInfo(inspected,inspected.byId[fund.id]) }}</small><small v-if="inspected.byId[fund.id]?.end_nav_date">NAV {{ formatDate(inspected.byId[fund.id].start_nav_date) }} ({{ inspected.byId[fund.id].start_nav_value??'—' }}) → {{ formatDate(inspected.byId[fund.id].end_nav_date) }} ({{ inspected.byId[fund.id].end_nav_value??'—' }})</small><small v-else>{{ inspected.byId[fund.id]?.unavailable_reason||'No active membership on this date' }}</small></div><b>{{ hoverValue(inspected.byId[fund.id]) }}</b></div><small v-if="metric.includes('gap_')">Distances use unrounded {{ oneYear?'1Y period':'annualised' }} returns at the cutoff rank.</small></div>
      </section>
      <p v-else class="history-hint">No values available for the selected funds and metric.</p>
      <p v-if="rolling" class="history-audit-hint">Select a value in the table to check its NAV dates and calculation.</p>
      <div class="history-table-wrap" role="region" aria-label="Daily metric table" tabindex="0"><table class="history-table"><thead><tr><th scope="col">Date</th><th v-if="rolling" scope="col">Requested start</th><th v-for="fund in activeFunds" :key="fund.id" scope="col">{{ fund.name }}</th></tr></thead><tbody><template v-for="day in records" :key="day.date"><tr><th scope="row">{{ formatDate(day.date) }}</th><td v-if="rolling">{{ formatDate(day.requested_start_date) }}</td><td v-for="fund in activeFunds" :key="fund.id" :class="['data-cell',heat(day.byId[fund.id])]" :title="detail(day.byId[fund.id])"><button v-if="rolling" type="button" class="history-value" :aria-label="`Validate ${fund.name} on ${formatDate(day.date)}: ${shown(day.byId[fund.id]?.[metric])}`" :aria-expanded="validation?.date===day.date&&validation?.fundId===fund.id" @click="inspectReturn(day,fund)">{{ shown(day.byId[fund.id]?.[metric]) }}</button><template v-else>{{ shown(day.byId[fund.id]?.[metric]) }}</template></td></tr>
        <tr v-if="rolling&&audit&&audit.day.date===day.date" class="history-audit-row" data-csv-ignore><td :colspan="activeFunds.length+2"><section id="rolling-return-audit" class="history-audit" aria-label="Return calculation validation"><div class="history-audit-head"><div><strong>{{ audit.fund.name }}</strong><span> {{ selectedMetric }}: {{ shown(audit.record?.[metric]) }}</span></div><button type="button" class="sheet-link" @click="validation=null">Close</button></div>
          <div class="history-audit-dates"><span><b>Requested window</b> {{ formatDate(audit.day.requested_start_date) }} → {{ formatDate(audit.day.date) }}</span><span><b>Actual NAV window</b> {{ formatDate(audit.record?.start_nav_date) }} → {{ formatDate(audit.record?.end_nav_date) }}</span></div>
          <template v-if="audit.check.status!=='unavailable'"><p><b>Start NAV:</b> {{ audit.record.start_nav_value }} <b>End NAV:</b> {{ audit.record.end_nav_value }} <b>Actual days:</b> {{ audit.check.elapsed }}</p><p><b>Net period return:</b> ({{ audit.record.end_nav_value }} ÷ {{ audit.record.start_nav_value }} − 1) × 100 = {{ precise(audit.check.period) }}</p><p v-if="!oneYear"><b>Net annualised return:</b> {{ precise(audit.check.period) }} × 365 ÷ {{ audit.check.elapsed }} = {{ precise(audit.check.annualised) }}</p><p :class="['history-audit-status',audit.check.status]">{{ audit.check.status==='matched'?'NAV calculation matches the returned result.':'NAV calculation does not match the returned result.' }}</p>
          <template v-if="audit.check.grossStatus!=='unavailable'"><p><b>Average annual TER:</b> {{ precise(audit.record.average_ter_pct) }}</p><p v-if="!oneYear"><b>Estimated gross annualised:</b> {{ precise(audit.check.annualised) }} + {{ precise(audit.record.average_ter_pct) }} = {{ precise(audit.check.grossAnnual) }}</p><p><b>Estimated gross period:</b> {{ precise(audit.check.period) }} + {{ precise(audit.record.average_ter_pct) }} × {{ audit.check.elapsed }} ÷ 365 = {{ precise(audit.check.grossPeriod) }}</p><p :class="['history-audit-status',audit.check.grossStatus]">{{ audit.check.grossStatus==='matched'?'TER-adjusted arithmetic matches the returned result.':'TER-adjusted arithmetic does not match the returned result.' }}</p></template><p v-else><b>Gross return unavailable:</b> {{ audit.record.ter_unavailable_reason||'The required TER calculation is not available.' }}</p>
          <p v-if="cutoffInfo(audit.day,audit.record)"><b>Selected quartile gap:</b> {{ cutoffInfo(audit.day,audit.record) }} = {{ shown(audit.record?.[metric]) }}</p><p v-for="warning in audit.record.ter_warnings" :key="warning" class="history-audit-warning">{{ warning }}</p><p class="history-audit-note">This checks the arithmetic using the saved NAV values and calculated average TER. Values above are rounded for display.</p></template>
          <p v-else class="history-audit-warning">{{ audit.check.reason||'The calculation is unavailable for this date.' }}</p>
        </section></td></tr></template></tbody></table></div>
      <p class="history-hint">The selected membership rule determines the peer set. Each date uses the latest NAV on or before that date within seven days. <template v-if="rolling">The start date also moves each day, so a rolling return can change on a day with no new end NAV. For 1Y, returns and quartile gaps use the actual period without annualisation; gross return adds TER prorated over the actual NAV days. Other periods use simple annualisation for rankings and quartile gaps.</template> Actual NAV dates and data gaps are available on hover. Gross results need TER coverage. <template v-if="!rolling">Quartile gaps use annualised returns.</template> Missing data is shown as —. Historical results are recalculated from current data.</p>
    </template>
  </section>
</template>
