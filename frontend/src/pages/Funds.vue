<script setup>
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { api, queryString } from '../api.js'
import { fundRows } from '../fundList.js'
import { fileName, saveCsv, saveExcel } from '../xlsx.js'
import FundTable from '../components/FundTable.vue'
import Pagination from '../components/Pagination.vue'
const props = defineProps({ bootstrap: Object })
const emit = defineEmits(['openFund'])
const LIMIT = 50
const search = ref(''), amc = ref(''), sub = ref(''), page = ref(1), data = ref({items:[],total:0}), loading = ref(true), error = ref(''), saving = ref('')
let timer, request = 0, open = true
const filters = () => ({ q: search.value, amc_id: amc.value, subcategory_id: sub.value })
async function load() {
  const current = ++request
  loading.value = true; error.value = ''
  try { const result = await api(`/funds?${queryString({ ...filters(), page: page.value, limit: LIMIT })}`); if (current === request) data.value = result }
  catch (e) { if (current === request) error.value = e.message }
  finally { if (current === request) loading.value = false }
}
watch([search,amc,sub], () => { clearTimeout(timer); timer=setTimeout(() => { if (page.value === 1) load(); else page.value = 1 },180) })
watch(page, load)
onMounted(load); onUnmounted(() => { clearTimeout(timer); request++; open = false })
const amcName = computed(() => props.bootstrap.amcs.find(a => a.id === amc.value)?.name)
const subName = computed(() => props.bootstrap.subcategories.find(s => s.id === sub.value)?.name)
// Every matching fund, not only the page on screen.
async function save(kind) {
  const wanted = filters(), name = fileName('Funds', amcName.value, subName.value, wanted.q, data.value.as_of), items = []
  error.value = ''; saving.value = 'Preparing…'
  try {
    for (let page = 1, total = 1; (page - 1) * 100 < total; page++) {
      const result = await api(`/funds?${queryString({ ...wanted, as_of: data.value.as_of, page, limit: 100 })}`)
      if (!open) return
      items.push(...result.items); total = result.total
      if (total > 300) saving.value = `Preparing… ${Math.min(99, Math.round(items.length / total * 100))}%`
    }
    if (kind === 'csv') saveCsv(fundRows(items), name)
    else await saveExcel([{ name: 'Funds', rows: fundRows(items), left: 1, filter: true }], name)
  } catch (e) { error.value = e.message } finally { saving.value = '' }
}
</script>
<template>
  <div class="page-heading"><div><h1>Fund library</h1></div></div>
  <section class="sheet-card">
    <div class="filters"><input v-model="search" type="search" placeholder="Search by fund name or AMFI code" aria-label="Search funds" /><select v-model="amc" aria-label="Filter by AMC"><option value="">All fund houses</option><option v-for="a in bootstrap.amcs" :key="a.id" :value="a.id">{{ a.name }}</option></select><select v-model="sub" aria-label="Filter by subcategory"><option value="">All subcategories</option><optgroup v-for="c in bootstrap.categories.filter(c=>!c.archived)" :key="c.id" :label="c.name"><option v-for="s in bootstrap.subcategories.filter(s=>s.category_id===c.id&&!s.archived)" :key="s.id" :value="s.id">{{ s.name }}</option></optgroup></select>
      <span class="count" role="status">{{ data.total.toLocaleString('en-IN') }} funds</span>
      <span class="card-actions"><button type="button" class="button secondary" :disabled="!!saving||loading||!data.total" @click="save('csv')">CSV</button><button type="button" class="button secondary" :disabled="!!saving||loading||!data.total" title="Every matching fund, not only this page" @click="save('xlsx')">{{ saving || 'Export to Excel' }}</button></span></div>
    <div class="error-banner" v-if="error" role="alert">{{ error }}<button class="text-button" @click="load">Retry</button></div>
    <FundTable :class="{busy:loading}" :items="data.items" :loading="loading&&!data.items.length" :as-of="data.as_of||bootstrap.today" @open="emit('openFund',$event)" />
    <Pagination v-if="data.total>LIMIT" :limit="LIMIT" :page="page" :total="data.total" @change="page=$event" />
    <p class="line-note">NAV is the Direct plan, Growth option. Click a fund for its history, TER and peer sets.</p>
  </section>
</template>
