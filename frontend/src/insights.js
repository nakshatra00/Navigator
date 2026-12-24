// Thresholds are returned on the comparison's ranking basis, never inferred.
export function freshness(date,reference,limit=7){
  if(!date)return {label:'Unavailable',state:'missing'}
  const days=(Date.parse(`${reference}T00:00:00Z`)-Date.parse(`${date}T00:00:00Z`))/86400000
  if(!Number.isFinite(days)||days<0)return {label:'Unknown',state:'missing'}
  return {label:days>limit?`${days} days old`:'Reported',state:days>limit?'stale':'current',days}
}
export function thresholdBasis(metric,oneYear){
  if(metric===(oneYear?'period_return_pct':'annualised_return_pct'))return 'net_thresholds'
  if(metric===(oneYear?'estimated_gross_period_return_pct':'estimated_gross_return_pct'))return 'gross_thresholds'
  return null
}
export function thresholdValues(days,source,key){return days.map(d=>d?.[source]?.[key]??null)}
