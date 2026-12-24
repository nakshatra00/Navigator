<script setup>
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { api, formatDate } from './api.js'
import Icon from './components/Icon.vue'
import FundDetail from './components/FundDetail.vue'
import Overview from './pages/Overview.vue'
import Funds from './pages/Funds.vue'
import Peers from './pages/Peers.vue'
import Taxonomy from './pages/Taxonomy.vue'
import Quality from './pages/Quality.vue'
import Returns from './pages/Returns.vue'
import AnchorDates from './pages/AnchorDates.vue'
import ReturnsHistory from './pages/ReturnsHistory.vue'
import Updates from './pages/Updates.vue'
const nav=[{id:'updates',label:'Data Update',icon:'refresh'},{id:'overview',label:'Overview',icon:'grid'},{id:'funds',label:'Fund library',icon:'funds'},{id:'peers',label:'Peer sets',icon:'peers'},{id:'returns',label:'Returns',icon:'returns'},{id:'history',label:'Returns history',icon:'returns'},{id:'rolling',label:'Rolling returns',icon:'returns'},{id:'anchors',label:'Anchor dates',icon:'calendar'},{id:'taxonomy',label:'Classifications',icon:'layers'},{id:'quality',label:'Data quality',icon:'shield'}]
const primaryNav=['returns','history','rolling','peers','funds','updates'].map(id=>nav.find(item=>item.id===id))
const moreNav=nav.filter(item=>!primaryNav.includes(item))
const page=ref('returns'),bootstrap=ref(null),error=ref(''),refreshing=ref(false),fundId=ref(null),toast=ref(''),mobileNav=ref(false),returnsPeer=ref(null)
let timer
const current=computed(()=>nav.find(item=>item.id===page.value)||nav[0])
function syncRoute(){const hash=location.hash.slice(1);page.value=nav.some(item=>item.id===hash)?hash:'returns';mobileNav.value=false}
function navigate(id){location.hash=id;syncRoute()}
async function refresh(){refreshing.value=true;error.value='';try{bootstrap.value=await api('/bootstrap')}catch(e){error.value=e.message}finally{refreshing.value=false}}
function notify(message){toast.value=message;clearTimeout(timer);timer=setTimeout(()=>toast.value='',5000)}
onMounted(()=>{syncRoute();window.addEventListener('hashchange',syncRoute);refresh()})
onUnmounted(()=>{window.removeEventListener('hashchange',syncRoute);clearTimeout(timer)})
</script>
<template>
  <div class="app-shell top-layout"><a href="#main-content" class="skip-link">Skip to content</a>
    <header class="workspace-header">
      <a class="workspace-brand" href="#returns" aria-label="NAVigator home"><span class="workspace-logo" aria-hidden="true"><svg viewBox="0 0 40 40" fill="none"><circle cx="19" cy="21" r="12.5" stroke="currentColor" stroke-opacity=".55" stroke-width="1.4"/><path d="m25.8 13.8-4.4 10.5-9.1 4.1 4.1-9.1 9.4-5.5Z" fill="currentColor"/><path d="m29.8 4.5 1.3 3.4 3.4 1.3-3.4 1.3-1.3 3.4-1.3-3.4-3.4-1.3 3.4-1.3 1.3-3.4Z" fill="currentColor"/></svg></span><span class="workspace-wordmark"><strong>NAV<em>igator</em></strong></span></a>
      <nav class="workspace-nav" aria-label="Main navigation"><a v-for="item in primaryNav" :key="item.id" :href="`#${item.id}`" :class="{active:page===item.id}" :aria-current="page===item.id?'page':undefined">{{ item.label }}</a><details class="nav-more"><summary :class="{active:moreNav.some(item=>item.id===page)}">More <span aria-hidden="true">⌄</span></summary><div class="nav-more-menu"><a v-for="item in moreNav" :key="item.id" :href="`#${item.id}`" :aria-current="page===item.id?'page':undefined" @click="$event.currentTarget.closest('details').open=false">{{ item.label }}</a></div></details></nav>
      <div class="header-status" v-if="bootstrap"><span>NAV <strong>{{ formatDate(bootstrap.latest_nav_date,true) }}</strong></span><span>TER <strong>{{ bootstrap.latest_ter_date ? formatDate(bootstrap.latest_ter_date,true) : '—' }}</strong></span><button class="header-refresh" :disabled="refreshing" @click="refresh"><Icon name="refresh" :size="14" /><span>{{ refreshing?'Refreshing':'Refresh' }}</span></button></div>
    </header>
    <div class="main-shell"><main id="main-content">
      <div v-if="error" class="error-banner" role="alert">{{ error }}<button class="button secondary" @click="refresh">Retry connection</button></div>
      <div v-if="!bootstrap&&!error" class="loading-state"><span class="spinner"></span><h2>Opening workspace…</h2></div>
      <template v-if="bootstrap">
        <Overview v-if="page==='overview'" :bootstrap="bootstrap" @navigate="navigate" />
        <Funds v-else-if="page==='funds'" :bootstrap="bootstrap" @open-fund="fundId=$event" />
        <Peers v-else-if="page==='peers'" :bootstrap="bootstrap" :initial-peer-id="returnsPeer" @changed="refresh" @notify="notify" @open-fund="fundId=$event" @open-returns="returnsPeer=$event;navigate('returns')" />
        <Returns v-else-if="page==='returns'" :bootstrap="bootstrap" :initial-peer-id="returnsPeer" @navigate="navigate" @manage-peer="returnsPeer=$event;navigate('peers')" @notify="notify" />
        <ReturnsHistory v-else-if="page==='history'" :bootstrap="bootstrap" :initial-peer-id="returnsPeer" @navigate="navigate" @manage-peer="returnsPeer=$event;navigate('peers')" />
        <ReturnsHistory v-else-if="page==='rolling'" :bootstrap="bootstrap" :initial-peer-id="returnsPeer" mode="rolling" @navigate="navigate" @manage-peer="returnsPeer=$event;navigate('peers')" />
        <AnchorDates v-else-if="page==='anchors'" @navigate="navigate" @notify="notify" />
        <Taxonomy v-else-if="page==='taxonomy'" :bootstrap="bootstrap" @changed="refresh" @notify="notify" />
        <Updates v-else-if="page==='updates'" :bootstrap="bootstrap" @changed="refresh" />
        <Quality v-else-if="page==='quality'" :bootstrap="bootstrap" />
      </template>
    </main></div>
    <footer class="workspace-footer">
      <div class="footer-inner">
        <div class="footer-brand"><div class="footer-logo"><img src="/aditya-birla-asset-management.png" alt="Aditya Birla Capital Asset Management" /></div><span>Aditya Birla Sun Life AMC Limited</span></div>
        <div class="footer-identity"><span class="footer-kicker"><span class="footer-dot" aria-hidden="true"></span> NAVigator</span><strong>Fixed Income <em>Intelligence</em></strong><span class="footer-caption">Research. Compare. Understand.</span></div>
        <nav class="footer-nav" aria-label="Footer navigation"><span>EXPLORE</span><a href="#returns">Returns <span aria-hidden="true">↗</span></a><a href="#history">Returns history <span aria-hidden="true">↗</span></a><a href="#peers">Peer sets <span aria-hidden="true">↗</span></a></nav>
      </div>
      <div class="footer-bottom"><span>NAVigator</span><span>Fixed income research workspace</span></div>
    </footer>
    <div v-if="toast" class="toast" role="status"><span class="toast-icon"><Icon name="check" :size="17" /></span>{{ toast }}<button class="icon-button" aria-label="Dismiss notification" @click="toast=''">×</button></div>
    <FundDetail v-if="fundId&&bootstrap" :key="fundId" :fund-id="fundId" :bootstrap="bootstrap" @close="fundId=null" @changed="refresh" @notify="notify" />
  </div>
</template>

