import test from 'node:test'
import assert from 'node:assert/strict'
import { historyIndex } from '../src/chartHistory.js'

test('chart pointer maps to the nearest calendar date including inset edges',()=>{
  assert.equal(historyIndex(20,0,800,11),0)
  assert.equal(historyIndex(400,0,800,11),5)
  assert.equal(historyIndex(780,0,800,11),10)
  assert.equal(historyIndex(2000,0,800,11),10)
  assert.equal(historyIndex(0,10,400,11),0)
  assert.equal(historyIndex(200,0,400,1),0)
})
