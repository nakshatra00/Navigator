<script setup>
import Icon from '../components/Icon.vue'
import { formatDate } from '../api.js'
defineProps({ paused: Boolean, latest: Object })
defineEmits(['toggle'])
const lines = [
  'M0 408 L68 380 116 389 176 338 231 362 281 332 331 340 417 277 459 295 510 246 556 253 645 178',
  'M0 408 L58 417 98 393 145 418 194 382 262 397 326 362 402 373 453 342 495 361 554 331 606 346 700 308',
  'M0 408 L74 399 118 363 153 372 221 322 270 346 308 309 352 314 397 265 431 274 489 208 534 218 575 170 610 180 667 115'
]
</script>
<template>
  <main class="landing" :class="{ still: paused }">
    <header>
      <div class="identity">
        <!-- Use the original artwork as a luminance mask for its two text regions. -->
        <svg class="amc" viewBox="24 23 710 286" role="img" aria-label="Aditya Birla Capital Asset Management">
          <defs>
            <filter id="white-type" color-interpolation-filters="sRGB">
              <feColorMatrix values="0 0 0 0 1  0 0 0 0 1  0 0 0 0 1  0 -1.32 0 0 1.23"/>
            </filter>
            <clipPath id="lettering"><path d="M301 23H735V200H301Z M24 242H734V310H24Z"/></clipPath>
            <clipPath id="emblem"><path d="M27 27H283V189H27Z M27 218H728V227H27Z"/></clipPath>
          </defs>
          <image href="/aditya-birla-asset-management.png" width="780" height="330" clip-path="url(#emblem)"/>
          <image href="/aditya-birla-asset-management.png" width="780" height="330" clip-path="url(#lettering)" filter="url(#white-type)"/>
        </svg>
        <span aria-hidden="true" class="cross">&times;</span>
        <span><b>NAV</b>igator</span>
      </div>
      <button :aria-label="paused?'Play motion':'Pause motion'" type="button" @click="$emit('toggle')">
        <svg width="14" height="14" viewBox="0 0 16 16" fill="currentColor" aria-hidden="true">
          <path :d="paused?'M4 2l10 6-10 6Z':'M3 2h3v12H3zm7 0h3v12h-3z'"/>
        </svg>{{ paused?'Play':'Pause' }} motion
      </button>
    </header>
    <section class="intro">
      <div class="copy">
        <div class="kicker">Fixed income research</div>
        <h1>See where <br>your fund <em>stands.</em></h1>
        <p>Compare mutual fund returns, peer rankings and quartile gaps over time.</p>
        <a href="#returns">Enter Workspace <Icon name="arrow" :size="23" /></a>
      </div>
      <figure aria-label="Sample comparison. The highlighted fund ranks first among three illustrative funds.">
        <svg class="dial" viewBox="0 0 700 570" aria-hidden="true">
          <defs>
            <radialGradient id="face"><stop stop-color="#ff563c" stop-opacity=".37"/><stop offset="1" stop-color="#520013" stop-opacity=".2"/></radialGradient>
            <linearGradient id="gold"><stop stop-color="#e28b3a"/><stop offset=".55" stop-color="#fff3bd"/><stop offset="1" stop-color="#ffb14f"/></linearGradient>
          </defs>
          <g transform="translate(361 274)">
            <circle r="251" fill="none" stroke="#ffdda552" stroke-dasharray="2 7"/>
            <circle r="228" fill="url(#face)" stroke="#ffc79085"/>
            <circle r="190" fill="none" stroke="#ffd89150"/>
            <circle r="132" fill="none" stroke="#ffd89155" stroke-dasharray="4 6"/>
            <g class="ticks" stroke="#ffe2af">
              <path v-for="i in 120" :key="i" :transform="'rotate('+i*3+')'" :d="i%5?'M0 -220v6':'M0 -220v16'" :opacity="i%5?.45:.95" :stroke-width="i%5?1:2"/>
            </g>
            <g fill="#ffdfac" font-size="17" text-anchor="middle" font-weight="600">
              <text y="-165">N</text><text y="182">S</text><text x="-173" y="6">W</text><text x="173" y="6">E</text>
            </g>
            <g class="needle">
              <path d="M0 -186 24 0H-24Z" fill="url(#gold)"/>
              <path d="M0 -186 0 0H-24Z" fill="#fff4ce"/>
              <path d="M0 186 24 0H-24Z" fill="#d55849"/>
              <path d="M0 186 0 0H-24Z" fill="#8c1125"/>
              <circle r="22" fill="#750d1f" stroke="url(#gold)" stroke-width="4"/>
              <circle r="8" fill="url(#gold)"/>
            </g>
          </g>
          <g fill="none" stroke-linejoin="round" stroke-linecap="round">
            <path v-for="(line,i) in lines" :key="i" :d="line" pathLength="1" class="trace"
              :stroke="i===2?'#ffdf89':'#ffb4aa'" :stroke-width="i===2?3.5:2" :opacity="i===2?1:.65"/>
          </g>
          <g class="points" fill="#fff3ad">
            <circle cx="221" cy="322" r="4"/><circle cx="489" cy="208" r="5"/>
            <circle cx="667" cy="115" r="6"/><circle class="pulse" cx="667" cy="115" r="13" fill="none" stroke="#ffe197"/>
            <rect x="556" y="58" width="132" height="36" rx="18" fill="#400514" stroke="#ffda8f88"/>
            <text x="622" y="82" text-anchor="middle" font-size="17" font-weight="600">Rank 1 of 3</text>
          </g>
        </svg>
        <figcaption>Sample comparison</figcaption>
      </figure>
    </section>
    <footer>
      <template v-if="latest">
        <span>NAV to <b>{{ formatDate(latest.latest_nav_date) }}</b></span>
        <span>TER to <b>{{ formatDate(latest.latest_ter_date) }}</b></span>
      </template>
    </footer>
  </main>
</template>
<style scoped>
.landing {
  min-height:100svh; display:flex; flex-direction:column; position:relative; isolation:isolate;
  /* One unit for the whole page, so it fills any window in the same proportions. */
  --u:min(1vw,1.78svh);
  width:100%; max-width:none; margin:0;
  overflow:hidden; color:white; padding:0 6vw; font-family:"Segoe UI",Arial,sans-serif;
  background:radial-gradient(ellipse at 77% 48%,#b21a2d 0%,transparent 52%),linear-gradient(115deg,#370814,#73091d 62%,#500617);
}
/* The same drifting shapes as the workspace, wider than the window so no edge shows. */
.landing::before {
  content:""; position:absolute; inset:0 -80px; z-index:-1; pointer-events:none;
  background:
    linear-gradient(132deg,transparent 54%,#ffbb5116 54% 61%,#ff794315 61% 72%,transparent 72%),
    linear-gradient(56deg,transparent 63%,#72001726 63% 74%,#ffd6840c 74% 85%,transparent 85%);
  animation:facet-drift 15s ease-in-out infinite;
}
@keyframes facet-drift { 50% { transform:translateX(clamp(18px,4vw,64px)) } }
.identity { display:flex; align-items:center; gap:clamp(12px,1.55vw,26px); font-size:clamp(21px,calc(2.3*var(--u)),58px); letter-spacing:-.045em }
.amc { width:clamp(116px,calc(11.5*var(--u)),300px); height:auto }
.cross { color:#f5c483; font-size:.75em; font-weight:300 }
header,button,a,.kicker { display:flex; align-items:center }
header { justify-content:space-between; padding:clamp(18px,4svh,56px) 0 0 }
button { padding:9px 14px; gap:7px; border-radius:24px; font-size:13px; color:#fff; border:1px solid #ffffff54; background:#42000c29 }
button:hover { background:#ffffff23 }
.intro { display:grid; grid-template-columns:43fr 57fr; align-items:center; flex:1; padding:1svh 0 }
.copy { animation:enter .85s ease-out }
.kicker,figcaption { text-transform:uppercase; letter-spacing:.2em; font-weight:600; font-size:clamp(12px,calc(.9*var(--u)),22px); color:#ffda99 }
.kicker { gap:14px }
.kicker::before { content:""; height:2px; width:38px; background:currentColor }
h1 { font:600 clamp(42px,calc(5.3*var(--u)),150px)/1.1 "Segoe UI",sans-serif; letter-spacing:-.055em; margin:22px 0; color:white }
em { font-family:Georgia,serif; font-weight:400; color:#ffd28a }
p { max-width:25em; font-size:clamp(16px,calc(1.4*var(--u)),36px); line-height:1.6; color:#ffe1df; margin:0 }
a { width:fit-content; gap:28px; margin-top:36px; background:#fff8eb; color:#8e1121; padding:.95em 1.5em; border-radius:9px; font-weight:650; font-size:clamp(16px,calc(1.25*var(--u)),30px); box-shadow:0 10px 35px #31000d4d; transition:transform .3s,background .3s }
a svg { transition:transform .3s }
a:hover { transform:translateY(-3px); background:#ffda98 }
a:hover svg { transform:translateX(6px) }
:is(a,button):focus-visible { outline:3px solid #ffda98; outline-offset:5px }
figure { margin:0; text-align:center; position:relative; isolation:isolate }
figure::before {
  content:""; position:absolute; inset:0; z-index:-1; pointer-events:none;
  background:repeating-conic-gradient(from -12deg at 52% 46%, #ffbd4215 0deg 13deg, #ff772709 13deg 27deg, transparent 27deg 45deg);
  mask-image:radial-gradient(ellipse at 52% 46%, transparent 6%, black 42%, transparent 70%);
  animation:sunrise 14s ease-in-out infinite alternate;
}
@keyframes sunrise { from { opacity:.45; transform:scale(.94) } to { opacity:1; transform:scale(1.06) } }
.still figure::before { animation-play-state:paused }
@media(prefers-reduced-motion:reduce){ figure::before { animation:none } }
@media(max-width:410px){
  header button { font-size:0; gap:0; padding:10px }
}

.dial { width:100%; max-height:76svh; display:block; overflow:visible }
figcaption { position:relative; left:1.5%; color:#ffdfd9; font-size:clamp(11px,calc(.75*var(--u)),18px) }
footer { display:flex; flex-wrap:wrap; gap:8px 2.4em; min-height:1.5em; padding:0 0 clamp(18px,4svh,48px); font-size:clamp(13px,calc(.95*var(--u)),22px); color:#ffe1df }
footer b { font-weight:600; color:white }
.ticks { animation:turn 110s linear infinite }
.needle { transform:rotate(38deg); animation:seek 10s ease-in-out infinite; filter:drop-shadow(3px 8px 8px #59000b88) drop-shadow(0 0 6px #ffbd4844) }
.trace { stroke-dasharray:1; animation:trace 3s ease-in-out; }
.trace:last-child,.points { filter:drop-shadow(0 0 3px #ffab3780); }
.points { animation:reveal 3.4s ease }
.pulse { transform-origin:667px 115px; animation:pulse 2.6s infinite }
.still *, .still::before { animation-play-state:paused }
.still .trace,.still .points,.still .copy { animation:none }

@keyframes enter { from { opacity:.35; transform:translateY(16px) } }
@keyframes turn { to { transform:rotate(360deg) } }
@keyframes seek { 0%,100%{transform:rotate(38deg)} 50%{transform:rotate(57deg)} }
@keyframes trace { from { stroke-dashoffset:1 } to { stroke-dashoffset:0 } }
@keyframes reveal { 0%,70%{opacity:0} 100%{opacity:1} }
@keyframes pulse { from {transform:scale(.6)} to {transform:scale(1.8);opacity:0} }
@media(max-width:800px){
  .intro { grid-template-columns:1fr; gap:24px; padding:36px 0 20px }
  button { padding:7px 9px; font-size:12px }
  h1 { font-size:clamp(36px,10vw,64px); margin:16px 0 }
  a { margin-top:22px }
  figure { width:min(100%,440px); margin:auto }
}
@media(prefers-reduced-motion:reduce){
  .landing::before,.landing * { animation:none; transition:none }
  button { display:none }
  a:hover,a:hover svg { transform:none }
}
</style>
