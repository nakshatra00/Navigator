<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { api } from '../api.js'
import ReturnHistory from '../components/ReturnHistory.vue'
const props=defineProps({bootstrap:Object,initialPeerId:Number,mode:{type:String,default:'anchor'}})
const emit=defineEmits(['navigate','managePeer'])
const historyMode=ref(props.mode==='rolling'?'rolling':'daily')
const peers=ref([]),selectedId=ref(props.initialPeerId||Number(props.bootstrap.settings.banking_comparison_peer_id)||''),error=ref(''),loading=ref(true)
const active=computed(()=>peers.value.filter(p=>!p.archived&&!p.category_archived&&!p.subcategory_archived))
const selected=computed(()=>active.value.find(p=>p.id===Number(selectedId.value)))
async function load(){loading.value=true;error.value='';try{peers.value=await api(`/peers?as_of=${props.bootstrap.today}`);if(!selected.value)selectedId.value=active.value[0]?.id||''}catch(e){error.value=e.message}finally{loading.value=false}}
onMounted(load)
watch(()=>props.bootstrap,load)
</script>
<template>
  <div class="returns-title"><div><p class="section-kicker">PERFORMANCE OVER TIME</p><h1>{{ mode==='rolling'?'Rolling returns':'Returns history' }}</h1><p>{{ mode==='rolling'?'Track returns, ranks and quartile gaps over moving periods.':'Chart daily changes, rolling periods or returns from a fixed start date.' }}</p></div><a class="sheet-link" href="#returns">← Back to comparison</a></div>
  <div v-if="error" class="error-banner" role="alert">{{ error }}<button class="text-button" @click="load">Retry</button></div>
  <section v-if="active.length" class="returns-sheet">
    <div class="sheet-peer"><label>Peer set<select v-model="selectedId" aria-label="Select peer set"><option v-for="peer in active" :key="peer.id" :value="peer.id">{{ peer.name }}</option></select></label><span v-if="selected" class="sheet-category">{{ selected.subcategory }}</span><button class="sheet-link" @click="emit('managePeer',Number(selectedId))">Manage funds →</button></div>
    <div v-if="mode!=='rolling'" class="history-mode" aria-label="History calculation type"><span>Show</span><div class="basis-toggle"><button type="button" :class="{active:historyMode==='daily'}" :aria-pressed="historyMode==='daily'" @click="historyMode='daily'">Daily change</button><button type="button" :class="{active:historyMode==='rolling'}" :aria-pressed="historyMode==='rolling'" @click="historyMode='rolling'">Rolling period</button><button type="button" :class="{active:historyMode==='anchor'}" :aria-pressed="historyMode==='anchor'" @click="historyMode='anchor'">Fixed start date</button></div></div>
    <ReturnHistory v-if="selected" :key="`${selected.id}-${historyMode}`" :peer-id="selected.id" :bootstrap="bootstrap" :mode="historyMode" />
  </section>
  <section v-else class="panel empty-workspace"><h2>{{ loading?'Loading peer sets…':'Create a peer set to view history.' }}</h2><button class="button primary" @click="emit('navigate','peers')">Open peer sets</button></section>
</template>
