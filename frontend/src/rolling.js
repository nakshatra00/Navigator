import { code as amfi, day as dateCell, percent } from './xlsx.js'
import { ANNUALISED, GROSS } from './returnAudit.js'

export const PERIODS=['1W','2W','1M','2M','3M','6M','1Y','3Y','5Y'],COMMON=['1M','3M','6M','1Y','3Y','5Y']
export const returnField=(basis,actual)=>actual?(basis==='gross'?'estimated_gross_period_return_pct':'period_return_pct'):(basis==='gross'?'estimated_gross_return_pct':'annualised_return_pct')
// Weekends and holidays repeat the last NAV, so only days on which the fund published one are counted.
export const onNavDay=(day,record)=>!!record&&record.end_nav_date===day.date
export function summarise(days,fundId,field){
  let count=0,sum=0,low=Infinity,high=-Infinity,negative=0
  for(const day of days){
    const record=day.byId?day.byId[fundId]:day.funds.find(f=>f.fund_id===fundId),v=record?.[field]
    if(!onNavDay(day,record)||!Number.isFinite(v))continue
    count++;sum+=v;if(v<low)low=v;if(v>high)high=v;if(v<0)negative++
  }
  return count?{count,average:sum/count,low,high,negative:negative/count*100}:null
}

// The lowest rank in the first, second and third quartile, as the server rounds them.
export const cutoffRank=(count,n)=>Math.max(1,Math.floor((count*n+2)/4))
export const quartileOf=(rank,count)=>rank==null||!(count>1)?null:[1,2,3].find(n=>rank<=cutoffRank(count,n))||4
// Average rank, the share of days in each quartile and the share on which your fund was ahead.
export function standing(days,fundId,basis,ownId){
  const rank=basis==='gross'?'gross_rank':'rank',eligible=`${basis}_eligible_funds`,quartiles=[0,0,0,0]
  let count=0,sum=0,placed=0,ahead=0,both=0
  for(const day of days){
    const find=id=>day.byId?day.byId[id]:day.funds.find(f=>f.fund_id===id),record=find(fundId),own=find(ownId)
    if(!onNavDay(day,record)||record[rank]==null)continue
    count++;sum+=record[rank]
    const q=quartileOf(record[rank],day[eligible]);if(q){quartiles[q-1]++;placed++}
    if(ownId!=null&&fundId!==ownId&&onNavDay(day,own)&&own[rank]!=null){both++;if(own[rank]<record[rank])ahead++}
  }
  return {averageRank:count?sum/count:null,quartiles:placed?quartiles.map(n=>n/placed*100):null,ahead:both?ahead/both*100:null}
}
// One sentence on where your fund stands on the last day shown. days are all the days loaded.
export function headline(days,at,fundId,basis,formatDate){
  const rank=basis==='gross'?'gross_rank':'rank',gapKey=`${basis==='gross'?'gross_':''}gap_to_median_pp`,eligible=`${basis}_eligible_funds`
  const record=i=>days[i]?.byId[fundId],top=i=>record(i)[rank]<=cutoffRank(days[i][eligible],2),now=record(at)
  if(now?.[rank]==null||!(days[at][eligible]>1))return ''
  const gap=now[gapKey],here=top(at);let i=at
  while(i>=0&&(record(i)?.[rank]==null||top(i)===here))i--
  const place=Math.abs(gap)<.005?'level with the median':`${Math.abs(gap).toFixed(2)} pp ${gap>0?'above':'below'} the median`
  let next=i+1;while(record(next)?.[rank]==null)next++
  return `Ranked ${now[rank]} of ${days[at][eligible]}, ${place}. ${i<0?(here?'In the top half on every date loaded.':'Not in the top half on any date loaded.'):here?`In the top half since ${formatDate(days[next].date)}.`:`Last in the top half on ${formatDate(days[i].date)}.`}`
}

const shift=(day,n)=>new Date(Date.parse(`${day}T00:00:00Z`)+n*86400000).toISOString().slice(0,10)
// The server gives at most ten years of rolling returns at a time.
export function dayParts(from,to,size=3653){
  const parts=[]
  for(let first=from;first<=to;){const last=shift(first,size-1)<to?shift(first,size-1):to;parts.push([first,last]);first=shift(last,1)}
  return parts
}

// One summary sheet, one sheet for each period and one that says what the figures are.
// results: [{period, days, funds}] from the rolling returns of the same peer set.
export function rollingSheets(results,{peer,basis,actual,from,to,members,isOwn=()=>false}){
  const field=returnField(basis,actual),ownId=results.flatMap(r=>r.funds).find(isOwn)?.id,funds=[...new Map(results.flatMap(r=>r.funds).map(f=>[f.id,f])).values()]
    .sort((a,b)=>isOwn(b)-isOwn(a)||a.name.localeCompare(b.name))
  const summary=[['Fund','AMFI code','Period','Average','Lowest','Highest','Negative returns','NAV dates counted','Average rank','Days in Q1','Days in Q2','Days in Q3','Days in Q4','Days your fund was ahead']],sheets=[]
  for(const {period,days} of results){
    const byDay=days.map(d=>({...d,byId:Object.fromEntries(d.funds.map(f=>[f.fund_id,f]))}))
    for(const f of funds){
      const s=summarise(byDay,f.id,field),r=standing(byDay,f.id,basis,ownId)
      summary.push([f.name,amfi(f.amfi_code),period,...(s?[percent(s.average),percent(s.low),percent(s.high),percent(s.negative),s.count]:[null,null,null,null,0]),r.averageRank==null?null:Number(r.averageRank.toFixed(2)),...(r.quartiles||[null,null,null,null]).map(percent),percent(r.ahead)])
    }
    // Cutoffs are worked out on annualised returns, so they are left out beside actual returns.
    const cuts=actual?[]:[['q1','Q1 cutoff'],['median','Q2 cutoff'],['q3','Q3 cutoff']],source=basis==='gross'?'gross_thresholds':'net_thresholds'
    const rows=byDay.filter(d=>d.funds.some(f=>onNavDay(d,f))).map(d=>[dateCell(d.date),dateCell(d.requested_start_date),
      ...funds.map(f=>onNavDay(d,d.byId[f.id])?percent(d.byId[f.id][field]):null),...cuts.map(([key])=>percent(d[source]?.[key]))])
    sheets.push({name:`Rolling ${period}`,rows:[['Date','Counted from',...funds.map(f=>f.name),...cuts.map(c=>c[1])],['AMFI code',null,...funds.map(f=>amfi(f.amfi_code))],...rows],heads:2,left:2})
  }
  const about=[['Rolling returns',null],['Peer set',peer],['Periods',results.map(r=>r.period).join(', ')],['Returns',`${basis==='gross'?'Estimated gross':'Net'}, ${actual?'actual over the period':'annualised'}`],
    ['From',dateCell(from)],['To',dateCell(to)],['Funds compared',members?dateCell(members):'Peer set on each date'],
    ...(actual?[]:[['Annualised',ANNUALISED]]),...(basis==='gross'?[['Estimated gross',GROSS]]:[]),
    ['Dates','Each date is the end of a period. Only dates with a new NAV are listed and counted; a cell is blank when that fund published none or has no return.'],
    ['Start of the period','The latest NAV in the seven days up to “Counted from”.'],['Negative returns','Share of the dates counted with a return below zero'],['Ranks and quartiles','On annualised returns, against every fund in the peer set with a return that day']]
  return [{name:'Summary',rows:summary,heads:1,left:1,filter:true},...sheets,{name:'Details',rows:about,heads:1}]
}
