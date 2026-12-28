import test from 'node:test'
import assert from 'node:assert/strict'
import { clampWindow, dateTicks, firstOn, fitScale, historyIndex, lastOn, lineRuns, niceTicks, rankTicks, zoomWindow } from '../src/chartHistory.js'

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
test('zooming keeps the day under the pointer and stays inside the days loaded',()=>{
  assert.deepEqual(zoomWindow([0,100],.5,50,100),[25,75])
  assert.deepEqual(zoomWindow([0,100],.5,0,100),[0,50])
  assert.deepEqual(zoomWindow([80,100],2,100,100),[60,100])
  assert.deepEqual(clampWindow(-20,30,100),[0,50])
  assert.deepEqual(clampWindow(50,51,100),[50,56])
  assert.deepEqual(clampWindow(2,3,4),[0,4])
})
test('dates are found when weekends are missing',()=>{
  const dates=['2026-12-17','2026-12-18','2026-12-21']
  assert.deepEqual([firstOn(dates,'2026-12-19'),lastOn(dates,'2026-12-19'),firstOn(dates,'2026-12-18'),lastOn(dates,'2026-12-18')],[2,1,1,1])
  assert.deepEqual(dateTicks(['2026-01-30','2026-02-02','2026-02-27','2026-03-02','2026-04-01'],8),[1,3,4])
})
test('the scale fits the values instead of jumping to round ones',()=>{
  const {range,ticks}=fitScale(2.38,8.56,6)
  assert.ok(range[0]>2&&range[1]<9)
  assert.ok(ticks.length>2&&ticks.every(t=>t>=range[0]&&t<=range[1]))
  assert.equal(fitScale(0,5).range[0],0)
})
