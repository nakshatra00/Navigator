import test from 'node:test'
import assert from 'node:assert/strict'
import { gridDays, joinGrids } from '../src/grid.js'

const part=(starts,net,gross,rank)=>({starts,net,gross,ter:net.map(r=>r.map(()=>.3)),elapsed:net.map(r=>r.map(v=>v==null?null:366)),rank,gross_rank:rank,net_cutoffs:starts.map(()=>[7,6,6,5]),gross_cutoffs:starts.map(()=>[8,7,7,6])})
const grid={start_date:'2026-12-17',dates:['2026-12-17','2026-12-18'],funds:[{id:1,name:'A'},{id:2,name:'B'}],absent:[[],[0]],no_nav:[[1],[]],
  periods:{'1Y':part(['2025-12-17','2025-12-18'],[[7,5],[null,6]],[[8,6],[null,7]],[[1,2],[null,1]]),'3Y':part(['2023-12-17','2023-12-18'],[[7,5],[null,6]],[[8,6],[null,7]],[[1,2],[null,1]])}}

test('one period becomes a record for each day and fund',()=>{
  const days=gridDays(grid,'1Y')
  assert.deepEqual(days.map(d=>d.funds.map(f=>f.fund_id)),[[1],[1,2]])        // fund 2 joined on the second day
  assert.deepEqual(days.map(d=>d.net_eligible_funds),[1,2])
  assert.deepEqual([days[0].funds[0].end_nav_date,days[1].funds[0].end_nav_date],['2026-12-17',null])
  assert.equal(days[1].funds[0].gap_to_median_pp,-1);assert.equal(days[1].funds[0].gross_gap_to_q1_pp,-2)
  assert.equal(days[0].net_thresholds.q1,7)
})
test('the return before annualising is simple up to a year and compounded after it',()=>{
  assert.ok(Math.abs(gridDays(grid,'1Y')[0].funds[0].period_return_pct-7*366/365)<1e-9)
  assert.ok(Math.abs(gridDays(grid,'3Y')[0].funds[0].period_return_pct-(1.07**(366/365)-1)*100)<1e-9)
})
test('earlier days go in front, also for a fund that only one part has',()=>{
  const older={...grid,start_date:'2026-12-15',dates:['2026-12-15'],funds:[{id:1,name:'A'},{id:3,name:'C'}],absent:[[],[]],no_nav:[[],[]],periods:{'1Y':part(['2025-12-15'],[[4],[3]],[[5],[4]],[[1],[2]])}}
  const all=joinGrids(older,{...grid,periods:{'1Y':grid.periods['1Y']}})
  assert.deepEqual([all.start_date,all.dates,all.funds.map(f=>f.id)],['2026-12-15',['2026-12-15','2026-12-17','2026-12-18'],[1,3,2]])
  assert.deepEqual(all.periods['1Y'].net,[[4,7,5],[3,null,null],[null,null,6]])
  assert.deepEqual([all.absent,all.no_nav],[[[],[1,2],[0,1]],[[2],[1,2],[0]]])
  assert.deepEqual(gridDays(all,'1Y').map(d=>d.funds.map(f=>f.fund_id)),[[1,3],[1],[1,2]])
})
