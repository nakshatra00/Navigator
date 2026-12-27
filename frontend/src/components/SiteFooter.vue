<script setup>
import CompanyLogo from './CompanyLogo.vue'
</script>
<template>
  <footer class="site-footer">
    <CompanyLogo class="company" />
    <span class="rule" aria-hidden="true"></span>
    <strong>FIXED INCOME INTELLIGENCE</strong>
    <div class="more"><slot /></div>
  </footer>
</template>
<style scoped>
/* Positioned, so that the fixed page background does not cover it. */
.site-footer { position:relative; z-index:1; display:flex; flex-wrap:wrap; align-items:center; gap:8px 16px; padding:10px var(--gutter,24px); background:#2b0610; border-top:1px solid #ffffff2b; color:white; font:13px/1.4 "Segoe UI",Arial,sans-serif }
.company { width:96px; height:auto; flex:none }
.rule { width:1px; height:30px; background:#ffffff66 }
strong { font-weight:600; letter-spacing:.03em }
.more { margin-left:auto; display:flex; flex-wrap:wrap; gap:4px 24px; color:#f3d3d3 }
@media(max-width:540px) { .site-footer { gap:8px 11px; font-size:12px } .company { width:84px } .more { margin-left:0; width:100% } }
</style>
