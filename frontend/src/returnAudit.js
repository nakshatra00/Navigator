// Periods longer than one year are compounded. The dates asked for decide, so every fund uses the same method.
export function overOneYear(from,to){
  if(!from||!to)return false
  const [y,m,d]=to.split('-').map(Number),last=new Date(Date.UTC(y-1,m,0)).getUTCDate()
  return from<`${y-1}-${String(m).padStart(2,'0')}-${String(Math.min(d,last)).padStart(2,'0')}`
}
export const ANNUALISED='Over more than one year: compounded, (end NAV ÷ start NAV) ^ (365 ÷ days) − 1. Up to one year: simple, period return × 365 ÷ days.'
// Independently check the displayed calculations against the published NAV text.
export function auditReturn(record,{periodOnly=false,compound=false}={}){
  if(!record)return {status:'unavailable',reason:'The fund was not an active peer on this date.'}
  const number=value=>value==null||value===''?NaN:Number(String(value).replaceAll(',',''))
  const start=number(record.start_nav_value),end=number(record.end_nav_value)
  const elapsed=(Date.parse(`${record.end_nav_date}T00:00:00Z`)-Date.parse(`${record.start_nav_date}T00:00:00Z`))/86400000
  if(!Number.isFinite(start)||!Number.isFinite(end)||start<=0||end<=0||!Number.isInteger(elapsed)||elapsed<=0){
    return {status:'unavailable',reason:record.unavailable_reason||'Eligible NAV values and different actual NAV dates are required.'}
  }
  const period=(end/start-1)*100,annualised=compound?((end/start)**(365/elapsed)-1)*100:period*365/elapsed
  const matches=(actual,expected)=>actual!=null&&Number.isFinite(actual)&&Math.abs(actual-expected)<=1e-7*Math.max(1,Math.abs(expected))
  const status=record.period_return_pct==null||(!periodOnly&&record.annualised_return_pct==null)?'unavailable':matches(record.period_return_pct,period)&&(periodOnly||matches(record.annualised_return_pct,annualised))?'matched':'mismatch'
  const avg=record.average_ter_pct
  let grossStatus='unavailable',grossAnnual=null,grossPeriod=null
  if(avg!=null&&Number.isFinite(avg)){
    grossAnnual=annualised+avg;grossPeriod=period+avg*elapsed/365
    if((periodOnly||record.estimated_gross_return_pct!=null)&&record.estimated_gross_period_return_pct!=null){
      grossStatus=(periodOnly||matches(record.estimated_gross_return_pct,grossAnnual))&&matches(record.estimated_gross_period_return_pct,grossPeriod)?'matched':'mismatch'
    }
  }
  return {status,reason:record.unavailable_reason,elapsed,period,annualised,grossStatus,grossAnnual,grossPeriod}
}
