/** Welcome choir for the start-up sweep, played by the C++ engine (audio/stem_player.cpp welcome_choir; the Web Audio original is
 * legacy/welcomeSound.ts). Sent on the click itself, not after the vehicle starts. */
export function playWelcome(command: (name: string, payload: Record<string, unknown>) => unknown, volume = .11) {  // .16 heard as a little too loud (2026-11-18)
  void Promise.resolve(command('nativeWelcome', { volume })).catch(() => {})  // a missing chime must not block starting the car
}
