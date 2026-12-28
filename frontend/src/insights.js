// Thresholds are returned on the comparison's ranking basis, never inferred.
export function freshness(date,reference,limit=7){
  if(!date)return {label:'Unavailable',state:'missing'}
  const days=(Date.parse(`${reference}T00:00:00Z`)-Date.parse(`${date}T00:00:00Z`))/86400000
  if(!Number.isFinite(days)||days<0)return {label:'Unknown',state:'missing'}
  return {label:days>limit?`${days} days old`:'Reported',state:days>limit?'stale':'current',days}
}
export function thresholdBasis(metric){
  if(metric==='annualised_return_pct')return 'net_thresholds'
  if(metric==='estimated_gross_return_pct')return 'gross_thresholds'
  return null
}
// The gap to Q1 is always shown for your fund; Q2 and Q3 only when it is below them.
export function ownFundGaps(period,basis){
  if(!period)return []
  const prefix=basis==='gross'?'gross_':''
  return [['q1','q1'],['q2','median'],['q3','q3']].map(([key,field])=>({key,value:period[`${prefix}gap_to_${field}_pp`]??null}))
    .filter(gap=>gap.key==='q1'||(gap.value!=null&&gap.value<=-0.005))
}
// The quartile a fund is in: the first cutoff it reaches. None without a return, or in a set too small for cutoffs.
export function quartile(period,basis){
  const prefix=basis==='gross'?'gross_':'',gaps=['q1','median','q3'].map(field=>period?.[`${prefix}gap_to_${field}_pp`])
  if(gaps.some(gap=>gap==null))return null
  return gaps.findIndex(gap=>gap>=0)+1||4
}
// Funds are named by their fund house, unless two in the list share one.
export function shortNames(funds,amcs){
  const house=f=>(amcs[f.id]||'').replace(/ Mutual Fund$/i,'')
  const count={};for(const f of funds)count[house(f)]=(count[house(f)]||0)+1
  return Object.fromEntries(funds.map(f=>[f.id,house(f)&&count[house(f)]===1?house(f):f.name]))
}
export function thresholdValues(days,source,key){return days.map(d=>d?.[source]?.[key]??null)}
