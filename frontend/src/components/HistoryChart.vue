<script setup>
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { formatDate } from '../api.js'
import { dateTicks, historyIndex, lineRuns, niceTicks, rankTicks } from '../chartHistory.js'
// series: {id, name, label, color, own, dashed, values}, one value for each date
const props=defineProps({dates:Array,series:Array,kind:String,zero:Boolean,focus:[Number,String],shown:Function,label:String,empty:Array,spread:Array})
const box=ref(null),width=ref(900),height=ref(400),hover=ref(null)
const pad={top:14,bottom:30,left:62}
const right=computed(()=>props.series.some(s=>s.label)?38:16)
let observer
onMounted(()=>{observer=new ResizeObserver(([e])=>{width.value=Math.max(280,e.contentRect.width);height.value=Math.max(240,e.contentRect.height)});observer.observe(box.value)})
onUnmounted(()=>observer?.disconnect())
watch(()=>[props.dates,props.kind],()=>{hover.value=null})
const rank=computed(()=>props.kind==='rank')
const ticks=computed(()=>{
  let min=Infinity,max=-Infinity
  for(const s of props.series)for(const v of s.values)if(v!=null&&Number.isFinite(v)){if(v<min)min=v;if(v>max)max=v}
  for(const b of props.spread||[])if(b){min=Math.min(min,b[0]);max=Math.max(max,b[1])}
  if(min===Infinity)return []
  if(rank.value)return rankTicks(Math.max(max,2))
  if(props.zero){min=Math.min(0,min);max=Math.max(0,max)}
  return niceTicks(min,max)
})
const range=computed(()=>{
  if(!rank.value)return [ticks.value[0],ticks.value.at(-1)]
  return [Math.max(2,...props.series.flatMap(s=>lineRuns(s.values).flat().map(i=>s.values[i]))),1]
})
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
const bands=computed(()=>lineRuns((props.empty||[]).map(e=>e?1:null)).map(run=>({x:x(Math.max(0,run[0]-.5)),width:x(Math.min(props.dates.length-1,run.at(-1)+.5))-x(Math.max(0,run[0]-.5))})))
const areas=computed(()=>ticks.value.length&&props.spread?lineRuns(props.spread.map(b=>b?1:null)).map(run=>[...run.map(i=>`${x(i).toFixed(1)},${y(props.spread[i][1]).toFixed(1)}`),...run.slice().reverse().map(i=>`${x(i).toFixed(1)},${y(props.spread[i][0]).toFixed(1)}`)].join(' ')):[])
const tip=computed(()=>{
  if(hover.value===null)return null
  const rows=props.series.map(s=>({...s,value:s.values[hover.value]}))
  const missing=v=>v==null||!Number.isFinite(v)
  rows.sort((a,b)=>missing(a.value)||missing(b.value)?missing(a.value)-missing(b.value):(rank.value?1:-1)*(a.value-b.value))
  const at=x(hover.value)
  return {rows,at,style:at>pad.left+inner.value/2?{right:`${width.value-at+14}px`}:{left:`${at+14}px`}}
})
function point(event){const r=event.currentTarget.getBoundingClientRect(),k=r.width/width.value;hover.value=historyIndex(event.clientX,r.left+pad.left*k,inner.value*k,props.dates.length)}
function key(event){
  const last=props.dates.length-1,now=hover.value??last
  const next={ArrowLeft:now-1,ArrowRight:now+1,Home:0,End:last}[event.key]
  if(next===undefined)return
  event.preventDefault();hover.value=Math.max(0,Math.min(last,next))
}
</script>
<template>
  <div ref="box" class="plot">
    <svg v-if="ticks.length" :viewBox="`0 0 ${width} ${height}`" tabindex="0" role="slider" :aria-label="`${label}. Use the arrow keys to read each date.`" aria-valuemin="0" :aria-valuemax="dates.length-1" :aria-valuenow="hover??dates.length-1" :aria-valuetext="tip?`${formatDate(dates[hover])}: ${tip.rows.map(r=>`${r.name} ${shown(r.value)}`).join(', ')}`:formatDate(dates.at(-1))"
      @pointermove="point" @pointerdown="point" @pointerleave="e=>{if(e.pointerType==='mouse')hover=null}" @keydown="key" @blur="hover=null">
      <rect v-for="(b,i) in bands" :key="`b${i}`" :x="b.x" :y="pad.top" :width="b.width" :height="height-pad.top-pad.bottom" class="band" />
      <polygon v-for="(a,i) in areas" :key="`a${i}`" :points="a" class="spread" />
      <g v-for="t in ticks" :key="t"><line :x1="pad.left" :x2="width-right" :y1="y(t)" :y2="y(t)" :class="{base:t===0&&!rank}" /><text :x="pad.left-12" :y="y(t)+4" text-anchor="end">{{ tickText(t) }}</text></g>
      <text v-for="m in dateMarks" :key="m.i" :x="x(m.i)" :y="height-8" :text-anchor="m.i===0?'start':'middle'">{{ m.text }}</text>
      <g v-for="s in lines" :key="s.id" :class="{faded:focus!=null&&s.id!==focus}"><template v-for="(run,i) in s.runs" :key="i"><polyline v-if="run.length>1" :points="run.join(' ')" :stroke="s.color" :stroke-width="s.own||s.id===focus?3:s.dashed?1.5:2" :stroke-dasharray="s.dashed||null" /><circle v-else :cx="run[0].split(',')[0]" :cy="run[0].split(',')[1]" r="4" :fill="s.color" /></template></g>
      <text v-for="l in endLabels" :key="l.text" :x="width-right+8" :y="l.y+4" class="end">{{ l.text }}</text>
      <template v-if="tip"><line class="cross" :x1="tip.at" :x2="tip.at" :y1="pad.top" :y2="height-pad.bottom" /><template v-for="r in tip.rows" :key="r.id"><circle v-if="r.value!=null&&!r.dashed" :cx="tip.at" :cy="y(r.value)" r="4.5" :fill="r.color" stroke="white" stroke-width="2" /></template></template>
    </svg>
    <p v-else class="none">{{ series.length?'No values are available for these funds and dates.':'Choose a fund to draw its line.' }}</p>
    <div v-if="tip" class="tip" :style="tip.style"><strong>{{ formatDate(dates[hover]) }}</strong><div v-for="r in tip.rows" :key="r.id" :class="{own:r.own}"><i :style="r.dashed?{borderTop:`2px dashed ${r.color}`}:{background:r.color,height:'3px'}"></i><span>{{ r.name }}</span><b>{{ shown(r.value) }}</b></div></div>
  </div>
</template>
<style scoped>
.plot { position:relative; min-width:0; height:100%; min-height:240px }
svg { position:absolute; inset:0; width:100%; height:100%; display:block; touch-action:pan-y; outline-offset:-2px }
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
