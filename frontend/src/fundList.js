import { code, day, nav } from './xlsx.js'
export const isOwn=name=>/aditya birla/i.test(name||'')
// NAVs, TERs and returns are of the Direct plan, Growth option. AMFI's own scheme name is the proof, so a name that does not say Direct is not shown as if it did.
export const planOf=fund=>!fund.amfi_code?'No Direct Growth':/\bdirect\b/i.test(fund.amfi_name||'')?'Direct · Growth':/\betf\b|exchange traded/i.test(fund.name)?'ETF, one plan':'Plan not in name'
// Aditya Birla funds first; the rest keep their order.
export const ownFirst=funds=>[...funds].sort((a,b)=>isOwn(b.name)-isOwn(a.name))
const ter=fund=>fund.ter_conflict||fund.latest_ter==null||fund.latest_ter===''?null:{number:Number(fund.latest_ter)/100,style:'percent'}
export function fundRows(funds){
  return [['Fund','AMFI code','Fund house','Official subcategory','Direct Growth NAV','NAV date','Direct plan TER','TER date'],
    ...funds.map(f=>[f.name,code(f.amfi_code),f.amc,f.official_subcategory,nav(f.latest_nav),day(f.nav_date),ter(f),day(f.ter_date)])]
}
