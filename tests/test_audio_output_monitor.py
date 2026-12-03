import sys
import unittest
from types import SimpleNamespace
from unittest.mock import Mock

from backend.audio_output_monitor import AudioOutputMonitor


class AudioOutputMonitorTests(unittest.TestCase):
    def monitor(self):
        controller = SimpleNamespace(audio=Mock(), running=True, soundSweepActive=False,
            audio_error='', changed=Mock(), _update_audio=Mock(), car=object())
        controller._set_audio_error = lambda message: setattr(controller, 'audio_error', message)
        return SimpleNamespace(controller=controller, attempts=0, reopen=Mock())

    def test_recovery_preserves_vehicle_and_restores_sound_inputs(self):
        monitor = self.monitor()
        car = monitor.controller.car
        monitor.controller.audio.stop.side_effect = RuntimeError('Old device removed')
        AudioOutputMonitor.recover(monitor)
        audio = monitor.controller.audio
        audio.refresh_devices.assert_called_once()
        audio.start.assert_called_once()
        monitor.controller._update_audio.assert_called_once()
        self.assertIs(monitor.controller.car, car)
        self.assertEqual(monitor.controller.audio_error, '')

    def test_retries_are_bounded_and_failures_visible(self):
        monitor = self.monitor()
        monitor.controller.audio.start.side_effect = RuntimeError('Output missing')
        for _ in range(3):
            AudioOutputMonitor.recover(monitor)
        self.assertEqual(monitor.attempts, 3)
        self.assertEqual(monitor.reopen.start.call_count, 2)
        self.assertIn('Output missing', monitor.controller.audio_error)

    def test_standby_refresh_does_not_start_playback(self):
        monitor = self.monitor()
        monitor.controller.running = False
        AudioOutputMonitor.recover(monitor)
        monitor.controller.audio.refresh_devices.assert_called_once()
        monitor.controller.audio.start.assert_not_called()

    def test_system_change_schedules_recovery(self):
        monitor = self.monitor()
        monitor.output_signature = lambda: (b'new', 48000, 2)
        monitor.signature = (b'old', 44100, 2)
        monitor.schedule = lambda: AudioOutputMonitor.schedule(monitor)
        monitor.controller.audio.stream.active = True
        AudioOutputMonitor.check(monitor)
        monitor.reopen.start.assert_called_once()  # the health check really recovers (it used to store the new signature first and skip)
        self.assertEqual(monitor.signature, (b'new', 48000, 2))

    def test_default_output_switch_is_seen_without_qt(self):
        from backend.audio_output_monitor import _system_default
        self.assertIsInstance(AudioOutputMonitor.output_signature()[3], (int, type(None)))
        if sys.platform == 'darwin': self.assertIsInstance(_system_default(), int)

    def scheduled(self, signature, active):
        monitor = self.monitor()
        monitor.output_signature = lambda: signature
        monitor.signature = (b'dev', 48000, 2)
        monitor.controller.audio.stream.active = active
        AudioOutputMonitor.schedule(monitor)
        return monitor

    def test_repeated_device_announcement_does_not_restart_audio(self):
        self.scheduled((b'dev', 48000, 2), True).reopen.start.assert_not_called()

    def test_real_output_change_or_dead_stream_restarts_audio(self):
        monitor = self.scheduled((b'other', 44100, 2), True)
        monitor.reopen.start.assert_called_once()
        self.assertEqual(monitor.signature, (b'other', 44100, 2))
        self.scheduled((b'dev', 48000, 2), False).reopen.start.assert_called_once()

    def test_cpp_player_stream_closes_before_refresh_and_resumes(self):
        monitor = self.monitor()
        calls = []
        native = Mock()
        native.release.side_effect = lambda: calls.append('release') or True
        native.resume.side_effect = lambda playing: calls.append(('resume', playing))
        monitor.controller.audio.refresh_devices.side_effect = lambda: calls.append('refresh')
        monitor.native = native
        AudioOutputMonitor.recover(monitor)
        self.assertEqual(calls, ['release', 'refresh', ('resume', True)])  # PortAudio refuses to refresh with a stream open
