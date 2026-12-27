<script setup>
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { api, formatDate } from '../api.js'

defineProps({ bootstrap: Object })
const emit = defineEmits(['changed'])
const sources = [
  { id: 'nav', name: 'NAV', label: 'Net asset value', ext: '.txt', hint: 'AMFI NAVAll.txt' },
  { id: 'ter', name: 'TER', label: 'Total expense ratio', ext: '.xlsx', hint: 'AMFI monthly Excel workbook' },
]
const files = ref({}), pending = ref(false), activity = ref({ history: [] })
const error = ref(''), offline = ref(''), reset = ref({nav:0, ter:0})
const busy = computed(() => pending.value || !!activity.value.active)
const latest = computed(() => activity.value.history[0])
let timer, version = 0, lastFinished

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

async function run(kind, file) {
  if (busy.value) return
  error.value = ''
  if (file && (!file.size || file.size > 32*1024**2 || !file.name.toLowerCase().endsWith(sources.find(s => s.id === kind).ext))) {
    error.value = 'Select a nonempty file of the indicated type, up to 32 MB.'
    return
  }
  pending.value = true
  try {
    const result = file
      ? await api('/updates/upload/' + kind, { method:'POST', body:file, headers:{'Content-Type':'application/octet-stream'} })
      : await api('/updates/run/' + kind, { method:'POST', body:{} })
    if (file && !result.errors.length) {
      files.value[kind] = null
      reset.value[kind]++
    }
    if (result.errors.length) error.value = result.errors.join(' · ')
  } catch (e) {
    error.value = e.message
  } finally {
    await poll()
    pending.value = false
  }
}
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
        <p>Refresh 14 days of AMFI data for everyone in this workspace.</p>
      </div>
      <button class="button primary" :disabled="busy || !!offline" @click="run('all')">
        {{ busy ? 'Updating…' : 'Update Latest' }}
      </button>
    </div>
    <div v-if="busy" class="notice" role="status">
      {{ latest?.status === 'running' ? latest.stage : 'Checking update progress…' }} · Another update can start when this finishes.
    </div>
    <div v-if="offline || error" role="alert" class="notice warning">{{ offline || error }}</div>
    <div class="source-grid">
      <article v-for="source in sources" :key="source.id">
        <header><h2>{{ source.name }}</h2><span>{{ source.label }}</span></header>
        <small>Latest date in database</small>
        <strong class="date">{{ formatDate(bootstrap['latest_' + source.id + '_date']) }}</strong>
        <label :for="source.id">{{ source.hint }} ({{ source.ext }})</label>
        <div class="fileline">
          <input :id="source.id" :key="reset[source.id]" type="file" :accept="source.ext" :disabled="busy"
            @change="files[source.id]=$event.target.files[0]; error=''">
          <button class="button secondary" :disabled="busy || !files[source.id] || !!offline"
            @click="run(source.id, files[source.id])">Upload {{ source.name }}</button>
        </div>
      </article>
    </div>
    <p>Use original AMFI files up to 32 MB. Duplicate observations are skipped. If one source fails, the other can still update.</p>
    <article class="history">
      <header><h2>Update history</h2><span>Last 10 runs · All users</span></header>
      <p v-if="!latest">No updates recorded yet.</p>
      <section v-for="item in activity.history" :key="item.run_id" class="entry">
        <div class="topline">
          <b>{{ item.mode === 'upload' ? 'File upload' : 'AMFI download' }} · {{ !item.kind || item.kind === 'all' ? 'NAV + TER' : item.kind.toUpperCase() }}</b>
          <span :class="{issue:item.errors?.length}">{{ describe(item) }}</span>
        </div>
        <small>{{ new Date(item.started_at).toLocaleString('en-IN') }}</small>
        <p v-for="(stats,key) in item.summary" :key="key">
          {{ key.toUpperCase() }} · {{ stats.added.toLocaleString('en-IN') }} added · {{ stats.skipped.toLocaleString('en-IN') }} skipped
          <span v-if="stats.unmatched" class="issue"> · {{ stats.unmatched.toLocaleString('en-IN') }} {{ 'revised' in stats ? 'names without a fund' : 'unmatched' }}</span>
          <template v-if="stats.revised"> · {{ stats.revised.toLocaleString('en-IN') }} revised by AMFI</template>
          <span v-if="stats.invalid || stats.conflicts" class="issue"> · {{ stats.invalid }} invalid<template v-if="stats.conflicts"> · {{ stats.conflicts }} conflicts</template></span>
        </p>
        <p v-if="item.summary?.ter?.unmatched">{{ 'revised' in item.summary.ter ? 'TER under these names is saved but not joined to a fund. Data quality lists them.' : 'Unmatched TER rows were skipped. Check the scheme names and NAV coverage before trying again.' }}</p>
        <p v-for="message in item.errors" :key="message" class="issue">{{ message }}</p>
        <template v-if="item.mode === 'download'">
          <button v-for="kind in item.failed" :key="kind" class="button secondary" :disabled="busy || !!offline"
            @click="run(kind)">Retry {{ kind.toUpperCase() }}</button>
        </template>
        <p v-else-if="item.failed?.length">Choose a corrected file above and upload it again.</p>
      </section>
    </article>
  </section>
</template>

<style scoped>
.updates{display:grid;gap:16px;grid-template-columns:minmax(0,1fr)}
.topline,header,.fileline{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap}

header{justify-content:flex-start;margin-bottom:12px}
header span,p,small{color:var(--subtle);font-size:13px}
.source-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,360px),1fr));gap:18px}
article{background:white;border:1px solid var(--line);border-radius:var(--radius);padding:var(--inset);min-width:0}
.date{display:block;font-size:24px;line-height:1.4;padding:2px 0 12px;border-bottom:1px solid var(--line);margin-bottom:12px}
label{display:block;font-size:13px;font-weight:600;margin-bottom:8px}
input{min-width:0;flex:1 1 195px;max-width:100%;padding:8px;font-size:12px}
input::file-selector-button{border:0;border-radius:5px;padding:5px 9px;background:#f5eded;color:var(--green);cursor:pointer}
.entry{border-top:1px solid var(--line);padding:14px 0;overflow-wrap:anywhere}
.entry p,.entry button{margin-top:7px}
.entry span{color:#23674a;font-weight:600}
.notice{background:#edf6f0;padding:14px;border-radius:8px;overflow-wrap:anywhere}
.warning{background:#ffefda}
.entry .issue,.warning{color:#97410d}
</style>
