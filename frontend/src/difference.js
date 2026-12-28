// Two numbers picked on Returns. A pick is {id, kind, value, …}, where kind is percent, gap or rank.
// Only the same kind can be compared, so another kind, or a third number, starts again. Picking a number twice lets it go.
export function pickNumber(picks,next){
  if(picks.some(p=>p.id===next.id))return picks.filter(p=>p.id!==next.id)
  return picks.length===1&&picks[0].kind===next.kind?[...picks,next]:[next]
}
// First minus second, from the unrounded values.
export function difference([a,b]){
  const gap=a.value-b.value
  if(a.kind==='rank')return gap===0?'Same rank':`${Math.abs(gap)} ${Math.abs(gap)===1?'place':'places'}`
  const shown=Math.abs(gap)<0.005?0:gap
  return `${shown>0?'+':shown<0?'−':''}${Math.abs(shown).toFixed(2)} pp`
}
