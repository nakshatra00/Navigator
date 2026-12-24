<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { api } from '../api.js'
import Icon from '../components/Icon.vue'
import PeerComparison from '../components/PeerComparison.vue'

const props=defineProps({bootstrap:Object,initialPeerId:Number})
const emit=defineEmits(['navigate','notify','managePeer'])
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
onMounted(load)
watch(()=>props.initialPeerId,value=>{if(value)selectedId.value=value})
watch(()=>props.bootstrap,load)
</script>
<template>
  <div class="page-heading"><div><h1>Returns comparison</h1></div><div class="heading-tools"><span class="pill">Direct Growth</span><a class="sheet-link" href="#history">View returns history<Icon class="next-icon" name="arrow" :size="16" /></a></div></div>
  <div v-if="error" class="error-banner" role="alert">{{ error }}<button class="text-button" @click="load">Retry</button></div>
  <section v-if="activePeers.length" class="returns-sheet">
    <div class="sheet-peer"><label>Peer set<select v-model="selectedId" aria-label="Select peer set"><option v-for="peer in activePeers" :key="peer.id" :value="peer.id">{{ peer.name }}</option></select></label><span v-if="selected" class="sheet-category">{{ selected.subcategory }}</span><button class="sheet-link" @click="emit('managePeer',Number(selectedId))">Manage funds<Icon class="next-icon" name="arrow" :size="16" /></button></div>
    <PeerComparison v-if="selected" :key="selected.id" :peer-id="selected.id" :bootstrap="bootstrap" @notify="emit('notify',$event)" />
  </section>
  <section v-else class="panel empty-workspace"><h2>{{ loading?'Loading peer sets…':'Create a peer set to compare returns.' }}</h2><button class="button primary" @click="emit('navigate','peers')">Open peer sets</button></section>
</template>
