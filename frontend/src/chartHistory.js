// The nearest day to a pointer, where left and width describe the plotted area.
export function historyIndex(clientX,left,width,length){
  if(length<=1||width<=0)return 0
  return Math.max(0,Math.min(length-1,Math.round((clientX-left)/width*(length-1))))
}
// Round axis values that cover the whole range, at most a few more than the target.
export function niceTicks(min,max,target=5){
  if(min===max){min-=1;max+=1}
  const raw=(max-min)/target,power=10**Math.floor(Math.log10(raw)),step=[1,2,2.5,5,10].find(n=>n*power>=raw*.999)*power
  const first=Math.floor(min/step+1e-9),last=Math.ceil(max/step-1e-9)
  return Array.from({length:last-first+1},(_,i)=>Number(((first+i)*step).toPrecision(12)))
}
// Rank 1 to the lowest rank, thinned to fit.
export function rankTicks(max,target=8){
  const step=Math.max(1,Math.ceil((max-1)/target)),ticks=[]
  for(let n=1;n<=max;n+=step)ticks.push(n)
  return ticks
}
// Indexes of the days to name: month starts, or evenly spaced days in a short range.
export function dateTicks(dates,limit=8){
  const months=dates.map((d,i)=>({d,i})).filter(({d})=>d.endsWith('-01'))
  if(months.length<3){const step=Math.max(1,Math.ceil(dates.length/limit));return dates.map((_,i)=>i).filter(i=>i%step===0)}
  const step=[1,2,3,6,12,24,60].find(n=>months.length/n<=limit)||120
  return months.filter(({d})=>(Number(d.slice(0,4))*12+Number(d.slice(5,7))-1)%step===0).map(({i})=>i)
}
// One path for each unbroken run of values, so missing days stay blank.
export function lineRuns(values){
  const runs=[];let run=null
  values.forEach((v,i)=>{if(v==null||!Number.isFinite(v))run=null;else{if(!run)runs.push(run=[]);run.push(i)}})
  return runs
}
