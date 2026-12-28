<script setup>
import { computed, onUnmounted, ref } from 'vue'
import { formatDate } from '../api.js'
import { dateTicks, lineRuns } from '../chartHistory.js'
// Your fund over every loaded day, with a window to drag. modelValue is [first, last] as positions in dates.
const props=defineProps({dates:Array,values:Array,modelValue:Array,minimum:{type:Number,default:6}})
const emit=defineEmits(['update:modelValue','grab'])
const box=ref(null),last=computed(()=>Math.max(1,props.dates.length-1))
const at=i=>i/last.value*100
const path=computed(()=>{
  const real=props.values.filter(Number.isFinite);if(!real.length)return []
  const low=Math.min(...real),high=Math.max(...real),y=v=>36-(high===low?.5:(v-low)/(high-low))*30
  return lineRuns(props.values).map(run=>run.map(i=>`${(i/last.value*1000).toFixed(1)},${y(props.values[i]).toFixed(1)}`).join(' '))
})
const years=computed(()=>dateTicks(props.dates,6).filter(i=>at(i)<96).map(i=>({at:at(i),text:new Date(`${props.dates[i]}T12:00:00`).toLocaleDateString('en-IN',{month:'short',year:'numeric'})})))
function move(kind,delta,from=props.modelValue){
  let [a,b]=from
  if(kind==='both'){const d=Math.max(-a,Math.min(last.value-b,delta));a+=d;b+=d}
  else if(kind==='a')a=Math.max(0,Math.min(b-props.minimum,a+delta))
  else b=Math.min(last.value,Math.max(a+props.minimum,b+delta))
  emit('update:modelValue',[a,b])
}
let stop
function drag(event,kind){
  const start=event.clientX,from=[...props.modelValue],width=box.value.clientWidth,target=event.currentTarget
  emit('grab');target.setPointerCapture(event.pointerId);event.preventDefault();target.focus()
  const onMove=e=>move(kind,Math.round((e.clientX-start)/width*last.value),from)
  stop=()=>{target.removeEventListener('pointermove',onMove);target.removeEventListener('pointerup',stop);target.removeEventListener('pointercancel',stop)}
  target.addEventListener('pointermove',onMove);target.addEventListener('pointerup',stop);target.addEventListener('pointercancel',stop)
}
function key(event,kind){
  const step={ArrowLeft:-1,ArrowRight:1,PageDown:-30,PageUp:30,Home:-1e6,End:1e6}[event.key]
  if(step){event.preventDefault();emit('grab');move(kind,event.shiftKey?step*7:step)}
}
onUnmounted(()=>stop?.())
</script>
<template>
  <div class="rangebar"><div ref="box" class="track">
    <svg viewBox="0 0 1000 40" preserveAspectRatio="none" aria-hidden="true"><polyline v-for="(p,i) in path" :key="i" :points="p" /></svg>
    <i class="shade" :style="{left:0,width:at(modelValue[0])+'%'}"></i><i class="shade" :style="{left:at(modelValue[1])+'%',right:0}"></i>
    <button type="button" class="window" :style="{left:at(modelValue[0])+'%',width:at(modelValue[1])-at(modelValue[0])+'%'}" aria-label="Move the dates shown. Use the arrow keys." @pointerdown="drag($event,'both')" @keydown="key($event,'both')"></button>
    <button v-for="(kind,n) in ['a','b']" :key="kind" type="button" class="handle" role="slider" :style="{left:at(modelValue[n])+'%'}" :aria-label="n?'Last date shown':'First date shown'" aria-valuemin="0" :aria-valuemax="last" :aria-valuenow="modelValue[n]" :aria-valuetext="formatDate(dates[modelValue[n]])" @pointerdown="drag($event,kind)" @keydown="key($event,kind)"></button>
  </div><div class="years" aria-hidden="true"><span v-for="y in years" :key="y.at" :style="{left:y.at+'%'}">{{ y.text }}</span></div></div>
</template>
<style scoped>
.rangebar { margin:4px 38px 4px 62px; user-select:none }
.track { position:relative; height:44px; background:#f5f6f8; border-radius:6px }
svg { position:absolute; inset:2px 0; width:100%; height:40px }
polyline { fill:none; stroke:#870e25; stroke-width:1.5; vector-effect:non-scaling-stroke }
.shade { position:absolute; top:0; bottom:0; background:#ffffffb8 }
.window { position:absolute; top:0; bottom:0; padding:0; border:solid #c98d2e; border-width:2px 0; border-radius:0; background:#ffce701f; cursor:grab; touch-action:none }
.window:active { cursor:grabbing }
.handle { position:absolute; top:-2px; bottom:-2px; width:14px; margin-left:-7px; padding:0; border:0; border-radius:4px; background:#870e25; cursor:ew-resize; touch-action:none }
.handle::before { content:""; position:absolute; inset:15px 5px; border:solid #ffffffb0; border-width:0 1px }
.handle::after { content:""; position:absolute; inset:-4px -8px }
.years { position:relative; height:18px; font-size:12px; color:var(--subtle) } .years span { position:absolute; top:3px; white-space:nowrap }
</style>
