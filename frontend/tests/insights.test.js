import test from 'node:test'
import assert from 'node:assert/strict'
import {freshness,ownFundGaps,thresholdBasis,thresholdValues,shortNames,quartile } from '../src/insights.js'

test('freshness preserves missing and flags only dates older than seven days',()=>{
  assert.equal(freshness(null,'2026-11-17').state,'missing')
  assert.equal(freshness('2026-11-10','2026-11-17').state,'current')
  assert.equal(freshness('2026-11-09','2026-11-17').label,'8 days old')
  assert.equal(freshness('2026-11-18','2026-11-17').state,'missing')
})
test('reference lines only use thresholds with the matching return basis',()=>{
  assert.equal(thresholdBasis('annualised_return_pct'),'net_thresholds')
  assert.equal(thresholdBasis('period_return_pct'),null)
  assert.equal(thresholdBasis('estimated_gross_return_pct'),'gross_thresholds')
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
test('a fund is in the first quartile whose cutoff it reaches',()=>{
  const at=(q1,median,q3)=>quartile({gap_to_q1_pp:q1,gap_to_median_pp:median,gap_to_q3_pp:q3},'net')
  assert.deepEqual([at(0,1,2),at(-1,0,1),at(-2,-1,0),at(-3,-2,-1)],[1,2,3,4])
  assert.equal(at(null,null,null),null)
  assert.equal(quartile(undefined,'gross'),null)
  assert.equal(quartile({gross_gap_to_q1_pp:0.1,gross_gap_to_median_pp:1,gross_gap_to_q3_pp:2,gap_to_q1_pp:-1},'gross'),1)
})
