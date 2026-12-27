import test from 'node:test'
import assert from 'node:assert/strict'
import {freshness,ownFundGaps,thresholdBasis,thresholdValues,shortNames } from '../src/insights.js'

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

test('your fund shows gaps to Q2 and Q3 only when it is below them',()=>{

  const period={gap_to_q1_pp:.1,gap_to_median_pp:.4,gap_to_q3_pp:.5,gross_gap_to_q1_pp:-.8,gross_gap_to_median_pp:-.32,gross_gap_to_q3_pp:-.001}
  assert.deepEqual(ownFundGaps(period,'net').map(g=>g.key),['q1'])
  assert.deepEqual(ownFundGaps(period,'gross').map(g=>g.key),['q1','q2'])
  assert.deepEqual(ownFundGaps({},'net'),[{key:'q1',value:null}])
})
test('funds are named by fund house unless two share one',()=>{
  const funds=[{id:1,name:'Axis Gilt'},{id:2,name:'Axis Liquid'},{id:3,name:'DSP Gilt'},{id:4,name:'New Fund'}]
  assert.deepEqual(shortNames(funds,{1:'Axis Mutual Fund',2:'Axis Mutual Fund',3:'DSP Mutual Fund'}),{1:'Axis Gilt',2:'Axis Liquid',3:'DSP',4:'New Fund'})
})
