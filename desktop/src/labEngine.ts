import type { GranularMode } from './granularPlayer'
import { driveEnvelopeTarget } from './audioAutomation'
import { drivingSoundTargets, responseRiseSeconds, type DrivingInput, type SoundResponse } from './drivingSoundMapping'
import { trendGains, type StackTrend } from './stackVoice'
import { driveRow, nativeFxSupported, nativeSettings, type Command } from './nativeAudio'
import type { MapVoice } from './mapVoice'
import { SIMULATED_DRIVE_SECONDS } from './simulatedDrive'

/** Sound settings shared by every sound (Fx), the drive step the C++ player ports (rigTargets) and the player. */
export type Fx = { tone: number; follow: number; bodyHz: number; bodyDb: number; chorus: number; reverb: number; size: number; tremRate: number; tremDepth: number; rasp: number; vibDepth: number; vibRate: number
  pump: number; res: number  // pump 1: tremolo becomes a sidechain-style duck (sudden dip, slow swell); res: low-pass resonance (Q)
  peakHz?: number  // comfort cap: highest note (Hz) the drive may reach
  stage?: { resonances: [number, number, number][]; lowpassHz: number }  // fixed after-player stage of a 'stack' map voice (mapStage)
  trend?: StackTrend  // per-player drive trends of a 'stack' map voice with roles (mapTrend)
  gain?: number  // loudness match (tools/sound_map/loudness.py): playback gain so every pool sound starts equally loud
  drift?: number }  // 1: low-pass breathes +-1100 cents on a 14 s cycle (Dark ambience)
export type Motion = { mode: 'source' | GranularMode; travel: number; response: SoundResponse; input: 'drive' | 'manual'; position: number; pedal: number }
// Starts near the original styles' warmth: their chorus and room, a gentle body bump at 450 Hz.
export const FX_DEFAULT: Fx = { tone: 6000, follow: .5, bodyHz: 450, bodyDb: 3, chorus: 1, reverb: .25, size: 2, tremRate: 6, tremDepth: 0, rasp: 0, vibDepth: 0, vibRate: 5.2, pump: 0, res: .6 }
export const FX_OFF: Fx = { ...FX_DEFAULT, tone: 18000, follow: 0, bodyDb: 0, chorus: 0, reverb: 0 }
export const clamp = (value: number, min: number, max: number) => Math.max(min, Math.min(max, value))
export const manualInput = (x: number, pedal = .6): DrivingInput => ({ running: true, starting: false, speedKmh: 130 * x, throttle: pedal, power: pedal, motorLoad: pedal, rpm: 130 * x / 160 * 12000, maxRpm: 12000, acceleration: 0 })
/** One 50 ms drive step of a playing sound: pitch, player levels, drive level and low-pass. audio/stem_player.cpp drive_targets
 * is a port of it (tests/test_stem_player.py checks they agree). */
export function rigTargets(input: DrivingInput, stale: boolean, response: SoundResponse, mode: GranularMode, travel: number, fx: Fx, rootHz: number, previousDriveGain: number) {
  const target = drivingSoundTargets(input, stale, response, mode, travel)
  const envelope = driveEnvelopeTarget(target.driveGain, responseRiseSeconds[response], target.driveGain < previousDriveGain)
  return {
    target, rate: fx.peakHz && rootHz ? Math.min(target.rate, fx.peakHz / rootHz) : target.rate,
    levels: fx.trend ? trendGains(fx.trend, input.speedKmh, target.propulsion) : null,
    drive: envelope.gain * (fx.gain ?? 1), smoothing: envelope.smoothing,
    cutoff: clamp(fx.tone * 2 ** (fx.follow * (2 * target.propulsion - 1)), 200, 20000),
  }
}

/** The part of a Web Audio AnalyserNode the graphs use (frequencyBinCount bins of sampleRate / (2 x bins) Hz each). */
export type Scope = { fftSize: number; frequencyBinCount: number; context: { sampleRate: number }; getFloatTimeDomainData(out: Float32Array): void; getFloatFrequencyData(out: Float32Array): void }

/** Plays one sound at a time through the backend's C++ player (audio/stem_player.cpp via backend/native_audio.py): live driving,
 * where the backend feeds the vehicle state itself, or a fixed simulated drive. The Web Audio player it replaced is in
 * legacy/webAudioPlayer.ts. */
export class LabPlayer {
  /** What the graphs read while a sound plays: the backend's copy of the last output samples, fetched when a graph asks. */
  get analyser(): Scope | null { return this.playing_ ? this.scope : null }
  private readonly view = { wave: new Float32Array(2048), db: new Float32Array(2048).fill(-140), at: 0, waiting: false }
  private refresh() {
    const view = this.view, now = performance.now()
    if (view.waiting || now - view.at < 60 || !this.native) return
    view.waiting = true
    void this.native<{ wave?: number[]; db?: number[]; rate?: number }>('nativeScope').then(result => {
      if (result?.wave && result.db) { view.wave.set(result.wave.slice(0, 2048)); view.db.set(result.db.slice(0, 2048)); this.scope.context.sampleRate = result.rate ?? 48000 }
    }).finally(() => { view.waiting = false; view.at = performance.now() })
  }
  private readonly scope: Scope = {
    fftSize: 2048, frequencyBinCount: 2048, context: { sampleRate: 48000 },
    getFloatTimeDomainData: (out: Float32Array) => { this.refresh(); out.set(this.view.wave.subarray(0, out.length)) },
    getFloatFrequencyData: (out: Float32Array) => { this.refresh(); out.set(this.view.db.subarray(0, out.length)) },
  }
  candidateId: string | null = null
  native: Command | null = null  // the backend command function; set by the owner before play()
  private playing_ = false
  private input: 'live' | 'simulated' = 'live'
  private mode: GranularMode = 'rise'
  private request = 0  // every play/stop bumps it; a play still waiting (stems, upload) when a newer one starts gives up
  volume = .7
  get playing() { return this.playing_ }
  /** voice: the sound's settings (nativeAudio.nativeVoice); the backend builds its loops. Returns false when a newer play or a stop came first. */
  async play(id: string, voice: MapVoice | null, fx: Fx, rootHz: number, input: 'live' | 'simulated', simulated: (t: number) => DrivingInput, mode: GranularMode = 'rise', travel = 1) {
    this.stop(); const request = this.request
    const command = this.native, current = () => request === this.request
    if (!command) throw Error('The sound player is not connected to the backend.')
    if (!voice || !nativeFxSupported(fx)) throw Error('This sound needs the old Web Audio player (desktop/src/legacy), which the app no longer runs.')
    // Simulated drive: its 22 s as 50 ms steps (as the old Web Audio timer took them); a sweep that keeps going past the end loops.
    const sim = input === 'simulated'
    const drive = sim ? Array.from({ length: SIMULATED_DRIVE_SECONDS * 20 }, (_, step) => driveRow(simulated(step * .05 - .03))) : null
    const loop = sim && simulated(SIMULATED_DRIVE_SECONDS + 8).speedKmh !== simulated(SIMULATED_DRIVE_SECONDS).speedKmh
    this.starting++
    try { if (!await command('nativePlay', { voice, settings: nativeSettings(fx, rootHz, mode, travel), volume: this.volume, drive, loop })) throw Error('C++ audio could not start.') }
    finally { this.starting-- }
    // A newer play or a stop came while this one was starting. Its stop was already sent after this play (commands run in order), so
    // nothing more: a stop sent now would land after the newer play and silence it (2026-12-03: switching sounds sometimes stayed silent).
    if (!current()) return false
    this.playing_ = true; this.candidateId = id; this.input = input; this.mode = mode
    return true as const
  }
  private starting = 0  // plays sent and not yet answered
  stop() {
    this.request++; this.candidateId = null
    if (this.playing_ || this.starting) { this.playing_ = false; void this.native?.('nativeStop') }
  }
  context() { return { engine: 'cpp', volume: this.volume, candidateId: this.candidateId, input: this.input, style: this.mode, response: 'exponential', spatial: true } }
  close() { this.stop() }
}
