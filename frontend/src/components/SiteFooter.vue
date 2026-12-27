<script setup>
import CompanyLogo from './CompanyLogo.vue'
</script>
<template>
  <footer class="site-footer">
    <CompanyLogo class="company" />
    <span class="rule" aria-hidden="true"></span>
    <strong>FIXED INCOME INTELLIGENCE</strong>
    <span class="more">Aditya Birla Sun Life AMC Ltd.</span>
  </footer>
</template>
<style scoped>
/* The same colour as the top bar. Positioned, so that the fixed page background does not cover it. */
.site-footer { position:relative; z-index:1; display:flex; flex-wrap:wrap; align-items:center; gap:8px 16px; padding:10px var(--gutter); background:var(--crimson); border-top:1px solid #ffffff24; color:white; font:13px/1.4 "Segoe UI",Arial,sans-serif }
.company { width:96px; height:auto; flex:none }
.rule { width:1px; height:30px; background:#ffffff66 }
strong { font-weight:600; letter-spacing:.03em }
.more { margin-left:auto; color:#ffe2de }
@media(max-width:540px) { .site-footer { gap:8px 11px; font-size:12px } .company { width:84px } .more { margin-left:0; width:100% } }
</style>
