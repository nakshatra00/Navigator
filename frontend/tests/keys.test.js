import test from 'node:test'
import assert from 'node:assert/strict'
import { keyName, neighbour } from '../src/keys.js'
test('key names',()=>{
  assert.equal(keyName({key:'G',shiftKey:false}),'g')
  assert.equal(keyName({key:'ArrowUp',shiftKey:true}),'Shift+ArrowUp')
  assert.equal(keyName({key:'ArrowUp'}),'ArrowUp')
  assert.equal(keyName({key:'?',shiftKey:true}),'?')
  assert.equal(keyName({key:'G',shiftKey:true}),'G')
  assert.equal(keyName({key:'e',ctrlKey:true}),'')
})
test('the next peer set goes round at both ends',()=>{
  assert.equal(neighbour([1,2,3],3,1),1)
  assert.equal(neighbour([1,2,3],1,-1),3)
  assert.equal(neighbour([1,2,3],9,1),1)
  assert.equal(neighbour([],1,1),undefined)
})
