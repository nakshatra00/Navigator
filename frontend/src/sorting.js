// Stable, case-insensitive name sorting and numeric sorting with missing values last.
export function sortFunds(funds, value, direction='asc'){
  const sign=direction==='desc'?-1:1
  return [...funds].sort((a,b)=>{
    const x=value(a),y=value(b)
    const missing=v=>v==null||(typeof v==='number'&&!Number.isFinite(v))
    if(missing(x)||missing(y))return missing(x)===missing(y)?0:missing(x)?1:-1
    const order=typeof x==='string'&&typeof y==='string'?x.localeCompare(y,undefined,{sensitivity:'base',numeric:true}):x<y?-1:x>y?1:0
    return order*sign
  })
}
