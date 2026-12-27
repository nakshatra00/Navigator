import test from 'node:test'
import assert from 'node:assert/strict'
import { isLocal, updateButton } from '../src/updateButton.js'

test('the update file uses only cmd and the address it was saved from', () => {
  const text = updateButton('http://192.168.1.20:5174')
  assert.ok(text.includes('set "SERVER=http://192.168.1.20:5174"\r\n'))
  assert.ok(!/powershell/i.test(text) && !/[^\r]\n/.test(text))
  assert.throws(() => updateButton('http://x"&calc&"'))
  assert.ok(isLocal('127.0.0.1') && !isLocal('192.168.1.20'))
})
