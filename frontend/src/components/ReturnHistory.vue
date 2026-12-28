<script setup>
import { computed, nextTick, onMounted, onUnmounted, ref, shallowRef, watch } from 'vue'
import { api, formatDate, queryString } from '../api.js'
import { PRESETS } from '../anchorSelection.js'
import { downloadRows } from '../csv.js'
import { code as amfi, day as dateCell, fileName, percent, points, saveExcel } from '../xlsx.js'
import { ANNUALISED, GROSS, auditReturn, overOneYear } from '../returnAudit.js'
import { ownFundGaps, shortNames, thresholdBasis, thresholdValues } from '../insights.js'
import { firstOn, lastOn, clampWindow, zoomWindow } from '../chartHistory.js'
import { gridDays, joinGrids } from '../grid.js'
import { savePicture } from '../picture.js'
import { COMMON, dayParts, headline, onNavDay, quartileOf, returnField, standing, summarise } from '../rolling.js'
import { sortFunds } from '../sorting.js'
import { useMenus } from '../menus.js'
import { useKeys } from '../keys.js'
import HistoryChart from './HistoryChart.vue'
import Icon from './Icon.vue'
import Modal from './Modal.vue'
import PeriodCards from './PeriodCards.vue'
import RangeBar from './RangeBar.vue'
import RollingTable from './RollingTable.vue'
import RollingDownload from './RollingDownload.vue'

const props=defineProps({peerId:Number,bootstrap:Object})
const emit=defineEmits(['managePeer'])
// Five years load at once, so dragging needs nothing new. NAVs start in April 2006.
const YEARS5=1825,EARLIEST='2006-04-01'
const today=props.bootstrap.today,latest=computed(()=>props.bootstrap.latest_nav_date||props.bootstrap.settings.end)
function shift(day,n){const d=new Date(`${day}T00:00:00Z`);d.setUTCDate(d.getUTCDate()+n);return d.toISOString().slice(0,10)}
const days=(from,to)=>Math.round((Date.parse(`${to}T00:00:00Z`)-Date.parse(`${from}T00:00:00Z`))/86400000)+1
const validDate=date=>/^(19|20)\d\d-/.test(date||'')

const root=ref(null)
useMenus(root)
const mode=ref('rolling'),basis=ref('gross')
const period=ref('1Y'),customDays=ref(30)
const start=ref('FYTD'),customStart=ref(''),saved=ref([])
const oldest=ref('') // The earliest day asked for, when five years are not enough.
const membership=ref('today'),membershipDate=ref(today)
const result=shallowRef(null),busy=ref(false),error=ref(''),progress=ref('')
const selected=ref([]),lines=ref(['q1','median']),zero=ref(false),focus=ref(null),amcs=ref({}),tableOpen=ref(false),inspection=ref(null),downloading=ref(false)

const oneYear=computed(()=>result.value?.rolling_period==='1Y')
const daily=computed(()=>result.value?.mode==='daily')
// Annualising a few days gives very large numbers, so only Rolling opens on the annualised return.
const measureOf=ref({daily:'period',since:'period',rolling:'annual'})
const view=computed(()=>result.value?.mode||'rolling')
const measures=computed(()=>[
  ...(oneYear.value?[['annual','1-year return (365 days)'],['period','Actual return']]:daily.value?[['period','Daily change'],['annual','Annualised daily change']]:[['annual','Annualised return'],['period','Actual period return']]),
  ['rank','Rank'],...[['q1',1],['median',2],['q3',3],['q4',4]].map(([key,n])=>[key,`Gap to Q${n}${daily.value?' (annualised)':''}`]),['ter','Average TER']])
const measure=computed({
  get:()=>measureOf.value[view.value],
  set:v=>{measureOf.value[view.value]=v},
})
const kind=computed(()=>measure.value==='rank'?'rank':/^(q\d|median)$/.test(measure.value)?'gap':'percent')
const field=computed(()=>{
  const gross=basis.value==='gross',m=measure.value
  if(m==='annual'||m==='period')return returnField(basis.value,m==='period')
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

const allRecords=computed(()=>(result.value?.days||[]).map(d=>({...d,byId:Object.fromEntries(d.funds.map(f=>[f.fund_id,f]))})))
const allDates=computed(()=>allRecords.value.map(d=>d.date)),lastAt=computed(()=>Math.max(0,allDates.value.length-1))
// Rolling returns come only for days with a NAV, so positions are always found by date.
// The part of the loaded days on the chart. Zooming changes this only, so nothing is calculated again.
const win=ref([0,0]),shownRange=computed(()=>{const n=allRecords.value.length-1;return win.value[1]>n?spanOf(365):win.value})
const records=computed(()=>allRecords.value.slice(shownRange.value[0],shownRange.value[1]+1))
const spans=computed(()=>[...[['3M',91],['6M',182],['1Y',365],['3Y',1096],['5Y',YEARS5]].filter(([,n])=>allDates.value.length&&shift(allDates.value.at(-1),1-n)>allDates.value[0]),['All',1e6]])
const spanOf=n=>{const dates=allDates.value;return dates.length?[n>=1e6?0:Math.min(firstOn(dates,shift(dates.at(-1),1-n)),Math.max(0,dates.length-2)),dates.length-1]:[0,0]}
const setSpan=n=>{win.value=spanOf(n)}
const isSpan=n=>spanOf(n).join()===shownRange.value.join()
// Back undoes the last zoom or move.
const back=ref([]),hover=ref(null),select=ref(null)
function remember(){const now=shownRange.value;if(back.value.at(-1)?.join()!==now.join())back.value=[...back.value.slice(-29),now]}
function show(next){if(next.join()===shownRange.value.join())return;remember();hover.value=null;win.value=next}
function goBack(){const now=shownRange.value.join(),list=[...back.value];let to;do to=list.pop();while(to&&to.join()===now);back.value=list;hover.value=null;if(to)win.value=to}
const zoomTo=([a,b])=>show(clampWindow(shownRange.value[0]+a,shownRange.value[0]+b,lastAt.value))
const scaleBy=(factor,at)=>show(zoomWindow(shownRange.value,factor,at==null?(shownRange.value[0]+shownRange.value[1])/2:shownRange.value[0]+at,lastAt.value))
let grabbed=null
function grab(){remember();grabbed=shownRange.value}
const moveBy=n=>{if(grabbed)win.value=clampWindow(grabbed[0]+n,grabbed[1]+n,lastAt.value)}
const reset=()=>{pinned.value=null;show(spanOf(result.value.mode==='since'?1e6:365))}
const whole=computed(()=>shownRange.value[0]===0&&shownRange.value[1]===lastAt.value)
// A day to measure changes from. It stays when the dates move past it.
const pinned=ref(null),pinAt=computed(()=>{const i=dates.value.indexOf(pinned.value);return i<0?null:i})
const pinRecord=computed(()=>pinned.value?allRecords.value.find(d=>d.date===pinned.value):null)
function pin(at){const day=dates.value[at];pinned.value=pinned.value===day?null:day}
const loadedFrom=computed(()=>result.value?.mode==='rolling'?result.value.start_date:allDates.value[0]),canLoadOlder=computed(()=>result.value&&result.value.mode!=='since'&&loadedFrom.value>EARLIEST)
function loadOlder(){const next=shift(loadedFrom.value,-YEARS5);oldest.value=next<EARLIEST?EARLIEST:next;run()}
let dateTimer
// Date boxes report each part as it is typed, so wait a moment.
function typeDate(side,value){
  clearTimeout(dateTimer)
  dateTimer=setTimeout(()=>{
    if(!validDate(value)||!allDates.value.length)return
    const [a,b]=shownRange.value,end=lastAt.value
    // A last date before the first one moves the whole time frame, and the other way round.
    if(side==='to'){const to=Math.max(1,Math.min(end,lastOn(allDates.value,value)));show([a<to?a:Math.max(0,to-(b-a)),to])}
    else if(value<loadedFrom.value&&canLoadOlder.value){oldest.value=value<EARLIEST?EARLIEST:value;run(oldest.value)}
    else{const from=Math.max(0,Math.min(end-1,firstOn(allDates.value,value)));show([from,b>from?b:Math.min(end,from+b-a)])}
  },600)
}
const ownValues=computed(()=>allRecords.value.map(d=>d.byId[own.value?.id]?.[field.value]??null))
// Best to worst fund on each day, behind your fund.
const spread=computed(()=>kind.value==='rank'?null:records.value.map(d=>{const v=d.funds.map(f=>f[field.value]).filter(Number.isFinite);return v.length>1?[Math.min(...v),Math.max(...v)]:null}))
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

const lineSource=computed(()=>thresholdBasis(field.value))
const quartiles=[['q1','Q1','6 4'],['median','Q2','2 4'],['q3','Q3','9 3 2 3']]
const cutoffAt=(day,key)=>day?.[lineSource.value]?.[key]
const series=computed(()=>[
  ...shownFunds.value.map(f=>({id:f.id,name:names.value[f.id],color:color(f),own:isOwn(f),values:records.value.map(d=>d.byId[f.id]?.[field.value]??null)})),
  ...(lineSource.value&&shownFunds.value.length?quartiles.filter(([key])=>lines.value.includes(key)).map(([key,label,dash])=>({id:key,name:label,label,color:'#566174',dashed:dash,values:thresholdValues(records.value,lineSource.value,key)})):[]),
])

// Each line on the pinned day, to show the change since then.
const pinValues=computed(()=>{
  const d=pinRecord.value
  return d&&Object.fromEntries([...shownFunds.value.map(f=>[f.id,d.byId[f.id]?.[field.value]]),...(lineSource.value?quartiles.map(([key])=>[key,cutoffAt(d,key)]):[]),['under',underValue(d)]])
})

const own=computed(()=>{const mine=(result.value?.funds||[]).filter(isOwn);return mine.find(f=>last.value?.byId[f.id])||mine[0]})
const ownNow=computed(()=>own.value&&last.value?.byId[own.value.id])
// Daily gaps are annualised, so they would not match the change beside them.
const ownGaps=computed(()=>daily.value?[]:ownFundGaps(ownNow.value,basis.value).filter(g=>result.value.mode!=='rolling'||g.key==='q1'))
const eligible=computed(()=>last.value?.[basis.value==='gross'?'gross_thresholds':'net_thresholds']?.eligible_funds)
// Days on which your fund published a NAV. The others repeat the last one.
const ownDays=computed(()=>records.value.filter(d=>onNavDay(d,d.byId[own.value?.id])))
const aboveQ1=computed(()=>{
  const gaps=ownDays.value.map(d=>d.byId[own.value?.id]?.[`${basis.value==='gross'?'gross_':''}gap_to_q1_pp`]).filter(v=>v!=null)
  return gaps.length?{days:gaps.filter(v=>v>=0).length,of:gaps.length}:null
})
const averageRank=computed(()=>{const r=ownDays.value.map(d=>d.byId[own.value?.id]?.[basis.value==='gross'?'gross_rank':'rank']).filter(v=>v!=null);return r.length?(r.reduce((a,b)=>a+b,0)/r.length).toFixed(1):null})
const ownReturn=computed(()=>ownNow.value?.[returnField(basis.value,daily.value)])
const averageReturn=computed(()=>result.value?.mode==='rolling'&&own.value?summarise(records.value,own.value.id,returnField(basis.value,false)):null)
const sentence=computed(()=>own.value&&!daily.value?headline(allRecords.value,shownRange.value[1],own.value.id,basis.value,formatDate):'')
// The graph below: your fund's rank, or its gap to a quartile or to one fund, on the same dates.
const under=ref('rank'),versus=ref(null),underOpen=ref(true)
const others=computed(()=>funds.value.filter(f=>f.id!==own.value?.id)),rival=computed(()=>others.value.find(f=>f.id===versus.value)||others.value[0])
const underRank=computed(()=>under.value==='rank'),underOptions=[['rank','Rank'],['q1','Gap to Q1'],['median','Gap to Q2'],['fund','Gap to a fund']]
const underName=computed(()=>underRank.value?'Rank':under.value==='fund'?`Gap to ${names.value[rival.value?.id]||''}`:underOptions.find(o=>o[0]===under.value)[1])
function underValue(day){
  const mine=day?.byId[own.value?.id],prefix=basis.value==='gross'?'gross_':''
  if(!mine)return null
  if(underRank.value)return mine[`${prefix}rank`]
  if(under.value!=='fund')return mine[`${prefix}gap_to_${under.value}_pp`]
  const key=returnField(basis.value,false),theirs=day.byId[rival.value?.id]?.[key]
  return mine[key]==null||theirs==null?null:mine[key]-theirs
}
const underSeries=computed(()=>[{id:'under',name:underName.value,color:underRank.value?'#870e25':'#566174',own:underRank.value,values:records.value.map(underValue)}])
const zones=computed(()=>underRank.value?records.value.map(d=>d[`${basis.value}_eligible_funds`]||0):null)
const underShown=v=>v==null?'—':underRank.value?String(v):`${shown(v,'gap')} pp`
const hasUnder=computed(()=>!!own.value&&!daily.value&&records.value.some(d=>underValue(d)!=null))
// Every fund's rolling returns over the dates shown. It follows the chart when that shows actual returns.
const summaryActual=computed(()=>measure.value==='period')
const summary=computed(()=>result.value?.mode!=='rolling'?[]:sortFunds(result.value.funds.map(f=>({...f,...summarise(records.value,f.id,returnField(basis.value,summaryActual.value)),...standing(records.value,f.id,basis.value,own.value?.id)})),f=>f.average,'desc'))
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
  const day=inspection.value.day||records.value.find(d=>d.date===inspection.value.date),fund=result.value.funds.find(f=>f.id===inspection.value.fundId)
  if(!day||!fund)return null
  const record=day.byId[fund.id]
  const compound=overOneYear(day.requested_start_date,day.date)
  return {day,fund,record,compound,check:auditReturn(record,{compound}),gap:gapWorking(day,record)}
})
// Rolling returns come without NAVs, so the working of one day is asked for when a value is clicked.
async function openCell(day,fund){
  if(result.value.mode!=='rolling'){inspection.value={date:day.date,fundId:fund.id};return}
  const r=result.value
  try{
    const [one]=(await api(`/peers/${props.peerId}/rolling-returns?${queryString({period:r.rolling_period,days:r.rolling_days||'',start_date:day.date,end_date:day.date,membership_as_of:r.membership_as_of||''})}`)).days
    if(result.value===r)inspection.value={date:day.date,fundId:fund.id,day:{...one,byId:Object.fromEntries(one.funds.map(f=>[f.fund_id,f]))}}
  }catch(e){error.value=e.message}
}
const precise=v=>v==null||!Number.isFinite(v)?'—':`${v.toFixed(4)}%`
function gapWorking(day,record){
  if(kind.value!=='gap'||!record)return null
  const gross=basis.value==='gross',t=day[gross?'gross_thresholds':'net_thresholds'],key=measure.value
  const value=record[returnField(basis.value,false)]
  const cut=t?.[key],rank=t?.cutoff_ranks?.[key]
  return value==null||cut==null?null:`${precise(value)} − ${key==='median'?'Q2':key.toUpperCase()} rank ${rank} (${precise(cut)}) = ${shown(record[field.value])} pp`
}
function cellTitle(r){
  if(!r)return 'Not in the peer set on this date.'
  if(result.value.mode==='rolling')return `${r.end_nav_date?'':'No new NAV on this day, so the last one is used. '}Click to see the NAV dates and working.`
  return [`NAV ${formatDate(r.start_nav_date)} → ${formatDate(r.end_nav_date)}.`,r.unavailable_reason,r.ter_unavailable_reason,...(r.ter_warnings||[])].filter(Boolean).join(' ')
}
function exportCsv(){
  const moving=result.value.mode!=='since',cell=v=>`${shown(v)}${kind.value==='gap'&&v!=null?' pp':''}`
  const name={daily:'daily-returns',rolling:'rolling-returns',since:'returns-history'}[result.value.mode]
  downloadRows([['Date',...(moving?['Requested start']:[]),...shownFunds.value.map(f=>f.name)],
    ...records.value.map(d=>[formatDate(d.date),...(moving?[formatDate(d.requested_start_date)]:[]),...shownFunds.value.map(f=>cell(d.byId[f.id]?.[field.value]))])],`${name}-${field.value}.csv`)
}

// Every fund, for the dates on the chart, with a second sheet that says what the figures are.
const exporting=ref(false)
async function exportExcel(){
  const r=result.value,moving=r.mode!=='since',cell={rank:v=>v??null,gap:points,percent}[kind.value]
  const list=[...funds.value].sort((a,b)=>isOwn(b)-isOwn(a)),cuts=lineSource.value?quartiles:[],source=lineSource.value
  const rows=[['Date',...(moving?['Counted from']:[]),...list.map(f=>f.name),...cuts.map(q=>`${q[1]} cutoff`)],['AMFI code',...(moving?[null]:[]),...list.map(f=>amfi(f.amfi_code))],
    ...records.value.map(d=>[dateCell(d.date),...(moving?[dateCell(d.requested_start_date)]:[]),...list.map(f=>cell(d.byId[f.id]?.[field.value])),...cuts.map(q=>percent(d[source]?.[q[0]]))])]
  const what=measure.value==='ter'?measureName.value:`${measureName.value}, ${basis.value==='gross'?'estimated gross':'net'}`
  const about=[['Returns history',null],['Peer set',r.peer_set.name],['View',viewName.value],['Shown',what],['From',dateCell(dates.value[0])],['To',dateCell(dates.value.at(-1))],
    ['Funds compared',r.membership_as_of?dateCell(r.membership_as_of):'Peer set on each date'],['Annualised',ANNUALISED],['Estimated gross',GROSS],['Gaps','In percentage points'],['NAVs used','Latest published in the seven days up to each date']]
  exporting.value=true;error.value=''
  try{await saveExcel([{name:'Returns history',rows,heads:2,left:moving?2:1},{name:'Details',rows:about,heads:1}],fileName(r.peer_set.name,viewName.value,measureName.value,dates.value[0],'to',dates.value.at(-1)))}
  catch(e){error.value=e.message}finally{exporting.value=false}
}

// The two graphs as one PNG, for a presentation.
const card=ref(null),fullscreen=ref(false),canFull=document.fullscreenEnabled
async function picture(){
  const r=result.value,net=basis.value==='gross'?'estimated gross':'net';hover.value=null;await nextTick()
  try{
    await savePicture([...card.value.querySelectorAll('.plot svg')],{title:`${r.peer_set.name} · ${viewName.value}`,subtitle:`${measureName.value}, ${net} · ${formatDate(dates.value[0])} to ${formatDate(dates.value.at(-1))}${hasUnder.value&&underOpen.value?` · Below: ${names.value[own.value.id]}, ${underName.value.replace(/^(Rank|Gap)/,w=>w.toLowerCase())}`:''}`,
      names:series.value.map(s=>({name:s.name,color:s.color,dashed:s.dashed}))},fileName(r.peer_set.name,viewName.value,measureName.value,dates.value[0],'to',dates.value.at(-1)))
  }catch(e){error.value=e.message}
}
const toggleFull=()=>document.fullscreenElement?document.exitFullscreen():card.value.requestFullscreen().catch(e=>{error.value=e.message})
const watchFull=()=>{fullscreen.value=document.fullscreenElement===card.value&&!!card.value}
document.addEventListener('fullscreenchange',watchFull)
onUnmounted(()=>document.removeEventListener('fullscreenchange',watchFull))

// Rolling returns of the common periods load together, so changing between them is instant. Others are asked for alone.
const grids=new Map(),common=shallowRef(null)
async function loadGrid(periods,extra,first,end,members,current){
  const key=JSON.stringify([props.peerId,periods,extra,end,members]);let grid=grids.get(key)
  if(!grid||grid.start_date>first){
    const parts=dayParts(first,grid?shift(grid.start_date,-1):end)
    for(const [n,[from,to]] of parts.reverse().entries()){
      if(parts.length>1)progress.value=`${n+1} of ${parts.length}`
      const part=await api(`/peers/${props.peerId}/rolling-grid?${queryString({periods:periods.join(','),days:extra,start_date:from,end_date:to,membership_as_of:members})}`)
      if(current!==runRequest)return null
      grid=grid?joinGrids(part,grid):part
    }
    grids.delete(key);grids.set(key,grid);if(grids.size>6)grids.delete(grids.keys().next().value)
  }
  return grid
}
// Everything that needs a new calculation. The rest only changes what is drawn.
const request=computed(()=>JSON.stringify([props.peerId,latest.value,mode.value,mode.value==='rolling'&&[period.value,period.value==='CUSTOM'&&customDays.value],mode.value==='since'&&[start.value,start.value==='CUSTOM'&&customStart.value],membership.value,membership.value==='custom'&&membershipDate.value]))
let runRequest=0,timer,loadedPeer=null
// Results already worked out, so going back to a view is instant. New data clears them.
const done=new Map()
watch(()=>props.bootstrap,()=>{done.clear();grids.clear();clearTimeout(timer);timer=setTimeout(run,300)})
watch(request,()=>{clearTimeout(timer);timer=setTimeout(run,300)})
async function run(showFrom){
  const current=++runRequest,wanted=mode.value,moving=wanted!=='since'
  if(mode.value==='since'&&start.value==='CUSTOM'&&!validDate(customStart.value)||membership.value==='custom'&&!validDate(membershipDate.value)){busy.value=false;return}
  error.value='';busy.value=true;progress.value=''
  try{
    const code=wanted==='daily'?'1D':period.value
    if(code==='CUSTOM'&&wanted==='rolling'&&(!Number.isInteger(Number(customDays.value))||customDays.value<1||customDays.value>36500))throw new Error('The rolling period must be between 1 and 36,500 days.')
    const end=latest.value
    let anchor=null
    if(!moving){
      if(start.value==='CUSTOM')anchor=customStart.value
      else if(start.value.startsWith('saved:'))anchor=saved.value.find(a=>a.id===Number(start.value.slice(6)))?.anchor_date
      else anchor=(await api(`/returns/anchors?${queryString({end_date:end,periods:start.value})}`))[0].anchor_date
      if(!anchor)throw new Error('Choose a start date.')
    }
    const first=moving?oldest.value||shift(end,1-YEARS5):shift(anchor,1)
    if(first>end)throw new Error('The start date must be before the last date shown.')
    const members=membership.value==='today'?today:membership.value==='custom'?membershipDate.value:''
    const key=JSON.stringify([props.peerId,wanted,code,code==='CUSTOM'&&customDays.value,anchor,end,members])
    // Only the days not loaded yet are calculated.
    let next=done.get(key),periodGrids=null
    if(wanted==='rolling'){
      const extra=code==='CUSTOM'?customDays.value:'',shared=await loadGrid(COMMON,'',first,end,members,current)
      if(!shared)return
      const grid=COMMON.includes(code)?shared:await loadGrid([code],extra,first,end,members,current)
      if(!grid)return
      periodGrids=shared
      if(!next||next.start_date!==grid.start_date)next={mode:wanted,peer_set:grid.peer_set,start_date:grid.start_date,end_date:end,days:gridDays(grid,code),funds:grid.funds,membership_as_of:grid.membership_as_of,rolling_period:code,rolling_days:grid.rolling_days}
    }else if(!next||next.start_date>first){
      const stop=next?shift(next.start_date,-1):end,total=days(first,stop),fundMap=new Map((next?.funds||[]).map(f=>[f.id,f])),added=[];let head=next
      if(total>10000)throw new Error('Choose at most 10,000 days.')
      for(let from=first;from<=stop;){
        const to=shift(from,365)<stop?shift(from,365):stop
        const query=moving?{period:code,days:code==='CUSTOM'?customDays.value:''}:{anchor_date:anchor}
        const part=await api(`/peers/${props.peerId}/${moving?'rolling-returns':'returns-history'}?${queryString({...query,start_date:from,end_date:to,membership_as_of:members})}`)
        if(current!==runRequest)return
        head||=part;added.push(...part.days);part.funds.forEach(f=>fundMap.set(f.id,f))
        if(total>366)progress.value=`${added.length.toLocaleString('en-IN')} of ${total.toLocaleString('en-IN')} days`
        from=shift(to,1)
      }
      next={...head,mode:wanted,start_date:first,end_date:end,days:[...added,...(next?.days||[])],funds:[...fundMap.values()]}
    }
    const newPeer=loadedPeer!==props.peerId
    if(newPeer)amcs.value=Object.fromEntries((await api(`/peers/${props.peerId}?as_of=${today}`)).memberships.map(m=>[m.fund_id,m.amc]))
    if(current!==runRequest)return
    done.delete(key);done.set(key,next);if(done.size>8)done.delete(done.keys().next().value)
    inspection.value=null;focus.value=null
    // Keep the dates on the chart. Another view, or a new last date, starts on its own.
    const kept=result.value?.mode===wanted&&moving&&result.value.end_date===end&&dates.value.length?[validDate(showFrom)?showFrom:dates.value[0],dates.value.at(-1)]:null
    const here=new Set(next.funds.map(f=>f.id)),ids=newPeer?[]:selected.value.filter(id=>here.has(id)),none=!newPeer&&result.value&&!selected.value.length
    const before=allDates.value.length,first0=allDates.value[0]
    result.value=next;common.value=periodGrids;loadedPeer=props.peerId
    if(kept){const all=allDates.value;win.value=clampWindow(firstOn(all,kept[0]),lastOn(all,kept[1]),all.length-1)}else setSpan(moving?365:1e6)
    // Positions change when the days loaded do, so older steps would show other dates.
    if(!kept||before!==allDates.value.length||first0!==allDates.value[0])back.value=[]
    if(!kept){pinned.value=null}
    hover.value=null
    selected.value=ids.length||none?ids:startingFunds()
  }catch(e){if(current===runRequest)error.value=e.message}finally{if(current===runRequest){busy.value=false;progress.value=''}}
}
// Your fund, or the three that lead the peer set on the last date when it has none.
function startingFunds(){
  const rank=basis.value==='gross'?'gross_rank':'rank',day=last.value
  const leaders=sortFunds(result.value.funds.filter(f=>!isOwn(f)),f=>day?.byId[f.id]?.[rank])
  return (own.value?[own.value]:leaders.slice(0,3)).map(f=>f.id)
}
onMounted(async()=>{try{saved.value=(await api('/anchor-dates')).filter(a=>!a.archived)}catch(e){error.value=e.message}run()})
useKeys({g:()=>{basis.value=basis.value==='gross'?'net':'gross'},e:()=>{if(result.value&&!busy.value&&!exporting.value)exportExcel()}})
onUnmounted(()=>{clearTimeout(timer);clearTimeout(dateTimer);runRequest++})
</script>

<template>
  <section ref="root" class="returns" aria-label="Returns history" :aria-busy="busy">
    <div class="headline">
      <slot />
      <span v-if="result" class="quiet">{{ result.funds.length }} funds · Direct, Growth</span>
      <span v-if="memberNote" class="note-pill">{{ memberNote }}</span>
      <div class="tools">
        <button type="button" class="excel" title="What the chart shows, for every fund" :disabled="!result||busy||exporting" @click="exportExcel"><Icon name="download" :size="15" />Export to Excel</button>
        <button v-if="mode==='rolling'" type="button" class="excel" title="Several rolling periods in one Excel file" :disabled="!result||busy" @click="downloading=true"><Icon name="download" :size="15" />Download rolling returns</button>
        <div class="switch" role="group" aria-label="Net or gross returns"><button v-for="b in ['net','gross']" :key="b" type="button" :aria-pressed="basis===b" @click="basis=b">{{ b==='net'?'Net':'Gross' }}</button></div>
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
      <PeriodCards v-if="common&&result.mode==='rolling'" :grid="common" :from="dates[0]" :to="dates.at(-1)" :basis="basis" :own-id="own?.id" :model-value="period" @update:model-value="period=$event" />
      <section v-if="own" class="own" aria-label="Your fund">
        <div><small>Your fund · {{ viewName }} · {{ formatDate(last?.date) }}</small><strong>{{ own.name }}</strong><p v-if="sentence" class="sentence">{{ sentence }}</p><small v-if="ownNow?.unavailable_reason">{{ ownNow.unavailable_reason }}</small><small v-else-if="result.mode==='rolling'&&ownReturn==null">No return for this period. It needs a NAV at both ends.</small></div>
        <div><small>Rank</small><strong>{{ shown(ownNow?.[basis==='gross'?'gross_rank':'rank'],'rank') }} <em v-if="eligible">of {{ eligible }}</em></strong></div>
        <div><small>{{ basis==='gross'?'Gross':'Net' }} {{ oneYear?'return, 365 days':daily?'change':'annualised' }}</small><strong>{{ shown(ownReturn,'percent') }}</strong></div>
        <div v-for="gap in ownGaps" :key="gap.key"><small>Gap to {{ gap.key.toUpperCase() }}</small><strong :class="tone(gap.value)">{{ shown(gap.value,'gap') }}<em v-if="gap.value!=null"> pp</em></strong></div>
        <template v-if="averageReturn"><div class="split"><small>Average return</small><strong>{{ shown(averageReturn.average,'percent') }}</strong></div><div><small>Lowest to highest</small><strong>{{ shown(averageReturn.low,'percent') }} <em>to</em> {{ shown(averageReturn.high,'percent') }}</strong></div></template>
        <div v-if="averageRank" class="split"><small>Average rank</small><strong>{{ averageRank }} <em>in this time frame</em></strong></div>
        <div v-if="aboveQ1"><small>At or above Q1</small><strong>{{ aboveQ1.days }} <em>of {{ aboveQ1.of }} NAV dates</em></strong></div>
      </section>
      <p v-if="emptyCount" class="data-note">The peer set had no funds on {{ emptyCount }} of {{ records.length }} days. They are shaded on the chart.</p>
      <div ref="card" class="card">
        <div class="graph">
          <div class="graph-head"><select v-model="measure" class="measure" aria-label="What to show"><option v-for="m in measures" :key="m[0]" :value="m[0]">{{ m[1] }}</option></select><span v-show="!busy" class="dates"><input type="date" :value="dates[0]" :min="canLoadOlder?EARLIEST:loadedFrom" :max="dates.at(-1)" aria-label="First date shown" @input="typeDate('from',$event.target.value)" />to<input type="date" :value="dates.at(-1)" :min="dates[0]" :max="allDates.at(-1)" aria-label="Last date shown" @input="typeDate('to',$event.target.value)" /></span><span role="status">{{ busy?`Calculating… ${progress}`:'' }}</span><span v-if="spread" class="key"><i></i>Best to worst fund</span><span class="spans" role="group" aria-label="Time frame"><button v-for="s in spans" :key="s[0]" type="button" :aria-pressed="isSpan(s[1])" @click="show(spanOf(s[1]))">{{ s[0] }}</button><button v-if="canLoadOlder" type="button" class="older" :disabled="busy" @click="loadOlder">Load earlier years</button></span></div>
          <div class="zoom" role="group" aria-label="Zoom"><button type="button" :disabled="dates.length<9" @click="scaleBy(.6)">Zoom in</button><button type="button" :disabled="whole" @click="scaleBy(1/.6)">Zoom out</button><button type="button" :disabled="!back.length" @click="goBack">Back</button><button v-if="pinned" type="button" class="pinned" @click="pinned=null">Pinned {{ formatDate(pinned) }} · Remove</button><span class="tip-line">Drag across the graph to zoom. Click a day to pin it.</span><button type="button" class="far" @click="picture">Save picture</button><button v-if="canFull" type="button" @click="toggleFull">{{ fullscreen?'Leave full screen':'Full screen' }}</button></div>
          <div class="graph-body"><HistoryChart v-model:hover="hover" v-model:select="select" :pin="pinAt" :pinned="pinValues" :pin-date="pinned" @zoom="zoomTo" @scale="scaleBy" @grab="grab" @move="moveBy" @pin="pin" @reset="reset" :dates="dates" :series="series" :kind="kind" :zero="zero" :focus="focus" :shown="shown" :empty="emptyDays" :spread="spread" :label="`${measureName}, ${viewName}`" /></div>
          <section v-if="hasUnder" class="under" aria-label="Your fund against its peers"><div class="under-head"><h2>Your fund against its peers</h2><template v-if="underOpen"><button v-for="[id,name] in underOptions" :key="id" type="button" :aria-pressed="under===id" @click="under=id">{{ name }}</button><select v-if="under==='fund'" class="pick" aria-label="Fund to compare with" :value="rival?.id" @change="versus=Number($event.target.value)"><option v-for="f in others" :key="f.id" :value="f.id">{{ names[f.id] }}</option></select></template><button type="button" class="far" :aria-expanded="underOpen" @click="underOpen=!underOpen">{{ underOpen?'Hide':'Show' }}</button></div>
            <div v-if="underOpen" class="under-body"><HistoryChart v-model:hover="hover" v-model:select="select" small :pin="pinAt" :pinned="pinValues" :pin-date="pinned" @zoom="zoomTo" @scale="scaleBy" @grab="grab" @move="moveBy" @pin="pin" @reset="reset" :dates="dates" :series="underSeries" :kind="underRank?'rank':'gap'" :zero="!underRank" :fill="!underRank" :zones="zones" :shown="underShown" :label="`${underName}, ${viewName}`" /></div></section>
          <RangeBar v-if="allDates.length>13" :dates="allDates" :values="ownValues" :model-value="shownRange" @grab="remember" @update:model-value="win=$event" />
        </div>
        <aside aria-label="Funds on the chart">
          <div class="aside-head"><label><input v-model="all" type="checkbox" :indeterminate="selected.length>0&&!all" /><strong>Funds</strong></label><span>{{ formatDate(last?.date,true) }}</span></div>
          <div class="fund-list" @pointerleave="focus=null"><label v-for="fund in funds" :key="fund.id" :class="{mine:isOwn(fund),off:!selected.includes(fund.id)}" :title="fund.name" @pointerenter="focus=selected.includes(fund.id)?fund.id:null"><input v-model="selected" type="checkbox" :value="fund.id" :style="{accentColor:color(fund)}" /><span>{{ names[fund.id] }}</span><b>{{ shown(latestValue(fund)) }}</b></label></div>
          <div v-if="lineSource" class="quartiles"><label v-for="[key,label,dash] in quartiles" :key="key"><input v-model="lines" type="checkbox" :value="key" /><span>{{ label }}</span><svg width="26" height="4" aria-hidden="true"><line x2="26" y1="2" y2="2" stroke="#566174" stroke-width="2" :stroke-dasharray="dash" /></svg><b>{{ shown(cutoffAt(last,key)) }}</b></label></div>
        </aside>
      </div>
      <section v-if="summary.length" class="daily summary" aria-label="Rolling return summary"><h2>{{ viewName }} summary <span>{{ basis==='gross'?'Estimated gross':'Net' }}, {{ summaryActual?'actual return':'annualised' }} · {{ formatDate(dates[0]) }} to {{ formatDate(dates.at(-1)) }}</span></h2>
        <RollingTable :funds="summary" :names="names" :is-own="isOwn" :has-own="!!own" :shown="v=>shown(v,'percent')" />
      </section>
      <details class="daily" :open="tableOpen" @toggle="tableOpen=$event.target.open"><summary>Daily table <span>{{ records.length }} days, newest first</span></summary>
        <div v-if="tableOpen&&shownFunds.length" class="daily-scroll" tabindex="0" role="region" aria-label="Daily table"><table>
          <thead><tr><th scope="col">Date</th><th v-if="result.mode==='rolling'" scope="col">Counted from</th><th v-for="fund in shownFunds" :key="fund.id" scope="col" :title="fund.name" :class="{mine:isOwn(fund)}">{{ names[fund.id] }}</th></tr></thead>
          <tbody><tr v-for="day in tableDays" :key="day.date"><th scope="row">{{ formatDate(day.date) }}</th><td v-if="result.mode==='rolling'" class="from">{{ formatDate(day.requested_start_date) }}</td><td v-for="fund in shownFunds" :key="fund.id" :class="[{mine:isOwn(fund)},kind==='gap'&&tone(day.byId[fund.id]?.[field])]" :title="cellTitle(day.byId[fund.id])"><button type="button" class="cell" :aria-label="`${fund.name}, ${formatDate(day.date)}: ${shown(day.byId[fund.id]?.[field])}`" @click="openCell(day,fund)">{{ shown(day.byId[fund.id]?.[field]) }}</button></td></tr></tbody>
        </table></div>
        <p v-else-if="tableOpen">Choose a fund to see its values.</p>
      </details>
      <details class="method"><summary>How this is calculated</summary><p>Direct plan, Growth option. Each day uses the latest NAV published in the seven days up to it. Rolling shows only days with a new NAV; in the other views weekends and holidays repeat the last value. Open the daily table and click any number to see its NAV dates and working.</p><p>Drag across a graph to zoom, or hold Ctrl and turn the mouse wheel. Hold Shift and drag to move along, and double-click to go back to the start. The strip under the chart also changes the dates. Click a day to pin it, then point at another to see the change between them. Your fund’s average rank, its days at or above Q1 and the summary follow the dates shown. They count only days on which the fund published a NAV. The grey area runs from the lowest to the highest fund each day.</p><p><b>Rolling</b> moves the start date with each day. <b>Since a date</b> keeps one start date. <b>Daily change</b> compares each fund’s last two published NAVs.</p><p>Funds are ranked on the annualised return in every view. For rolling 1Y that is the return scaled to 365 days, so a fund whose NAVs are a day or two further apart gains nothing. Choose <b>Actual return</b> to see it unscaled.</p><p><b>Annualised return.</b> {{ ANNUALISED }}</p><p><b>Estimated gross.</b> {{ GROSS }}</p><p>Ranks and the Q1, Q2 and Q3 lines use every fund in the peer set, including those not on the chart. Funds are listed by their value on the last date. Missing data is shown as —.</p></details>
    </div>
    <Modal v-if="inspect" :title="inspect.fund.name" :subtitle="`${viewName} · ${formatDate(inspect.day.date)}`" @close="inspection=null"><div class="comparison-detail">
      <p><b>{{ measureName }}:</b> {{ shown(inspect.record?.[field]) }}{{ kind==='gap'?' pp':'' }}</p>
      <p><b>Requested period:</b> {{ formatDate(inspect.day.requested_start_date) }} → {{ formatDate(inspect.day.date) }}</p>
      <template v-if="inspect.check.status!=='unavailable'">
        <p><b>Actual NAVs:</b> {{ formatDate(inspect.record.start_nav_date) }} ({{ inspect.record.start_nav_value }}) → {{ formatDate(inspect.record.end_nav_date) }} ({{ inspect.record.end_nav_value }}) · {{ inspect.check.elapsed }} days</p>
        <p><b>Net period:</b> (end NAV ÷ start NAV − 1) × 100 = {{ precise(inspect.check.period) }}</p>
        <p><b>Net annualised:</b> <template v-if="inspect.compound">((end NAV ÷ start NAV) ^ (365 ÷ {{ inspect.check.elapsed }} days) − 1) × 100</template><template v-else>{{ precise(inspect.check.period) }} × 365 ÷ {{ inspect.check.elapsed }} days</template> = {{ precise(inspect.check.annualised) }}</p>
        <template v-if="inspect.check.grossStatus!=='unavailable'"><p><b>Calendar-weighted TER:</b> {{ precise(inspect.record.average_ter_pct) }}</p><p><b>Estimated gross period:</b> (end NAV ÷ start NAV × e ^ ({{ precise(inspect.record.average_ter_pct) }} × {{ inspect.check.elapsed }} ÷ 365) − 1) × 100 = {{ precise(inspect.check.grossPeriod) }}</p><p><b>Estimated gross annualised:</b> the same way as net = {{ precise(inspect.check.grossAnnual) }}</p></template>
        <p v-if="inspect.gap"><b>Quartile gap:</b> {{ inspect.gap }}</p>
        <p v-if="[inspect.check.status,inspect.check.grossStatus].includes('mismatch')" class="detail-warning">This working does not match the calculated result.</p>
      </template>
      <p v-for="warning in [inspect.check.reason,inspect.record?.ter_unavailable_reason,...(inspect.record?.ter_warnings||[])].filter(Boolean)" :key="warning" class="detail-warning">{{ warning }}</p>
      <p class="detail-note">Values are rounded for display.</p>
    </div></Modal>
    <RollingDownload v-if="downloading" :peer-id="peerId" :peer-name="result.peer_set.name" :basis="basis" :from="dates[0]" :to="dates.at(-1)" :latest="latest" :earliest="EARLIEST" :members="result.membership_as_of||''" :is-own="isOwn" @close="downloading=false" />
  </section>
</template>
<style scoped src="./returns.css"></style>
<style scoped>
.top-layout .returns .pick { width:auto; min-height:36px; border-radius:7px; font-size:14px }
.view-options { display:flex; align-items:center; gap:10px; padding-bottom:6px }
.view-options label { display:flex; align-items:center; gap:8px; font-size:14px; color:#ffe1df }
.top-layout .returns .view-options input { width:auto; min-height:36px; border-radius:7px }
.top-layout .returns .view-options input[type=number] { width:84px }
.results { transition:opacity .15s } .results.busy .graph-body { opacity:.45 }
.card { display:grid; grid-template-columns:minmax(0,1fr) 270px; background:white; border:1px solid var(--line); border-radius:10px }
.graph { display:flex; flex-direction:column; min-width:0; padding:12px 8px 8px 16px }
.graph-head { display:flex; align-items:center; flex-wrap:wrap; gap:4px 14px; margin-bottom:6px; font-size:14px; color:var(--subtle) }
.top-layout .returns .measure { field-sizing:content; width:auto; border:0; background-color:transparent; padding-left:4px; font-size:17px; font-weight:600; color:var(--ink); cursor:pointer }
.top-layout .returns .measure:hover { color:var(--wine) }
@supports not (appearance:base-select) { .measure option { font-size:15px; font-weight:400 } }
.zoom,.under-head { display:flex; align-items:center; flex-wrap:wrap; gap:6px; font-size:13px; color:var(--subtle) } .zoom { margin-bottom:4px }
:is(.zoom,.under-head) button { min-height:30px; border:1px solid var(--line); border-radius:6px; background:white; padding:3px 11px; font-size:13px; color:var(--ink) } :is(.zoom,.under-head) button:hover:not(:disabled) { border-color:var(--wine); color:var(--wine) } :is(.zoom,.under-head) button:disabled { opacity:.45 }
:is(.zoom,.under-head) button:is([aria-pressed=true],.pinned) { background:var(--ivory); border-color:var(--gold-edge); color:var(--wine); font-weight:600 }
.zoom .far,.under-head .far { margin-left:auto } .tip-line { margin-left:6px }
.under { border-top:1px solid var(--line); margin:8px 0 2px; padding-top:10px } .under h2 { margin:0 8px 0 4px; font-size:15px; font-weight:600; color:var(--ink) } .under-body { height:170px }
.sentence { margin:2px 0 0; font-size:15px; color:var(--ink) }
.card:fullscreen { overflow:auto; border-radius:0 }
.spans { display:flex; gap:2px; margin-left:auto; margin-right:30px } .spans button { border:0; background:none; border-radius:6px; padding:5px 11px; font-size:14px; color:var(--subtle) } .spans button:hover { background:#f5f6f8 } .spans button[aria-pressed=true] { background:var(--ivory); color:var(--wine); font-weight:600 }
.spans .older { color:var(--wine) }
.dates { display:flex; align-items:center; gap:6px } .top-layout .returns .dates input { width:auto; min-height:32px; border-color:transparent; padding:4px 6px; font-size:14px } .top-layout .returns .dates input:is(:hover,:focus) { border-color:var(--field-border) }
.key { display:flex; align-items:center; gap:6px; font-size:13px } .key i { width:18px; height:10px; background:#e9ebf0; border-radius:2px }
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
.summary h2 { margin:0; padding:12px 18px; color:var(--wine); font-size:15px } .summary h2 span { margin-left:8px; font-weight:400; font-size:14px; color:var(--subtle) }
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
@media(max-width:1500px) { .own > div:first-child { flex-basis:100% } }
</style>
