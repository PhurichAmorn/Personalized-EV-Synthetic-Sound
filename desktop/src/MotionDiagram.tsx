import { useEffect, useRef, type RefObject } from 'react'
import { drivingSoundTargets } from './drivingSoundMapping'
import { useT } from './i18n'
import { simulatedDrive, SIMULATED_DRIVE_SECONDS } from './simulatedDrive'

type Mode = 'rise' | 'evolving'
type Point = { speed: number; semitones: number; gain: number }
const TOP_SPEED = 120, STEP = 1  // km/h: the sweep's top speed, and the spacing of the drawn points
const PLOT_W = 330, PLOT_Y = 58, PLOT_H = 110, PANEL_X = { rise: 64, evolving: 500 }
const LOW = -24, HIGH = 12  // semitones from the chosen pitch

/** The sweep's time at each speed while it accelerates, so the lines use the pedal the sweep really has at that speed. */
const climbTime = (speed: number) => { let t = 1; while (t < 14 && simulatedDrive(t).speedKmh < speed) t += .02; return t }
/** The voices at each speed: Rising plays one; Evolving crossfades two an octave apart (Source::mix_voices in audio/stem_player.cpp). */
function voices(mode: Mode): Point[][] {
  const lines: Point[][] = [[]]
  if (mode === 'evolving') lines.push([])
  for (let speed = 0; speed <= TOP_SPEED; speed += STEP) {
    const { semitones, stage } = drivingSoundTargets(simulatedDrive(climbTime(speed)), false, 'exponential', mode)
    lines.forEach((line, i) => {
      const u = (stage + i) % 2
      line.push(mode === 'rise' ? { speed, semitones, gain: 1 } : { speed, semitones: semitones + 12 * (u - 1), gain: Math.sin(Math.PI / 2 * u) ** 2 })
    })
  }
  return lines
}
const LINES: Record<Mode, Point[][]> = { rise: voices('rise'), evolving: voices('evolving') }

const y = (semitones: number) => PLOT_Y + PLOT_H * (HIGH - semitones) / (HIGH - LOW)
/** One voice as thin lines that fade with its loudness; a new line starts where a faded-out voice drops back to the bottom. */
function fadingLines(line: Point[], x0: number) {
  const runs: Point[][] = [[]]
  line.forEach((p, i) => { if (i && p.semitones < line[i - 1].semitones - 6) runs.push([]); runs[runs.length - 1].push(p) })
  const x = (p: Point) => x0 + PLOT_W * p.speed / TOP_SPEED
  return runs.filter(run => run.length > 1).map(run => ({
    from: x(run[0]), to: x(run[run.length - 1]), d: 'M' + run.map(p => `${x(p).toFixed(1)} ${y(p.semitones).toFixed(1)}`).join('L'),
    stops: Array.from({ length: 9 }, (_, i) => run[Math.round(i / 8 * (run.length - 1))].gain),
  }))
}
const PATHS = { rise: LINES.rise.flatMap(line => fadingLines(line, PANEL_X.rise)), evolving: LINES.evolving.flatMap(line => fadingLines(line, PANEL_X.evolving)) }

/** Rising and Evolving as pitch over speed, side by side; during the sound sweep dots follow the voices of the chosen one.
 * ponytail: the dots stay on the lines, so they leave out the player's short pitch smoothing and the small pitch drop when the pedal lifts. */
export default function MotionDiagram({ rootHz, mode, playing, startedAt }: { rootHz: number; mode: Mode; playing: boolean; startedAt: RefObject<number> }) {
  const t = useT(), cursor = useRef<SVGGElement>(null)
  useEffect(() => {
    const group = cursor.current
    if (!playing || !group) return
    const line = group.querySelector('line')!, label = group.querySelector('text')!, dots = group.querySelectorAll('circle')
    let frame = 0
    const move = () => {
      const { speedKmh } = simulatedDrive((performance.now() - startedAt.current) / 1000 % SIMULATED_DRIVE_SECONDS)
      const x = PANEL_X[mode] + PLOT_W * speedKmh / TOP_SPEED
      line.setAttribute('x1', String(x)); line.setAttribute('x2', String(x))
      label.setAttribute('x', String(x)); label.textContent = `${Math.round(speedKmh)} km/h`
      LINES[mode].forEach((points, i) => {
        const p = points[Math.round(speedKmh / STEP)]
        dots[i].setAttribute('cx', String(x)); dots[i].setAttribute('cy', String(y(p.semitones))); dots[i].setAttribute('r', String(5 * Math.sqrt(p.gain)))
      })
      frame = requestAnimationFrame(move)
    }
    move()
    return () => cancelAnimationFrame(frame)
  }, [playing, mode])
  return <figure className="block-diagram motion-diagram">
    <svg viewBox="0 0 870 216" role="img" aria-label={t('How the pitch follows speed in Rising and Evolving')}>
      {(['rise', 'evolving'] as const).map(item => {
        const x = PANEL_X[item]
        return <g key={item} className={'body' + (item === mode ? '' : ' idle')}>
          <text className="name" x={x} y="20">{t(item === 'rise' ? 'Rising' : 'Evolving')}</text>
          <text x={x} y="39">{t(item === 'rise' ? 'One voice climbs with speed' : 'Two voices climb; one fades out as the other fades in')}</text>
          {[-24, -12, 0, 12].map(semitones => <g key={semitones}>
            <line x1={x} x2={x + PLOT_W} y1={y(semitones)} y2={y(semitones)} />
            <text className="value" x={x - 10} y={y(semitones) + 5}>{Math.round(rootHz * 2 ** (semitones / 12))} Hz</text>
          </g>)}
          {PATHS[item].map((path, i) => <g key={i}>
            <linearGradient id={`voice-${item}-${i}`} gradientUnits="userSpaceOnUse" x1={path.from} x2={path.to} y1="0" y2="0">
              {path.stops.map((gain, n) => <stop key={n} offset={n / (path.stops.length - 1)} stopColor="#d9733f" stopOpacity={gain} />)}
            </linearGradient>
            <path d={path.d} style={{ stroke: `url(#voice-${item}-${i})` }} />
          </g>)}
          {[0, 40, 80, 120].map(speed => <text key={speed} className="tick" x={x + PLOT_W * speed / TOP_SPEED} y={PLOT_Y + PLOT_H + 36}>{speed}{speed === 120 ? ' km/h' : ''}</text>)}
        </g>
      })}
      <g ref={cursor} className="cursor" visibility={playing ? 'visible' : 'hidden'}>
        <line y1={PLOT_Y} y2={PLOT_Y + PLOT_H} /><text className="tick now" y={PLOT_Y + PLOT_H + 17} />
        {LINES[mode].map((_, i) => <circle key={i} />)}
      </g>
    </svg>
    <figcaption>{t('Pitch of the body layer as the car speeds up; the other layers move with it. A fading line is a voice getting quieter. Play the sound sweep to follow it.')}</figcaption>
  </figure>
}
