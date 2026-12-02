/** The C++ sound path (backend/native_audio.py): the page sends a building-block sound's voice settings; the backend builds its
 * loops (audio/stem_voice.cpp) and plays them (audio/stem_player.cpp) with the vehicle state it owns. */
import type { DrivingInput } from './drivingSoundMapping'
import type { GranularMode } from './granularPlayer'
import type { Fx } from './labEngine'
import type { MapVoice } from './mapVoice'

export type Command = <T = unknown>(name: string, payload?: Record<string, unknown>) => Promise<T | null>

/** Only effects building-block sounds use are ported; other (older-search) sounds needed the legacy Web Audio player. */
export const nativeFxSupported = (fx: Fx) => !(fx.chorus || fx.vibDepth || fx.tremDepth || fx.rasp || fx.bodyDb || fx.pump || fx.drift)

export const nativeSettings = (fx: Fx, rootHz: number, mode: GranularMode, travel: number) => ({
  evolving: mode === 'evolving', travel, resonance_db: fx.res, reverb: fx.reverb, size: fx.size, tone: fx.tone, follow: fx.follow,
  peak_hz: fx.peakHz ?? 0, root_hz: rootHz, gain: fx.gain ?? 1,
  stage: fx.stage ? [...fx.stage.resonances[0], fx.stage.lowpassHz] : null,
  trend: fx.trend ? [...fx.trend.rest, ...fx.trend.full, ...fx.trend.mix] : null,
})

/** The voice the C++ builder takes ('stack': building-block sounds), or null for sounds it cannot build (older searches). */
export const nativeVoice = (recipe: unknown): MapVoice | null => { const voice = (recipe as { voice?: MapVoice } | null)?.voice; return voice?.kind === 'stack' ? voice : null }
/** Start building these sounds in the backend now, so pressing play is instant. */
export const prepareVoices = (command: Command, recipes: unknown[]) => command('nativePrepare', { voices: recipes.map(nativeVoice).filter(Boolean) })

/** One 50 ms drive step for the C++ player (audio/stem_player.cpp read_input); null where the drive has no value. */
export const driveRow = (i: DrivingInput) => [+i.running, +i.starting, i.speedKmh, i.throttle, i.brake ?? null, i.motorLoad ?? null, i.rpm ?? null,
  i.maxRpm ?? null, i.power ?? null, i.acceleration ?? null, i.kmhPerOctave ?? null].map(v => v === null ? null : Math.round(v * 1e6) / 1e6)
