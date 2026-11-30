import assert from 'node:assert/strict'
import test from 'node:test'
import { canHearDrive, heardBoth } from './listening.ts'

const pair = [{ id: 'a' }, { id: 'b' }]
const driving = { sourceMode: 'BeamNG' as const, beamngConnected: true, power: .5, motorLoad: .5, speed: 5 }

test('answers stay locked until both sounds of this pair are heard', () => {
  for (const heard of [[], ['a'], ['b'], ['a', 'old']]) assert.equal(heardBoth(pair, new Set(heard)), false, heard.join())
})

test('answers unlock once both sounds are heard, in either order', () => {
  assert.equal(heardBoth(pair, new Set(['b', 'a'])), true)
})

test('answers stay locked when there is no pair', () => {
  assert.equal(heardBoth([], new Set()), false)
})

test('driving counts at any speed, with no target speed', () => {
  assert.equal(canHearDrive(driving), true)
  assert.equal(canHearDrive({ ...driving, power: 0, motorLoad: -.2 }), true)  // regen
})

test('a parked car with no pedal pressed does not count, because the sound is silent', () => {
  assert.equal(canHearDrive({ ...driving, power: 0, motorLoad: 0, speed: 0 }), false)
})

test('the last power value does not count while BeamNG is disconnected, because the sound is muted', () => {
  assert.equal(canHearDrive({ ...driving, beamngConnected: false }), false)
})

test('the BeamNG connection does not matter in Simulator mode', () => {
  assert.equal(canHearDrive({ ...driving, sourceMode: 'Simulator', beamngConnected: false }), true)
})
