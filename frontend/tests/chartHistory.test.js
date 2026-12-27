import test from 'node:test'
import assert from 'node:assert/strict'
import { dateTicks, historyIndex, lineRuns, niceTicks, rankTicks } from '../src/chartHistory.js'

test('chart pointer maps to the nearest date and stays inside the plot',()=>{
  assert.equal(historyIndex(20,20,760,11),0)
  assert.equal(historyIndex(400,20,760,11),5)
  assert.equal(historyIndex(780,20,760,11),10)
  assert.equal(historyIndex(2000,20,760,11),10)
  assert.equal(historyIndex(0,20,760,11),0)
  assert.equal(historyIndex(200,0,400,1),0)
})
test('axis values are round and cover the range',()=>{
  assert.deepEqual(niceTicks(3.41,5.42),[3,3.5,4,4.5,5,5.5])
  assert.deepEqual(niceTicks(-0.17,0.32),[-0.2,-0.1,0,0.1,0.2,0.3,0.4])
  const flat=niceTicks(0,0)
  assert.ok(flat[0]<0&&flat.at(-1)>0)
  assert.deepEqual(rankTicks(11),[1,3,5,7,9,11])
})
test('month starts are named in long ranges, spaced days in short ones',()=>{
  const from=Date.UTC(2026,0,1),days=n=>Array.from({length:n},(_,i)=>new Date(from+i*864e5).toISOString().slice(0,10))
  assert.deepEqual(dateTicks(days(120),8),[0,31,59,90])
  assert.deepEqual(dateTicks(days(10),5),[0,2,4,6,8])
  assert.ok(dateTicks(days(1826),8).length<=8)
})
test('missing days break a line instead of being joined',()=>{
  assert.deepEqual(lineRuns([1,2,null,3,NaN]),[[0,1],[3]])
})
