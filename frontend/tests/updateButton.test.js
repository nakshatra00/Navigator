import test from 'node:test'
import assert from 'node:assert/strict'
import { isLocal, updateButton } from '../src/updateButton.js'

test('the update file is one safe command for the address it was saved from', () => {
  const lines = updateButton('http://192.168.1.20:5174').split('\r\n')
  const command = lines.find(line => line.startsWith('powershell'))
  assert.ok(command.includes(`$server='http://192.168.1.20:5174'`))
  assert.equal(command.match(/"/g).length, 2)
  assert.ok(!command.includes('%') && command.length < 8000)
  assert.throws(() => updateButton(`http://x';calc;'`))
  assert.ok(isLocal('127.0.0.1') && !isLocal('192.168.1.20'))
})
