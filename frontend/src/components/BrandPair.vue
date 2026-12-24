<template>
  <div class="brand-pair">
    <img src="/aditya-birla-asset-management.png" alt="Aditya Birla Capital Asset Management" width="780" height="330" />
    <span class="separator" aria-hidden="true">&times;</span>
    <span class="wordmark"><svg viewBox="0 0 40 40" width="37" aria-hidden="true">
        <circle cx="20" cy="20" r="18" fill="none" stroke="currentColor" stroke-width="1.7"/>
        <path d="M30 10 24 24 10 30 16 16Z" fill="#ffd18b"/><path d="M30 10 24 24 16 16Z" fill="white"/>
      </svg><span><b>NAV</b>igator</span></span>
  </div>
</template>
<style scoped>
.brand-pair { display:inline-flex; align-items:center; gap:clamp(12px,1.5vw,24px); color:inherit }
.brand-pair img { width:clamp(146px,13vw,202px); height:auto; background:white; border-radius:4px }
.separator { font-size:24px; font-weight:300; color:var(--gold) }
.wordmark { display:flex; align-items:center; gap:9px; font-size:clamp(24px,2.3vw,34px); letter-spacing:-.04em; line-height:1.2 }
.wordmark svg { flex:none; width:1.35em }
.compact { gap:7px; color:var(--wine-dark) }
.compact img { width:108px }
.compact .wordmark { font-size:17px; gap:4px }
.compact .separator { font-size:18px; color:#b5620a }
.compact .wordmark svg { display:none }
@media(max-width:650px){
  .brand-pair { gap:7px }
  .brand-pair img { width:108px }
  .wordmark { font-size:18px }
  .wordmark svg { display:none }
  .separator { font-size:17px }
}
</style>
