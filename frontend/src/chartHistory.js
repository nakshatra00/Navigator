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
// A scale that fits the values with a little room, and the round values inside it.
export function fitScale(min,max,target=5){
  if(min===max){min-=1;max+=1}
  const room=(max-min)*.05,low=min===0?0:min-room,high=max===0?0:max+room
  return {range:[low,high],ticks:niceTicks(low,high,target).filter(t=>t>=low-1e-9&&t<=high+1e-9)}
}
// Rank 1 to the lowest rank, thinned to fit.
export function rankTicks(max,target=8){
  const step=Math.max(1,Math.ceil((max-1)/target)),ticks=[]
  for(let n=1;n<=max;n+=step)ticks.push(n)
  return ticks
}
// Indexes of the days to name: the first day given in a month, or evenly spaced days in a short range.
export function dateTicks(dates,limit=8){
  const months=dates.map((d,i)=>({d,i})).filter(({d,i})=>i?d.slice(0,7)!==dates[i-1].slice(0,7):d.endsWith('-01'))
  if(months.length<3){const step=Math.max(1,Math.ceil(dates.length/limit));return dates.map((_,i)=>i).filter(i=>i%step===0)}
  const step=[1,2,3,6,12,24,60].find(n=>months.length/n<=limit)||120
  return months.filter(({d})=>(Number(d.slice(0,4))*12+Number(d.slice(5,7))-1)%step===0).map(({i})=>i)
}
// The first position on or after a date, and the last one on or before it. Dates are in order, and some days can be missing.
export function firstOn(dates,day){let a=0,b=dates.length;while(a<b){const m=(a+b)>>1;if(dates[m]<day)a=m+1;else b=m}return a}
export const lastOn=(dates,day)=>{const i=firstOn(dates,day);return dates[i]===day?i:i-1}
// The part of the chart to show, at least `least` steps long and inside the days loaded.
export function clampWindow(from,to,last,least=6){
  const width=Math.min(last,Math.max(least,Math.round(to-from))),start=Math.max(0,Math.min(last-width,Math.round(from)))
  return [start,start+width]
}
// Zoom by a factor, keeping the day under the pointer where it is.
export const zoomWindow=([a,b],factor,at,last)=>clampWindow(at-(at-a)*factor,at+(b-at)*factor,last)
// One path for each unbroken run of values, so missing days stay blank.
export function lineRuns(values){
  const runs=[];let run=null
  values.forEach((v,i)=>{if(v==null||!Number.isFinite(v))run=null;else{if(!run)runs.push(run=[]);run.push(i)}})
  return runs
}
