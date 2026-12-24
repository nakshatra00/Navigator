import test from 'node:test'
import assert from 'node:assert/strict'
import { auditReturn } from '../src/returnAudit.js'

test('checks exact NAV dates, annualisation and weighted TER gross arithmetic',()=>{
  const net=(405.2139/390.3384-1)*100,annual=net*365/367
  const record={start_nav_value:'390.3384',end_nav_value:'405.2139',start_nav_date:'2025-11-14',end_nav_date:'2026-11-16',period_return_pct:net,annualised_return_pct:annual,average_ter_pct:.41,estimated_gross_return_pct:annual+.41,estimated_gross_period_return_pct:net+.41*367/365}
  const result=auditReturn(record)
  assert.equal(result.elapsed,367);assert.equal(result.status,'matched');assert.equal(result.grossStatus,'matched')
  assert.equal(auditReturn({...record,average_ter_pct:0,estimated_gross_return_pct:annual,estimated_gross_period_return_pct:net}).grossStatus,'matched')
  assert.equal(auditReturn({...record,estimated_gross_return_pct:99}).grossStatus,'mismatch')
  assert.equal(auditReturn({...record,annualised_return_pct:99}).status,'mismatch')
  assert.equal(auditReturn({...record,average_ter_pct:null}).grossStatus,'unavailable')
  assert.equal(auditReturn({...record,start_nav_value:'0'}).status,'unavailable')
  assert.equal(auditReturn({...record,start_nav_date:'2026-11-16'}).status,'unavailable')
  assert.equal(auditReturn(null).status,'unavailable')
})

test('one-year validation checks period returns without requiring annualised values',()=>{
  const net=(110/100-1)*100, gross=net+0.4*367/365
  const record={start_nav_value:'100',end_nav_value:'110',start_nav_date:'2025-11-14',end_nav_date:'2026-11-16',period_return_pct:net,average_ter_pct:0.4,estimated_gross_period_return_pct:gross}
  assert.equal(auditReturn(record,{periodOnly:true}).status,'matched')
  assert.equal(auditReturn(record,{periodOnly:true}).grossStatus,'matched')
  assert.equal(auditReturn({...record,period_return_pct:99},{periodOnly:true}).status,'mismatch')
  assert.equal(auditReturn({...record,estimated_gross_period_return_pct:99},{periodOnly:true}).grossStatus,'mismatch')
  assert.equal(auditReturn(record).status,'unavailable')
})
