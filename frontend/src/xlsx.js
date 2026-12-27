import { csvString } from './csv.js'
// Writes a real Excel workbook without a library or internet. A cell is text, a number, null, or one of these:
export const day=value=>value?{day:value}:null                                                    // '2026-12-24' as a date
export const percent=value=>Number.isFinite(value)?{number:value/100,style:'percent'}:null        // 4.5 as 4.50%
export const points=value=>Number.isFinite(value)?{number:value,style:'points'}:null              // a gap in percentage points
export const nav=value=>value==null||value===''?null:{number:Number(value),style:'nav',text:String(value)}
export const code=value=>/^[1-9]\d*$/.test(value??'')?Number(value):value??null                   // AMFI codes match as numbers in lookups
const styles=['general','head','day','percent','points','nav']

const xml=text=>String(text).replace(/[\u0000-\u0008\u000b\u000c\u000e-\u001f\ufffe\uffff]/g,'').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;')
export function column(index){let name='';for(let n=index+1;n;n=Math.floor((n-1)/26))name=String.fromCharCode(65+(n-1)%26)+name;return name}
// Excel counts days from 30 December 1899.
export const serial=value=>Math.round(Date.parse(`${value}T00:00:00Z`)/86400000)+25569
function cell(value,at,head){
  if(value==null||value==='')return ''
  const style=styles.indexOf(head?'head':value.day?'day':value.style||'general'),s=style?` s="${style}"`:''
  const number=value.day?serial(value.day):typeof value==='number'?value:value.number
  if(typeof number==='number')return Number.isFinite(number)?`<c r="${at}"${s}><v>${number}</v></c>`:''
  return `<c r="${at}"${s} t="inlineStr"><is><t xml:space="preserve">${xml(value)}</t></is></c>`
}
const width=value=>value==null?0:value.day?12:typeof value==='object'?10:String(value).length+2
function sheetXml({rows,heads=1,left=0,filter=false}){
  const columns=Math.max(1,...rows.map(r=>r.length)),wide=Array(columns).fill(9)
  for(const row of rows.slice(0,200))row.forEach((v,i)=>{wide[i]=Math.min(60,Math.max(wide[i],width(v)))})
  const corner=`${column(left)}${heads+1}`,pane=left&&heads?'bottomRight':heads?'bottomLeft':'topRight'
  return `<?xml version="1.0" encoding="UTF-8" standalone="yes"?><worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetViews><sheetView workbookViewId="0">${heads||left?`<pane${left?` xSplit="${left}"`:''}${heads?` ySplit="${heads}"`:''} topLeftCell="${corner}" activePane="${pane}" state="frozen"/><selection pane="${pane}"/>`:''}</sheetView></sheetViews><cols>${wide.map((w,i)=>`<col min="${i+1}" max="${i+1}" width="${w}" customWidth="1"/>`).join('')}</cols><sheetData>${
    rows.map((row,r)=>`<row r="${r+1}">${row.map((v,i)=>cell(v,`${column(i)}${r+1}`,r<heads)).join('')}</row>`).join('')}</sheetData>${filter&&rows.length>heads?`<autoFilter ref="A${heads}:${column(columns-1)}${rows.length}"/>`:''}</worksheet>`
}
const main='http://schemas.openxmlformats.org/spreadsheetml/2006/main',office='http://schemas.openxmlformats.org/officeDocument/2006/relationships',pack='http://schemas.openxmlformats.org/package/2006'
const stylesXml=`<?xml version="1.0" encoding="UTF-8" standalone="yes"?><styleSheet xmlns="${main}"><numFmts count="4"><numFmt numFmtId="164" formatCode="dd\\-mmm\\-yyyy"/><numFmt numFmtId="165" formatCode="0.00%"/><numFmt numFmtId="166" formatCode="+0.00;\\-0.00;0.00"/><numFmt numFmtId="167" formatCode="0.0000"/></numFmts><fonts count="2"><font><sz val="11"/><name val="Calibri"/></font><font><b/><sz val="11"/><color rgb="FFFFFFFF"/><name val="Calibri"/></font></fonts><fills count="3"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill><fill><patternFill patternType="solid"><fgColor rgb="FF870E25"/></patternFill></fill></fills><borders count="1"><border/></borders><cellStyleXfs count="1"><xf/></cellStyleXfs><cellXfs count="6"><xf xfId="0"/><xf xfId="0" fontId="1" fillId="2" applyFont="1" applyFill="1"/>${[164,165,166,167].map(id=>`<xf xfId="0" numFmtId="${id}" applyNumberFormat="1"/>`).join('')}</cellXfs><cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles></styleSheet>`

const table=Array.from({length:256},(_,n)=>{for(let k=0;k<8;k++)n=n&1?0xedb88320^(n>>>1):n>>>1;return n>>>0})
export function crc32(bytes){let c=0xffffffff;for(const b of bytes)c=table[(c^b)&255]^(c>>>8);return (c^0xffffffff)>>>0}
async function zip(files){
  const parts=[],index=[];let offset=0
  for(const [name,text] of files){
    const path=new TextEncoder().encode(name),raw=new TextEncoder().encode(text)
    const packed=new Uint8Array(await new Response(new Blob([raw]).stream().pipeThrough(new CompressionStream('deflate-raw'))).arrayBuffer())
    // Shared by the file's own header and the index at the end. Bit 11 marks the names as UTF-8; the date is 1 Jan 1980.
    const info=new DataView(new ArrayBuffer(26));[20,0x800,8,0,0x21].forEach((v,i)=>info.setUint16(i*2,v,true));[crc32(raw),packed.length,raw.length].forEach((v,i)=>info.setUint32(10+i*4,v,true));info.setUint16(22,path.length,true)
    const local=new Uint8Array(30),entry=new Uint8Array(46)
    local.set([80,75,3,4]);local.set(new Uint8Array(info.buffer),4)
    entry.set([80,75,1,2,20,0]);entry.set(new Uint8Array(info.buffer),6);new DataView(entry.buffer).setUint32(42,offset,true)
    parts.push(local,path,packed);index.push(entry,path);offset+=30+path.length+packed.length
  }
  const size=index.reduce((n,p)=>n+p.length,0),end=new DataView(new ArrayBuffer(22))
  end.setUint32(0,0x06054b50,true);end.setUint16(8,files.length,true);end.setUint16(10,files.length,true);end.setUint32(12,size,true);end.setUint32(16,offset,true)
  return new Blob([...parts,...index,end.buffer],{type:'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'})
}
// sheets: {name, rows, heads: heading rows, left: columns kept in view, filter}
export function workbook(sheets){
  const files=sheets.map((sheet,i)=>[`xl/worksheets/sheet${i+1}.xml`,sheetXml(sheet)])
  return zip([
    ['[Content_Types].xml',`<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Types xmlns="${pack}/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>${files.map(([name])=>`<Override PartName="/${name}" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>`).join('')}</Types>`],
    ['_rels/.rels',`<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="${pack}/relationships"><Relationship Id="rId1" Type="${office}/officeDocument" Target="xl/workbook.xml"/></Relationships>`],
    ['xl/workbook.xml',`<?xml version="1.0" encoding="UTF-8" standalone="yes"?><workbook xmlns="${main}" xmlns:r="${office}"><sheets>${sheets.map((s,i)=>`<sheet name="${xml(s.name)}" sheetId="${i+1}" r:id="rId${i+1}"/>`).join('')}</sheets></workbook>`],
    ['xl/_rels/workbook.xml.rels',`<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="${pack}/relationships">${sheets.map((s,i)=>`<Relationship Id="rId${i+1}" Type="${office}/worksheet" Target="worksheets/sheet${i+1}.xml"/>`).join('')}<Relationship Id="rId${sheets.length+1}" Type="${office}/styles" Target="styles.xml"/></Relationships>`],
    ['xl/styles.xml',stylesXml],...files])
}
// The same cells as plain text for a CSV file.
export const plain=rows=>rows.map(row=>row.map(v=>v==null?'':v.day||(typeof v==='object'?v.text??(v.style==='percent'?`${Number((v.number*100).toFixed(6))}%`:Number(v.number.toFixed(6))):v)))
export function saveFile(blob,filename){
  const url=URL.createObjectURL(blob),link=document.createElement('a')
  link.href=url;link.download=filename;document.body.appendChild(link);link.click();link.remove()
  setTimeout(()=>URL.revokeObjectURL(url),1000)
}
export const fileName=(...parts)=>parts.filter(Boolean).join(' ').replace(/[^\w .-]+/g,' ').replace(/\s+/g,' ').trim()
export const saveExcel=async(sheets,name)=>saveFile(await workbook(sheets),`${name}.xlsx`)
export const saveCsv=(rows,name)=>saveFile(new Blob([csvString(plain(rows))],{type:'text/csv;charset=utf-8'}),`${name}.csv`)
