<script setup>
import { onMounted, ref, watch } from 'vue'
import { api, queryString } from '../api.js'
import Icon from '../components/Icon.vue'
import Pagination from '../components/Pagination.vue'
import TableExport from '../components/TableExport.vue'
defineProps({bootstrap:Object})
const kind=ref(''),page=ref(1),data=ref({items:[],total:0}),error=ref(''),loading=ref(false)
let request=0
async function load(){const id=++request;loading.value=true;try{const result=await api(`/issues?${queryString({kind:kind.value,page:page.value})}`);if(id===request)data.value=result}catch(e){error.value=e.message}finally{if(id===request)loading.value=false}}
watch(kind,()=>{page.value=1;load()});watch(page,load);onMounted(load)
const label=value=>value.replaceAll('_',' ').replace(/^./,c=>c.toUpperCase())
</script>
<template>
  <div class="page-title"><div><span class="eyebrow">KNOW WHAT IS IN YOUR DATA</span><h1>Data quality<span class="title-dot">.</span></h1><p>Source warnings, unresolved mappings and preserved anomalies.</p></div><span class="pill large-pill"><Icon name="shield" :size="18" />Source-backed records</span></div>
  <div class="quality-cards"><div class="panel"><Icon name="database" /><strong>{{ bootstrap.stats.open_issues.toLocaleString('en-IN') }}</strong><span>Open source issues</span></div><div class="panel"><Icon name="info" /><strong>{{ bootstrap.stats.funds-bootstrap.stats.funds_with_expenses }}</strong><span>Funds without mapped TER</span></div><div class="panel"><Icon name="check" /><strong>Preserved</strong><span>Published zero NAVs stay visible</span></div></div>
  <section class="panel"><div class="filter-bar"><div><h2>Source review queue</h2><p class="small muted">Warnings may refer to a fund, series or source date. They are not all missing funds.</p></div><select v-model="kind" aria-label="Issue type"><option value="">All issue types</option><option v-for="item in bootstrap.issue_counts" :key="item.kind" :value="item.kind">{{ label(item.kind) }} ({{ item.count }})</option></select></div><div class="error-banner" v-if="error">{{ error }}<button class="text-button" @click="load">Retry</button></div><div class="table-scroll"><TableExport filename="data-issues.csv" /><table><thead><tr><th>Issue</th><th>Entity</th><th>Source</th><th>Detail</th></tr></thead><tbody><tr v-for="item in data.items" :key="item.id"><td><span class="issue-tag">{{ label(item.kind) }}</span></td><td><code>{{ item.entity }}</code></td><td class="small">{{ item.source_id?'Document '+item.source_id:'Mapping review' }}<small class="table-caption" v-if="item.source_row">Row {{ item.source_row }}</small></td><td class="issue-detail"><details><summary>{{ item.detail.slice(0,110) }}{{ item.detail.length>110?'…':'' }}</summary><pre>{{ item.detail }}</pre></details></td></tr><tr v-if="!data.items.length"><td colspan="4" class="table-empty">{{ loading?'Loading source issues…':'No matching open issues.' }}</td></tr></tbody></table></div><Pagination :page="page" :total="data.total" @change="page=$event" /></section>
</template>
