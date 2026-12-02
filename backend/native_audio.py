"""C++ sound path for the page: the page sends a building-block sound's voice settings; the backend builds its loops in C++
(audio/stem_voice.cpp, on a background thread) and plays them (audio/stem_player.cpp) with the vehicle state it owns, or with a
fixed drive the page sends (Sound Lab sweep, Sound trace replay)."""
import json
import math
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor

import numpy as np

from audio import LivePlayer, voice_stems

KEEP = 8  # sounds kept (about 6 MB each): a session's pair and the driver's own sound switch without building again
SETTINGS = {'evolving': bool, 'travel': float, 'resonance_db': float, 'reverb': float, 'size': float, 'tone': float, 'follow': float,
            'peak_hz': float, 'root_hz': float, 'gain': float, 'stage': list, 'trend': list}


def _number(value):
    if value is None:
        return math.nan
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError('Invalid native audio value')
    return float(value)


def _settings(payload):
    settings = payload.get('settings')
    if not isinstance(settings, dict) or any(key not in SETTINGS for key in settings):
        raise ValueError('Invalid native audio settings')
    for key, value in settings.items():
        if value is None and key in ('stage', 'trend'):
            continue
        if SETTINGS[key] is list:
            if not isinstance(value, list) or len(value) != (4 if key == 'stage' else 9):
                raise ValueError(f'Invalid native audio {key}')
            for v in value: _number(v)
        elif SETTINGS[key] is bool:
            if not isinstance(value, bool): raise ValueError(f'Invalid native audio {key}')
        else:
            _number(value)
    return settings


def _volume(payload):
    volume = _number(payload.get('volume'))
    if not 0 <= volume <= 1:
        raise ValueError('Invalid native audio volume')
    return volume


class NativeAudio:
    def __init__(self, controller):
        self.controller = controller
        self.stems = OrderedDict()  # voice JSON -> Future of its loops
        self.builder = ThreadPoolExecutor(1, thread_name_prefix='voice')  # the C++ build releases the GIL: the app keeps running
        self.player = None
        self.timer = None

    def _build(self, voice):
        """Future of the voice's loops, started now unless already built or building."""
        if not isinstance(voice, dict) or voice.get('kind') != 'stack':
            raise ValueError('Only building-block sounds play in C++')
        key = json.dumps(voice, sort_keys=True, separators=(',', ':'))
        if len(key) > 20000:
            raise ValueError('Invalid native audio voice')
        if key in self.stems:
            self.stems.move_to_end(key)
        else:
            self.stems[key] = self.builder.submit(voice_stems, voice)
            while len(self.stems) > KEEP:
                self.stems.popitem(last=False)
        return key, self.stems[key]

    def _stems(self, voice):
        key, future = self._build(voice)
        try:
            return future.result()
        except (ValueError, TypeError, RuntimeError) as exc:
            self.stems.pop(key, None)
            raise ValueError(f'Could not build the sound: {exc}') from exc

    def command(self, name, payload):
        if name == 'nativePrepare':
            voices = payload.get('voices')
            if not isinstance(voices, list) or len(voices) > KEEP:
                raise ValueError('Invalid native audio voices')
            for voice in voices: self._build(voice)
            return {}
        if name == 'nativePlay':
            return self._play(payload)
        if name == 'nativeStop':
            if self.player is not None: self.player.stop()
            return {}
        raise ValueError('Unknown native audio command')

    @staticmethod
    def _drive(rows):
        if not isinstance(rows, list) or not 0 < len(rows) <= 2000 or any(not isinstance(row, list) or len(row) != 11 for row in rows):
            raise ValueError('Invalid native audio drive')
        return np.array([[_number(v) for v in row] for row in rows], dtype=np.float64)

    def _play(self, payload):
        settings, volume = _settings(payload), _volume(payload)
        stems = self._stems(payload.get('voice'))
        if self.player is None:
            self.player = LivePlayer()
        self.pump()  # the sound's first step uses the current vehicle state
        try:
            # A fixed drive (Sound Lab's sweep) when the page sends one; else the live vehicle state from pump().
            drive = None if payload.get('drive') is None else self._drive(payload.get('drive'))
            self.player.play(stems, settings, volume, drive=drive, loop=payload.get('loop') is True)
        except RuntimeError as exc:
            raise ValueError(f'C++ audio output failed: {exc}') from exc
        if self.timer is None:
            from PySide6.QtCore import QTimer
            self.timer = QTimer()
            self.timer.setInterval(20)  # the player steps every 50 ms of audio time with the latest state
            self.timer.timeout.connect(self.pump)
        self.timer.start()
        return {'sampleRate': self.player.sample_rate}

    def pump(self):
        """Latest vehicle state to the player (the same values the page's liveDrivingInput reads from the snapshot)."""
        if self.player is None:
            return
        c = self.controller
        beamng = c.sourceMode == 'BeamNG'
        load = c._signed_motor_load()
        self.player.set_input(bool(c.running and (not beamng or c.beamngConnected)), bool(c.sound_starting), float(c.speed),
                              float(c.throttleInput), float(c.brakeInput), load if isinstance(load, (int, float)) else None,
                              float(c.rpm), float(c.maxRpm), float(c.power),
                              float(c.beamng_acceleration if beamng else c.car.acceleration_m_s2), float(c.kmhPerOctave))

    def close(self):
        if self.timer is not None:
            self.timer.stop()
        self.player = None  # stops the output stream
        self.builder.shutdown(wait=False, cancel_futures=True)
