<script setup>
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { api, formatDate } from './api.js'
import Icon from './components/Icon.vue'
import FundDetail from './components/FundDetail.vue'
import BrandPair from './components/BrandPair.vue'
import Logo from './components/Logo.vue'
import KeyHelp from './components/KeyHelp.vue'
import { useKeys } from './keys.js'
import SiteFooter from './components/SiteFooter.vue'
import Landing from './pages/Landing.vue'
import Funds from './pages/Funds.vue'
import Peers from './pages/Peers.vue'
import Taxonomy from './pages/Taxonomy.vue'
import Quality from './pages/Quality.vue'
import Returns from './pages/Returns.vue'
import Updates from './pages/Updates.vue'
import Downloads from './pages/Downloads.vue'
const nav=[{id:'returns',label:'Returns',icon:'returns'},{id:'history',label:'Returns history',icon:'history'},{id:'downloads',label:'Download NAV',icon:'download'},{id:'peers',label:'Peer sets',icon:'peers'},{id:'funds',label:'Fund library',icon:'funds'},{id:'updates',label:'Data',icon:'database',pages:['updates','quality','taxonomy']}]
const onPage=item=>(item.pages||[item.id]).includes(page.value),pages=nav.flatMap(item=>item.pages||[item.id])
// Pages that moved, so that saved links still work.
const moved={rolling:'history',overview:'updates',anchors:'returns'},chooseDates=ref(false)
const page=ref(location.hash?'returns':'home'),bootstrap=ref(null),error=ref(''),refreshing=ref(false),fundId=ref(null),toast=ref(''),mobileNav=ref(false),returnsPeer=ref(null)
const navRegion=ref(null), menuTrigger=ref(null)

function closeNavigation(event){
  if(event?.type==='keydown'){
    if(event.key!=='Escape' || !mobileNav.value)return
    menuTrigger.value?.focus()
  } else if(event && navRegion.value?.contains(event.target))return
  mobileNav.value=false
}
const highlight=ref(null)
let navObserver
function positionHighlight(){
  const nav=navRegion.value
  const active=nav?.querySelector('.mast-link[aria-current]')
  const target=active?.offsetWidth ? active : menuTrigger.value
  if(!target || !nav)return
  highlight.value={width:target.offsetWidth+'px',transform:'translateX('+target.offsetLeft+'px)'}
}
watch(page,positionHighlight,{flush:'post'})
let timer
function syncRoute(){const asked=location.hash.slice(1),hash=moved[asked]||asked;if(asked==='anchors')chooseDates.value=true
  page.value=!hash?'home':pages.includes(hash)?hash:'returns';mobileNav.value=false}
function navigate(id){location.hash=id;syncRoute()}
async function refresh(){refreshing.value=true;error.value='';try{bootstrap.value=await api('/bootstrap')}catch(e){error.value=e.message}finally{refreshing.value=false}}
function notify(message){toast.value=message;clearTimeout(timer);timer=setTimeout(()=>toast.value='',5000)}
const help=ref(false),inside=run=>()=>page.value==='home'?false:run()
useKeys({
  ...Object.fromEntries(nav.map((item,i)=>[String(i+1),()=>navigate(item.id)])),
  // A link or button that has the focus keeps its own Enter.
  Enter:event=>page.value==='home'&&!event.target.closest('a,button')?navigate('returns'):false,
  '?':inside(()=>{help.value=true}),
  '/':inside(()=>{const box=document.querySelector('#main-content input[type=search]');if(!box)return false;box.focus();box.select()}),
})
onMounted(()=>{
  document.addEventListener('pointerdown',closeNavigation)
  document.addEventListener('focusin',closeNavigation)
  document.addEventListener('keydown',closeNavigation)
  navObserver=new ResizeObserver(positionHighlight)
  navObserver.observe(navRegion.value)
  syncRoute();window.addEventListener('hashchange',syncRoute);refresh()})
onUnmounted(()=>{
  navObserver?.disconnect()
  document.removeEventListener('pointerdown',closeNavigation)
  document.removeEventListener('focusin',closeNavigation)
  document.removeEventListener('keydown',closeNavigation)
  window.removeEventListener('hashchange',syncRoute);clearTimeout(timer)})
</script>
<template>
  <Landing v-if="page==='home'" :latest="bootstrap" />
  <div v-show="page!=='home'" class="app-shell top-layout"><a href="#main-content" class="skip-link" @click.prevent="$refs.content.focus()">Skip to content</a>
    <header class="masthead">
      <a class="mast-brand" href="#" aria-label="NAVigator home">
        <Logo simple />
      </a>
      <nav ref="navRegion" class="mast-nav" aria-label="Main navigation">
        <a v-for="item in nav" :key="item.id" class="mast-link" :href="'#'+item.id"
           :aria-current="onPage(item)?'page':undefined" @click="mobileNav=false">{{ item.label }}</a>
        <button ref="menuTrigger" class="mast-menu" :aria-expanded="mobileNav" aria-controls="workspace-links" @click="mobileNav=!mobileNav">
          Menu
          <Icon name="chevron" :size="14" />
        </button>
        <span v-if="highlight" aria-hidden="true" class="nav-indicator" :style="highlight"></span>
        <div v-show="mobileNav" id="workspace-links">
          <a v-for="item in nav" :key="item.id" :href="'#'+item.id" :aria-current="onPage(item)?'page':undefined" @click="mobileNav=false"><Icon :name="item.icon" :size="16" />{{ item.label }}</a>
        </div>
      </nav>
      <div class="mast-dates" v-if="bootstrap">
        <span v-for="key in ['nav','ter']" :key="key" :title="formatDate(bootstrap['latest_'+key+'_date'])">
          {{ key.toUpperCase() }} <strong>{{ formatDate(bootstrap['latest_'+key+'_date'],true) }}</strong>
        </span>
        <button class="mast-keys" aria-label="Keyboard controls" title="Keyboard controls (?)" @click="help=true">?</button>
        <button :disabled="refreshing" @click="refresh" aria-label="Refresh workspace" title="Refresh workspace">
          <Icon name="refresh" :size="16" />
        </button>
      </div>
    </header>
    <div class="main-shell"><main id="main-content" ref="content" tabindex="-1" :data-view="page">
      <div v-if="error" class="error-banner" role="alert">{{ error }}<button class="button secondary" @click="refresh">Retry connection</button></div>
      <div v-if="!bootstrap&&!error" class="loading-state" role="status">
        <BrandPair class="opening-brand" />
        <svg class="market-loader" viewBox="0 0 108 48" aria-hidden="true">
        <path d="M3 37 25 19 41 29 63 10 78 22 104 4" />
        <path d="M3 37 25 19 41 29 63 10 78 22 104 4" pathLength="100" />
      </svg><h2>Opening workspace…</h2></div>
      <template v-if="bootstrap && page!=='home'">
        <Funds v-if="page==='funds'" :bootstrap="bootstrap" @open-fund="fundId=$event" />
        <Peers v-else-if="page==='peers'" :bootstrap="bootstrap" :initial-peer-id="returnsPeer" @choose="returnsPeer=$event" @changed="refresh" @notify="notify" @open-fund="fundId=$event" @open-returns="returnsPeer=$event;navigate('returns')" />
        <Returns v-else-if="page==='returns'||page==='history'" :view="page" :choose-dates="chooseDates" @dates-opened="chooseDates=false" @choose="returnsPeer=$event" @open-fund="fundId=$event" :bootstrap="bootstrap" :initial-peer-id="returnsPeer" @navigate="navigate" @manage-peer="returnsPeer=$event;navigate('peers')" @notify="notify" />
        <Taxonomy v-else-if="page==='taxonomy'" :bootstrap="bootstrap" @changed="refresh" @notify="notify" />
        <Updates v-else-if="page==='updates'" :bootstrap="bootstrap" @changed="refresh" />
        <Quality v-else-if="page==='quality'" :bootstrap="bootstrap" />
        <Downloads v-else-if="page==='downloads'" :bootstrap="bootstrap" :initial-peer-id="returnsPeer" @choose="returnsPeer=$event" />
      </template>
    </main></div>
    <SiteFooter />
    <KeyHelp v-if="help" @close="help=false" />
    <div v-if="toast" class="toast" role="status"><span class="toast-icon"><Icon name="check" :size="17" /></span>{{ toast }}<button class="icon-button" aria-label="Dismiss notification" @click="toast=''">×</button></div>
    <FundDetail v-if="fundId&&bootstrap" :key="fundId" :fund-id="fundId" :bootstrap="bootstrap" @close="fundId=null" @changed="refresh" @notify="notify" />
  </div>
</template>

<style scoped>
.loading-state .opening-brand { display:flex; justify-content:center; margin-bottom:30px }
.loading-state .opening-brand { font-size:20px }
.loading-state .opening-brand :deep(.company) { width:130px }
.mast-menu { display:none }
.mast-keys { color:var(--gold); font-weight:600 }
@media(max-width:1180px) { .mast-dates .mast-keys { display:none } }
@media(min-width:1061px) {
  .masthead { gap:clamp(30px,4vw,72px) }
  .mast-nav { gap:6px }
  .mast-link, .mast-menu { padding-inline:clamp(12px,1.25vw,22px); font-size:15px }
  .mast-dates { gap:18px }
  .mast-dates button { border:0; padding:8px }
}
@media(max-width:1060px) {
  .mast-menu { display:flex }
}
@media(max-width:540px) {
    .masthead { gap:4px }
}
</style>
