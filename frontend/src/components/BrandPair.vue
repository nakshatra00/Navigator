<script setup>
import CompanyLogo from './CompanyLogo.vue'
import Logo from './Logo.vue'
defineProps({ light: Boolean })
</script>
<template>
  <span class="brand-pair" :class="{ light }">
    <CompanyLogo v-if="light" class="company" />
    <img v-else class="company" src="/aditya-birla-asset-management.png" alt="Aditya Birla Capital Asset Management" width="780" height="330" />
    <span class="separator" aria-hidden="true"></span>
    <Logo simple />
  </span>
</template>
<style scoped>
.brand-pair { display:inline-flex; align-items:center; gap:14px; font-size:16px; color:var(--wine-dark); --logo-gold:#c98512 }
.light { color:white; --logo-gold:#f4b942 }
.company { width:96px; height:auto; flex:none }
.separator { align-self:stretch; width:1px; background:currentColor; opacity:.45 }
</style>
