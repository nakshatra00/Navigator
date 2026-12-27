// Preserve the displayed value, while preventing spreadsheet formula injection.
export function csvCell(value){
  let text=String(value??'').replace(/\r\n?/g,'\n')
  const trimmed=text.trimStart()
  const numeric=/^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:%|\s*pp)?$/i.test(trimmed)
  if (/^[=+@\-\t\r]/.test(trimmed)&&!numeric) text="'"+text
  return `"${text.replaceAll('"','""')}"`
}
export function csvString(rows){return '\ufeff'+rows.map(row=>row.map(csvCell).join(',')).join('\r\n')+'\r\n'}

export function tableRows(table){
  const headerRows=[...table.querySelectorAll('thead tr')],grid=[]
  headerRows.forEach((row,r)=>{
    grid[r]||=[];let column=0
    for(const cell of row.children){
      while(grid[r][column]!==undefined)column++
      const text=(cell.getAttribute?.('data-csv-label') || cell.innerText).replace(/\s+/g,' ').trim()
      for(let y=r;y<r+(cell.rowSpan||1);y++){
        grid[y]||=[]
        for(let x=column;x<column+(cell.colSpan||1);x++)grid[y][x]=text
      }
      column+=cell.colSpan||1
    }
  })
  const width=Math.max(0,...grid.map(row=>row.length))
  const headers=Array.from({length:width},(_,column)=>[...new Set(grid.map(row=>row[column]).filter(Boolean))].join(' · '))
  const included=headers.map((h,i)=>({h,i})).filter(({h})=>h&&!/^(select|open|manage)$/i.test(h))
  const result=[included.map(({h})=>h)]
  for(const row of table.querySelectorAll('tbody tr')){
    if(row.hasAttribute?.('data-csv-ignore'))continue
    if(row.querySelector('.table-empty'))continue
    const cells=[...row.children]
    result.push(included.map(({i})=>(cells[i]?.getAttribute?.('data-csv-value')||cells[i]?.innerText||'').replace(/\s+/g,' ').trim()))
  }
  return result
}

export const downloadTable=(table,filename)=>downloadRows(tableRows(table),filename)
export function downloadRows(rows,filename){
  const blob=new Blob([csvString(rows)],{type:'text/csv;charset=utf-8'})
  const url=URL.createObjectURL(blob),link=document.createElement('a')
  link.href=url;link.download=filename;document.body.appendChild(link);link.click();link.remove()
  setTimeout(()=>URL.revokeObjectURL(url),1000)
}
