import { onMounted, onUnmounted } from 'vue'
// Closes open <details class="menu"> on Escape or a click outside. Call the result to close them all.
export function useMenus(root){
  function close(event){
    if(event?.type==='keydown'&&event.key!=='Escape')return
    // Escape in an open dropdown closes only the dropdown.
    if(event?.type==='keydown'&&event.target.closest?.('option'))return
    for(const menu of root.value?.querySelectorAll('details.menu[open]')||[])if(!event||event.type==='keydown'||!menu.contains(event.target)){
      menu.open=false
      if(event?.type==='keydown')menu.querySelector('summary').focus()
    }
  }
  onMounted(()=>{document.addEventListener('pointerdown',close);document.addEventListener('keydown',close)})
  onUnmounted(()=>{document.removeEventListener('pointerdown',close);document.removeEventListener('keydown',close)})
  return close
}
