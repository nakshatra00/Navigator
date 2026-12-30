import test from 'node:test'
import assert from 'node:assert/strict'
import { oldLink } from '../src/oldLink.js'

test('old # addresses lead to the page they meant', () => {
  assert.equal(oldLink('#history'), 'history')
  assert.equal(oldLink('#rolling'), 'history')
  assert.equal(oldLink('#overview'), 'updates')
  assert.equal(oldLink('#anchors'), 'returns')
  assert.equal(oldLink('#constructor'), 'constructor')
  assert.equal(oldLink('#'), '')
  assert.equal(oldLink(''), '')
})
