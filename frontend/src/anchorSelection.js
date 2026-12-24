export const PRESETS=['FYTD','QTD','1D','1W','2W','1M','2M','3M','6M','1Y','3Y','5Y']
const KEY='nav-research-anchor-selection-v2'
const LEGACY_KEY='nav-research-anchor-selection-v1'
export function loadSelection(){
  try{
    const raw=localStorage.getItem(KEY)
    if(raw){const data=JSON.parse(raw);return {presets:Array.isArray(data.presets)?data.presets.filter(p=>PRESETS.includes(p)):[],saved:Array.isArray(data.saved)?data.saved.filter(Number.isInteger):[]}}
    // Adopt the new all-period default once, while retaining saved-date choices.
    const legacy=localStorage.getItem(LEGACY_KEY)
    if(legacy){const data=JSON.parse(legacy);return {presets:[...PRESETS],saved:Array.isArray(data.saved)?data.saved.filter(Number.isInteger):[]}}
  }catch{}
  return {presets:[...PRESETS],saved:[]}
}
export function saveSelection(value){localStorage.setItem(KEY,JSON.stringify({presets:value.presets,saved:value.saved}))}
export function savedKey(anchor){return `@${anchor.id}:${anchor.name}`.slice(0,80)}
export function anchorLabel(key){return /^@\d+:/.test(key)?key.replace(/^@\d+:/,''):key}
