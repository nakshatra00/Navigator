let token = ''
let renewal = null

export function queryString(values = {}) {
  return new URLSearchParams(Object.entries(values).filter(([, v]) => v !== '' && v !== null && v !== undefined)).toString()
}

async function readResponse(response) {
  let data
  try { data = await response.json() } catch { throw new Error('The local API is unavailable. Check that the workspace server is running.') }
  return data
}

async function renewToken() {
  if (!renewal) renewal = (async () => {
    let response = await fetch('/api/security-token')
    // Support a server that was started before the lightweight token endpoint existed.
    if (response.status === 404) response = await fetch('/api/bootstrap')
    const data = await readResponse(response)
    if (!response.ok || !data.csrf_token) throw new Error('Could not reconnect to the local workspace. Check that the server is running and try again.')
    token = data.csrf_token
  })().finally(() => { renewal = null })
  return renewal
}

export async function api(path, options = {}) {
  const send = () => fetch(`/api${path}`, {
    ...options,
    headers: { 'Content-Type': 'application/json', ...options.headers, 'X-Navdb-Token': token },
    body: options.body === undefined ? undefined : options.body instanceof Blob ? options.body : JSON.stringify(options.body),
  })
  let response, data
  try {
    const sentToken=token
    response=await send(); data=await readResponse(response)
    const stale=response.status===403 && (data.code==='TOKEN_RENEWAL_REQUIRED' || data.error==='Your session has expired. Reload the page.')
    if (stale) {
      if (sentToken===token) await renewToken()
      response=await send(); data=await readResponse(response)
    }
  } catch (e) {
    if (e instanceof TypeError) throw new Error('Cannot connect to the local workspace. Check that the server is running and try again.')
    throw e
  }
  if (response.status===403 && (data.code==='TOKEN_RENEWAL_REQUIRED' || data.error==='Your session has expired. Reload the page.')) throw new Error('Could not reconnect to the local workspace. Please try again.')
  if (!response.ok) throw new Error(data.error || (typeof data.detail === "string" && data.detail) || `Request failed (${response.status})`)
  if (data.csrf_token) token = data.csrf_token
  return data
}

export function formatDate(value, short = false) {
  if (!value) return '—'
  return new Date(`${value}T12:00:00`).toLocaleDateString('en-IN', { day: 'numeric', month: 'short', ...(short ? {} : { year: 'numeric' }) })
}

export function money(value) {
  if (value === null || value === undefined || value === '') return '—'
  // Table presentation only; API/raw exports preserve the exact source value.
  return Number(value).toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 4 })
}

export function rate(value) {
  return value === null || value === undefined || value === '' ? '—' : `${Number(value).toLocaleString('en-IN', { maximumFractionDigits: 4 })}%`
}

export function activeMembership(member, date) {
  return member.valid_from <= date && (!member.valid_to || member.valid_to > date)
}

export function chartPoints(items, width = 600, height = 160) {
  const values = items.map(item => Number(item.value))
  if (!values.length || values.some(v => !Number.isFinite(v))) return ''
  const low = Math.min(...values), high = Math.max(...values), span = high - low || 1
  return values.map((value, index) => `${(index / Math.max(1, values.length - 1) * (width - 16) + 8).toFixed(2)},${(height - 12 - (value - low) / span * (height - 24)).toFixed(2)}`).join(' ')
}

