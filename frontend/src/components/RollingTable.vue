<script setup>
import { computed, ref } from 'vue'
// Every fund over the dates on the graph. funds hold the figures of summarise and standing.
const props=defineProps({funds:Array,names:Object,isOwn:Function,hasOwn:Boolean,shown:Function})
const columns=computed(()=>[['name','Fund'],['average','Average'],['low','Lowest to highest'],['negative','Negative returns'],['averageRank','Average rank'],...(props.hasOwn?[['ahead','Days your fund was ahead']]:[]),['q1','Days in Q1, Q2, Q3 and Q4']])
const sort=ref(['average',-1])
const value=(f,key)=>key==='name'?props.names[f.id]:key==='q1'?f.quartiles?.[0]:f[key]
// Funds without a value stay at the end, whichever way the column is sorted.
const rows=computed(()=>{const [key,way]=sort.value;return [...props.funds].sort((a,b)=>{const x=value(a,key),y=value(b,key);return x==null||y==null?(x==null)-(y==null):way*(typeof x==='string'?x.localeCompare(y):x-y)})})
const choose=key=>{sort.value=[key,sort.value[0]===key?-sort.value[1]:['name','averageRank','negative'].includes(key)?1:-1]}
const most=computed(()=>Math.max(0,...props.funds.map(f=>f.count||0)))
const range=computed(()=>{const with_=props.funds.filter(f=>f.count),low=Math.min(...with_.map(f=>f.low)),high=Math.max(...with_.map(f=>f.high));return v=>2+(v-low)/(high-low||1)*96})
const share=v=>v==null?'—':`${v.toFixed(0)}%`
</script>
<template>
  <div class="scroll" tabindex="0" role="region" aria-label="Rolling return summary table"><table>
    <thead><tr><th v-for="[key,label] in columns" :key="key" scope="col" :aria-sort="sort[0]===key?(sort[1]>0?'ascending':'descending'):null"><button type="button" @click="choose(key)">{{ label }}<span v-if="sort[0]===key" aria-hidden="true"> {{ sort[1]>0?'↑':'↓' }}</span></button></th></tr></thead>
    <tbody><tr v-for="f in rows" :key="f.id" :class="{mine:isOwn(f)}"><th scope="row" :title="f.name">{{ names[f.id] }}<small v-if="f.count&&f.count<most*.95">Only {{ f.count }} of {{ most }} NAV dates</small></th>
      <template v-if="f.count"><td>{{ shown(f.average) }}</td><td class="wide"><div class="range"><i :style="{left:`${range(f.low)}%`,width:`${range(f.high)-range(f.low)}%`}"></i><b :style="{left:`${range(f.average)}%`}"></b></div><small>{{ shown(f.low) }} to {{ shown(f.high) }}</small></td><td>{{ shown(f.negative) }}</td><td>{{ f.averageRank?.toFixed(1)??'—' }}</td><td v-if="hasOwn">{{ share(f.ahead) }}</td>
        <td class="wide"><div v-if="f.quartiles" class="split" role="img" :aria-label="f.quartiles.map((v,i)=>`Q${i+1} ${share(v)}`).join(', ')"><template v-for="(v,i) in f.quartiles" :key="i"><i v-if="v" :class="`q${i+1}`" :style="{width:`${v}%`}" :title="`Q${i+1}: ${share(v)}`">{{ v>=16?share(v):'' }}</i></template></div><template v-else>—</template></td></template>
      <td v-else :colspan="columns.length-1" class="none">No return for this period in these dates</td></tr></tbody>
  </table></div>
</template>
<style scoped>
.scroll { overflow:auto; max-height:640px; border-top:1px solid var(--line) }
table { width:100%; border-collapse:separate; border-spacing:0; font-variant-numeric:tabular-nums }
td,th { padding:5px 18px; height:44px; text-align:right; border-bottom:1px solid #eef0f2; font-weight:400; font-size:14px; white-space:nowrap; color:var(--ink); background:white }
thead th { position:sticky; top:0; z-index:1; height:38px; border-color:var(--line) } thead button { border:0; background:none; padding:4px 0; font-size:13px; font-weight:600; color:var(--subtle); cursor:pointer } thead button:hover,[aria-sort] button { color:var(--wine) }
:is(td,th):first-child { position:sticky; left:0; text-align:left } thead th:first-child { z-index:2 }
tr.mine > :is(td,th) { background:#fff7e6; font-weight:600 }
small { display:block; font-size:12px; font-weight:400; color:var(--subtle) } .none { text-align:left; color:var(--subtle) }
.wide { min-width:210px }
.range { position:relative; height:16px } .range i { position:absolute; top:6px; height:4px; border-radius:2px; background:#c3c9d3 } .range b { position:absolute; top:2px; width:12px; height:12px; margin-left:-6px; border-radius:50%; background:var(--subtle); border:2px solid white } .mine .range i { background:#d9a5b0 } .mine .range b { background:var(--wine) }
.split { display:flex; gap:1px; height:20px; border-radius:4px; overflow:hidden } .split i { overflow:hidden; text-align:center; font-style:normal; font-weight:400; font-size:12px; line-height:20px; color:var(--ink) }
.q1 { background:#9fd3b4 } .q2 { background:#dcebc9 } .q3 { background:#fbe0a6 } .q4 { background:#f1b0b1 }
@media(max-width:600px) { :is(td,th):first-child { white-space:normal; max-width:38vw; padding-left:12px } }
</style>
