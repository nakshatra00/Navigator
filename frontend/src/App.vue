<script setup>
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { api, formatDate } from './api.js'
import Icon from './components/Icon.vue'
import FundDetail from './components/FundDetail.vue'
import BrandPair from './components/BrandPair.vue'
import Landing from './pages/Landing.vue'
import Overview from './pages/Overview.vue'
import Funds from './pages/Funds.vue'
import Peers from './pages/Peers.vue'
import Taxonomy from './pages/Taxonomy.vue'
import Quality from './pages/Quality.vue'
import Returns from './pages/Returns.vue'
import AnchorDates from './pages/AnchorDates.vue'
import ReturnsHistory from './pages/ReturnsHistory.vue'
import Updates from './pages/Updates.vue'
const nav=[{id:'updates',label:'Data Update',icon:'refresh'},{id:'overview',label:'Overview',icon:'grid'},{id:'funds',label:'Fund library',icon:'funds'},{id:'peers',label:'Peer sets',icon:'peers'},{id:'returns',label:'Returns',icon:'returns'},{id:'history',label:'Returns history',icon:'history'},{id:'rolling',label:'Rolling returns',icon:'rolling'},{id:'anchors',label:'Anchor dates',icon:'calendar'},{id:'taxonomy',label:'Classifications',icon:'layers'},{id:'quality',label:'Data quality',icon:'shield'}]
const primaryNav=['returns','peers','funds'].map(id=>nav.find(item=>item.id===id))
const navigationGroups=[
  {label:'Research',ids:['returns','history','rolling','peers','funds','overview']},
  {label:'Data & settings',ids:['updates','quality','anchors','taxonomy']}
].map(group=>({label:group.label,items:group.ids.map(id=>nav.find(item=>item.id===id))}))
const page=ref(location.hash?'returns':'home'),bootstrap=ref(null),error=ref(''),refreshing=ref(false),fundId=ref(null),toast=ref(''),mobileNav=ref(false),returnsPeer=ref(null)
const navRegion=ref(null), menuTrigger=ref(null)
const motionKey='navigator.pauseBackgroundMotion'
const motionPaused=ref(false)
try { motionPaused.value=localStorage.getItem(motionKey)==='true' } catch { /* Storage may be blocked. */ }
function toggleMotion(){
  motionPaused.value=!motionPaused.value
  try { localStorage.setItem(motionKey,String(motionPaused.value)) } catch { /* Keep this session's choice. */ }
}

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
const current=computed(()=>nav.find(item=>item.id===page.value)||nav[0])
function syncRoute(){const hash=location.hash.slice(1);page.value=!hash?'home':nav.some(item=>item.id===hash)?hash:'returns';mobileNav.value=false}
function navigate(id){location.hash=id;syncRoute()}
async function refresh(){refreshing.value=true;error.value='';try{bootstrap.value=await api('/bootstrap')}catch(e){error.value=e.message}finally{refreshing.value=false}}
function notify(message){toast.value=message;clearTimeout(timer);timer=setTimeout(()=>toast.value='',5000)}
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
  <Landing v-if="page==='home'" :paused="motionPaused" @toggle="toggleMotion" />
  <div v-show="page!=='home'" class="app-shell top-layout" :class="{'motion-paused':motionPaused}"><a href="#main-content" class="skip-link" @click.prevent="$refs.content.focus()">Skip to content</a>
    <header class="masthead">
      <a class="mast-brand" href="#" aria-label="ABSLAMC and NAVigator home">
        <span class="amc-name">ABSLAMC <i aria-hidden="true">&times;</i></span>
        <svg viewBox="0 0 40 40" fill="none" aria-hidden="true">
          <circle cx="19" cy="21" r="14" stroke="currentColor" stroke-opacity=".7" stroke-width="1.5"/>
          <path d="M19 7v3m0 22v3M5 21h3m22 0h3" stroke="currentColor" stroke-width="1.5"/>
          <g class="compass-needle">
            <path d="M27.5 12.5 22 24l-6-6Z" fill="currentColor"/>
            <path d="M10.5 29.5 16 18l6 6Z" fill="var(--gold)"/>
            <circle cx="19" cy="21" r="1.65" fill="var(--wine-dark)"/>
          </g>
          <path class="compass-star" d="M31 1.5 32.6 6 37 7.5 32.6 9 31 13.5 29.4 9 25 7.5 29.4 6Z" fill="var(--gold)"/>
        </svg><span>NAV<span>igator</span></span>
      </a>
      <nav ref="navRegion" class="mast-nav" aria-label="Main navigation">
        <a v-for="item in primaryNav" :key="item.id" class="mast-link" :href="'#'+item.id"
           :aria-current="page===item.id?'page':undefined" @click="mobileNav=false">{{ item.label }}</a>
        <button ref="menuTrigger" class="mast-menu" :class="{secondaryPage:!primaryNav.includes(current)}"
                :aria-expanded="mobileNav" aria-controls="workspace-links" @click="mobileNav=!mobileNav">
          <span class="mast-wide">More</span>
          <span class="mast-small">Menu</span>
          <Icon name="chevron" :size="14" />
        </button>
        <span v-if="highlight" aria-hidden="true" class="nav-indicator" :style="highlight"></span>
        <div v-show="mobileNav" id="workspace-links">
          <BrandPair class="compact menu-brand" />
          <div v-for="group in navigationGroups" :key="group.label" class="link-group">
            <strong>{{ group.label }}</strong>
            <a v-for="item in group.items" :key="item.id" :href="'#'+item.id"
               :class="{primaryLink:primaryNav.includes(item)}" :aria-current="page===item.id?'page':undefined"
               @click="mobileNav=false">
              <Icon :name="item.icon" :size="16" />{{ item.label }}
            </a>
          </div>
          <button type="button" class="motion-toggle" @click="toggleMotion">
            <svg width="16" height="16" viewBox="0 0 16 16" fill="currentColor" aria-hidden="true">
              <path v-if="motionPaused" d="M4 2l10 6-10 6Z"/>
              <path v-else d="M3 2h3v12H3zm7 0h3v12h-3z"/>
            </svg>
            {{ motionPaused ? 'Resume background motion' : 'Pause background motion' }}
          </button>
        </div>
      </nav>
      <div class="mast-dates" v-if="bootstrap">
        <span v-for="key in ['nav','ter']" :key="key" :title="formatDate(bootstrap['latest_'+key+'_date'])">
          {{ key.toUpperCase() }} <strong>{{ formatDate(bootstrap['latest_'+key+'_date'],true) }}</strong>
        </span>
        <button :disabled="refreshing" @click="refresh" aria-label="Refresh workspace" title="Refresh workspace">
          <Icon name="refresh" :size="16" />
        </button>
      </div>
    </header>
    <div class="main-shell"><main id="main-content" ref="content" tabindex="-1" :data-view="page">
      <div v-if="error" class="error-banner" role="alert">{{ error }}<button class="button secondary" @click="refresh">Retry connection</button></div>
      <div v-if="!bootstrap&&!error" class="loading-state" role="status">
        <BrandPair class="compact opening-brand" />
        <svg class="market-loader" viewBox="0 0 108 48" aria-hidden="true">
        <path d="M3 37 25 19 41 29 63 10 78 22 104 4" />
        <path d="M3 37 25 19 41 29 63 10 78 22 104 4" pathLength="100" />
      </svg><h2>Opening workspace…</h2></div>
      <template v-if="bootstrap && page!=='home'">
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
    <footer class="mast-footer">
      <img src="/aditya-birla-asset-management.png" alt="Aditya Birla Capital Asset Management" />
      <span>Aditya Birla Sun Life AMC Ltd.</span>
      <nav aria-label="Footer navigation"><a href="#returns">Returns</a><a href="#history">Returns history</a><a href="#peers">Peer sets</a></nav>
    </footer>
    <div v-if="toast" class="toast" role="status"><span class="toast-icon"><Icon name="check" :size="17" /></span>{{ toast }}<button class="icon-button" aria-label="Dismiss notification" @click="toast=''">×</button></div>
    <FundDetail v-if="fundId&&bootstrap" :key="fundId" :fund-id="fundId" :bootstrap="bootstrap" @close="fundId=null" @changed="refresh" @notify="notify" />
  </div>
</template>

<style scoped>
.amc-name { display:inline-flex; align-items:center; gap:10px; font-size: .85em; letter-spacing:.02em }
.amc-name i { font-style:normal; font-weight:300; font-size:1.35em; color:var(--gold) }
#workspace-links .menu-brand { display:none }
.loading-state .opening-brand { display:flex; justify-content:center; margin-bottom:30px }
.loading-state .opening-brand img { width:145px }
.mast-footer img { width:132px }
.link-group strong { display:block; color:var(--subtle); padding:8px 10px 4px; font-size:11px; text-transform:uppercase; letter-spacing:.09em }
.link-group + .link-group { border-top:1px solid var(--line); margin-top:4px }
#workspace-links .link-group a { padding:8px 10px }
@media(min-width:1061px) {
  .masthead { gap:clamp(30px,4vw,72px) }
  .mast-brand { font-size:19px; gap:8px }
  .mast-brand svg { width:35px; height:35px }
  .mast-nav { gap:6px }
  .mast-link, .mast-menu { padding-inline:clamp(12px,1.25vw,22px); font-size:15px }
  .mast-dates { gap:18px }
  .mast-dates button { border:0; padding:8px }
}
@media(max-width:1060px) {
  #workspace-links .menu-brand { display:flex; justify-content:center; padding:6px 0 12px; border-bottom:1px solid var(--line) }
}
@media(max-width:540px) {
  .amc-name { display:none }
  .masthead { gap:4px }
  .mast-brand { font-size:15px; gap:4px }
  .mast-footer { font-size:12px }
  .mast-footer img { width:110px }
}
</style>
