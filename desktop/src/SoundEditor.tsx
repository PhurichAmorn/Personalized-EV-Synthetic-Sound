import { lazy, Suspense, useEffect, useRef, useState, useImperativeHandle, type Ref } from 'react'
import { createPortal } from 'react-dom'
import type { State } from './App'
import SourceSearch from './SourceSearch'
import type { GranularMode } from './granularPlayer'
import { liveDrivingInput } from './drivingSoundMapping'
import { canHearDrive } from './listening'
import { LabPlayer, type Scope } from './labEngine'
import { isLiveRecipe, liveSound, type LiveRecipe } from './levels'
import { nativeVoice, prepareVoices } from './nativeAudio'
import { simulatedDrive } from './simulatedDrive'
import type { DiscoveryCandidate } from './SourceSearch'
// Sound Lab page loads on first open: the BeamNG overlay and a plain drive never download it.
const SoundLab = lazy(() => import('./SoundLab'))
/** What the dashboard and the BeamNG overlay control: the car's sound (the driver's own sound, else the standard sound). */
export type SourceHandle = { start: (refresh?: boolean, mode?: GranularMode) => void; stop: () => void; analyser: () => Scope | null }

export default function SoundEditor({ active, state, onCommand, embedded = false, ref, granularMode, onModeChange, onSourceSelected, onAudioError, personalizeOpen = false, gsSelected }: { gsSelected: boolean; onAudioError?: (message: string) => void; personalizeOpen?: boolean; onSourceSelected?: () => void; granularMode: GranularMode; onModeChange: (mode: GranularMode) => void; ref?: Ref<SourceHandle>; embedded?: boolean; active: boolean; state: State; onCommand: (name: string, payload?: Record<string, unknown>) => Promise<unknown> | void }) {
  const [discoveryContainer] = useState(() => document.createElement('div'))
  useEffect(() => {
    const host = personalizeOpen ? document.getElementById('source-discovery-slot') : null
    if (host) host.appendChild(discoveryContainer)
    return () => discoveryContainer.remove()
  }, [personalizeOpen, state.search.active, state.sourceDiscovery?.active, discoveryContainer])
  // Every current sound plays through the C++ player (labEngine.ts LabPlayer -> backend). The Web Audio players are in legacy/.
  const [lab] = useState(() => new LabPlayer())
  const command = useRef(onCommand)
  command.current = onCommand
  const [labPlaying, setLabPlaying] = useState(false)
  const driving = liveDrivingInput(state)
  const latest = useRef({ input: driving, at: performance.now() })
  useEffect(() => { latest.current = { input: driving, at: performance.now() } }, [state])
  useEffect(() => () => lab.close(), [lab])
  lab.native = async (name, payload) => (await command.current(name, payload) ?? null) as never
  const stopLab = () => { lab.stop(); setLabPlaying(false) }
  const stopAll = () => { startToken.current++; stopLab() }
  const audition = async (candidate: DiscoveryCandidate, input: 'driving' | 'simulated', motion?: GranularMode) => {
    if (!isLiveRecipe(candidate.recipe)) { stopLab(); return 'This sound needs the old Web Audio player (desktop/src/legacy), which the app no longer runs.' }
    try {
      const { plain, fx, mode, travel } = liveSound(candidate.recipe)
      const started = await lab.play(candidate.id, nativeVoice(candidate.recipe), fx, plain.rootHz, input === 'simulated' ? 'simulated' : 'live', simulatedDrive, motion ?? mode, travel)
      if (started) setLabPlaying(true)
      return true  // superseded by a newer click: not an error
    } catch (problem) { stopLab(); return problem instanceof Error ? problem.message : 'Could not play the sound.' }
  }
  // GS plays the driver's sound (newest saved final, kept across restarts) in the GS mode; the stock source only before any session.
  const my = state.mySound
  const mine = my && isLiveRecipe(my.recipe) ? { id: my.id, label: my.label, recipe: my.recipe, urls: [], traces: {} } : null
  // Load the driver's own sound at app start (from disk after its first build), so GS and BeamNG never wait for a build.
  useEffect(() => { if (mine && lab.native) void prepareVoices(lab.native, [mine.recipe]) }, [mine?.id])
  // Standard sound (no own sound yet): the Sound Lab's default building-block sound, so it plays through the same path as session
  // sounds. Before 2026-12-02 it was the stock source on the Web Audio player (now legacy/SteadySource.tsx).
  const standard = useRef<Promise<LiveRecipe | null> | null>(null)
  const startToken = useRef(0)
  const standardSound = () => standard.current ??= (async () => {
    const options = await command.current('blockOptions') as { default?: object } | null
    const built = options && await command.current('blockBuild', { blocks: options.default, motion: 'rise' }) as { recipe?: LiveRecipe } | null
    if (!built?.recipe) standard.current = null  // try again next time
    return built?.recipe ?? null
  })()
  const report = (result: boolean | string) => { if (typeof result === 'string') onAudioError?.(result) }
  const startSound = (_refresh = false, motion = granularMode) => {
    const token = ++startToken.current
    onSourceSelected?.()
    if (mine) { void audition(mine, 'driving', motion).then(report); return }
    void standardSound().then(recipe => {
      if (token !== startToken.current) return  // stopped or restarted meanwhile
      if (!recipe) { onAudioError?.('The standard sound could not be built.'); return }
      void audition({ id: 'standard', label: 'Standard sound', recipe, urls: [], traces: {} } as DiscoveryCandidate, 'driving', motion).then(report)
    })
  }
  useImperativeHandle(ref, () => ({ start: startSound, analyser: () => lab.analyser, stop: stopAll }))
  const discoveryWorkspace = embedded && (!!state.sourceDiscovery?.active || (personalizeOpen && !!state.sourceDiscovery?.finalists?.length))
  // The one mute rule: the backend car sound plays only when a theme is chosen and nothing app-side plays (session, podium, GS).
  const muteBackend = !state.search.active && !state.soundSweepActive && (gsSelected || labPlaying || discoveryWorkspace)
  useEffect(() => { void command.current('sourceAudition', { value: muteBackend }) }, [muteBackend])
  useEffect(() => () => { void command.current('sourceAudition', { value: false }) }, [])
  const backendReady = typeof state.sourceAudition === 'boolean' && typeof state.motorLoad === 'number'
  return <section className={"sound-editor" + (embedded ? " sound-editor-embedded" : "")} hidden={!active || embedded} aria-label="Sound Lab">
    {active && <>
      {!embedded && <Suspense fallback={null}><SoundLab state={state} onCommand={onCommand} onStart={stopAll} stopToken={0} /></Suspense>}
      {backendReady && !state.search.active && !state.soundSweepActive && createPortal(<SourceSearch hidden={!personalizeOpen} discovery={state.sourceDiscovery} onCommand={onCommand} onContext={() => lab.playing ? { ...lab.context(), speedKmh: Math.round(Number(latest.current.input.speedKmh) || 0) } : { input: 'live', style: granularMode }} mode={granularMode} onModeChange={onModeChange} playing={labPlaying} running={state.running && !state.starting} activity={canHearDrive(state)} onStop={stopAll} onAudition={audition} analyser={() => lab.analyser} />, discoveryContainer)}
      {!(backendReady && !state.search.active && !state.soundSweepActive) && <p className="sound-editor-error">{!backendReady ? 'Restart EV Sound Lab to load live source support.' : 'Stop the experiment or audio debug sweep to try the source renderer.'}</p>}
    </>}
  </section>
}

type Command = (name: string, payload?: Record<string, unknown>) => Promise<unknown> | void
/** One owner for what the car plays: GS (the driver's sound, else the stock source) or a backend theme. Dashboard and the BeamNG overlay both use it. */
export function useCarSound(state: State, onCommand: Command, personalizeOpen: boolean) {
  const ref = useRef<SourceHandle>(null)
  const [gs, setGs] = useState(true)
  const [mode, setMode] = useState<GranularMode>('rise')
  const start = (next = mode) => { setGs(true); ref.current?.start(true, next) }
  // A paused session counts as idle: driving again plays the driver's sound (2026-11-21; it was silent until the session ended).
  const idle = !state.search.active && !state.soundSweepActive
  const session = !!state.sourceDiscovery?.active
  // Car on, or Personalize closed: GS (re)starts in the GS mode, which also ends any podium playback.
  // ...and when the driver's sound changes (picked in the list), GS switches to it.
  // A new driver's sound also brings its motion (the session's pair 1 choice): GS switches to Rise or Evolving with it.
  const soundId = useRef(state.mySound?.id)
  useEffect(() => {
    const changed = soundId.current !== state.mySound?.id; soundId.current = state.mySound?.id
    const own = (state.mySound?.recipe as { motion?: unknown } | undefined)?.motion
    const next = changed && (own === 'rise' || own === 'evolving') ? own : mode
    if (next !== mode) setMode(next)
    if (state.running && !state.starting && gs && idle && !personalizeOpen) start(next)
    else if (personalizeOpen && session) ref.current?.stop()  // resuming a paused session: GS gives way to the pair
  }, [state.running, state.starting, personalizeOpen, state.mySound?.id])
  return {
    gs, mode, start: () => start(),
    select: (next: GranularMode) => { setMode(next); start(next) },
    cycle: () => { const next = mode === 'rise' ? 'evolving' : 'rise'; setMode(next); start(next) },
    stop: () => ref.current?.stop(),
    resume: () => { if (gs && state.running) ref.current?.start() },
    analyser: () => ref.current?.analyser() ?? null,
    editor: { ref, gsSelected: gs, granularMode: mode, onModeChange: setMode, onSourceSelected: () => setGs(true), personalizeOpen },
  }
}
