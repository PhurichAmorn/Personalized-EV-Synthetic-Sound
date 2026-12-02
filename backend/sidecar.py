"""Local simulator process. Standard output carries protocol messages only."""

import os
import socket
import sys
import threading
import time
import traceback

from PySide6.QtCore import QCoreApplication, QObject, QSocketNotifier, Qt, QTimer, Signal

from backend.bridge import DesktopBridge
from backend.protocol import decode_command, encode_message
from backend.audio_output_monitor import AudioOutputMonitor
from backend.controller import SimulatorController
from backend.gamepad_input import GamepadInput
from backend.beamng_telemetry import decode_ev_sound_packet


# Longest gap between state messages while nothing changes (page treats live input as stale after 750 ms).
STATE_HEARTBEAT_SECONDS = 0.25


class StdinPump(QObject):
    """Windows: QSocketNotifier cannot watch a pipe, so a thread reads stdin and queues chunks to the Qt thread."""
    received = Signal(bytes)

    def __init__(self, handler, parent):
        super().__init__(parent)
        self.received.connect(handler, Qt.ConnectionType.QueuedConnection)
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self):
        while True:
            try:
                chunk = os.read(0, 65536)
            except OSError:
                chunk = b''
            self.received.emit(chunk)
            if not chunk:
                return


class Sidecar:
    def __init__(self, app):
        self.app = app
        self.controller = SimulatorController(app)
        self.bridge = DesktopBridge(self.controller)
        self.gamepad = GamepadInput(app)
        self.controller.gamepad = self.gamepad
        self.gamepad.devicesChanged.connect(self.controller.controllerDevicesChanged)
        self.gamepad.batteryChanged.connect(self.controller.controllerBatteryChanged)
        self.gamepad.stateChanged.connect(self.controller.setGamepadState)
        self.gamepad.navigation.connect(lambda action: self.send({'event': 'navigate', 'data': action}))
        self.audio_monitor = AudioOutputMonitor(self.controller, app)
        self.audio_monitor.native = self.bridge.native_audio
        self.buffer = bytearray()
        self.last_publish = self.last_check = 0.0
        self.last_message = None
        self.dirty = True
        c = self.controller
        for signal in (c.changed, c.vehicleChanged, c.sessionChanged, c.soundThemeChanged, c.audioErrorChanged,
                       c.controllerChanged, c.controllerDevicesChanged, c.controllerBatteryChanged, c.inputChanged):
            signal.connect(self.mark_dirty)
        self.beamng_seen = False
        self.beamng_last_error = ''
        if os.environ.get('EV_SOUND_STALL_TRACE'):
            threading.Thread(target=self.watch_stalls, args=(threading.get_ident(),), daemon=True).start()
        if sys.platform == 'win32':
            self.input = StdinPump(self.handle_input, app)
        else:
            self.input = QSocketNotifier(0, QSocketNotifier.Type.Read, app)
            self.input.activated.connect(self.read_input)
        self.telemetry_socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.telemetry_notifier = None
        try:
            self.telemetry_socket.setblocking(False)
            self.telemetry_socket.bind(('127.0.0.1', 4445))
            self.telemetry_notifier = QSocketNotifier(self.telemetry_socket.fileno(), QSocketNotifier.Type.Read, app)
            self.telemetry_notifier.activated.connect(self.read_telemetry)
        except OSError as exc:
            self.telemetry_socket.close()
            self.telemetry_socket = None
            self.controller.set_beamng_error(f'BeamNG telemetry unavailable: {exc}')
            sys.stderr.write(f'[beamng] cannot listen on 127.0.0.1:4445: {exc}\n')
        self.display = QTimer(app)
        self.display.setInterval(33)
        self.display.timeout.connect(self.publish_state)
        self.display.start()
        self.startup = QTimer(app)
        self.startup.setSingleShot(True)
        self.startup.timeout.connect(lambda: self.controller.setSoundStarting(False))
        app.aboutToQuit.connect(self.close)
        self.send({'event': 'hello', 'data': {'version': 1}})
        self.publish_state()

    @staticmethod
    def send(message):
        sys.stdout.write(encode_message(message))
        sys.stdout.flush()

    def watch_stalls(self, main_id):
        """Debug (EV_SOUND_STALL_TRACE=1): when no state was sent for 120 ms, print what each thread is doing."""
        reported = 0.0
        while True:
            time.sleep(0.02)
            last = self.last_check
            if last and time.monotonic() - last > 0.12 and last != reported:
                reported = last
                lines = [f'[trace] state stalled {(time.monotonic() - last) * 1000:.0f} ms; thread stacks:']
                for ident, frame in sys._current_frames().items():
                    name = 'MAIN' if ident == main_id else next((t.name for t in threading.enumerate() if t.ident == ident), str(ident))
                    if ident != threading.get_ident():
                        lines.append(f'--- {name}')
                        lines.extend(line.rstrip() for line in traceback.format_stack(frame)[-6:])
                sys.stderr.write('\n'.join(lines) + '\n')

    def mark_dirty(self):
        self.dirty = True

    def publish_state(self):
        # Stall log (stderr, shown in the dev terminal): a gap here means the backend, not the page, froze.
        start = time.monotonic()
        if self.last_check and start - self.last_check > 0.15:
            sys.stderr.write(f'[stall] state timer late by {(start - self.last_check) * 1000:.0f} ms\n')
        self.last_check = start
        c = self.controller
        due = start - self.last_publish >= STATE_HEARTBEAT_SECONDS
        # Idle (car off, no signal or command since the last state): build the snapshot 4x/s instead of 30x/s.
        if not (due or self.dirty or c.running or c.soundSweepActive or c._beamng_fresh() or any(c.controller_pedals())):
            return
        self.dirty = False
        message = encode_message({'event': 'state', 'data': self.bridge.snapshot()})
        # Identical state (e.g. car on but parked) is not re-sent, so the page does not re-render for nothing.
        # The heartbeat still sends it, keeping the page's 750 ms live-input staleness check satisfied.
        if message == self.last_message and not due:
            return
        self.last_message = message
        sys.stdout.write(message)
        sys.stdout.flush()
        self.last_publish = time.monotonic()
        if self.last_publish - start > 0.03:
            sys.stderr.write(f'[slow] building+sending state took {(self.last_publish - start) * 1000:.0f} ms\n')

    def read_telemetry(self, _fd=None):
        while self.telemetry_socket is not None:
            try:
                packet, address = self.telemetry_socket.recvfrom(2048)
            except BlockingIOError:
                return
            except OSError as exc:
                self.controller.set_beamng_error(f'BeamNG telemetry receive failed: {exc}')
                return
            if address[0] not in ('127.0.0.1', '::1'):
                sys.stderr.write(f'[beamng] ignored packet from non-local address {address[0]}\n')
                continue
            try:
                self.controller.receive_beamng_telemetry(decode_ev_sound_packet(packet))
                if not self.beamng_seen:
                    self.beamng_seen = True
                    sys.stderr.write(f'[beamng] first valid packet from {address[0]}:{address[1]} ({len(packet)} bytes)\n')
            except ValueError as exc:
                self.controller.set_beamng_error(f'Invalid BeamNG telemetry: {exc}')
                if str(exc) != self.beamng_last_error:
                    self.beamng_last_error = str(exc)
                    sys.stderr.write(f'[beamng] rejected packet ({len(packet)} bytes): {exc}\n')

    def read_input(self, _fd=None):
        self.handle_input(os.read(0, 65536))

    def handle_input(self, chunk):
        if not chunk:
            self.app.quit()
            return
        self.buffer.extend(chunk)
        if len(self.buffer) > 65536 and b'\n' not in self.buffer:
            self.buffer.clear()
            self.send({'event': 'error', 'data': 'Command too large'})
            return
        while b'\n' in self.buffer:
            line, _, rest = self.buffer.partition(b'\n')
            self.buffer = bytearray(rest)
            ident = None
            try:
                ident, command, payload = decode_command(line)
                if command == 'quit':
                    result = {}
                    self.send({'id': ident, 'result': result})
                    self.app.quit()
                    return
                was_running = self.controller.running
                result = self.bridge.snapshot() if command == 'snapshot' else self.bridge.command(command, payload)
                if self.controller.running and not was_running:
                    self.controller.setSoundStarting(True)
                    self.startup.start(1550)
                    if command in ('toggle','vehicleStart'):
                        result = self.bridge.snapshot()
                elif not self.controller.running and was_running:
                    self.startup.stop()
                elif command in ('toggle', 'vehicleStart'):
                    result = self.bridge.snapshot()
                self.send({'id': ident, 'result': result})
                self.dirty = True  # publish the command's effect on the next 33 ms tick
            except (ValueError, TypeError) as exc:
                self.send({'id': ident, 'error': str(exc)} if ident is not None else
                          {'event': 'error', 'data': str(exc)})
            except Exception as exc:
                self.send({'id': ident, 'error': str(exc)} if ident is not None else
                          {'event': 'error', 'data': str(exc)})

    def close(self):
        self.bridge.history.clear()
        self.bridge.native_audio.close()
        for search in self.bridge.searches.values(): search.close()
        if isinstance(self.input, QSocketNotifier):
            self.input.setEnabled(False)
        self.display.stop()
        if self.telemetry_notifier is not None:
            self.telemetry_notifier.setEnabled(False)
        if self.telemetry_socket is not None:
            self.telemetry_socket.close()
        self.startup.stop()
        self.audio_monitor.close()
        self.gamepad.close()
        self.controller.search.close()
        self.controller.shutdown()


def main():
    app = QCoreApplication(sys.argv)
    Sidecar(app)
    return app.exec()


if __name__ == '__main__':
    sys.exit(main())
