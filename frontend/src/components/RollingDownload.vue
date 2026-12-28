<script setup>
import { computed, onUnmounted, ref } from 'vue'
import { api, queryString } from '../api.js'
import { gridDays } from '../grid.js'
import { COMMON, PERIODS, dayParts, rollingSheets } from '../rolling.js'
import { fileName, saveExcel } from '../xlsx.js'
import Modal from './Modal.vue'

const props=defineProps({peerId:Number,peerName:String,basis:String,from:String,to:String,latest:String,earliest:String,members:String,isOwn:Function})
const emit=defineEmits(['close'])
const periods=ref([...COMMON]),kind=ref(props.basis),actual=ref(false),from=ref(props.from),to=ref(props.to)
const busy=ref(false),progress=ref(''),error=ref('')
const problem=computed(()=>!periods.value.length?'Tick at least one period.':!/^(19|20)\d\d-/.test(from.value)||!/^(19|20)\d\d-/.test(to.value)?'Choose both dates.':from.value<props.earliest?'NAVs start in April 2006.':to.value>props.latest?'The last date is after the latest NAV.':from.value>to.value?'The first date must be on or before the last date.':'')
let open=true
onUnmounted(()=>{open=false})
async function save(){
  if(problem.value||busy.value)return
  const chosen=PERIODS.filter(p=>periods.value.includes(p)),first=from.value,last=to.value,parts=dayParts(first,last),basis=kind.value,inFull=actual.value
  busy.value=true;error.value='';let step=0
  try{
    const results=chosen.map(period=>({period,days:[],funds:[]}))
    for(const [start,end] of parts){
      progress.value=`Calculating${parts.length>1?`, step ${++step} of ${parts.length}`:'…'}`
      const grid=await api(`/peers/${props.peerId}/rolling-grid?${queryString({periods:chosen.join(','),start_date:start,end_date:end,membership_as_of:props.members})}`)
      if(!open)return
      for(const r of results){r.days.push(...gridDays(grid,r.period));r.funds=[...new Map([...r.funds,...grid.funds].map(f=>[f.id,f])).values()]}
    }
    progress.value='Writing the file'
    await saveExcel(rollingSheets(results,{peer:props.peerName,basis,actual:inFull,from:first,to:last,members:props.members,isOwn:props.isOwn}),fileName(props.peerName,'rolling returns',chosen.join(' '),basis,first,'to',last))
    if(open)emit('close')
  }catch(e){error.value=e.message}finally{busy.value=false;progress.value=''}
}
</script>
<template>
  <Modal title="Download rolling returns" :subtitle="`${peerName} · every fund, in one Excel file`" @close="emit('close')">
    <form class="body" @submit.prevent="save">
      <fieldset :disabled="busy"><legend>Periods</legend><div class="periods"><label v-for="p in PERIODS" :key="p"><input v-model="periods" type="checkbox" :value="p" />{{ p }}</label></div></fieldset>
      <div class="pair"><label>From<input v-model="from" type="date" :min="earliest" :max="to" :disabled="busy" /></label><label>To<input v-model="to" type="date" :min="from" :max="latest" :disabled="busy" /></label></div>
      <div class="pair"><label>Returns<select v-model="kind" :disabled="busy"><option value="net">Net</option><option value="gross">Estimated gross</option></select></label><label>Shown as<select v-model="actual" :disabled="busy"><option :value="false">Annualised</option><option :value="true">Actual over the period</option></select></label></div>
      <p>The file has a summary with the average, lowest and highest return, the share of negative ones, the average rank and the days in each quartile, then a sheet of daily values for each period.</p>
      <p v-if="error||problem" class="problem" role="alert">{{ error||problem }}</p>
      <div class="go"><span role="status">{{ progress }}</span><button type="submit" class="button primary" :disabled="busy||!!problem">{{ busy?'Preparing…':'Download Excel' }}</button></div>
    </form>
  </Modal>
</template>
<style scoped>
.body { display:grid; gap:18px; padding:20px 24px 22px; font-size:14px }
fieldset { border:0; margin:0; padding:0; min-width:0 } legend,.pair label { font-size:13px; font-weight:600; color:var(--subtle) } legend { padding:0 0 8px }
.periods { display:grid; grid-template-columns:repeat(auto-fill,minmax(80px,1fr)); gap:4px 12px } .periods label { display:flex; align-items:center; gap:8px; min-height:32px; cursor:pointer } .periods input { margin:0; accent-color:var(--wine) }
.pair { display:grid; grid-template-columns:1fr 1fr; gap:14px } .pair label { display:grid; gap:5px; min-width:0 } .pair :is(input,select) { width:100%; min-height:38px; font-weight:400 }
p { margin:0; color:var(--subtle); font-size:13px } .problem { color:#b3202f }
.go { display:flex; align-items:center; justify-content:flex-end; gap:14px } .go span { margin-right:auto; font-size:13px; color:var(--subtle) }
</style>
