import type { State } from './App'
import type { GranularMode } from './granularPlayer'
export type DrivingInput = { running: boolean; starting: boolean; speedKmh: number; throttle: number; brake?: number; motorLoad: number | null; rpm?: number; maxRpm?: number; power?: number; acceleration?: number; kmhPerOctave?: number }
type LiveState = Pick<State, 'running' | 'starting' | 'speed' | 'power' | 'acceleration' | 'rpm' | 'maxRpm' | 'kmhPerOctave' | 'throttleInput' | 'brakeInput' | 'motorLoad' | 'sourceMode' | 'beamngConnected'>
/** App state -> the live driving input both browser players use. */
export const liveDrivingInput = (state: LiveState): DrivingInput => ({
  // The backend keeps sending state with the last BeamNG values after telemetry stops, so the 750 ms check on app state never sees it.
  running: state.running && (state.sourceMode !== 'BeamNG' || state.beamngConnected),
  starting: state.starting, speedKmh: state.speed, power: state.power, acceleration: state.acceleration, rpm: state.rpm, maxRpm: state.maxRpm,
  kmhPerOctave: state.kmhPerOctave, throttle: state.throttleInput, brake: state.brakeInput, motorLoad: typeof state.motorLoad === 'number' ? state.motorLoad : null,
})
const unit = (value: number) => Math.max(0, Math.min(1, Number.isFinite(value) ? value : 0))
const ease = (value: number) => { const x = unit(value); return x * x * (3 - 2 * x) }
/** Speed where Rise/Evolving pitch reaches its top. */
export const TOP_KMH = 140
export type SoundResponse = 'exponential' | 'linear' | 'logarithmic'
export const responseRiseSeconds: Record<SoundResponse, number> = { exponential: .8, linear: .65, logarithmic: .5 }
export function soundResponse(value: number, mode: SoundResponse) {
  const x = unit(value)
  if (x === 0 || x === 1) return x
  if (mode === 'exponential') return x * x * x  // p = 3 (was 2, 2026-11-26): lower for longer, steeper near full pedal
  if (mode === 'logarithmic') return Math.log1p(9 * x) / Math.log(10)
  return x
}
/** Power leads Steady; RPM/speed lead Rise/Evolving, with pedal/load presence and acceleration colour. */
/** travel: multiple of the usual pitch climb (1 = shared mapping); a family can climb further from the same resting pitch. */
export function drivingSoundTargets(input: DrivingInput, stale = false, response: SoundResponse = 'exponential', mode: GranularMode = 'evolving', travel = 1) {
  // Service brake overrides propulsion (as in the vehicle model): throttle must not drive the sound.
  const pedal = unit(input.brake ?? 0) > 0 ? 0 : unit(input.throttle)
  const load = input.motorLoad !== null && Number.isFinite(input.motorLoad) ? Math.max(-1, Math.min(1, input.motorLoad)) : null
  const power = load !== null && load < 0 ? 0 : unit(input.power ?? (load === null ? pedal : Math.max(0, load)))
  const effort = mode === 'steady' ? power : load === null ? pedal : unit(.35 * pedal + .65 * Math.max(0, load))
  const propulsion = soundResponse(effort, response)
  // Keep curve-shaped colour while giving partial pedal a responsive, continuous level.
  const speed = Math.max(0, Number.isFinite(input.speedKmh) ? input.speedKmh : 0)
  // Rise and Evolving stay faintly audible while rolling off the pedal, so slowing down is heard (Evolving too since 2026-11-20).
  const coastFloor = mode !== 'steady' ? .004 * ease(speed / 20) : 0
  const presence = Math.max(.65 * effort + .35 * propulsion, coastFloor)  // faint (-24 dB; level goes through sqrt in driveEnvelopeTarget), .07 was still -11.5 dB (2026-11-18)
  const acceleration = mode !== 'steady' ? unit((input.acceleration ?? 0) / 4) : 0
  const regen = load === null ? 0 : Math.max(0, -load)
  const hasRpm = Number.isFinite(input.rpm) && Number.isFinite(input.maxRpm) && input.maxRpm! > 0
  // Even climb with speed up to TOP_KMH (the old curve spent half its climb by 50 km/h and then sounded stalled, 2026-11-18).
  // Rise climbs further and a little faster early (heard as too little climb, 2026-11-18); Evolving keeps the even climb.
  const speedRegister = mode === 'rise' ? unit(speed / 120) ** .75 : unit(speed / TOP_KMH)
  const motion = hasRpm ? unit(input.rpm! / (.12 * input.maxRpm!)) : unit(input.speedKmh / 15)
  const intent = unit((pedal - .03) / .12)
  const activity = mode === 'steady' ? 1 : Math.max(motion * motion * (3 - 2 * motion), intent * intent * (3 - 2 * intent))
  const pitchRegister = mode === 'steady' ? propulsion
    : .9 * speedRegister + .1 * power
  const highSpeed = Math.max(0, Number.isFinite(input.speedKmh) ? input.speedKmh - 100 : 0)
  // Quiet settled low-speed cruising, without weakening launch, strong demand or regen.
  const quietCruise = mode === 'evolving' && Number.isFinite(input.acceleration)
    ? ease(input.speedKmh / 5) * (1 - ease((input.speedKmh - 30) / 40))
      * (1 - ease((Math.max(pedal, power) - .25) / .4)) * (1 - ease((input.acceleration ?? 0) / .8))
    : 0
  // A little launch depth tapers away without raising the upper pitch endpoint.
  const launchDepth = 1 * (1 - pitchRegister) ** 2
  // Regen adds no pitch in any mode: Rising regen now sounds like Evolving's (2026-11-20; Rising had +6 then +3 semitones, heard as too
  // aggressive; Evolving +6/+3/+2 too high, 2026-11-18). Regen still darkens (cutoff) and adds a little level (driveGain), the same in both.
  const semitones = -10 - launchDepth + (mode === 'steady' ? 9 : mode === 'rise' ? 13 : 11) * travel * pitchRegister + (mode === 'evolving' ? 4 * (1 - Math.exp(-highSpeed / 80)) : 0)
  return {
    cycleSpeed: mode === 'evolving' ? .25 + .75 * Math.max(pedal, power) : 1,
    // No parking: Evolving's sweeps follow speed stages (stage below); parked sweeps were heard as a stall (2026-11-18).
    loopHold: 0,
    // Evolving Shepard position: one octave per kmhPerOctave km/h, set per car from power per kg so the sweep pace matches the eSBR300's
    // 80 km/h (40 heard as too fast there, 2026-11-19; a fast car swept too fast and a slow one too slowly at a fixed 80, 2026-11-21).
    stage: mode === 'evolving' ? speed / (input.kmhPerOctave && input.kmhPerOctave > 0 ? input.kmhPerOctave : 80) : 0,
    rate: Math.pow(2, semitones / 12), semitones,
    bodyGain: 1,
    padGain: .65 + .2 * propulsion,
    glassGain: .1 + propulsion * .25 + .08 * acceleration,
    airGain: 1,
    cutoff: 1300 + 900 * propulsion - 200 * regen + 350 * acceleration,
    driveGain: input.running && !input.starting && !stale ? activity * (.9 * Math.max(presence * (1 - .6 * quietCruise), coastFloor) + .03 * regen) : 0,  // regen -6 dB again: heard as too loud 2026-11-18 and 2026-11-19
    propulsion, regen,
  }
}
