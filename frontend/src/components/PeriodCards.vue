<script setup>
import { computed } from 'vue'
import { firstOn, lastOn, lineRuns } from '../chartHistory.js'
import { COMMON, quartileOf } from '../rolling.js'
// Your fund in every common period on the last day shown, or the median when the peer set has none of your funds.
const props=defineProps({grid:Object,from:String,to:String,basis:String,ownId:Number,modelValue:String})
const emit=defineEmits(['update:modelValue'])
const cards=computed(()=>{
  const {dates,funds,periods}=props.grid,k=funds.findIndex(f=>f.id===props.ownId),a=firstOn(dates,props.from),b=Math.max(a,lastOn(dates,props.to)),rankKey=props.basis==='gross'?'gross_rank':'rank'
  return COMMON.map(period=>{
    const part=periods[period],values=part[props.basis],count=values.reduce((n,row)=>n+(row[b]!=null),0)
    if(k<0)return {period,value:part[`${props.basis}_cutoffs`][b]?.[1],count}
    const ranks=part[rankKey][k].slice(a,b+1),rank=ranks.at(-1),low=Math.max(2,...ranks.filter(r=>r!=null))
    return {period,value:values[k][b],rank,count,quartile:quartileOf(rank,count),
      lines:lineRuns(ranks).map(run=>run.map(i=>`${(i/Math.max(1,ranks.length-1)*100).toFixed(1)},${(2+(ranks[i]-1)/(low-1)*20).toFixed(1)}`).join(' '))}
  })
})
const percent=v=>v==null?'—':`${v.toFixed(2)}%`
</script>
<template>
  <div class="cards" role="group" aria-label="Rolling period">
    <button v-for="c in cards" :key="c.period" type="button" :aria-pressed="modelValue===c.period" :title="c.lines?'The line is your fund’s rank over the dates shown, best at the top.':''" @click="emit('update:modelValue',c.period)">
      <span><b>{{ c.period }}</b><i v-if="c.quartile" :class="`q${c.quartile}`">Q{{ c.quartile }}</i></span>
      <strong>{{ percent(c.value) }}</strong>
      <span>{{ c.lines?(c.rank==null?'No history':`Rank ${c.rank} of ${c.count}`):`Median of ${c.count}` }}</span>
      <svg v-if="c.lines" viewBox="0 0 100 24" preserveAspectRatio="none" aria-hidden="true"><polyline v-for="(p,i) in c.lines" :key="i" :points="p" /></svg>
    </button>
  </div>
</template>
<style scoped>
.cards { display:grid; grid-template-columns:repeat(6,minmax(0,1fr)); gap:10px; margin-bottom:12px }
button { display:grid; gap:1px; text-align:left; padding:9px 13px 8px; background:white; border:2px solid transparent; border-radius:10px; color:var(--ink); font-size:13px; cursor:pointer }
button:hover { border-color:#ffffff80; background:#fffdf8 } button[aria-pressed=true] { background:var(--ivory); border-color:var(--gold) } button:focus-visible { outline:2px solid var(--gold); outline-offset:2px }
span { display:flex; justify-content:space-between; align-items:center; color:var(--subtle) } b { font-size:15px; color:var(--ink) }
i { font-style:normal; font-weight:600; color:var(--ink); border-radius:5px; padding:0 7px } .q1 { background:#9fd3b4 } .q2 { background:#dcebc9 } .q3 { background:#fbe0a6 } .q4 { background:#f1b0b1 }
strong { font-size:19px; font-weight:600; font-variant-numeric:tabular-nums }
svg { width:100%; height:24px; margin-top:4px } polyline { fill:none; stroke:#870e25; stroke-width:1.5; vector-effect:non-scaling-stroke }
@media(max-width:900px) { .cards { grid-template-columns:repeat(3,minmax(0,1fr)) } }
@media(max-width:480px) { .cards { grid-template-columns:repeat(2,minmax(0,1fr)) } }
</style>
