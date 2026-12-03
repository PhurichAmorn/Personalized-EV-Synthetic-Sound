/** Welcome choir for the start-up sweep, played by the C++ engine (audio/stem_player.cpp welcome_choir; the Web Audio original is
 * legacy/welcomeSound.ts). Sent on the click itself, not after the vehicle starts. */
export function playWelcome(command: (name: string, payload: Record<string, unknown>) => unknown, volume = .035) {  // 10 dB below the old .11, heard as too loud through the C++ output (2026-12-03); .16 was louder still
  void Promise.resolve(command('nativeWelcome', { volume })).catch(() => {})  // a missing chime must not block starting the car
}
