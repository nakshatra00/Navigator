import assert from 'node:assert/strict'
import test from 'node:test'
import { fundRows, ownFirst, planOf } from '../src/fundList.js'

test('Our funds come first and the rest keep their order',()=>{
  const list=['Axis','Aditya Birla Sun Life Gilt','Bandhan','ADITYA BIRLA SUN LIFE Liquid'].map(name=>({name}))
  assert.deepEqual(ownFirst(list).map(f=>f.name),['Aditya Birla Sun Life Gilt','ADITYA BIRLA SUN LIFE Liquid','Axis','Bandhan'])
})
test('A fund list keeps codes and values as numbers and leaves a disputed TER blank',()=>{
  const fund={name:'A',amfi_code:'119000',amc:'H',official_subcategory:'Gilt',latest_nav:'24.18',nav_date:'2026-12-24',latest_ter:'0.41',ter_date:'2026-12-23'}
  const [,row,twice,none]=fundRows([fund,{...fund,ter_conflict:1},{name:'B'}])
  assert.equal(row[1],119000);assert.equal(row[4].number,24.18);assert.ok(Math.abs(row[6].number-.0041)<1e-12);assert.equal(twice[6],null)
  assert.deepEqual([none[1],none[4],none[5],none[6]],[null,null,null,null])
})
test('the plan shown for a fund',()=>{
  assert.equal(planOf({name:'Kotak Gilt Fund',amfi_code:'119759',amfi_name:'Kotak Gilt Fund -Investment Regular-Growth - Direct'}),'Direct · Growth')
  assert.equal(planOf({name:'UTI Nifty Bank ETF',amfi_code:'148173'}),'ETF, one plan')
  assert.equal(planOf({name:'Union FMP',amfi_code:'151622',amfi_name:'Union FMP'}),'Plan not in name')
  assert.equal(planOf({name:'Old Fund',amfi_code:null}),'No Direct Growth')
})
