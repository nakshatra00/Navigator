import { code, day, nav, percent } from './xlsx.js'
// Rows for the screen, Excel and CSV on the Download NAV page. `data` is the answer of /api/nav/….
export function pointRows(data){
  return [['Fund','AMFI code','ISIN','Start NAV date','Start NAV','End NAV date','End NAV','Return','Annualised return','Note'],
    ...data.funds.map(f=>[f.fund_name,code(f.amfi_code),f.isin,day(f.start_nav_date),nav(f.start_nav),day(f.end_nav_date),nav(f.end_nav),percent(f.period_return_pct),percent(f.annualised_return_pct),f.unavailable_reason])]
}
export function historyRows(data){
  return [['Fund',...data.funds.map(f=>f.fund_name)],['AMFI code',...data.funds.map(f=>code(f.amfi_code))],['ISIN',...data.funds.map(f=>f.isin)],
    ...data.days.map(([date,...values])=>[day(date),...values.map(nav)])]
}
