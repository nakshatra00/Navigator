import test from 'node:test'
import assert from 'node:assert/strict'
import { activeMembership, api, chartPoints, formatDate, money, queryString, rate } from '../src/api.js'

test('missing financial values remain blank while zero stays zero', () => {
  assert.equal(money(null), '—')
  assert.equal(money('0.0000'), '0.00')
  assert.equal(rate('0'), '0%')
  assert.equal(rate(null), '—')
  assert.equal(rate('0.6500'), '0.65%')
})
test('query parameters preserve zero and escape search text', () => {
  const query = new URLSearchParams(queryString({q:'A&B', page:0, empty:'', missing:null}))
  assert.equal(query.get('q'),'A&B')
  assert.equal(query.get('page'),'0')
  assert.equal(query.has('empty'),false)
})
test('membership uses inclusive start and exclusive end', () => {
  const member={valid_from:'2026-10-16',valid_to:'2026-11-01'}
  assert.equal(activeMembership(member,'2026-10-15'),false)
  assert.equal(activeMembership(member,'2026-10-16'),true)
  assert.equal(activeMembership(member,'2026-11-01'),false)
  assert.equal(activeMembership({...member,valid_to:null},'2027-01-01'),true)
})
test('charts handle flat, zero, empty and invalid source values', () => {
  assert.equal(chartPoints([]),'')
  assert.equal(chartPoints([{value:'not a number'}]),'')
  assert.equal(chartPoints([{value:'0'},{value:'0'}]).includes('NaN'),false)
  assert.equal(chartPoints([{value:'10'},{value:'11'}]),'8.00,148.00 592.00,12.00')
  assert.equal(formatDate(null),'—')
})
test('API forwards CSRF tokens and preserves server validation messages', async () => {
  const original=globalThis.fetch
  const calls=[]
  try {
    globalThis.fetch=async (url,options)=>{calls.push({url,options});return {ok:true,json:async()=>({csrf_token:'session-token'})}}
    await api('/bootstrap')
    await api('/peers',{method:'POST',body:{name:'Research'}})
    assert.equal(calls[1].options.headers['X-Navdb-Token'],'session-token')
    assert.equal(JSON.parse(calls[1].options.body).name,'Research')
    globalThis.fetch=async()=>({ok:false,json:async()=>({error:'Dates overlap.'})})
    await assert.rejects(api('/memberships'),/Dates overlap/)
    globalThis.fetch=async()=>({ok:false,json:async()=>{throw new Error('not JSON')}})
    await assert.rejects(api('/bootstrap'),/local API is unavailable/)
  } finally {globalThis.fetch=original}
})

test('renews an outdated token and retries the rejected write once', async () => {
  const original=globalThis.fetch,calls=[]
  try {
    globalThis.fetch=async (url,options={})=>{
      calls.push({url,options})
      if(url==='/api/bootstrap')return {ok:true,json:async()=>({csrf_token:'old-token'})}
      if(url==='/api/security-token')return {ok:true,json:async()=>({csrf_token:'new-token'})}
      if(options.headers['X-Navdb-Token']==='old-token')return {ok:false,status:403,json:async()=>({code:'TOKEN_RENEWAL_REQUIRED'})}
      return {ok:true,json:async()=>({added:1})}
    }
    await api('/bootstrap')
    assert.deepEqual(await api('/memberships',{method:'POST',body:{fund_ids:[12]}}),{added:1})
    assert.deepEqual(calls.map(c=>c.url),['/api/bootstrap','/api/memberships','/api/security-token','/api/memberships'])
    assert.equal(calls[3].options.headers['X-Navdb-Token'],'new-token')
    assert.equal(calls[3].options.body,calls[1].options.body)
  } finally {globalThis.fetch=original}
})

test('does not retry other rejections or ambiguous network failures', async () => {
  const original=globalThis.fetch;let calls=0
  try {
    globalThis.fetch=async()=>{calls++;return {ok:false,status:403,json:async()=>({error:'Cross-origin writes are not allowed.'})}}
    await assert.rejects(api('/peers',{method:'POST',body:{name:'X'}}),/Cross-origin/)
    assert.equal(calls,1)
    globalThis.fetch=async()=>{calls++;throw new TypeError('network failure')}
    await assert.rejects(api('/peers',{method:'POST',body:{name:'X'}}),/Cannot connect/)
    assert.equal(calls,2)
  } finally {globalThis.fetch=original}
})
