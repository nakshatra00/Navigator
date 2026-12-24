<script setup>
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { api, chartPoints, formatDate, money, rate } from '../api.js'
import Icon from './Icon.vue'
const props = defineProps({ fundId: Number, bootstrap: Object })
const emit = defineEmits(['close', 'changed', 'notify'])
const fund = ref(null), error = ref(''), loading = ref(true), saving = ref(false), seriesId = ref(''), observations = ref([]), subId = ref('')
const sheet = ref(null)
let chartRequest = 0
const points = computed(() => chartPoints(observations.value))
const customSubs = computed(() => props.bootstrap.subcategories.filter(s => s.origin === 'custom' && !s.archived && !s.parent_archived))
async function load() {
  try { fund.value = await api(`/funds/${props.fundId}`); if (!seriesId.value) seriesId.value = String(fund.value.series[0]?.id || '') }
  catch (e) { error.value = e.message } finally { loading.value = false }
}
async function loadChart() {
  const request = ++chartRequest
  observations.value = []
  if (!seriesId.value) return
  try { const result = await api(`/nav?series_id=${seriesId.value}`); if (request === chartRequest) observations.value = result }
  catch (e) { error.value = e.message }
}
async function save(path, options, message) {
  saving.value = true; error.value = ''
  try { await api(path, options); await load(); emit('changed'); emit('notify', message) }
  catch (e) { error.value = e.message } finally { saving.value = false }
}
const currentSeries = computed(() => fund.value?.series.find(s => String(s.id) === seriesId.value))
onMounted(()=>{sheet.value.showModal();load()})
onUnmounted(()=>{chartRequest++;sheet.value?.close()})
watch(seriesId, loadChart)
</script>
<template>
  <dialog ref="sheet" class="detail-sheet" aria-label="Fund details" @cancel.prevent="emit('close')">
    <div class="sheet-toolbar"><span class="eyebrow">FUND PROFILE</span><button class="icon-button" aria-label="Close fund details" @click="emit('close')"><Icon name="close" /></button></div>
    <p v-if="loading" class="muted">Loading fund details…</p>
    <div v-if="error" class="error-banner" role="alert">{{ error }}</div>
    <template v-if="fund">
      <h2>{{ fund.name }}</h2><p class="muted small">{{ fund.amc }}</p>
      <div class="pill-row"><span class="pill green">Direct plans only</span><span class="pill">{{ fund.series.length }} NAV series</span></div>
      <section class="detail-section"><h3>NAV history</h3>
        <label class="field">Published option<select v-model="seriesId"><option v-for="s in fund.series" :key="s.id" :value="String(s.id)">{{ s.amfi_code }} · {{ s.option_name }}{{ s.representative ? ' · Representative' : '' }}</option></select></label>
        <div class="nav-metric"><span>₹{{ money(currentSeries?.latest_nav) }}</span><small>{{ formatDate(currentSeries?.nav_date) }}</small></div>
        <svg v-if="points" class="nav-chart" viewBox="0 0 600 160" role="img" :aria-label="`Published NAV history for ${currentSeries?.amfi_code}`"><path d="M0 148H600M0 80H600M0 12H600" stroke="#e7ece9" stroke-dasharray="3 5" /><polyline :points="points" stroke="#16755d" fill="none" stroke-width="3" vector-effect="non-scaling-stroke" /></svg>
        <div class="chart-caption"><span>{{ formatDate(observations[0]?.date, true) }}</span><span>{{ observations.length }} observations</span><span>{{ formatDate(observations.at(-1)?.date, true) }}</span></div>
        <button v-if="currentSeries?.option_type === 'GROWTH' && !currentSeries.representative" class="button secondary full-width" :disabled="saving" @click="save(`/representatives/${seriesId}`, {method:'PUT',body:{}}, 'Representative Growth series saved.')">Use this Growth series for peer comparisons</button>
        <details class="source-details"><summary>View published NAV values</summary><div class="mini-table"><div v-for="row in [...observations].reverse()" :key="row.date"><span>{{ formatDate(row.date) }}</span><code>{{ row.value }}</code></div></div></details>
      </section>
      <section class="detail-section"><div class="section-line"><h3>Expense disclosure</h3><span class="pill">Direct plan</span></div>
        <template v-if="fund.expenses.length">
          <div class="ter-metric">{{ rate(fund.expenses[0].total_raw) }}<small>Published total TER · {{ formatDate(fund.expenses[0].observation_date) }}</small></div>
          <dl class="components"><template v-for="component in fund.expenses[0].components" :key="component.source_label"><dt>{{ component.source_label.replace('Direct Plan - ', '').replace(' (%)','') }}</dt><dd>{{ rate(component.raw_value) }}</dd></template></dl>
          <p class="small muted">Annual percentage points. Plan-level disclosure; no expense history is inferred for missing dates.</p>
          <details class="source-details"><summary>Source and reference period</summary><p class="small">{{ fund.expenses[0].definition_version }}<br>Reference: {{ formatDate(fund.expenses[0].reference_start) }}–{{ formatDate(fund.expenses[0].reference_end) }}<br>Source row {{ fund.expenses[0].source_row }}</p><a :href="fund.expenses[0].source_url" target="_blank" rel="noreferrer" class="text-link">Official source ↗</a></details>
        </template><div v-else class="soft-notice">No expense disclosure is mapped to this fund for the pilot period.</div>
      </section>
      <section class="detail-section"><h3>Classifications</h3><div class="classification-item" v-for="c in fund.classifications" :key="c.id"><div><strong>{{ c.subcategory }}</strong><small>{{ c.category }} · {{ c.origin }} · observed {{ formatDate(c.observed_date, true) }}</small></div><button v-if="c.origin === 'custom'" class="icon-button" aria-label="Remove custom assignment" :disabled="saving" @click="save(`/classifications/${c.id}`, {method:'DELETE',body:{}}, 'Custom assignment removed.')"><Icon name="close" :size="15" /></button></div>
        <form v-if="customSubs.length" class="inline-form" @submit.prevent="save('/classifications', {method:'POST',body:{fund_id:fund.id,subcategory_id:Number(subId),observed_date:bootstrap.today}}, 'Custom classification assigned.'); subId=''">
          <select v-model="subId" aria-label="Custom subcategory" required><option value="">Assign a custom subcategory</option><option v-for="s in customSubs" :key="s.id" :value="s.id">{{ s.category_name }} / {{ s.name }}</option></select><button class="button secondary" :disabled="saving || !subId">Assign</button>
        </form><p v-else class="small muted">Create a custom category in Classifications to add research assignments.</p>
      </section>
      <section class="detail-section"><h3>Peer-set history</h3><div v-for="member in fund.memberships" :key="member.id" class="membership-history"><strong>{{ member.peer_name }}</strong><span>{{ member.subcategory }}</span><small>{{ formatDate(member.valid_from) }} → {{ member.valid_to ? formatDate(member.valid_to) + ' (exclusive)' : 'Ongoing' }}</small></div><p v-if="!fund.memberships.length" class="muted small">This fund has no peer-set memberships yet.</p></section>
    </template>
  </dialog>
</template>
