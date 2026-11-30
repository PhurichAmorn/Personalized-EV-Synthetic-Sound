import type { State } from './App'

// No speed target: hearing a sound means it plays while the car responds to the driver (SourceSearch.tsx waits 1.2 s).

type DriveState = Pick<State, 'sourceMode' | 'beamngConnected' | 'power' | 'motorLoad' | 'speed'>
/** Is the car responding to the driver, so a playing sound can be heard? Without BeamNG data the sound is muted but the last power value stays. */
export const canHearDrive = (state: DriveState) => (state.sourceMode !== 'BeamNG' || state.beamngConnected) && (state.power > .01 || ((state.motorLoad ?? 0) < -.01 && state.speed > 1))

/** An answer needs both sounds of the pair to have been heard. */
export const heardBoth = (pair: { id: string }[], heard: ReadonlySet<string>) => pair.length === 2 && pair.every(c => heard.has(c.id))
