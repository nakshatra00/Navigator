import test from 'node:test'
import assert from 'node:assert/strict'
import {PRESETS,loadSelection,saveSelection,savedKey,anchorLabel} from '../src/anchorSelection.js'

test('anchor selections persist and saved labels remain distinct from standard periods',()=>{
  const original=globalThis.localStorage,store=new Map()
  globalThis.localStorage={getItem:key=>store.get(key)||null,setItem:(key,next)=>{store.set(key,next)}}
  try{
    assert.deepEqual(loadSelection().presets,PRESETS)
    store.set('nav-research-anchor-selection-v1',JSON.stringify({presets:['FYTD'],saved:[4]}))
    assert.deepEqual(loadSelection(),{presets:PRESETS,saved:[4]})
    saveSelection({presets:['FYTD'],saved:[4]})
    assert.deepEqual(loadSelection(),{presets:['FYTD'],saved:[4]})
    assert.equal(savedKey({id:4,name:'Launch'}),'@4:Launch')
    assert.equal(anchorLabel('@4:Launch'),'Launch')
    assert.equal(anchorLabel('FYTD'),'FYTD')
  }finally{globalThis.localStorage=original}
})
