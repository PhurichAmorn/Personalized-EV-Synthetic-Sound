import { useEffect, useState } from 'react'
import { useT } from './i18n'
import { layerWaves, type StackParams } from './stackVoice'

type Blocks = Record<string, string | number | boolean | null>
const WINDOW = .03, WARM_UP = .05  // seconds drawn, and seconds the low-pass settles before them
const LANES = [335, 225, 130, 45], WAVE_X = 250, WAVE_W = 400, UNIT = 30  // lane centres (layer 1 first); pixels for a level of 1
const JOIN_X = 735, MID = 200, FILTER_X = 790, FILTER_W = 120, OUT_X = 960, OUT_W = 230

/** Second-order low-pass at the sound's brightness cutoff (the set value; while driving the app moves it with the pedal and pitch). */
function lowpass(x: Float32Array, hz: number, rate: number) {
  const w = 2 * Math.PI * Math.min(hz, rate * .45) / rate, c = Math.cos(w), alpha = Math.sin(w) * Math.SQRT1_2, a0 = 1 + alpha
  let x1 = 0, x2 = 0, y1 = 0, y2 = 0
  return x.map(v => { const y = ((1 - c) / 2 * (v + 2 * x1 + x2) + 2 * c * y1 - (1 - alpha) * y2) / a0; x2 = x1; x1 = v; y2 = y1; y1 = y; return y })
}
const line = (wave: Float32Array, x: number, width: number, y: number, unit: number) =>
  Array.from(wave, (v, i) => `${i ? 'L' : 'M'}${(x + width * i / (wave.length - 1)).toFixed(1)} ${(y - v * unit).toFixed(1)}`).join('')

function draw(p: StackParams) {
  const { rate, waves } = layerWaves(p, WARM_UP + WINDOW), from = Math.round(WARM_UP * rate)
  const sum = lowpass(waves[0].map((_, i) => waves.reduce((total, wave) => total + wave[i], 0)), p.cutoff, rate).slice(from)
  const peak = sum.reduce((m, v) => Math.max(m, Math.abs(v)), 1e-6)
  return { layers: waves.map((wave, k) => line(wave.slice(from), WAVE_X, WAVE_W, LANES[k], UNIT)), out: line(sum, OUT_X, OUT_W, MID, 88 / peak) }  // loudness is matched, so the result always fills its space
}

/** How the chosen blocks make the sound: the four octave layers as waves, added, filtered by brightness, then the finished wave.
 * Drawn from the recipe the backend built, so it shows the same sound that plays. */
export default function BlockDiagram({ stack, blocks, names, blocked }: { stack: StackParams; blocks: Blocks; names: Record<string, string>; blocked: boolean }) {
  const t = useT()
  const [shown, setShown] = useState<{ stack: StackParams; blocks: Blocks; paths: ReturnType<typeof draw> } | null>(null)
  useEffect(() => {  // a new texture takes a moment to build: let the clicked button repaint first
    const timer = setTimeout(() => setShown({ stack, blocks, paths: draw(stack) }), 20)
    return () => clearTimeout(timer)
  }, [stack])
  if (!shown) return <div className="block-diagram" />
  const { paths, blocks: b } = shown, p = shown.stack
  const knobs = [b.buzz ? 'Buzz' : '', b.chord === 'on' ? 'Chord' : '', b.bell ? 'Bell' : '', b.vowel ? 'Vowel' : ''].filter(Boolean).map(name => t(name).toLowerCase())
  const synthTop = b.top === 'synth' || b.top === 'bell'
  const cutX = FILTER_X + FILTER_W * Math.max(0, Math.min(1, Math.log(p.cutoff / 200) / Math.log(50)))  // 200 Hz-10 kHz
  return <figure className="block-diagram">
    <svg viewBox="0 0 1200 400" role="img" aria-label={t('How the chosen blocks combine into one sound')}>
      {paths.layers.map((path, k) => {
        const second = k === 3 && !!b.partner, kind = k === 0 ? 'body' : second ? 'second' : 'top', y = LANES[k]
        const name = t(names[String(k === 0 ? b.body : second ? b.partner : b.top)] ?? '')
        return <g key={k} className={kind}>
          <text className="name" x="16" y={y - 3}>{name}</text>
          <text x="16" y={y + 17}>{k === 2 && synthTop && knobs.length ? `+ ${knobs.join(', ')}` : t(k === 0 ? 'Body' : second ? 'Second texture' : 'Top texture')}</text>
          <text className="value" x={WAVE_X - 18} y={y + 5}>{Math.round(p.rootHz * 2 ** k)} Hz</text>
          <line x1={WAVE_X} x2={WAVE_X + WAVE_W} y1={y} y2={y} />
          <path className="wave" d={path} />
          <path className="flow" style={{ strokeWidth: 1 + 5 * p.fall ** k }} d={`M${WAVE_X + WAVE_W + 12} ${y}C${JOIN_X - 25} ${y} ${JOIN_X - 45} ${MID} ${JOIN_X - 15} ${MID}`} />
        </g>
      })}
      <circle cx={JOIN_X} cy={MID} r="15" /><path className="plus" d={`M${JOIN_X - 6} ${MID}h12M${JOIN_X} ${MID - 6}v12`} />
      <path className="link" d={`M${JOIN_X + 15} ${MID}H${FILTER_X - 8}M${FILTER_X + FILTER_W + 8} ${MID}H${OUT_X - 8}`} />
      <text className="name" x={FILTER_X} y={MID - 62}>{t('Brightness')}</text>
      <path className="passed" d={`M${FILTER_X} ${MID + 40}V${MID - 30}H${cutX - 12}Q${cutX} ${MID - 30} ${cutX + 6} ${MID - 8}L${Math.min(cutX + 24, FILTER_X + FILTER_W + 6)} ${MID + 40}Z`} />
      <line x1={FILTER_X} x2={FILTER_X + FILTER_W} y1={MID + 40} y2={MID + 40} />
      <text x={FILTER_X} y={MID + 62}>{t('keeps below')}</text>
      <text x={FILTER_X} y={MID + 81}>{(Math.round(p.cutoff / 10) * 10).toLocaleString()} Hz</text>
      <text className="name" x={OUT_X} y={MID - 118}>{t(blocked ? 'Not used in sessions' : 'Finished sound')}</text>
      <line x1={OUT_X} x2={OUT_X + OUT_W} y1={MID} y2={MID} />
      <path className={blocked ? 'wave blocked' : 'wave'} d={paths.out} />
    </svg>
    <figcaption>{t('Waves show 0.03 seconds at the chosen pitch, before driving and reverb change them. Thicker lines are louder layers.')}</figcaption>
  </figure>
}
