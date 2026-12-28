<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { api } from '../api.js'
import PeerComparison from '../components/PeerComparison.vue'
import { neighbour, peerKeys, useKeys } from '../keys.js'
import ReturnHistory from '../components/ReturnHistory.vue'

const props=defineProps({bootstrap:Object,initialPeerId:Number,view:String,chooseDates:Boolean})
const emit=defineEmits(['navigate','notify','managePeer','openFund','choose','datesOpened'])
const peers=ref([]),selectedId=ref(props.initialPeerId||Number(props.bootstrap.settings.banking_comparison_peer_id)||''),error=ref(''),loading=ref(true)
const activePeers=computed(()=>peers.value.filter(p=>!p.archived&&!p.category_archived&&!p.subcategory_archived))
const selected=computed(()=>activePeers.value.find(p=>p.id===Number(selectedId.value)))
async function load(){
  error.value='';loading.value=true
  try{
    peers.value=await api(`/peers?as_of=${props.bootstrap.today}`)
    if(!activePeers.value.some(p=>p.id===Number(selectedId.value))) selectedId.value=activePeers.value[0]?.id||''
  }catch(e){error.value=e.message}finally{loading.value=false}
}
// The period, basis and date stay the same from one peer set to the next.
const keep={}
useKeys(peerKeys(step=>{const next=neighbour(activePeers.value.map(p=>p.id),Number(selectedId.value),step);if(next)selectedId.value=next}))
onMounted(load)
watch(selectedId,id=>{if(id)emit('choose',Number(id))})
watch(()=>props.initialPeerId,value=>{if(value)selectedId.value=value})
watch(()=>props.bootstrap,load)
</script>
<template>
  <h1 class="sr-only">{{ view==='history'?'Returns history':'Returns' }}</h1>
  <span class="sr-only" role="status">{{ selected?.name }}</span>
  <div v-if="error" class="error-banner" role="alert">{{ error }}<button class="text-button" @click="load">Retry</button></div>
  <component :is="view==='history'?ReturnHistory:PeerComparison" v-if="selected" :key="view==='history'?'history':selected.id" :peer-id="selected.id" :bootstrap="bootstrap" v-bind="view==='history'?{}:{chooseDates,keep,onDatesOpened:()=>emit('datesOpened')}" @notify="emit('notify',$event)" @manage-peer="emit('managePeer',$event)" @open-fund="emit('openFund',$event)">
    <select v-model="selectedId" class="peer-title" data-peers title="Shift + up or down for the previous or next peer set" aria-label="Peer set"><option v-for="peer in activePeers" :key="peer.id" :value="peer.id" :data-note="`${peer.member_count} fund${peer.member_count===1?'':'s'}`">{{ peer.name }}</option></select>
  </component>
  <section v-else-if="!error" class="panel empty-workspace"><h2>{{ loading?'Loading peer sets…':'Create a peer set to compare returns.' }}</h2><button v-if="!loading" class="button primary" @click="emit('navigate','peers')">Open peer sets</button></section>
</template>
<style scoped>
/* The peer set is the page title and the way to change it. */
.top-layout .peer-title { field-sizing:content; width:auto; max-width:100%; border:0; background-color:transparent; color:white; font-size:25px; font-weight:600; letter-spacing:-.4px; padding:2px 4px 2px 0; cursor:pointer }
.top-layout .peer-title:hover { color:var(--gold) }
@supports not (appearance:base-select) { .peer-title option { color:var(--ink); background:white; font-size:15px; letter-spacing:0 } }
</style>
