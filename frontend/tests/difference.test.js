import test from 'node:test'
import assert from 'node:assert/strict'
import { difference, pickNumber } from '../src/difference.js'
const at=(id,value,kind='percent')=>({id,value,kind})
test('two numbers of the same kind make a pair and a third starts again',()=>{
  const a=at('a',6.5),b=at('b',5.09),c=at('c',1),rank=at('r',3,'rank')
  assert.deepEqual(pickNumber([],a),[a])
  assert.deepEqual(pickNumber([a],b),[a,b])
  assert.deepEqual(pickNumber([a,b],c),[c])
  assert.deepEqual(pickNumber([a],rank),[rank])
  assert.deepEqual(pickNumber([a],a),[])
  assert.deepEqual(pickNumber([a,b],a),[b])
})
test('the difference is the first minus the second',()=>{
  assert.equal(difference([at('a',6.5),at('b',5.09)]),'+1.41 pp')
  assert.equal(difference([at('b',5.09),at('a',6.5)]),'−1.41 pp')
  assert.equal(difference([at('a',5.001),at('b',5)]),'0.00 pp')
  assert.equal(difference([at('a',2,'rank'),at('b',11,'rank')]),'9 places')
  assert.equal(difference([at('a',2,'rank'),at('b',3,'rank')]),'1 place')
  assert.equal(difference([at('a',2,'rank'),at('b',2,'rank')]),'Same rank')
})
