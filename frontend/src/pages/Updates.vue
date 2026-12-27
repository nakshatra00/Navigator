<script setup>
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { api, formatDate } from '../api.js'
import { isLocal, updateButton } from '../updateButton.js'
import DataHead from '../components/DataHead.vue'

const props = defineProps({ bootstrap: Object })
const emit = defineEmits(['changed'])
const status = computed(() => ['nav', 'ter'].map(kind => ({
  kind, name: kind === 'nav' ? 'NAV' : 'TER',
  day: props.bootstrap[`latest_${kind}_date`], newest: props.bootstrap[`newest_${kind}_date`],
})))
const downloads = computed(() => (props.bootstrap.downloads || []).map(item => ({ ...item, ...describeLink(item) })))
const files = ref([]), input = ref(null), pending = ref(false), dragging = ref(false), activity = ref({ history: [] })
const error = ref(''), offline = ref('')
const busy = computed(() => pending.value || !!activity.value.active)
const latest = computed(() => activity.value.history[0])
let timer, version = 0, lastFinished

function describeLink(item) {
  if (item.kind === 'nav') return { title: 'NAV history', detail: `${formatDate(item.start, true)} to ${formatDate(item.end)}. The direct file opens as text: press Ctrl+S to save it.` }
  if (item.kind === 'ter') return { title: 'TER', detail: `${new Date(`${item.month}-15T12:00:00`).toLocaleDateString('en-IN', { month: 'long', year: 'numeric' })}. Excel file.` }
  return { title: 'Scheme list', detail: 'Fund names and categories. Needed only when new funds appear. The website shows one fund at a time, so use the direct file to upload.' }
}

async function poll() {
  const request = ++version
  try {
    const result = await api('/updates')
    if (request !== version) return
    activity.value = result
    offline.value = ''
    const finished = result.history.find(item => item.finished_at)?.run_id || ''
    if (lastFinished !== undefined && lastFinished !== finished) emit('changed')
    lastFinished = finished
  } catch (e) {
    if (request === version) offline.value = e.message
  }
}

onMounted(() => { poll(); timer = setInterval(poll, 3000) })
onUnmounted(() => { clearInterval(timer); version++ })

function choose(list) {
  dragging.value = false
  if (busy.value) return
  error.value = ''
  files.value = [...list]
  const wrong = files.value.find(f => !f.size || f.size > 64 * 1024 ** 2)
  if (wrong) { error.value = `${wrong.name} is empty or over 64 MB.`; clear() }
}
function clear() { files.value = []; if (input.value) input.value.value = '' }

async function run(send) {
  if (busy.value) return
  error.value = ''
  pending.value = true
  try {
    const result = await send()
    if (result.errors.length) error.value = result.errors.join(' · ')
    else if (result.mode === 'upload') clear()
  } catch (e) {
    error.value = e.message
  } finally {
    await poll()
    pending.value = false
  }
}
const refresh = kind => run(() => api('/updates/run/' + kind, { method: 'POST', body: {} }))
const upload = () => run(() => api('/updates/upload', { method: 'POST', body: new Blob(files.value),
  headers: { 'Content-Type': 'application/octet-stream', 'X-Files': encodeURIComponent(JSON.stringify(files.value.map(f => [f.name, f.size]))) } }))

const local = isLocal(location.hostname)
function saveButton() {
  const link = document.createElement('a')
  link.href = URL.createObjectURL(new Blob([updateButton(location.origin)], { type: 'application/octet-stream' }))
  link.download = 'Update NAVigator.cmd'
  link.click()
  setTimeout(() => URL.revokeObjectURL(link.href), 1000)
}

const facts = computed(() => { const s = props.bootstrap.stats; return [['Funds', s.funds], ['NAV series', s.nav_series], ['NAV values', s.nav_observations], ['TER values', s.expense_disclosures], ['Funds with TER', s.funds_with_expenses]] })
const busiest = computed(() => Math.max(1, ...props.bootstrap.publications.map(d => d.count)))
const changes = stats => !stats ? '—' : [stats.added ? `${count(stats.added)} added` : 'Nothing new', stats.revised ? `${count(stats.revised)} corrected by AMFI` : ''].filter(Boolean).join(', ')
const problems = item => ['nav', 'ter'].flatMap(key => { const s = item.summary?.[key] || {}, name = key.toUpperCase(); return [
  s.unmatched && `${count(s.unmatched)} ${name} names without a fund, listed under Data quality`,
  s.invalid && `${count(s.invalid)} unusable ${name} rows`, s.conflicts && `${count(s.conflicts)} ${name} conflicts`] }).concat(item.errors || []).filter(Boolean)
const count = n => (n || 0).toLocaleString('en-IN')
function describe(item) {
  if (item.status === 'running') return item.stage
  if (item.status === 'interrupted') return 'Interrupted'
  if (item.errors?.length) return Object.keys(item.summary || {}).length ? 'Partly updated' : 'Needs attention'
  return 'Complete'
}
</script>

<template>
  <DataHead page="updates"><button class="button primary" :disabled="busy || !!offline" @click="refresh('all')">{{ busy ? 'Updating…' : 'Update Latest' }}</button></DataHead>
  <div class="updates">
    <div v-if="busy" class="notice" role="status">{{ latest?.status === 'running' ? latest.stage : 'Checking update progress…' }} · This takes about two minutes.</div>
    <div v-if="offline || error" role="alert" class="notice warning">{{ offline || error }}</div>
    <section class="sheet-card strip">
      <div v-for="item in status" :key="item.kind" class="main"><small>{{ item.name }} complete to</small><strong>{{ formatDate(item.day) }}</strong><small>{{ item.newest > item.day ? `Some funds up to ${formatDate(item.newest, true)}` : 'Nearly every fund has this day' }}</small></div>
      <div v-for="[name, value] in facts" :key="name"><small>{{ name }}</small><b>{{ count(value) }}</b></div>
    </section>
    <div class="columns">
      <div>
        <section class="sheet-card">
          <h2>Update history</h2>
          <div class="grid-scroll"><table class="grid"><thead><tr><th>When</th><th>How</th><th>NAV</th><th>TER</th><th>Result</th></tr></thead><tbody>
            <template v-for="item in activity.history" :key="item.run_id"><tr><td>{{ new Date(item.started_at).toLocaleString('en-IN', { day: 'numeric', month: 'short', hour: 'numeric', minute: '2-digit' }) }}</td><td>{{ item.mode === 'upload' ? 'File upload' : 'AMFI download' }}</td><td>{{ changes(item.summary?.nav) }}</td><td>{{ changes(item.summary?.ter) }}</td>
              <td :class="item.errors?.length ? 'late' : 'good'">{{ describe(item) }}<template v-if="item.mode === 'download'"><button v-for="kind in item.failed" :key="kind" class="row-action" :disabled="busy || !!offline" @click="refresh(kind)">Retry {{ kind.toUpperCase() }}</button></template></td></tr>
              <tr v-if="problems(item).length || (item.mode === 'upload' && item.master)" class="extra"><td></td><td colspan="4" class="wrap"><span v-if="item.mode === 'upload' && item.master">Scheme list with {{ count(item.master) }} schemes. </span><span v-for="message in problems(item)" :key="message" class="late">{{ message }}. </span></td></tr></template>
            <tr v-if="!latest"><td colspan="5" class="nothing">No updates recorded yet.</td></tr></tbody></table></div>
          <p class="line-note">The last 10 updates, by anyone who uses this app.</p>
        </section>
        <section class="sheet-card">
          <h2>NAVs published each day</h2>
          <div class="bars" role="img" :aria-label="`NAVs published each day from ${formatDate(bootstrap.publication_range.start)} to ${formatDate(bootstrap.publication_range.end)}`"><span v-for="d in bootstrap.publications" :key="d.date" :title="`${formatDate(d.date)}: ${count(d.count)} NAVs`"><i :style="{ height: `${Math.max(2, d.count / busiest * 100)}%` }"></i></span></div>
          <div class="ends"><span>{{ formatDate(bootstrap.publication_range.start) }}</span><span>{{ formatDate(bootstrap.publication_range.end) }}</span></div>
          <p class="line-note">Low days are weekends and holidays, when only a few funds publish. Missing days are never filled in.</p>
        </section>
      </div>
      <div>
        <section class="sheet-card">
          <h2>Update from another PC</h2>
          <p>For a server without internet. Use a Windows PC that has internet and can open this page.</p>
          <p v-if="local">Open this page on that PC at the office address, not localhost, to get its update button.</p>
          <template v-else>
            <button class="button secondary save" @click="saveButton">Save the update button</button>
            <p>Do this once per PC. Then double-click <b>Update NAVigator</b> on that PC whenever you want new data: it downloads from AMFI and updates this server.</p>
          </template>
        </section>
        <section class="sheet-card">
          <h2>Update by hand</h2>
          <p>Get the files from AMFI, then add them here.</p>
          <ul class="links">
            <li v-for="item in downloads" :key="item.url"><b>{{ item.title }}</b><a :href="item.url" target="_blank" rel="noopener noreferrer" :aria-label="`${item.title}: direct file`">Direct file</a><a :href="item.page" target="_blank" rel="noopener noreferrer" :aria-label="`${item.title}: AMFI website`">AMFI website</a><span>{{ item.detail }}</span></li>
          </ul>
          <div class="drop" :class="{ dragging }" @dragover.prevent="dragging = true" @dragleave="dragging = false" @drop.prevent="choose($event.dataTransfer.files)">
            <label for="amfi-files">Drop AMFI files here, or choose them</label>
            <input id="amfi-files" ref="input" type="file" multiple accept=".txt,.xlsx,.csv" :disabled="busy" @change="choose($event.target.files)">
            <p v-if="files.length">{{ files.map(f => f.name).join(', ') }}</p>
            <button class="button secondary" :disabled="busy || !files.length || !!offline" @click="upload">Upload{{ files.length > 1 ? ` ${files.length} files` : '' }}</button>
          </div>
        </section>
      </div>
    </div>
  </div>
</template>

<style scoped>
.updates,.columns > div { display:grid; gap:14px; align-content:start; min-width:0 }
.columns { display:grid; grid-template-columns:minmax(0,1.7fr) minmax(0,1fr); gap:14px }
h2 { margin:0 0 8px } p,small,.links span,.ends { color:var(--subtle); font-size:13px; line-height:1.5 } p { margin:0 } p + p { margin-top:6px } .line-note { margin-top:10px }
.strip { display:flex; flex-wrap:wrap; align-items:center; gap:14px clamp(20px,3vw,56px) } .strip > div { display:grid } .strip strong { font-size:22px; line-height:1.35; font-weight:600 } .strip b { font-size:16px; line-height:1.5; font-weight:600; font-variant-numeric:tabular-nums }
.strip .main + div:not(.main) { border-left:1px solid var(--line); padding-left:clamp(20px,3vw,56px) }
.good { color:#23674a !important } .extra td { height:auto !important; padding-top:0 !important } tr:has(+ .extra) td { border-bottom:0 !important }
.bars { display:flex; align-items:flex-end; gap:3px; height:120px; border-bottom:1px solid var(--line) } .bars span { flex:1; height:100%; display:flex; align-items:flex-end } .bars i { width:100%; background:#b3475a; border-radius:3px 3px 0 0 } .bars span:hover i { background:var(--wine) }
.ends { display:flex; justify-content:space-between; margin-top:5px }
.links { list-style:none; margin:10px 0 14px; padding:0; display:grid; gap:10px } .links li { display:flex; flex-wrap:wrap; gap:0 14px; align-items:baseline } .links b { min-width:88px; font-size:14px; font-weight:600 } .links a { font-size:13px; font-weight:600; color:var(--wine) } .links span { flex-basis:100% }
.save { margin:10px 0 }
.drop { border:1px dashed var(--field-border); border-radius:8px; padding:14px; display:grid; gap:10px; justify-items:start; overflow-wrap:anywhere } .drop.dragging { background:var(--ivory) } .drop label { font-size:13px; font-weight:600 }
.notice { background:#edf6f0; overflow-wrap:anywhere } .warning { background:#ffefda; color:#97410d }
@media(max-width:1060px) { .columns { grid-template-columns:minmax(0,1fr) } }
</style>
