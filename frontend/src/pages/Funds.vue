<script setup>
import { onMounted, onUnmounted, ref, watch } from 'vue'
import { api, queryString } from '../api.js'
import FundTable from '../components/FundTable.vue'
import Pagination from '../components/Pagination.vue'
import Icon from '../components/Icon.vue'
defineProps({ bootstrap: Object })
const emit = defineEmits(['openFund'])
const search = ref(''), amc = ref(''), sub = ref(''), page = ref(1), data = ref({items:[],total:0}), loading = ref(false), error = ref('')
let timer, request = 0
async function load() {
  const current = ++request
  loading.value = true; error.value = ''
  try { const result = await api(`/funds?${queryString({q:search.value,amc_id:amc.value,subcategory_id:sub.value,page:page.value})}`); if (current === request) data.value = result }
  catch (e) { if (current === request) error.value = e.message }
  finally { if (current === request) loading.value = false }
}
watch([search,amc,sub], () => { page.value=1; clearTimeout(timer); timer=setTimeout(load,180) })
watch(page, load)
onMounted(load); onUnmounted(() => { clearTimeout(timer); request++ })
</script>
<template>
  <div class="page-title"><div><span class="eyebrow">THE COMPLETE IMPORTED UNIVERSE</span><h1>Fund library<span class="title-dot">.</span></h1><p>Explore Direct plans. Keep Growth and IDCW observations distinct.</p></div><span class="pill large-pill"><Icon name="funds" :size="17" />{{ bootstrap.stats.funds.toLocaleString('en-IN') }} funds</span></div>
  <section class="panel library-panel"><div class="filter-bar"><label class="search-box"><Icon name="search" :size="18" /><input v-model="search" type="search" placeholder="Search by fund name or AMFI code" aria-label="Search funds" /></label><select v-model="amc" aria-label="Filter by AMC"><option value="">All fund houses</option><option v-for="a in bootstrap.amcs" :key="a.id" :value="a.id">{{ a.name }}</option></select><select v-model="sub" aria-label="Filter by subcategory"><option value="">All subcategories</option><optgroup v-for="c in bootstrap.categories.filter(c=>!c.archived)" :key="c.id" :label="c.name"><option v-for="s in bootstrap.subcategories.filter(s=>s.category_id===c.id&&!s.archived)" :key="s.id" :value="s.id">{{ s.name }}</option></optgroup></select></div>
    <div class="error-banner" v-if="error" role="alert">{{ error }}<button class="text-button" @click="load">Retry</button></div>
    <div class="results-heading"><span>{{ data.total.toLocaleString('en-IN') }} matching funds</span><span class="muted">NAV column uses the selected Growth representative</span></div>
    <FundTable :items="data.items" :loading="loading" :as-of="data.as_of||bootstrap.today" @open="emit('openFund',$event)" /><Pagination :page="page" :total="data.total" @change="page=$event" />
  </section><p class="footnote"><Icon name="info" :size="15" />Official records are source-backed. Custom classifications and peer memberships are managed separately.</p>
</template>
