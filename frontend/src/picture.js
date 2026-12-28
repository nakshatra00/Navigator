import { saveFile } from './xlsx.js'
// The server's rules allow data: images only, not blob: ones.
// Saves charts that are on the page as one PNG, with a title and the names of the lines.
const COPIED=['fill','stroke','stroke-width','stroke-dasharray','stroke-linejoin','stroke-linecap','opacity','fill-opacity','font-size','font-weight','text-anchor']
function drawing(svg){
  const copy=svg.cloneNode(true),box=svg.getBoundingClientRect(),from=svg.querySelectorAll('*'),to=copy.querySelectorAll('*')
  from.forEach((node,i)=>{const style=getComputedStyle(node);for(const key of COPIED)to[i].style.setProperty(key,style.getPropertyValue(key))})
  copy.querySelectorAll('.pointer').forEach(n=>n.remove())
  copy.setAttribute('xmlns','http://www.w3.org/2000/svg');copy.setAttribute('width',box.width);copy.setAttribute('height',box.height);copy.style.fontFamily='Segoe UI, Arial, sans-serif'
  return {width:box.width,height:box.height,url:`data:image/svg+xml;charset=utf-8,${encodeURIComponent(new XMLSerializer().serializeToString(copy))}`}
}
const load=url=>new Promise((done,fail)=>{const image=new Image();image.onload=()=>done(image);image.onerror=()=>fail(new Error('The picture could not be made.'));image.src=url})
export async function savePicture(svgs,{title,subtitle,names},name){
  const parts=svgs.map(drawing),width=Math.max(...parts.map(p=>p.width))+32,canvas=document.createElement('canvas'),c=canvas.getContext('2d'),font=(size,weight=400)=>`${weight} ${size}px "Segoe UI", Arial, sans-serif`
  // Work out where each name goes first, as a long list takes more than one row.
  c.font=font(13);let x=16,row=0
  const legend=names.map(n=>{const w=c.measureText(n.name).width+38;if(x+w>width-16&&x>16){x=16;row++}const at={...n,x,row};x+=w;return at})
  const top=62+(row+1)*22,height=top+parts.reduce((n,p)=>n+p.height+8,0)+8
  canvas.width=width*2;canvas.height=height*2;c.scale(2,2);c.fillStyle='white';c.fillRect(0,0,width,height)
  c.fillStyle='#202631';c.font=font(18,600);c.fillText(title,16,28);c.fillStyle='#566174';c.font=font(13);c.fillText(subtitle,16,48)
  for(const n of legend){const y=70+n.row*22;c.strokeStyle=n.color;c.lineWidth=n.dashed?1.5:3;c.setLineDash(n.dashed?n.dashed.split(' ').map(Number):[]);c.beginPath();c.moveTo(n.x,y-4);c.lineTo(n.x+18,y-4);c.stroke();c.fillStyle='#202631';c.fillText(n.name,n.x+24,y)}
  let y=top
  for(const p of parts){c.drawImage(await load(p.url),16,y,p.width,p.height);y+=p.height+8}
  const blob=await new Promise(done=>canvas.toBlob(done,'image/png'))
  if(!blob)throw new Error('The picture could not be made.')
  saveFile(blob,`${name}.png`)
}
