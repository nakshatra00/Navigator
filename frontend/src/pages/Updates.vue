<script setup>
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { api, formatDate } from '../api.js'
import { isLocal, updateButton } from '../updateButton.js'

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

const count = n => (n || 0).toLocaleString('en-IN')
function describe(item) {
  if (item.status === 'running') return item.stage
  if (item.status === 'interrupted') return 'Interrupted'
  if (item.errors?.length) return Object.keys(item.summary || {}).length ? 'Partly updated' : 'Needs attention'
  return 'Complete'
}
</script>

<template>
  <section class="updates">
    <div class="page-heading">
      <div>
        <h1>Data Update</h1>
        <p>Brings NAV and TER up to date from AMFI for everyone in this workspace.</p>
      </div>
      <button class="button primary" :disabled="busy || !!offline" @click="refresh('all')">
        {{ busy ? 'Updating…' : 'Update Latest' }}
      </button>
    </div>
    <div v-if="busy" class="notice" role="status">
      {{ latest?.status === 'running' ? latest.stage : 'Checking update progress…' }} · This takes about two minutes.
    </div>
    <div v-if="offline || error" role="alert" class="notice warning">{{ offline || error }}</div>
    <div class="source-grid">
      <article v-for="item in status" :key="item.kind">
        <small>{{ item.name }} complete to</small>
        <strong class="date">{{ formatDate(item.day) }}</strong>
        <small v-if="item.newest > item.day">Some funds are newer, up to {{ formatDate(item.newest, true) }}.</small>
        <small v-else>Nearly every fund has a value for this day.</small>
      </article>
    </div>
    <article>
      <h2>Update from another PC</h2>
      <p>For a server without internet. Use a Windows PC that has internet and can open this page.</p>
      <p v-if="local">Open this page on that PC at the office address, not localhost, to get its update button.</p>
      <template v-else>
        <button class="button secondary save" @click="saveButton">Save the update button</button>
        <p>Do this once per PC. Then double-click <b>Update NAVigator</b> on that PC whenever you want new data: it downloads from AMFI and updates this server.</p>
      </template>
    </article>
    <article>
      <h2>Update by hand</h2>
      <p>Or get these files from the direct link or AMFI's website, and add them below.</p>
      <ul class="links">
        <li v-for="item in downloads" :key="item.url">
          <b>{{ item.title }}</b>
          <span class="where"><a :href="item.url" target="_blank" rel="noopener noreferrer" :aria-label="`${item.title}: direct file`">Direct file</a>
            <a :href="item.page" target="_blank" rel="noopener noreferrer" :aria-label="`${item.title}: AMFI website`">AMFI website</a></span>
          <span>{{ item.detail }}</span>
        </li>
      </ul>
      <div class="drop" :class="{ dragging }" @dragover.prevent="dragging = true" @dragleave="dragging = false" @drop.prevent="choose($event.dataTransfer.files)">
        <label for="amfi-files">Drop AMFI files here, or choose them</label>
        <input id="amfi-files" ref="input" type="file" multiple accept=".txt,.xlsx,.csv" :disabled="busy" @change="choose($event.target.files)">
        <p v-if="files.length">{{ files.map(f => f.name).join(', ') }}</p>
        <button class="button secondary" :disabled="busy || !files.length || !!offline" @click="upload">Upload{{ files.length > 1 ? ` ${files.length} files` : '' }}</button>
      </div>
    </article>
    <article class="history">
      <header><h2>Update history</h2><span>Last 10 runs · All users</span></header>
      <p v-if="!latest">No updates recorded yet.</p>
      <section v-for="item in activity.history" :key="item.run_id" class="entry">
        <div class="topline">
          <b>{{ item.mode === 'upload' ? 'File upload' : 'AMFI download' }}</b>
          <span :class="{issue:item.errors?.length}">{{ describe(item) }}</span>
        </div>
        <small>{{ new Date(item.started_at).toLocaleString('en-IN') }}</small>
        <p v-for="(stats,key) in item.summary" :key="key">
          {{ key.toUpperCase() }} · {{ stats.added ? count(stats.added) + ' values added' : 'nothing new' }}
          <template v-if="stats.revised"> · {{ count(stats.revised) }} corrected by AMFI</template>
          <span v-if="stats.unmatched" class="issue"> · {{ count(stats.unmatched) }} names without a fund, listed under Data quality</span>
          <span v-if="stats.invalid" class="issue"> · {{ count(stats.invalid) }} unusable rows</span>
          <span v-if="stats.conflicts" class="issue"> · {{ count(stats.conflicts) }} conflicts</span>
        </p>
        <p v-if="item.mode === 'upload' && item.master">Scheme list · {{ count(item.master) }} schemes</p>
        <p v-for="message in item.errors" :key="message" class="issue">{{ message }}</p>
        <template v-if="item.mode === 'download'">
          <button v-for="kind in item.failed" :key="kind" class="button secondary" :disabled="busy || !!offline"
            @click="refresh(kind)">Retry {{ kind.toUpperCase() }}</button>
        </template>
      </section>
    </article>
  </section>
</template>

<style scoped>
.updates{display:grid;gap:16px;grid-template-columns:minmax(0,1fr)}
.topline,header{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap}
header{justify-content:flex-start;margin-bottom:12px}
header span,p,small,.links span{color:var(--subtle);font-size:13px}
.source-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,260px),1fr));gap:18px}
article{background:white;border:1px solid var(--line);border-radius:var(--radius);padding:var(--inset);min-width:0}
.date{display:block;font-size:24px;line-height:1.4;padding:2px 0 4px}
.links{list-style:none;margin:12px 0 16px;padding:0;display:grid;gap:8px}
.links li{display:flex;gap:4px 12px;flex-wrap:wrap;align-items:baseline}
.links b{min-width:96px;font-size:14px}
.links .where{display:flex;gap:16px}
.links a{font-weight:600;color:var(--green)}
.save{margin:12px 0}
.drop{border:1px dashed var(--line);border-radius:8px;padding:16px;display:grid;gap:10px;justify-items:start;overflow-wrap:anywhere}
.drop.dragging{background:#f5eded}
label{font-size:13px;font-weight:600}
input{max-width:100%;font-size:12px}
input::file-selector-button{border:0;border-radius:5px;padding:5px 9px;background:#f5eded;color:var(--green);cursor:pointer}
.entry{border-top:1px solid var(--line);padding:14px 0;overflow-wrap:anywhere}
.entry p,.entry button{margin-top:7px}
.entry span{color:#23674a;font-weight:600}
.notice{background:#edf6f0;padding:14px;border-radius:8px;overflow-wrap:anywhere}
.warning{background:#ffefda}
.entry .issue,.warning{color:#97410d}
</style>
