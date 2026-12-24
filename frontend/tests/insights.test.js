import test from 'node:test'
import assert from 'node:assert/strict'
import {freshness,thresholdBasis,thresholdValues} from '../src/insights.js'

test('freshness preserves missing and flags only dates older than seven days',()=>{
  assert.equal(freshness(null,'2026-11-17').state,'missing')
  assert.equal(freshness('2026-11-10','2026-11-17').state,'current')
  assert.equal(freshness('2026-11-09','2026-11-17').label,'8 days old')
  assert.equal(freshness('2026-11-18','2026-11-17').state,'missing')
})
test('reference lines only use thresholds with the matching return basis',()=>{
  assert.equal(thresholdBasis('annualised_return_pct',false),'net_thresholds')
  assert.equal(thresholdBasis('period_return_pct',false),null)
  assert.equal(thresholdBasis('period_return_pct',true),'net_thresholds')
  assert.equal(thresholdBasis('estimated_gross_period_return_pct',true),'gross_thresholds')
  assert.deepEqual(thresholdValues([{net_thresholds:{q1:0}},{net_thresholds:null}],'net_thresholds','q1'),[0,null])
})
