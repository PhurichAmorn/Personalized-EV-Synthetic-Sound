# Sound behavior: native procedural method and source path

## Purpose and design contract

This document defines the project's original procedural oscillator method, kept as the baseline and comparison method, and briefly the browser source path that personalization uses (last sections). Its intended outcome is a continuous, vehicle-responsive sound with clear, smooth changes in pitch, tonal colour, drive presence, and regeneration. Avoid strong oscillation, unstable level, or effects that obscure the relationship to vehicle state.

This is a durable behavior guide, not a feature log. Small implementation or parameter edits do not require a documentation change. Update it when the method, sound-to-state contract, or intended listening outcome changes materially. Source code remains authoritative for exact DSP values.

## Native procedural method

The driving sound is generated procedurally by the native C++17 engine in `audio/`. Python does not synthesize a fallback sound: `audio/__init__.py` loads the required pybind11 extension, and `backend/controller.py` passes simulator state and the active profile to `SoundEngine.set_driving_parameters(...)`. The engine renders through its native audio callback. Public presets/search profiles do not use BMW, Kia, or other manufacturer recordings. They use the electric oscillator or engine-order synthesis paths. The granular player used by the [browser source path](#browser-source-path) is separate. A legacy native grain branch remains for older or partial-blend profiles; its buffer is generated internally from synthetic tones.

The sound is built from continuous oscillator layers:

- **Electric tone:** a speed-linked fundamental with related lower and upper partials, smoothed pitch, filtered colour, and configurable harmonic richness.
- **Engine-order tone:** an optional harmonic-order synthesizer. The Sport **ICE Inspired** recipe uses a virtual RPM curve and an order-based pulse texture; it is synthetic and does not simulate real cylinders or use an engine recording.
- **Deep layers:** a speed-linked traction tone and a sustained chordal/orchestral-style oscillator layer. The current Deep baseline has no repeating phrase cycle.
- **Transient and response shaping:** smooth drive and regeneration envelopes, pedal-linked presence, acceleration emphasis, and bounded startup cue.

Oscillator phase is kept continuous across profile changes. Profile values and control targets are smoothed; a limiter-shaped output mix constrains peaks. The renderer is mono duplicated to output channels. It is a research sound design, not an OEM reproduction or validated cabin calibration.

## Vehicle inputs and sound mapping

The controller sends vehicle speed, accelerator position, signed motor load, longitudinal acceleration, operating state, active sound profile, and playback volume.

| Input | Role in sound |
| --- | --- |
| Speed | Drives a bounded, saturating speed progression. This changes electric pitch and Deep traction register; the order recipe derives virtual RPM from the same speed progression. |
| Accelerator | Represents driver intent. A smoothed, gamma-shaped pedal signal affects propulsion presence and harmonic colour. For ICE Inspired it also adds a bounded virtual-RPM rise, strongest at low speed. |
| Signed motor load | Positive load drives propulsion level. Negative load drives a separate, quieter regeneration layer. A brake request alone does not create regenerative sound. |
| Longitudinal acceleration | Positive acceleration adds smoothed presence and harmonic emphasis. It does not replace motor load. |
| Operating state | `off` mutes; `starting` plays a short startup cue; `ready` enables driving response. |
| Playback volume | Separate smoothed output multiplier; not a sound-profile parameter. |

Pedal request and delivered motor load stay separate: pedal means intent; signed load reflects what the simulator delivered after vehicle limits. Sound processing does not feed back into vehicle physics. See [Vehicle physics](vehicle_physics.md) for the simulator mapping.

## Native themes and recipes

The native engine has three main themes: **Comfort**, **Sport**, and **Deep**. Each has two recipes. They remain in the code as the baseline, but the current app screens have no controls for choosing them. The dashboard offers Rising and Evolving, which use the [browser source path](#browser-source-path).

| Theme | Recipes | Main distinction |
| --- | --- | --- |
| Comfort | Clean Electric; Warm Motor | Restrained or warmer, fuller electric tone with gentle response. |
| Sport | Electric Sport; ICE Inspired | Faster, brighter electric response or synthetic engine-order character with throttle-linked virtual RPM. |
| Deep | Traction Glide; Orchestral Rise | Low speed-linked traction foundation or a stronger sustained chordal layer with a quicker pitch rise. |

Current personalization sessions do not use these recipes. Older native-search records keep their saved sound profiles.

## Browser source path

The native engine above is the baseline. The app's second sound path, the source path, plays building-block sounds. Since 2026-12-02 it
plays through the C++ stem player (`audio/stem_player.cpp`, run by `backend/native_audio.py`): the page builds a sound's loops,
uploads them once, and the backend plays them to the output device with the vehicle state it owns, stepping every 50 ms on the audio
clock. Before that it played in the React window with Web Audio, which is what P01-P04 heard; that player is kept in
`desktop/src/legacy/` (`webAudioPlayer.ts`, and `SteadySource.tsx` for the old stock standard sound) and the app cannot start it.
`tests/test_stem_player.py` checks the C++ port against the JavaScript player and drive mapping. Measured against Web Audio renders,
Rising matches; Evolving runs about 0.5-0.7 dB quieter with moment-to-moment differences up to about 3 dB, partly from how browsers
update block-rate parameters. Older-search sounds that used chorus, vibrato or tremolo need the legacy player and do not play.
Only one path sounds at a time: `desktop/src/SoundEditor.tsx` holds the rule, and the `sourceAudition` bridge command mutes the
native engine while the source path plays. The source path plays:

- **Personalize sound sessions:** each candidate is built from building blocks (`experiment/sound_blocks.py`, voice
  `desktop/src/stackVoice.ts` via `mapVoice.ts`) and played while driving. See [Interactive algorithm](interactive_algorithm.md).
- **Rising / Evolving on the dashboard and BeamNG overlay:** the standard sound when the app starts (the Sound Lab's default block
  sound; before 2026-12-02 an older stock source). The driver's own sound plays after
  they finish a session and get a final sound, or select a saved sound, in the current app run. Saved sounds stay available after a
  restart, but the app returns to the standard sound.
- **Sound Lab:** a block builder for listening to any block combination with a simulated drive, and a count of how many sounds a
  session can reach.

Five-second stereo stems loop through a granular player (`desktop/public/audio/granular-processor.mjs`, ported to C++). Each new
grain's position is adjusted to line up with the previous grain and reduce discontinuities; the positions are not random.
`desktop/src/drivingSoundMapping.ts` (ported in `stem_player.cpp`) turns vehicle state (pedals, signed motor load, speed, RPM, acceleration) into playback targets.
Session sounds use these to control pitch, level, layer balance and brightness. Their brightness follows pedal and drive load, while layer
balance also follows speed. The standard sound also gets brighter with acceleration. Rising climbs with speed. Evolving also crossfades
two voices an octave apart; they move up as speed rises and back down as it falls, at a pace set for the selected car.
Sound starts only with motion or pedal, and regeneration leaves only a quiet trace. Code is
authoritative for the exact curves and smoothing times. Real-time performance and listening quality are judged in drives, not
qualified by tests.

### Offline signal checking

`audio.signal_checks.check_signal` evaluates normalized mono/stereo source or rendered audio without a learned model. Policy `continuous-ev-v1` returns pass, review or reject, individual findings, measurements and thresholds. Rejection covers invalid/overloaded samples, estimated inter-sample overload, full-scale flat tops, silent source loops, missing explicitly expected audio, and strong source-loop value/slope discontinuities. Suspected isolated impulses, short internal dropouts, scaled flat-topped distortion and persistent high-band energy/prominent upper tones request review. These diagnostics do not infer pleasantness, certify listening comfort or establish aliasing from output alone. Thresholds are engineering starting points, not universally validated perceptual boundaries.

Only explicitly looping sources receive a wrap-boundary check. Rendered launch/idle/stop silence is allowed; an optional sample-aligned boolean intent mask suppresses intentional gaps and enables missing-expected-audio checks. Stereo channel power is retained to avoid hiding faults through mono cancellation. Checks return reports without mutating or repairing audio.

Run `.venv/bin/python -m tools.check_signals input.wav --output artifacts/signal-report.json`; add `--loop` only for a repeating source. `--repeats 3` measures check time independently of file reading. Costs for synthesis and mapped rendering are separate from diagnostic time.

## Runtime and maintenance

`audio/engine.cpp`, `audio/dsp.cpp`, `audio/order.cpp`, and `audio/config.cpp` implement the native engine, synthesis layers, order synthesizer, and profiles. `audio/bindings.cpp` exposes the engine to Python. `./launch.sh` builds the required extension before starting the Tauri app. If native loading or audio output fails, the app reports that failure; no Python fallback renderer exists.

For research findings, OEM design references, and analyzed clip trends, see [Sound design research](../research/sound/sound_design_research.md). The browser path's design goals and open questions are in [Source-first sound approach](../design/source_first_sound_approach.md). For interactive candidate groups and search policy, see [Interactive algorithm](interactive_algorithm.md).
