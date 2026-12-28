import test from 'node:test'
import assert from 'node:assert/strict'
import { dayParts, rollingSheets, summarise } from '../src/rolling.js'

const record=(id,date,end,value)=>({fund_id:id,end_nav_date:end,annualised_return_pct:value,period_return_pct:value,estimated_gross_return_pct:value+1,estimated_gross_period_return_pct:value+1})
const days=[['2026-12-18',2,4],['2026-12-19',2,4],['2026-12-21',-1,null]].map(([date,a,b])=>{const end=date==='2026-12-19'?'2026-12-18':date;return {date,requested_start_date:'2025'+date.slice(4),funds:[record(1,date,end,a),{...record(2,date,end,0),annualised_return_pct:b}],net_thresholds:{q1:4,median:2,q3:2}}})
const funds=[{id:1,name:'Zed Fund',amfi_code:'100001'},{id:2,name:'Alpha Fund',amfi_code:'100002'}]

test('the summary counts only days with a new NAV and a return',()=>{
  assert.deepEqual(summarise(days,1,'annualised_return_pct'),{count:2,average:.5,low:-1,high:2,negative:50})
  assert.equal(summarise(days,2,'annualised_return_pct').count,1)
  assert.equal(summarise(days,3,'annualised_return_pct'),null)
})
test('long ranges are asked for in parts of at most 366 days, without gaps',()=>{
  assert.deepEqual(dayParts('2025-01-01','2026-12-24'),[['2025-01-01','2026-01-01'],['2026-01-02','2026-12-24']])
  assert.deepEqual(dayParts('2026-12-24','2026-12-24'),[['2026-12-24','2026-12-24']])
})
test('the workbook has a summary, a sheet for each period and the details',()=>{
  const sheets=rollingSheets([{period:'1M',days,funds},{period:'1Y',days,funds}],{peer:'Test',basis:'net',actual:false,from:'2026-12-18',to:'2026-12-21',members:'',isOwn:f=>f.id===1})
  assert.deepEqual(sheets.map(s=>s.name),['Summary','Rolling 1M','Rolling 1Y','Details'])
  assert.deepEqual(sheets[0].rows[1],['Zed Fund',100001,'1M',{number:.005,style:'percent'},{number:-.01,style:'percent'},{number:.02,style:'percent'},{number:.5,style:'percent'},2])
  assert.equal(sheets[0].rows.length,5)
  // Saturday repeats Friday, so it is left out. Your fund comes first.
  assert.deepEqual(sheets[1].rows.slice(2).map(r=>r[0].day),['2026-12-18','2026-12-21'])
  assert.deepEqual(sheets[1].rows[0],['Date','Counted from','Zed Fund','Alpha Fund','Q1 cutoff','Q2 cutoff','Q3 cutoff'])
  assert.equal(sheets[1].rows[3][3],null)
  assert.equal(rollingSheets([{period:'1M',days,funds}],{basis:'net',actual:true})[1].rows[0].length,4)
})
