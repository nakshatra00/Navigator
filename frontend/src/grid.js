import { overOneYear } from './returnAudit.js'
// Rolling returns for several periods arrive as lists, in the order of dates and funds. This turns one period into a record for each day and fund, as the other views have.
const GAPS=['q1','median','q3','q4']
export function gridDays(grid,period){
  const part=grid.periods[period],absent=grid.absent.map(a=>new Set(a)),noNav=grid.no_nav.map(a=>new Set(a))
  const cutoffs=row=>({q1:row[0],median:row[1],q3:row[2],q4:row[3]})
  return grid.dates.map((date,i)=>{
    const from=part.starts[i],compound=overOneYear(from,date),net=cutoffs(part.net_cutoffs[i]),gross=cutoffs(part.gross_cutoffs[i]),funds=[]
    let netCount=0,grossCount=0
    grid.funds.forEach((fund,k)=>{
      if(absent[k].has(i))return
      const n=part.net[k][i],g=part.gross[k][i],elapsed=part.elapsed[k][i]
      // The return before it was annualised.
      const actual=v=>v==null?null:compound?((1+v/100)**(elapsed/365)-1)*100:v*elapsed/365
      if(n!=null)netCount++
      if(g!=null)grossCount++
      const record={fund_id:fund.id,end_nav_date:noNav[k].has(i)?null:date,annualised_return_pct:n,period_return_pct:actual(n),estimated_gross_return_pct:g,estimated_gross_period_return_pct:actual(g),
        average_ter_pct:part.ter[k][i],rank:part.rank[k][i],gross_rank:part.gross_rank[k][i]}
      for(const q of GAPS){record[`gap_to_${q}_pp`]=n==null||net[q]==null?null:n-net[q];record[`gross_gap_to_${q}_pp`]=g==null||gross[q]==null?null:g-gross[q]}
      funds.push(record)
    })
    return {date,requested_start_date:from,funds,net_eligible_funds:netCount,gross_eligible_funds:grossCount,net_thresholds:{...net,eligible_funds:netCount},gross_thresholds:{...gross,eligible_funds:grossCount}}
  })
}
// Earlier days in front of the ones already loaded. The two can hold different funds when the peer set changed.
export function joinGrids(older,newer){
  const funds=[...new Map([...older.funds,...newer.funds].map(f=>[f.id,f])).values()],a=older.dates.length,b=newer.dates.length
  const at=(grid,f)=>grid.funds.findIndex(x=>x.id===f.id),all=n=>Array.from({length:n},(_,i)=>i),blank=n=>Array(n).fill(null)
  const marks=(key,f)=>{const i=at(older,f),j=at(newer,f);return [...(i<0?all(a):older[key][i]),...(j<0?all(b):newer[key][j]).map(n=>n+a)]}
  const periods={}
  for(const [p,x] of Object.entries(older.periods)){
    const y=newer.periods[p],row=(key,f)=>{const i=at(older,f),j=at(newer,f);return [...(i<0?blank(a):x[key][i]),...(j<0?blank(b):y[key][j])]}
    periods[p]={starts:[...x.starts,...y.starts],net_cutoffs:[...x.net_cutoffs,...y.net_cutoffs],gross_cutoffs:[...x.gross_cutoffs,...y.gross_cutoffs]}
    for(const key of ['net','gross','ter','elapsed','rank','gross_rank'])periods[p][key]=funds.map(f=>row(key,f))
  }
  return {...newer,start_date:older.start_date,dates:[...older.dates,...newer.dates],funds,absent:funds.map(f=>marks('absent',f)),no_nav:funds.map(f=>marks('no_nav',f)),periods}
}
