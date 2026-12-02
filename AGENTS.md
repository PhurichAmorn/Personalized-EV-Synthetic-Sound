# Project instructions

## Purpose and scope

EV Sound Lab is an internal desktop research prototype for exploring personalized, vehicle-responsive EV cabin sound through interactive preference learning. The simplified vehicle is an experimental context; it is not a validated vehicle model or production calibration. OEM sound references inform original sound design, not claims of exact reproduction.

For user setup and launch instructions, see [README.md](README.md).

## Project map

Read [the project architecture guide](docs/system/project_architecture.md) for repository ownership and runtime data flow. Main layers:

- `desktop/`: Tauri shell and React interface.
- `backend/`: Python sidecar, controller, command bridge, gamepad, and audio monitoring.
- `simulation/`: vehicle and powertrain model.
- `audio/`: native C++ sound engine and Python binding.
- `experiment/`: interactive candidate search and local session records.
- `beamng/`: BeamNG telemetry protocol mod (sends vehicle state to the app over local UDP).
- `tools/`: offline rendering and analysis.
- `tests/`: automated checks.

## Reading the repo

Start from the layer the task touches. Open these only when the task needs them: `tools/` (one-off render and analysis scripts), `docs/research/` (long evidence notes), `artifacts/` (generated output), and the older searches in `experiment/legacy/`, `desktop/src/legacy/`, and `tests/legacy/` (Building blocks, its variants, the sound-map and native-profile searches, and the Web Audio player P01-P04 heard; kept for the benchmarks and as baselines; the app cannot start them). The app's search is `experiment/best_guess.py`.

## Project documents

[Documentation guide](docs/README.md) explains each document's purpose and when to read it.

- [Vehicle physics](docs/system/vehicle_physics.md): intended vehicle and pedal behavior.
- [Interactive algorithm](docs/system/interactive_algorithm.md): the current Best guess session, blind test, saved data and limits. Older searches are in [search history](docs/research/preference/search_history.md).
- [Sound behavior](docs/system/sound_behavior.md): native procedural oscillator method (baseline themes) and the source path (C++ stem player; the old Web Audio player is legacy).
- [Source-first sound approach](docs/design/source_first_sound_approach.md): the second method; Personalize sessions and the Rising / Evolving buttons play it through the C++ stem player.
- [Research guide](docs/research/README.md): topic, status and main takeaway of each research document.
- [Research notes](docs/research/sound/sound_design_research.md) and [interactive search research](docs/research/preference/interactive_search_research.md): evidence and limits behind design choices.
- [Best guess results](docs/research/benchmarks/best_guess/benchmark_guess_results.md): the current session against Building blocks on simulated listeners (`tools/benchmark_blocks.py`; GitHub Actions workflow `benchmark.yml`). The older [block-session benchmark](docs/research/benchmarks/archive/building_blocks/benchmark_blocks_results.md) is out of date.
- [BeamNG integration](docs/integrations/beamng_audio_integration.md): telemetry mod, UDP receiver, and always-on-top overlay are implemented. Sound plays through the desktop app, not through BeamNG. Use only the eSBR300 for study sessions.

## How to use documentation

These documents are durable project goals, behavior contracts, architecture boundaries, and research summaries—not a changelog. Read the relevant guide before changing its code layer. Keep intended outcome distinct from implementation status; label proposals as not implemented. Research claims should identify their source and limits; separate published findings from project interpretation.

Do not update docs for every feature, UI, or parameter edit. Update a guide when project intent, a stable behavior contract, a layer boundary, a significant research conclusion, or method status changes. Source code is authoritative for exact implementation values. Keep temporary experiments in their own analysis or session record rather than adding them to stable guides.

## Working rules

- Preserve existing simulation, audio, UI, and experiment behavior unless the request explicitly changes it.
- Keep changes within the requested layer; do not alter vehicle physics while changing sound, or sound generation while changing UI.
- Preserve phase continuity, smoothing, audio headroom, and experiment-record integrity when touching audio or search code.
- `experiment_data/` contains local participant/session data and must remain untracked. Do not expose or overwrite it during code changes.
- Do not describe procedural sounds or vehicle presets as exact manufacturer reproductions or validated calibrations.
- Preserve the native procedural sound method as a baseline next to the source path.
- Use the existing project environment. `./launch.sh` prepares dependencies and runs Tauri in development mode. Automated checks: `.venv/bin/python -m unittest discover -s tests -v`, `cd desktop && npm test`, and `cd desktop && npm run build`.
- For Tauri changes, use `cd desktop && npm run tauri dev` while editing. Release packaging is deferred for this research prototype.
- If C++ audio code changed, rebuild its Python binding with `.venv/bin/python setup.py build_ext --inplace` before checking the Tauri app. Report any build or launch failure instead of claiming the app is updated.
