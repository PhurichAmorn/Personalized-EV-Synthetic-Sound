"""The C++ sound path (audio/stem_player.cpp) must match the browser code it was ported from."""
import json
import math
import random
import shutil
import subprocess
import unittest
from pathlib import Path
from unittest.mock import Mock

import numpy as np

from audio import LivePlayer, drive_targets, render_drive, stem_player, voice_stems, welcome_choir
from backend.native_audio import NativeAudio
LOOP_FRAMES = 48000 * 5

ROOT = Path(__file__).resolve().parents[1]
NODE = shutil.which('node')
PLAYER = """
import { createRequire } from 'node:module'
const require = createRequire(import.meta.url)
import { SourceLoopEngine } from './desktop/public/audio/granular-processor.mjs'
const [rates, positions, evolving] = JSON.parse(require('fs').readFileSync(0, 'utf8')), frames = rates.length
const loop = [0, 1].map(c => Float32Array.from({ length: 48000 }, (_, i) => .4 * Math.sin(2 * Math.PI * (110 + c) * i / 48000) + .2 * Math.sin(2 * Math.PI * 335 * i / 48000)))
const engine = new SourceLoopEngine(loop, 48000)
engine.setEngine({ baseHz: 110, rasp: 0, cabin: 0, resonances: [[99.34, 3.47, .8]], lowpassHz: 1500, lowpassFollow: true })
const out = new Float32Array(frames * 2)
for (let i = 0; i < frames; i++) { out[2 * i] = engine.sample(rates[i], 0, evolving, 1, positions[i]); out[2 * i + 1] = engine.right }
process.stdout.write(Buffer.from(out.buffer))
"""
TARGETS = """
import { build } from './desktop/node_modules/esbuild/lib/main.js'
const bundle = await build({ entryPoints: ['desktop/src/labEngine.ts'], bundle: true, write: false, format: 'esm', platform: 'node', logLevel: 'error' })
const { rigTargets } = await import('data:text/javascript;base64,' + Buffer.from(bundle.outputFiles[0].text).toString('base64'))
const cases = JSON.parse(process.argv[1]), field = v => v === null ? undefined : v
process.stdout.write(JSON.stringify(cases.map(([row, fx, root, mode, previous, stale]) => {
  const input = { running: !!row[0], starting: !!row[1], speedKmh: row[2], throttle: row[3], brake: field(row[4]), motorLoad: row[5],
    rpm: field(row[6]), maxRpm: field(row[7]), power: field(row[8]), acceleration: field(row[9]), kmhPerOctave: field(row[10]) }
  const t = rigTargets(input, stale, 'exponential', mode, 1, fx, root, previous)
  return [t.rate, t.target.stage, ...(t.levels ?? [1, 1, 1]), t.drive, t.smoothing, t.cutoff, t.target.driveGain]
})))
"""
RACE = """
import { build } from './desktop/node_modules/esbuild/lib/main.js'
const bundle = await build({ entryPoints: ['desktop/src/labEngine.ts'], bundle: true, write: false, format: 'esm', platform: 'node', logLevel: 'error' })
const { LabPlayer, FX_OFF } = await import('data:text/javascript;base64,' + Buffer.from(bundle.outputFiles[0].text).toString('base64'))
// The backend runs commands in order; a play answers when its loops are built (slow for a new sound).
const sent = [], delays = { a: 60, b: 5 }
const player = new LabPlayer()
player.native = (name, payload) => { sent.push(payload?.voice ? name + ':' + payload.voice.id : name)
  return new Promise(done => setTimeout(() => done({ sampleRate: 48000 }), name === 'nativePlay' ? delays[payload.voice.id] : 0)) }
const voice = id => ({ kind: 'stack', id, stack: {} })
const plays = [player.play('a', voice('a'), FX_OFF, 75, 'live', () => ({})), player.play('b', voice('b'), FX_OFF, 75, 'live', () => ({}))]
const results = await Promise.all(plays)
await new Promise(done => setTimeout(done, 100))
process.stdout.write(JSON.stringify({ sent, results, playing: player.playing, id: player.candidateId }))
"""
STEMS = """
import { build } from './desktop/node_modules/esbuild/lib/main.js'
const bundle = await build({ entryPoints: ['desktop/src/mapVoice.ts'], bundle: true, write: false, format: 'esm', platform: 'node', logLevel: 'error' })
const { mapStems } = await import('data:text/javascript;base64,' + Buffer.from(bundle.outputFiles[0].text).toString('base64'))
const stems = mapStems(JSON.parse(require('fs').readFileSync(0, 'utf8')))
for (const stem of stems) for (const channel of stem) process.stdout.write(Buffer.from(channel.buffer, channel.byteOffset, channel.byteLength))
"""
# Building-block sounds covering every body and top texture, a partner, the Moody ensemble, a chord, buzz, bell and vowel.
BLOCK_SOUNDS = [{'body': 'soft', 'top': 'glass', 'partner': 'moody', 'pitch': 0}, {'body': 'electric', 'top': 'electric', 'level': 'strong', 'pitch': 4},
                {'body': 'blocks', 'top': 'blocks', 'pitch': 1}, {'body': 'glass', 'top': 'plain', 'level': 'soft', 'pitch': 3},
                {'body': 'soft', 'top': 'synth', 'chord': 'on', 'buzz': 2, 'vowel': True}, {'body': 'electric', 'top': 'bell', 'bell': True, 'partner': 'blocks'},
                {'body': 'soft', 'top': 'moody', 'pitch': 2}]
TREND = {'rest': [.9206, .3494, .9367], 'full': [.9953, .8371, .8221], 'mix': [.9565, .3234, .4426]}
SOUND = {'evolving': False, 'resonance_db': 2.165, 'reverb': .4, 'size': 2.5, 'tone': 2000, 'follow': 1, 'root_hz': 75, 'gain': 1.3,
         'stage': [99.34, 3.47, .8, 1500], 'trend': TREND['rest'] + TREND['full'] + TREND['mix']}


def stems():
    t = np.arange(LOOP_FRAMES) / 48000
    return np.stack([np.stack([.15 * np.sin(2 * np.pi * (75 * 2 ** p + c) * t) for c in (0, 1)]) for p in range(3)]).astype(np.float32)


class StemPlayerTest(unittest.TestCase):
    @unittest.skipUnless(NODE, 'Node runs the JavaScript player')
    def test_player_matches_javascript_player(self):
        t = np.arange(48000) / 48000
        loop = np.stack([.4 * np.sin(2 * np.pi * (110 + c) * t) + .2 * np.sin(2 * np.pi * 335 * t) for c in (0, 1)]).astype(np.float32)
        frames = np.arange(48000)
        # Pitch glides per sample; the Evolving position moves once per 128 samples, as the browser's k-rate parameter does.
        rates = (.6 + .9 * frames / 48000).astype(np.float32).astype(float)
        positions = (1.7 * (frames // 128 * 128) / 48000).astype(np.float32).astype(float)
        for evolving in (False, True):
            message = json.dumps([rates.tolist(), positions.tolist(), int(evolving)])
            raw = subprocess.run([NODE, '--input-type=module', '-e', PLAYER], input=message.encode(), cwd=ROOT, capture_output=True, check=True).stdout
            expected = np.frombuffer(raw, np.float32).reshape(-1, 2)
            actual = stem_player(loop, 48000, rates, positions, evolving, [99.34, 3.47, .8, 1500])
            self.assertGreater(np.abs(expected).max(), .1)
            np.testing.assert_allclose(actual, expected, atol=1e-5)

    @unittest.skipUnless(NODE, 'Node runs the TypeScript mapping')
    @unittest.skipUnless(NODE, 'needs node')
    def test_newer_play_survives_an_older_slow_one(self):
        # Switching sounds quickly: the older play answers last. It must not stop the newer sound (it sent nativeStop after it).
        out = json.loads(subprocess.run([NODE, '--input-type=module', '-e', RACE], cwd=ROOT, capture_output=True, check=True).stdout)
        self.assertEqual(out['results'], [False, True])
        self.assertTrue(out['playing']); self.assertEqual(out['id'], 'b')
        self.assertEqual(out['sent'][-1], 'nativePlay:b', out['sent'])  # nothing after the newer play reaches the backend

    def test_drive_targets_match_typescript(self):
        rng = random.Random(4)
        maybe = lambda value: None if rng.random() < .25 else value
        cases = []
        for _ in range(400):
            row = [int(rng.random() < .85), int(rng.random() < .1), rng.uniform(-5, 180), rng.random(), maybe(rng.choice([0, 0, rng.random()])),
                   maybe(rng.uniform(-1.2, 1.2)), maybe(rng.uniform(0, 14000)), maybe(rng.choice([12000, 16000])), maybe(rng.random()),
                   maybe(rng.uniform(-8, 6)), maybe(rng.choice([60, 80, 110]))]
            fx = {'tone': rng.choice([800, 2000, 5200]), 'follow': rng.choice([0, 1]), 'gain': rng.uniform(.5, 2)}
            if rng.random() < .5: fx['trend'] = TREND
            if rng.random() < .3: fx['peakHz'] = 260
            cases.append([row, fx, rng.choice([47, 75, 119]), rng.choice(['rise', 'evolving']), rng.random(), rng.random() < .1])
        raw = subprocess.run([NODE, '--input-type=module', '-e', TARGETS, json.dumps(cases)], cwd=ROOT, capture_output=True, check=True).stdout
        for (row, fx, root, mode, previous, stale), expected in zip(cases, json.loads(raw)):
            settings = {'evolving': mode == 'evolving', 'tone': fx['tone'], 'follow': fx['follow'], 'gain': fx['gain'], 'root_hz': root,
                        'peak_hz': fx.get('peakHz', 0), 'trend': TREND['rest'] + TREND['full'] + TREND['mix'] if 'trend' in fx else None}
            actual = drive_targets([math.nan if v is None else v for v in row], settings, previous, stale)
            np.testing.assert_allclose(actual, expected, rtol=1e-9, atol=1e-12, err_msg=str((row, fx, mode)))

    @unittest.skipUnless(NODE, 'Node runs the TypeScript loop builder')
    def test_loops_match_typescript(self):
        from experiment.sound_blocks import build
        script = "import { createRequire } from 'node:module'\nconst require = createRequire(import.meta.url)\n" + STEMS
        for sound in BLOCK_SOUNDS:
            voice = build(sound, 2000)[0]
            raw = subprocess.run([NODE, '--input-type=module', '-e', script], input=json.dumps(voice).encode(), cwd=ROOT, capture_output=True, check=True).stdout
            expected = np.frombuffer(raw, np.float32).reshape(3, 2, -1)
            actual = voice_stems(voice)
            self.assertGreater(np.abs(expected).max(), .05, sound)
            np.testing.assert_allclose(actual, expected, atol=2e-6, err_msg=str(sound))

    def test_live_player_plays_what_the_offline_render_plays(self):
        drive = [1, 0, 60, .5, 0, .4, 4500, 12000, .4, 1.2, 80]
        offline = render_drive(stems(), np.array([drive], float), 48000, 2, SOUND, .7)
        player = LivePlayer()
        player._use_rate(48000)
        player.set_input(True, False, 60, .5, 0, .4, 4500, 12000, .4, 1.2, 80)
        player.play(stems(), SOUND, .7, open=False)
        live = np.concatenate([player._pull(n) for n in (100, 1000, 27, 48000, 46873)])[:96000]
        self.assertGreater(np.abs(offline).max(), .01)
        np.testing.assert_allclose(live, offline, atol=1e-6)
        player.stop()
        tail = player._pull(48000)
        self.assertLess(np.abs(tail[24000:]).max(), 1e-6)  # faded out and dropped
        self.assertFalse(player.playing)

    def test_live_player_plays_a_fixed_drive(self):
        rows = np.array([[1, 0, s, .6, 0, .5, s * 75, 12000, .5, 1, 80] for s in range(0, 120, 3)], float)
        offline = render_drive(stems(), rows, 48000, 2, SOUND, .7)
        player = LivePlayer()
        player._use_rate(48000)
        player.set_input(False, False, 0, 0, None, None, None, None, None, None, None)  # ignored: the sound has its own drive
        player.play(stems(), SOUND, .7, open=False, drive=rows)
        np.testing.assert_allclose(player._pull(96000), offline, atol=1e-6)
        looped = LivePlayer()
        looped._use_rate(48000)
        looped.play(stems(), SOUND, .7, open=False, drive=rows[:10], loop=True)  # 0.5 s of drive, looping
        self.assertGreater(np.abs(looped._pull(96000)[72000:]).max(), .01)  # still sounding after the drive ran out

    def test_scope_and_close(self):
        player = LivePlayer()
        player._use_rate(48000)
        player.set_input(True, False, 60, .5, 0, .4, 4500, 12000, .4, 1.2, 80)
        player.play(stems(), SOUND, .7, open=False)
        out = player._pull(30000)
        self.assertGreater(np.abs(out).max(), .01)
        np.testing.assert_allclose(player.scope(), out[-4096:].mean(1), atol=1e-6)  # the graphs' samples are the last ones played
        player.close()
        self.assertFalse(player.playing)
        self.assertEqual(np.abs(player._pull(4096)).max(), 0)
        player.play(stems(), SOUND, .7, open=False)  # plays again after a device change
        self.assertGreater(np.abs(player._pull(48000)).max(), .01)

    def test_welcome_choir_plays_once_on_top(self):
        player = LivePlayer()
        player._use_rate(48000)
        player.welcome(.11, open=False)
        np.testing.assert_allclose(player._pull(240000), welcome_choir(48000, .11), atol=1e-7)  # alone: exactly the choir
        self.assertEqual(np.abs(player._pull(4800)).max(), 0)  # once, then silent

    def test_backend_resumes_after_device_change(self):
        audio = NativeAudio(Mock())
        audio.player, audio.last = Mock(), ('voice', {}, .7, None, False)
        audio._start = Mock()
        self.assertTrue(audio.release())
        audio.player.close.assert_called_once()
        audio.resume(True)
        audio._start.assert_called_once_with('voice', {}, .7, None, False)
        audio.close()

    def test_render_rejects_wrong_shape(self):
        with self.assertRaises(ValueError):
            render_drive(np.zeros((2, 2, 10), np.float32), np.zeros((1, 11)), 48000, 1, SOUND, .7)

    def test_backend_builds_and_refuses(self):
        from experiment.sound_blocks import build
        audio = NativeAudio(Mock())
        voice = build({'top': 'glass'}, 2000)[0]
        audio.command('nativePrepare', {'voices': [voice]})  # builds on its own thread
        np.testing.assert_array_equal(audio._stems(voice), voice_stems(voice))
        with self.assertRaises(ValueError):  # refused before any audio device is opened
            audio.command('nativePlay', {'voice': voice, 'settings': {**SOUND, 'unknown': 1}, 'volume': .7})
        with self.assertRaises(ValueError):
            audio.command('nativePlay', {'voice': {'kind': 'plain', 'plain': {}}, 'settings': SOUND, 'volume': .7})
        with self.assertRaises(ValueError):  # a texture block sounds never use
            audio._stems({**voice, 'stack': {**voice['stack'], 'timbres': [4, 4, 4, 4]}})
        audio.close()

if __name__ == '__main__':
    unittest.main()
