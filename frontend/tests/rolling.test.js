import test from 'node:test'
import assert from 'node:assert/strict'
import { cutoffRank, dayParts, headline, quartileOf, rollingSheets, standing, summarise } from '../src/rolling.js'

const record=(id,date,end,value)=>({fund_id:id,end_nav_date:end,annualised_return_pct:value,period_return_pct:value,estimated_gross_return_pct:value+1,estimated_gross_period_return_pct:value+1})
// Ranks of the two funds, for the days below.
const RANKS={'2026-12-18':[2,1],'2026-12-19':[2,1],'2026-12-21':[1,null]}
const days=[['2026-12-18',2,4],['2026-12-19',2,4],['2026-12-21',-1,null]].map(([date,a,b])=>{const end=date==='2026-12-19'?'2026-12-18':date;return {date,requested_start_date:'2025'+date.slice(4),net_eligible_funds:b==null?1:2,funds:[{...record(1,date,end,a),rank:RANKS[date][0]},{...record(2,date,end,0),annualised_return_pct:b,rank:RANKS[date][1]}],net_thresholds:{q1:4,median:2,q3:2}}})
const funds=[{id:1,name:'Zed Fund',amfi_code:'100001'},{id:2,name:'Alpha Fund',amfi_code:'100002'}]

test('the summary counts only days with a new NAV and a return',()=>{
  assert.deepEqual(summarise(days,1,'annualised_return_pct'),{count:2,average:.5,low:-1,high:2,negative:50})
  assert.equal(summarise(days,2,'annualised_return_pct').count,1)
  assert.equal(summarise(days,3,'annualised_return_pct'),null)
})
test('long ranges are asked for in parts, without gaps',()=>{
  assert.deepEqual(dayParts('2010-01-01','2026-12-24').map(p=>p[0]),['2010-01-01','2020-01-02'])
  assert.deepEqual(dayParts('2025-01-01','2026-12-24',366),[['2025-01-01','2026-01-01'],['2026-01-02','2026-12-24']])
  assert.deepEqual(dayParts('2026-12-24','2026-12-24'),[['2026-12-24','2026-12-24']])
})
test('the workbook has a summary, a sheet for each period and the details',()=>{
  const sheets=rollingSheets([{period:'1M',days,funds},{period:'1Y',days,funds}],{peer:'Test',basis:'net',actual:false,from:'2026-12-18',to:'2026-12-21',members:'',isOwn:f=>f.id===1})
  assert.deepEqual(sheets.map(s=>s.name),['Summary','Rolling 1M','Rolling 1Y','Details'])
  assert.deepEqual(sheets[0].rows[1],['Zed Fund',100001,'1M',{number:.005,style:'percent'},{number:-.01,style:'percent'},{number:.02,style:'percent'},{number:.5,style:'percent'},2,1.5,{number:0,style:'percent'},{number:0,style:'percent'},{number:1,style:'percent'},{number:0,style:'percent'},null])
  assert.equal(sheets[0].rows.length,5)
  // Saturday repeats Friday, so it is left out. Your fund comes first.
  assert.deepEqual(sheets[1].rows.slice(2).map(r=>r[0].day),['2026-12-18','2026-12-21'])
  assert.deepEqual(sheets[1].rows[0],['Date','Counted from','Zed Fund','Alpha Fund','Q1 cutoff','Q2 cutoff','Q3 cutoff'])
  assert.equal(sheets[1].rows[3][3],null)
  assert.equal(rollingSheets([{period:'1M',days,funds}],{basis:'net',actual:true})[1].rows[0].length,4)
})

test('quartiles follow the cutoff ranks of the server',()=>{
  assert.deepEqual([1,2,3].map(n=>cutoffRank(11,n)),[3,6,8])
  assert.deepEqual([1,2,3].map(n=>cutoffRank(10,n)),[3,5,8])
  assert.deepEqual([3,4,6,7,8,9].map(r=>quartileOf(r,11)),[1,2,2,3,3,4])
  assert.equal(quartileOf(1,1),null);assert.equal(quartileOf(null,11),null)
})
test('standing counts ranks, quartiles and the days your fund was ahead on NAV days only',()=>{
  assert.deepEqual(standing(days,2,'net',1),{averageRank:1,quartiles:[100,0,0,0],ahead:0})
  assert.deepEqual(standing(days,1,'net',1),{averageRank:1.5,quartiles:[0,0,100,0],ahead:null})
  assert.deepEqual(standing(days,9,'net',1),{averageRank:null,quartiles:null,ahead:null})
})
test('the sentence gives the rank, the gap and when it last changed half',()=>{
  const day=(date,rank,gap)=>({date,net_eligible_funds:11,byId:{1:{rank,gap_to_median_pp:gap}}}),list=[day('2026-12-16',4,.1),day('2026-12-17',6,0),day('2026-12-18',null,null),day('2026-12-21',9,-.4),day('2026-12-22',10,-.5)]
  assert.equal(headline(list,4,1,'net',d=>d),'Ranked 10 of 11, 0.50 pp below the median. Last in the top half on 2026-12-17.')
  assert.equal(headline(list,1,1,'net',d=>d),'Ranked 6 of 11, level with the median. In the top half on every date loaded.')
  assert.equal(headline([list[3],...list.slice(0,1)],1,1,'net',d=>d),'Ranked 4 of 11, 0.10 pp above the median. In the top half since 2026-12-16.')
  assert.equal(headline(list,2,1,'net',d=>d),'')
})
