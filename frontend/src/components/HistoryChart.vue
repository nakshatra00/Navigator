<script setup>
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { formatDate } from '../api.js'
import { dateTicks, fitScale, historyIndex, lineRuns, rankTicks } from '../chartHistory.js'
import { cutoffRank } from '../rolling.js'
// Two charts can share hover, the day pointed at. pin is a day to measure changes from, and select is a range being dragged.
// zones, the number of ranked funds each day, shades the quartiles behind a rank. fill shades the area to zero.
// series: {id, name, label, color, own, dashed, values}, one value for each date
const props=defineProps({dates:Array,series:Array,kind:String,zero:Boolean,focus:[Number,String],shown:Function,label:String,empty:Array,spread:Array,pin:Number,pinned:Object,pinDate:String,zones:Array,fill:Boolean,small:Boolean})
const emit=defineEmits(['zoom','scale','grab','move','pin','reset'])
const hover=defineModel('hover',{default:null}),select=defineModel('select',{default:null})
const box=ref(null),width=ref(900),height=ref(400)
const pad={top:14,bottom:30,left:62}
const right=computed(()=>props.small||props.series.some(s=>s.label)?38:16)
let observer
onMounted(()=>{observer=new ResizeObserver(([e])=>{width.value=Math.max(280,e.contentRect.width);height.value=Math.max(props.small?120:240,e.contentRect.height)});observer.observe(box.value)})
onUnmounted(()=>observer?.disconnect())
const rank=computed(()=>props.kind==='rank')
const most=computed(()=>props.zones?Math.max(2,...props.zones):0)
const scale=computed(()=>{
  let min=Infinity,max=-Infinity
  for(const s of props.series)for(const v of s.values)if(v!=null&&Number.isFinite(v)){if(v<min)min=v;if(v>max)max=v}
  for(const b of props.spread||[])if(b){min=Math.min(min,b[0]);max=Math.max(max,b[1])}
  if(min===Infinity)return {ticks:[]}
  if(props.zones)return {ticks:[...new Set([1,...[1,2,3].map(n=>cutoffRank(most.value,n)),most.value])],range:[most.value+.5,.5]}
  if(rank.value)return {ticks:rankTicks(Math.max(max,2)),range:[Math.max(2,...props.series.flatMap(s=>lineRuns(s.values).flat().map(i=>s.values[i]))),1]}
  if(props.zero){min=Math.min(0,min);max=Math.max(0,max)}
  return fitScale(min,max,props.small?4:6)
})
const ticks=computed(()=>scale.value.ticks),range=computed(()=>scale.value.range)
const inner=computed(()=>width.value-pad.left-right.value)
const x=i=>pad.left+(props.dates.length>1?i/(props.dates.length-1):.5)*inner.value
const y=v=>pad.top+(range.value[1]-v)/(range.value[1]-range.value[0])*(height.value-pad.top-pad.bottom)
const tickText=v=>rank.value?String(v):`${v.toFixed(Math.max(1,(String(Math.abs((ticks.value[1]??1)-(ticks.value[0]??0)).toPrecision(6)*1).split('.')[1]||'').length))}${props.kind==='gap'?'':'%'}`
const lines=computed(()=>ticks.value.length?props.series.map(s=>({...s,runs:lineRuns(s.values).map(run=>run.map(i=>`${x(i).toFixed(1)},${y(s.values[i]).toFixed(1)}`))})).sort((a,b)=>rankOf(a)-rankOf(b)):[])
// Draw quartile lines first and your fund, or the one pointed at, on top.
const rankOf=s=>s.id===props.focus?3:s.own?2:s.dashed?0:1
const dateMarks=computed(()=>{
  const long=props.dates.length>400
  return dateTicks(props.dates,Math.max(2,Math.floor(inner.value/95))).map(i=>({i,text:long?new Date(`${props.dates[i]}T12:00:00`).toLocaleDateString('en-IN',{month:'short',year:'numeric'}):formatDate(props.dates[i],true)}))
})
// Quartile lines are named at their right end. Names that would touch are moved apart.
const endLabels=computed(()=>{
  const list=props.series.filter(s=>s.label&&s.values.at(-1)!=null&&ticks.value.length).map(s=>({text:s.label,y:y(s.values.at(-1))})).sort((a,b)=>a.y-b.y)
  list.forEach((l,i)=>{if(i&&l.y-list[i-1].y<14)l.y=list[i-1].y+14})
  return list
})
// Quartile bands. Their edges move when the number of ranked funds changes.
const zoneRects=computed(()=>{
  if(!props.zones||!ticks.value.length)return []
  const list=[],n=props.zones
  for(let i=0;i<n.length;){
    let j=i;while(j+1<n.length&&n[j+1]===n[i])j++
    const end=Math.min(n.length-1,j+1),edges=[.5,...[1,2,3].map(q=>cutoffRank(n[i],q)+.5),n[i]+.5]
    if(n[i]>1)for(let q=0;q<4;q++)if(edges[q+1]>edges[q])list.push({q:q+1,x:x(i),width:x(end)-x(i),y:y(edges[q]),height:y(edges[q+1])-y(edges[q]),last:j===n.length-1})
    i=j+1
  }
  return list
})
const fills=computed(()=>props.fill&&ticks.value.length?lineRuns(props.series[0]?.values||[]).flatMap(run=>[['above',Math.max],['below',Math.min]].map(([name,pick])=>({name,points:[`${x(run[0]).toFixed(1)},${y(0)}`,...run.map(i=>`${x(i).toFixed(1)},${y(pick(0,props.series[0].values[i])).toFixed(1)}`),`${x(run.at(-1)).toFixed(1)},${y(0)}`].join(' ')}))):[])
const bands=computed(()=>lineRuns((props.empty||[]).map(e=>e?1:null)).map(run=>({x:x(Math.max(0,run[0]-.5)),width:x(Math.min(props.dates.length-1,run.at(-1)+.5))-x(Math.max(0,run[0]-.5))})))
const areas=computed(()=>ticks.value.length&&props.spread?lineRuns(props.spread.map(b=>b?1:null)).map(run=>[...run.map(i=>`${x(i).toFixed(1)},${y(props.spread[i][1]).toFixed(1)}`),...run.slice().reverse().map(i=>`${x(i).toFixed(1)},${y(props.spread[i][0]).toFixed(1)}`)].join(' ')):[])
const tip=computed(()=>{
  if(hover.value==null||hover.value>=props.dates.length||select.value)return null
  const compare=props.pinned&&props.pinDate!==props.dates[hover.value]
  const rows=props.series.map(s=>({...s,value:s.values[hover.value],change:!compare||props.pinned[s.id]==null||s.values[hover.value]==null?null:s.values[hover.value]-props.pinned[s.id]}))
  const missing=v=>v==null||!Number.isFinite(v)
  rows.sort((a,b)=>missing(a.value)||missing(b.value)?missing(a.value)-missing(b.value):(rank.value?1:-1)*(a.value-b.value))
  const at=x(hover.value)
  return {rows,at,style:at>pad.left+inner.value/2?{right:`${width.value-at+14}px`}:{left:`${at+14}px`}}
})
const dayAt=event=>{const r=svg.value.getBoundingClientRect(),k=r.width/width.value;return historyIndex(event.clientX,r.left+pad.left*k,inner.value*k,props.dates.length)}
// Drag to zoom, Shift and drag to move, click to pin a day. A finger only reads values, so the page can still scroll.
const svg=ref(null);let press=null
function down(event){
  if(event.button)return
  // Read once: a shared value changes only after the page has drawn again.
  const at=dayAt(event);hover.value=at;press={x:event.clientX,at,move:event.shiftKey,mouse:event.pointerType!=='touch',dragged:false}
  if(press.mouse)svg.value.setPointerCapture(event.pointerId)
}
function point(event){
  const at=dayAt(event)
  if(press?.mouse&&(press.dragged||Math.abs(event.clientX-press.x)>5)){
    if(!press.dragged&&press.move)emit('grab')
    press.dragged=true
    if(press.move){hover.value=null;return emit('move',(press.x-event.clientX)/svg.value.getBoundingClientRect().width*width.value/inner.value*(props.dates.length-1))}
    select.value=[press.at,at]
  }
  hover.value=at
}
function up(event){
  if(!press)return
  const {dragged,at,move,mouse}=press,range=select.value;press=null;select.value=null
  if(!dragged){if(mouse)emit('pin',at)}
  else if(!move&&range&&range[0]!==range[1])emit('zoom',[Math.min(...range),Math.max(...range)])
}
function cancel(){press=null;select.value=null}
function wheel(event){if(event.ctrlKey){event.preventDefault();emit('scale',event.deltaY<0?.8:1.25,dayAt(event))}}
const change=v=>`${v>(rank.value?0:.005)?'+':''}${rank.value?v:(Math.abs(v)<.005?0:v).toFixed(2)}`
function key(event){
  const last=props.dates.length-1,now=hover.value??last
  if(event.ctrlKey||event.altKey||event.metaKey)return
  const zoom={'+':.6,'=':.6,'-':1/.6}[event.key]
  if(zoom){event.preventDefault();return emit('scale',zoom,hover.value??last/2)}
  if(event.key==='Enter'&&hover.value!=null){event.preventDefault();return emit('pin',hover.value)}
  if(event.key==='0'){event.preventDefault();return emit('reset')}
  const next={ArrowLeft:now-1,ArrowRight:now+1,Home:0,End:last}[event.key]
  if(next===undefined)return
  event.preventDefault();hover.value=Math.max(0,Math.min(last,next))
}
</script>
<template>
  <div ref="box" class="plot" :class="{small}">
    <svg v-if="ticks.length" ref="svg" :viewBox="`0 0 ${width} ${height}`" tabindex="0" role="slider" :aria-label="`${label}. Use the arrow keys to read each date, plus and minus to zoom, Enter to pin a date and 0 to reset.`" aria-valuemin="0" :aria-valuemax="dates.length-1" :aria-valuenow="hover??dates.length-1" :aria-valuetext="tip?`${formatDate(dates[hover])}: ${tip.rows.map(r=>`${r.name} ${shown(r.value)}`).join(', ')}`:formatDate(dates.at(-1))"
      @pointermove="point" @pointerdown="down" @pointerup="up" @pointercancel="cancel" @pointerleave="e=>{if(e.pointerType==='mouse'&&!press)hover=null}" @wheel="wheel" @dblclick="emit('reset')" @keydown="key" @blur="hover=null">
      <rect v-for="(b,i) in bands" :key="`b${i}`" :x="b.x" :y="pad.top" :width="b.width" :height="height-pad.top-pad.bottom" class="band" />
      <polygon v-for="(a,i) in areas" :key="`a${i}`" :points="a" class="spread" />
      <g v-for="(z,i) in zoneRects" :key="`z${i}`"><rect :x="z.x" :y="z.y" :width="z.width" :height="z.height" :class="`zone${z.q}`" /><text v-if="z.last" :x="width-right+8" :y="z.y+z.height/2+4" class="end">Q{{ z.q }}</text></g>
      <polygon v-for="(f,i) in fills" :key="`f${i}`" :points="f.points" :class="f.name" />
      <g v-for="t in ticks" :key="t"><line v-if="!zones" :x1="pad.left" :x2="width-right" :y1="y(t)" :y2="y(t)" :class="{base:t===0&&!rank}" /><text :x="pad.left-12" :y="y(t)+4" text-anchor="end">{{ tickText(t) }}</text></g>
      <text v-for="m in dateMarks" :key="m.i" :x="x(m.i)" :y="height-8" :text-anchor="m.i===0?'start':'middle'">{{ m.text }}</text>
      <g v-for="s in lines" :key="s.id" :class="{faded:focus!=null&&s.id!==focus}"><template v-for="(run,i) in s.runs" :key="i"><polyline v-if="run.length>1" :points="run.join(' ')" :stroke="s.color" :stroke-width="s.own||s.id===focus?3:s.dashed?1.5:2" :stroke-dasharray="s.dashed||null" /><circle v-else :cx="run[0].split(',')[0]" :cy="run[0].split(',')[1]" r="4" :fill="s.color" /></template></g>
      <text v-for="l in endLabels" :key="l.text" :x="width-right+8" :y="l.y+4" class="end">{{ l.text }}</text>
      <line v-if="pin!=null" class="pin" :x1="x(pin)" :x2="x(pin)" :y1="pad.top" :y2="height-pad.bottom" />
      <rect v-if="select" class="select pointer" :x="x(Math.min(...select))" :width="Math.abs(x(select[1])-x(select[0]))" :y="pad.top" :height="height-pad.top-pad.bottom" />
      <template v-if="tip"><line class="cross pointer" :x1="tip.at" :x2="tip.at" :y1="pad.top" :y2="height-pad.bottom" /><template v-for="r in tip.rows" :key="r.id"><circle v-if="r.value!=null&&!r.dashed" :cx="tip.at" :cy="y(r.value)" r="4.5" class="pointer" :fill="r.color" stroke="white" stroke-width="2" /></template></template>
    </svg>
    <p v-else class="none">{{ series.length?'No values are available for these funds and dates.':'Choose a fund to draw its line.' }}</p>
    <div v-if="tip" class="tip" :style="tip.style"><strong>{{ formatDate(dates[hover]) }}</strong><small v-if="tip.rows.some(r=>r.change!=null)">Change from {{ formatDate(pinDate) }}</small><div v-for="r in tip.rows" :key="r.id" :class="{own:r.own}"><i :style="r.dashed?{borderTop:`2px dashed ${r.color}`}:{background:r.color,height:'3px'}"></i><span>{{ r.name }}</span><b>{{ shown(r.value) }}</b><em v-if="r.change!=null">{{ change(r.change) }}</em></div></div>
  </div>
</template>
<style scoped>
.plot { position:relative; min-width:0; height:100%; min-height:240px } .plot.small { min-height:120px }
svg { position:absolute; inset:0; width:100%; height:100%; display:block; touch-action:pan-y; outline-offset:-2px }
.zone1 { fill:#cfe8d8 } .zone2 { fill:#edf5e3 } .zone3 { fill:#fdeed0 } .zone4 { fill:#f8d7d8 } .above { fill:#1d7044; opacity:.28 } .below { fill:#c22a3d; opacity:.28 }
.select { fill:#cb963e; opacity:.28 } line.pin { stroke:#895710; stroke-width:1.5; stroke-dasharray:4 3 }
.tip small { display:block; color:var(--subtle) } .tip em { width:48px; text-align:right; font-style:normal; color:var(--subtle); font-variant-numeric:tabular-nums }
line { stroke:#e7eaee } .base { stroke:#aab1bc } .cross { stroke:#8b94a3 }
text { font-size:13px; fill:var(--subtle); font-variant-numeric:tabular-nums } .end { font-weight:600 }
polyline { fill:none; stroke-linejoin:round; stroke-linecap:round }
g { transition:opacity .12s } .faded { opacity:.22 }
.band { fill:#f0f1f4 } .spread { fill:#e9ebf0 }
.none { display:grid; place-items:center; height:100%; color:var(--subtle) }
.tip { position:absolute; top:10px; z-index:2; pointer-events:none; min-width:190px; padding:10px 12px; background:white; border:1px solid var(--line); border-radius:8px; box-shadow:0 6px 22px #1f101522; font-size:13px }
.tip strong { display:block; margin-bottom:4px }
.tip div { display:flex; align-items:center; gap:8px; line-height:1.65 }
.tip i { width:14px; flex:none } .tip b { margin-left:auto; padding-left:14px; font-weight:600; font-variant-numeric:tabular-nums } .own { font-weight:600 }
</style>
