import assert from 'node:assert/strict'
import test from 'node:test'
import { drivingSoundTargets, liveDrivingInput } from './drivingSoundMapping.ts'

test('brake held with throttle stays silent at standstill (Rise and Evolving follow the pedal)', () => {
  for (const mode of ['rise', 'evolving'] as const) {
    const input = { running: true, starting: false, speedKmh: 0, throttle: 1, motorLoad: 0, power: 0 }
    assert.ok(drivingSoundTargets(input, false, 'exponential', mode).driveGain > 0, `${mode}: throttle alone sounds`)
    assert.equal(drivingSoundTargets({ ...input, brake: 1 }, false, 'exponential', mode).driveGain, 0, `${mode}: throttle+brake silent`)
  }
})

test('Evolving sweep scales per car: one octave per kmhPerOctave km/h, 80 when unknown', () => {
  const input = { running: true, starting: false, speedKmh: 80, throttle: .5, motorLoad: .5, power: .5 }
  assert.equal(drivingSoundTargets(input, false, 'exponential', 'evolving').stage, 1)
  assert.equal(drivingSoundTargets({ ...input, kmhPerOctave: 40 }, false, 'exponential', 'evolving').stage, 2)
})

const moving = { running: true, starting: false, speed: 90, power: .5, acceleration: 0, rpm: 7000, maxRpm: 16000, throttleInput: .6, brakeInput: 0, motorLoad: .5 }
const level = (sourceMode: 'Simulator' | 'BeamNG', beamngConnected: boolean, mode: 'rise' | 'evolving') =>
  drivingSoundTargets(liveDrivingInput({ ...moving, sourceMode, beamngConnected }), false, 'exponential', mode).driveGain

test('BeamNG sound fades while telemetry is disconnected, though app state keeps arriving with the last values', () => {
  for (const mode of ['rise', 'evolving'] as const) assert.equal(level('BeamNG', false, mode), 0, mode)
})

test('BeamNG sound plays while telemetry is connected, so it returns when data does', () => {
  for (const mode of ['rise', 'evolving'] as const) assert.ok(level('BeamNG', true, mode) > 0, mode)
})

test('Simulator sound does not depend on the BeamNG connection', () => {
  for (const mode of ['rise', 'evolving'] as const) assert.ok(level('Simulator', false, mode) > 0, mode)
})
