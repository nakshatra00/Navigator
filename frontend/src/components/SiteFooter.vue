<script setup>
import CompanyLogo from './CompanyLogo.vue'
const gold='M6 31 L58 27 104 29 152 21 196 24 244 17 292 21 342 14 388 18 440 11 486 15 540 9 588 13 640 7 694 11'
</script>
<template>
  <footer class="site-footer">
    <CompanyLogo class="company" />
    <span class="rule" aria-hidden="true"></span>
    <strong>FIXED INCOME INTELLIGENCE</strong>
    <!-- Decoration only: these lines are not real data. -->
    <svg class="lines" viewBox="0 0 700 38" aria-hidden="true" fill="none" stroke-linejoin="round" stroke-linecap="round">
      <path class="peer" d="M6 31 L70 32 128 27 190 30 256 25 318 28 384 22 450 26 512 20 578 24 640 19 694 22"/>
      <path class="peer" d="M6 31 L64 33 132 31 200 33 270 29 338 32 408 28 476 31 548 27 618 30 694 28"/>
      <g class="gold">
        <path class="trace" :d="gold" pathLength="1"/>
        <g class="tip" :style="{ offsetPath:`path('${gold}')` }"><circle r="5.5" opacity=".28"/><circle r="2.4"/></g>
      </g>
    </svg>
    <span class="more">Aditya Birla Sun Life AMC Ltd.</span>
  </footer>
</template>
<style scoped>
/* The same colour as the top bar. Positioned, so that the fixed page background does not cover it. */
.site-footer { position:relative; z-index:1; overflow:hidden; display:flex; flex-wrap:wrap; align-items:center; gap:8px 16px; padding:10px var(--gutter); background:var(--crimson); border-top:1px solid #ffffff24; color:white; font:13px/1.4 "Segoe UI",Arial,sans-serif }
.company { width:96px; height:auto; flex:none }
.rule { width:1px; height:30px; background:#ffffff66 }
strong { font-weight:600; letter-spacing:.03em }
.site-footer::before {
  content:""; position:absolute; inset:0 -80px; z-index:-1; pointer-events:none;
  background:linear-gradient(132deg,transparent 30%,#ffbb5114 30% 38%,#ff794312 38% 50%,transparent 50%),linear-gradient(56deg,transparent 60%,#ffd6840d 60% 74%,transparent 74%);
  animation:facet-drift 18s ease-in-out infinite;
}
.lines { flex:1; min-width:0; max-width:900px; height:38px; margin:0 24px }
.peer { stroke:#ffb4aa; stroke-width:1.2; opacity:.2 }
.gold { opacity:.75; animation:show 12s linear infinite }
.trace { stroke:#ffdf89; stroke-width:1.6; stroke-dasharray:1; animation:draw 12s linear infinite }
.tip { fill:#ffe9ae; offset-distance:100%; offset-rotate:0deg; animation:travel 12s linear infinite }
/* The line goes back to its start only while it is invisible, so the loop has no jump. */
@keyframes show { 0% { opacity:0 } 4%, 78% { opacity:.75 } 92%, 100% { opacity:0 } }
@keyframes draw { 0% { stroke-dashoffset:1 } 62%, 100% { stroke-dashoffset:0 } }
@keyframes travel { 0% { offset-distance:0% } 62%, 100% { offset-distance:100% } }
.more { margin-left:auto; color:#ffe2de }
@media(max-width:1100px) { .lines { display:none } }
@media(prefers-reduced-motion:reduce) { .site-footer::before, .gold, .trace, .tip { animation:none } }
@media(max-width:540px) { .site-footer { gap:8px 11px; font-size:12px } .company { width:84px } .more { margin-left:0; width:100% } }
</style>
