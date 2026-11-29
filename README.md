# EV Sound Lab: Personalized EV Driving Sound through Interactive Preference Learning

EV Sound Lab is a desktop research prototype for personalizing procedural electric-vehicle sounds through interactive preference learning. Users compare sound pairs and provide preferences to guide the search. The current search (Best guess) fits a Bayesian Bradley-Terry model to the answers and plays its best guess against a Thompson-sampled challenger; other pair-choice methods and the paper's interactive genetic algorithm were compared against it on simulated listeners (see docs/research/benchmark_guess_results.md). A simplified vehicle simulator is included as an optional interaction context.

**Research group:** Makoto Fukumoto Lab, FIT

## Stack

| Layer | Tech |
| --- | --- |
| Desktop shell | Tauri 2 + Rust — `desktop/src-tauri/` |
| Frontend | React 19 + TypeScript + Vite — `desktop/src/` |
| Simulator and experiment backend | Python 3.12 + PySide6 — `simulation/`, `experiment/`, `backend/` |
| Audio engine | C++17 + pybind11 — `audio/` |
| Audio output | PortAudio + sounddevice |
| Controller input | pygame + SDL |
| Numerical/audio utilities | NumPy + SciPy |
| Native build and tests | CMake |

A desktop audio output device is required to listen. A game controller is optional; keyboard controls are available.

## Repository layout

```text
├── audio/                  # C++ synthesis engine and Python bindings
├── beamng/                 # BeamNG telemetry protocol mod
├── backend/                # Python simulator sidecar and input/audio services
├── desktop/                # React frontend and Tauri/Rust shell
├── docs/                   # Project guides, sound-design research, and proposals
├── experiment/             # Preference search and session management
├── simulation/             # Vehicle and powertrain model
├── tests/                  # Python and native engine tests
├── tools/                  # Development utilities
├── launch.sh               # Environment setup and desktop development launcher
└── requirements.txt        # Python dependencies
```

## Getting started

### Requirements

Python 3.12, Node.js/npm, Rust, and a C++17 compiler. On macOS, install Xcode Command Line Tools if a compiler is not available.

### Setup

```sh
git clone https://github.com/PhurichAmorn/Personalized-EV-Synthetic-Sound.git ev-sound-lab
cd ev-sound-lab
python3.12 -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python setup.py build_ext --inplace
cd desktop
npm ci
npm run tauri dev
```

This starts the Tauri window, Vite frontend, and Python simulator sidecar. After setup, `./launch.sh` from the repository root checks the environment and starts the app. `cd desktop && npm run dev` starts Vite only; it does not start the Tauri shell or simulator sidecar. The launcher requires the native audio extension to build successfully and stops with an error if compilation fails.

At launch, a chooser opens either **Simulator** (full dashboard with the built-in vehicle model) or **BeamNG** (a small always-on-top overlay driven by the BeamNG telemetry mod). See the [BeamNG integration guide](docs/integrations/beamng_audio_integration.md) for mod setup.

## License

MIT. See [LICENSE](LICENSE).

## Documentation

See the [documentation guide](docs/README.md) for repository architecture, vehicle physics, interactive search, both sound-generation approaches, research findings, and integration proposals.

## Windows quick start

Run `launch_windows.cmd` from the repo folder (needs Node LTS, Rust via rustup, Python 3.12 and Visual Studio Build Tools; no admin rights for the first three). It stops leftover processes (the usual cause of `EBUSY`), installs only what changed, builds the native audio module when its sources changed, and starts the app. Use `launch_windows.cmd -Clean` for a full reset of `node_modules` and the native build, and `-Pull` to run `git pull` first.
