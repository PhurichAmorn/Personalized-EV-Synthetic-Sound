# Project architecture and repository map

## Purpose

This guide shows where project responsibilities live and how the desktop, vehicle model, experiment search, and sound engine connect. Read it before moving code across layers or deciding where a new feature belongs. It describes durable ownership boundaries; exact implementation details stay in code.

## Repository ownership

| Path | Responsibility | Read with |
| --- | --- | --- |
| `desktop/` | React/TypeScript interface, Tauri 2 desktop shell, and the sound-loop builder for the source path (the old Web Audio player is in `desktop/src/legacy/`) | `desktop/src/`, `desktop/src-tauri/` |
| `backend/` | Python sidecar, simulator controller, UI command bridge, keyboard/controller input, audio output monitoring | `backend/sidecar.py`, `backend/controller.py`, `backend/bridge.py` |
| `beamng/` | BeamNG protocol mod that sends `EVS1` vehicle telemetry over local UDP; BeamNG stays the physics authority | [BeamNG integration](../integrations/beamng_audio_integration.md) |
| `simulation/` | Vehicle and powertrain state updates from pedal inputs and elapsed time | [Vehicle physics](vehicle_physics.md) |
| `audio/` | Native C++ sound engine, synthesis, presets, validation, PortAudio output, and Python binding | [Sound behavior](sound_behavior.md) |
| `experiment/` | The search session (Best guess, `experiment/best_guess.py`; older searches are in `experiment/legacy/`), the blind test (`experiment/evaluation.py`), building-block sounds and local session records. Source-discovery sessions autosave to untracked `experiment_data/source_history/` and appear in the Sound trace page; trace previews are re-rendered on demand and discarded when the page closes | [Interactive algorithm](interactive_algorithm.md); older searches: [Search history](../research/preference/search_history.md) |
| `tools/` | Offline audio analysis and rendering utilities; not part of normal runtime | [Sound design research](../research/sound/sound_design_research.md) |
| `tests/` | Automated checks for backend, simulation, audio, and UI-facing bridge behavior | Relevant source module |
| `docs/` | Durable behavior/design guidance, research findings, and the BeamNG integration guide | [Documentation guide](../README.md) |
| `experiment_data/` | Local participant and search records; gitignored | Never overwrite or publish as source material |

The root [README](../../README.md) covers setup, dependencies, and launching. `./launch.sh` (macOS) or `launch_windows.cmd` (Windows) starts the development app; `cd desktop && npm run dev` runs Vite only.

## Runtime data flow

```text
React UI
  ↕ Tauri commands/events
Rust desktop shell
  ↕ newline-delimited JSON over standard input/output
Python backend.sidecar
  ├─ SimulatorController → VehicleModel (Simulator source)
  │    or EVS1 UDP on 127.0.0.1:4445 ← BeamNG mod (BeamNG source)
  ├─ Best guess session → sound pairs, final sound and blind test
  │    → local session records (experiment_data/source_history/)
  └─ Pybind11 binding → native C++ SoundEngine → PortAudio (baseline, not normally heard)

React UI (same window)
  └─ sends each building-block sound's loops (built in the page) to the backend

Python backend.sidecar (same process as above)
  └─ C++ stem player (audio/stem_player.cpp) → output device, driven by the live vehicle state
     (Personalize sessions, the driver's own or the standard sound on Rising / Evolving, Sound Lab); native engine muted meanwhile
```

The UI sends commands and displays snapshots. The Python controller owns live application state and passes pedal inputs to the vehicle model. The Best guess session chooses building-block sounds but does not alter vehicle physics. The backend's C++ stem player plays those sounds using the vehicle state the controller owns. The controller also sends vehicle state and the active native profile to the C++ baseline engine. Only one path sounds at a time: `desktop/src/SoundEditor.tsx` decides, and the `sourceAudition` command mutes the native engine while the stem player plays. Sound output does not feed back into simulated torque or acceleration. At startup the user picks Simulator (dashboard window) or BeamNG (overlay window); the overlay switches the controller to the BeamNG source, and does not switch back to the simulator if telemetry stops. Instead, the sound fades out until data returns (see [BeamNG limits](../integrations/beamng_audio_integration.md#limits)).

## Change boundaries

- Change `simulation/` when vehicle motion, braking, battery limits, or pedal behavior changes. Keep its intended behavior in [Vehicle physics](vehicle_physics.md).
- Change `audio/` when synthesis or sound-to-state mapping changes. Keep the existing method's behavior contract in [Sound behavior](sound_behavior.md); keep design goals and open questions for the browser sound path in [Source-first sound approach](../design/source_first_sound_approach.md).
- Change `experiment/` when candidate generation, comparison feedback, or preference policy changes. Keep the search goal and current policy in [Interactive algorithm](interactive_algorithm.md).
- Change `desktop/` or `backend/` when the interface, transport, or command flow changes. Update this guide only when ownership or data flow changes in a lasting way.

Do not move responsibilities between layers just to avoid a small interface change. Keep UI presentation, vehicle physics, audio rendering, and search policy independently understandable and recordable.
