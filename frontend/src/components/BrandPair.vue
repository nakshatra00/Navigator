<script setup>
import CompanyLogo from './CompanyLogo.vue'
import Logo from './Logo.vue'
</script>
<template>
  <span class="brand-pair">
    <CompanyLogo class="company" />
    <span class="separator" aria-hidden="true"></span>
    <Logo simple />
  </span>
</template>
<style scoped>
.brand-pair { display:inline-flex; align-items:center; gap:14px; font-size:16px; color:white }
.company { width:96px; height:auto; flex:none }
.separator { align-self:stretch; width:1px; background:currentColor; opacity:.45 }
</style>
