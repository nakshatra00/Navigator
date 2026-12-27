import test from 'node:test'
import assert from 'node:assert/strict'
import { historyRows, pointRows } from '../src/navDownload.js'
import { plain } from '../src/xlsx.js'
const fund={fund_name:'Fund A',amfi_code:'119550',isin:'INF209K01YN0'}
test('point to point has one row a fund and keeps missing NAVs blank',()=>{
  const rows=plain(pointRows({funds:[{...fund,start_nav_date:'2026-03-31',start_nav:'10.0',end_nav_date:'2026-12-24',end_nav:'11',period_return_pct:10,annualised_return_pct:13.619403,unavailable_reason:null},{...fund,isin:null,unavailable_reason:'No NAV.'}]}))
  assert.deepEqual(rows[1],['Fund A',119550,'INF209K01YN0','2026-03-31','10.0','2026-12-24','11','10%','13.619403%',''])
  assert.deepEqual(rows[2],['Fund A',119550,'','','','','','','','No NAV.'])
})
test('daily history has codes and ISINs above one row a day',()=>{
  const rows=plain(historyRows({funds:[fund,{...fund,fund_name:'Fund B',amfi_code:null}],days:[['2026-12-24','10.5',null]]}))
  assert.deepEqual(rows,[['Fund','Fund A','Fund B'],['AMFI code',119550,''],['ISIN','INF209K01YN0','INF209K01YN0'],['2026-12-24','10.5','']])
})
