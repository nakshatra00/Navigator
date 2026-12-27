<script setup>
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { api, queryString } from '../api.js'
import { fileName, saveExcel } from '../xlsx.js'
import DataHead from '../components/DataHead.vue'
import Pagination from '../components/Pagination.vue'
const props=defineProps({bootstrap:Object})
// What each check means, in the order most worth a look.
const KINDS={
  ter_and_nav_gap_differ:['TER and NAV disagree','The gap between Direct and Regular returns does not match the gap between their TERs. The TER may be linked to the wrong fund.'],
  ter_not_linked:['TER without a fund','AMFI published a TER under a name that is not in its NAV files, so no fund shows it.'],
  ter_published_twice:['TER published twice','AMFI published two different TERs for the same fund, plan and day.'],
  nav_revised_by_amfi:['NAV corrected by AMFI','AMFI changed a NAV after publishing it. The app uses the newer value.'],
  ter_row_unusable:['TER row not usable','The row has a value that cannot be right, such as a negative TER.'],
  nav_row_unusable:['NAV row not usable','Mostly days when AMFI wrote N.A. instead of a NAV. Nothing is filled in for them.'],
}
const label=k=>KINDS[k]?.[0]||k.replaceAll('_',' ').replace(/^./,c=>c.toUpperCase())
const kinds=computed(()=>[...props.bootstrap.issue_counts].sort((a,b)=>((Object.keys(KINDS).indexOf(a.kind)+1)||99)-((Object.keys(KINDS).indexOf(b.kind)+1)||99)))
const kind=ref(kinds.value[0]?.kind||''),page=ref(1),data=ref({items:[],total:0}),error=ref(''),loading=ref(false),saving=ref(false)
const count=n=>(n||0).toLocaleString('en-IN'),PAGES=100
let request=0,open=true
async function load(){error.value='';const id=++request;loading.value=true;try{const result=await api(`/issues?${queryString({kind:kind.value,page:page.value})}`);if(id===request)data.value=result}catch(e){if(id===request)error.value=e.message}finally{if(id===request)loading.value=false}}
function choose(value){kind.value=value;data.value={items:[],total:0};if(page.value===1)load();else page.value=1}
const source=item=>item.source_id?`File ${item.source_id}, row ${item.source_row}`:''
async function save(){
  saving.value=true;error.value=''
  try{
    const items=[],wanted=kind.value
    for(let p=1,total=1;(p-1)*30<total&&p<=PAGES;p++){const r=await api(`/issues?${queryString({kind:wanted,page:p})}`);if(!open)return;items.push(...r.items);total=r.total}
    await saveExcel([{name:'Data quality',rows:[['Check','Fund or reason','Detail','Source file','Row'],...items.map(i=>[label(i.kind),i.entity,i.detail,i.source_id,i.source_row])],filter:true}],fileName('Data quality',wanted?label(wanted):'all'))
  }catch(e){error.value=e.message}finally{saving.value=false}
}
watch(page,load);onMounted(load);onUnmounted(()=>{request++;open=false})
</script>
<template>
  <DataHead page="quality" />
  <div class="two-pane">
    <aside class="sheet-card pick-list" aria-label="Checks"><button v-for="item in kinds" :key="item.kind" type="button" class="pick-item" :aria-pressed="kind===item.kind" @click="choose(item.kind)"><span>{{ label(item.kind) }}</span><small>{{ count(item.count) }}</small></button><button type="button" class="pick-item" :aria-pressed="!kind" @click="choose('')"><span>Everything</span><small>{{ count(bootstrap.stats.open_issues) }}</small></button></aside>
    <section class="sheet-card">
      <div class="card-head"><div><h2>{{ kind?label(kind):'Everything' }}</h2><p>{{ kind?KINDS[kind]?.[1]:'Every row from AMFI that could not be used or needs care.' }}</p></div><div class="card-actions"><button type="button" class="button secondary" :disabled="saving||loading||!data.total" :title="data.total>PAGES*30?`The first ${count(PAGES*30)} rows`:undefined" @click="save">{{ saving?'Preparing…':data.total>PAGES*30?`Export first ${count(PAGES*30)} to Excel`:'Export to Excel' }}</button></div></div>
      <div class="error-banner" role="alert" v-if="error">{{ error }}<button class="text-button" @click="load">Retry</button></div>
      <div class="grid-scroll gap" :class="{busy:loading&&data.items.length}"><table class="grid"><thead><tr><th v-if="!kind">Check</th><th>{{ /row_unusable$/.test(kind)?'Reason':'Fund' }}</th><th>Detail</th><th>Source</th></tr></thead><tbody>
        <tr v-for="(item,i) in data.items" :key="`${item.id}-${i}`"><td v-if="!kind">{{ label(item.kind) }}</td><td class="wrap">{{ item.entity }}</td><td class="wrap">{{ item.detail }}</td><td class="soft">{{ source(item)||'Mapping check' }}</td></tr>
        <tr v-if="!data.items.length"><td colspan="4" class="nothing">{{ loading?'Loading…':'Nothing to check here.' }}</td></tr></tbody></table></div>
      <Pagination v-if="data.total>30" :page="page" :total="data.total" @change="page=$event" />
      <p class="line-note">{{ count(bootstrap.stats.funds-bootstrap.stats.funds_with_expenses) }} of {{ count(bootstrap.stats.funds) }} funds have no TER, mostly older or closed ones. A published zero NAV is kept and shown as it is.</p>
    </section>
  </div>
</template>
<style scoped>.gap { margin-top:12px }</style>
