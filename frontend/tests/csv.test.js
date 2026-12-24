import test from 'node:test'
import assert from 'node:assert/strict'
import { csvCell, csvString, tableRows } from '../src/csv.js'

test('CSV escapes fields and protects spreadsheet formulas while preserving numeric returns',()=>{
  assert.equal(csvCell('Fund, "A"'), '"Fund, ""A"""')
  assert.equal(csvCell('=HYPERLINK("bad")'), '"\'=HYPERLINK(""bad"")"')
  assert.equal(csvCell('-1.25%'), '"-1.25%"')
  assert.equal(csvCell('-0.24 pp'), '"-0.24 pp"')
  assert.equal(csvCell('+CMD'), '"\'+CMD"')
  assert.equal(csvString([['Name','Return'],['A','0%']]),'\ufeff"Name","Return"\r\n"A","0%"\r\n')
})

test('exports merged headers and the displayed body without action columns',()=>{
  const cell=(text,rowSpan=1,colSpan=1)=>({innerText:text,rowSpan,colSpan})
  const header=[{children:[cell('Fund',2),cell('Net',1,2),cell('Manage',2)]},{children:[cell('FYTD'),cell('QTD')]}]
  const row={children:[cell('Scheme A'),cell('1%'),cell('2%'),cell('Edit')],querySelector:()=>null}
  const expanded={hasAttribute:name=>name==='data-csv-ignore',querySelector:()=>null,children:[cell('Expanded validation')]}
  const table={querySelectorAll:selector=>selector==='thead tr'?header:[row,expanded]}
  assert.deepEqual(tableRows(table),[['Fund','Net · FYTD','Net · QTD'],['Scheme A','1%','2%']])
})

test('exports the anchor date even when the visual heading is simplified',()=>{
  const headerCell={innerText:'',rowSpan:1,colSpan:1,getAttribute:name=>name==='data-csv-label'?'FYTD 2026-03-31':null}
  const table={querySelectorAll:selector=>selector==='thead tr'?[{children:[{innerText:'Net',rowSpan:1,colSpan:1}]},{children:[headerCell]}]:[]}
  assert.deepEqual(tableRows(table),[['Net · FYTD 2026-03-31']])
})
