import { onMounted, onUnmounted } from 'vue'
// What the help window lists. The keys themselves are handled where they act.
export const SHORTCUTS=[
  ['Anywhere',[[['1','to','6'],'Open a page, in the order of the top bar'],[['Shift','↑','↓'],'Previous or next peer set'],[['/'],'Go to the search box'],[['?'],'Show these keys']]],
  ['Returns and Returns history',[[['←','→'],'Change the period on Returns'],[['↑','↓'],'Move through the funds on Returns'],[['Enter'],'Open the chosen fund'],[['G'],'Switch between net and gross'],[['E'],'Export to Excel, also on Download NAV'],[['Right-click'],'Two numbers on Returns, for the difference']]],
  ['Graphs on Returns history',[[['Drag'],'Zoom to those dates'],[['Ctrl','wheel'],'Zoom where the pointer is'],[['Shift','drag'],'Move along'],[['Click'],'Pin a day, to see changes from it'],[['Double-click'],'Back to the first view'],[['←','→'],'Read each date, after clicking a graph'],[['+','−','0'],'Zoom in, zoom out, first view']]],
  ['Landing page',[[['Enter'],'Open Returns']]]]
// The name of a key press, such as "g", "Enter" or "Shift+ArrowUp". Empty when Ctrl, Alt or the Windows key is held.
export function keyName(event){
  if(event.ctrlKey||event.altKey||event.metaKey)return ''
  if(event.key.startsWith('Arrow'))return (event.shiftKey?'Shift+':'')+event.key
  return event.key.length===1&&!event.shiftKey?event.key.toLowerCase():event.key
}
// The item before or after the current one. It goes round at both ends.
export function neighbour(list,current,step){
  const at=list.indexOf(current)
  return list.length?list[at<0?0:(at+step+list.length)%list.length]:undefined
}
const TYPING='input:not([type=checkbox],[type=radio]),textarea,select,option,details.menu[open],[role=dialog],dialog'
// Runs map[key] for a key pressed outside a text box, a list or an open window. A closed peer set list still allows the Shift keys.
export function useKeys(map){
  function press(event){
    const run=map[keyName(event)]
    if(!run||event.repeat||event.defaultPrevented||document.querySelector('[role=dialog],dialog[open]'))return
    const box=event.target.closest?.(TYPING)
    if(box&&!(event.shiftKey&&box.matches('select[data-peers]')&&event.target===box))return
    if(run(event)!==false)event.preventDefault()
  }
  onMounted(()=>document.addEventListener('keydown',press))
  onUnmounted(()=>document.removeEventListener('keydown',press))
}
export const peerKeys=move=>({'Shift+ArrowUp':()=>move(-1),'Shift+ArrowDown':()=>move(1)})
