import test from 'node:test'
import assert from 'node:assert/strict'
import { sortFunds } from '../src/sorting.js'

test('sorts numeric values by full precision, keeping missing values last',()=>{
  const funds=[{name:'A',v:null},{name:'B',v:-1},{name:'C',v:0},{name:'D',v:2.001},{name:'E',v:2.002},{name:'F',v:NaN}]
  assert.deepEqual(sortFunds(funds,f=>f.v,'desc').map(f=>f.name),['E','D','C','B','A','F'])
  assert.deepEqual(sortFunds(funds,f=>f.v,'asc').map(f=>f.name),['B','C','D','E','A','F'])
  assert.equal(funds[0].name,'A')
})
test('sorts names case-insensitively and preserves ties',()=>{
  const funds=[{name:'beta',v:1},{name:'Alpha',v:1},{name:'alpha',v:1}]
  assert.deepEqual(sortFunds(funds,f=>f.name).map(f=>f.name),['Alpha','alpha','beta'])
  assert.deepEqual(sortFunds(funds,f=>f.v,'desc').map(f=>f.name),['beta','Alpha','alpha'])
})
