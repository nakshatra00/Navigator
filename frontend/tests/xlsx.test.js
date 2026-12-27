import test from 'node:test'
import assert from 'node:assert/strict'
import { inflateRawSync } from 'node:zlib'
import { code, column, crc32, day, fileName, nav, percent, plain, points, serial, workbook } from '../src/xlsx.js'

async function unzip(blob){
  const b=Buffer.from(await blob.arrayBuffer()),files={};let at=b.readUInt32LE(b.length-6)
  for(let n=b.readUInt16LE(b.length-12);n;n--){
    const crc=b.readUInt32LE(at+16),size=b.readUInt32LE(at+20),length=b.readUInt16LE(at+28),local=b.readUInt32LE(at+42)
    const name=b.toString('utf8',at+46,at+46+length),start=local+30+b.readUInt16LE(local+26),raw=inflateRawSync(b.subarray(start,start+size))
    assert.equal(b.readUInt32LE(local),0x04034b50);assert.equal(crc32(raw),crc);files[name]=raw.toString();at+=46+length
  }
  return files
}
test('columns, dates and codes use Excel’s own forms',()=>{
  assert.deepEqual([0,25,26,701,702].map(column),['A','Z','AA','ZZ','AAA'])
  assert.equal(serial('2024-02-29'),45351);assert.equal(serial('1900-03-01'),61)
  assert.equal(code('119551'),119551);assert.equal(code('INF209K'),'INF209K');assert.equal(code(null),null);assert.equal(code('0123'),'0123')
})
test('a workbook keeps numbers, dates and text apart',async()=>{
  const files=await unzip(await workbook([{name:'Returns & ranks',heads:1,left:1,filter:true,rows:[['Fund','NAV'],['A <b> & "c"',nav('392.8087')],['=1+1',percent(4.5)],[day('2026-12-24'),points(-.25)],[null,nav(null)]]}]))
  const sheet=files['xl/worksheets/sheet1.xml']
  assert.match(sheet,/<c r="B2" s="5"><v>392\.8087<\/v><\/c>/);assert.match(sheet,/<c r="B3" s="3"><v>0\.045<\/v>/)
  assert.match(sheet,/<c r="A4" s="2"><v>46380<\/v>/);assert.match(sheet,/<c r="B4" s="4"><v>-0\.25<\/v>/)
  assert.match(sheet,/A &lt;b&gt; &amp; &quot;c&quot;/);assert.match(sheet,/t="inlineStr"><is><t xml:space="preserve">=1\+1/)
  assert.match(sheet,/<row r="5"><\/row>/);assert.match(sheet,/topLeftCell="B2"/);assert.match(files['xl/workbook.xml'],/Returns &amp; ranks/)
})
test('the CSV has the same values, with NAVs exactly as published',()=>{
  assert.deepEqual(plain([[day('2026-12-24'),nav('10.5000'),percent(4.123456789),points(-.1),119551,null]]),[['2026-12-24','10.5000','4.123457%',-.1,119551,'']])
  assert.equal(fileName('NAV','Banking & PSU: Debt','2026-12-24'),'NAV Banking PSU Debt 2026-12-24')
})
