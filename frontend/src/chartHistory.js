// SVG plot is inset 20 units from either edge in an 800-unit viewBox.
export function historyIndex(clientX,left,width,length){
  if(length<=1||width<=0)return 0
  const svgX=(clientX-left)/width*800
  return Math.max(0,Math.min(length-1,Math.round((svgX-20)/760*(length-1))))
}
