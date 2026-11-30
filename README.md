# EV Sound Lab: Personalized EV Driving Sound through Interactive Preference Learning

EV Sound Lab is a desktop research prototype for personalizing procedural electric-vehicle sounds through interactive preference learning. Users compare sound pairs and provide preferences to guide the search. The current search (Best guess) fits a Bayesian Bradley-Terry model to the answers and plays its best guess against a Thompson-sampled challenger; other pair-choice methods and the paper's interactive genetic algorithm were compared against it on simulated listeners (see docs/research/benchmarks/best_guess/benchmark_guess_results.md). A simplified vehicle simulator is included as an optional interaction context.

**Research group:** Makoto Fukumoto Lab, FIT

## Getting started

### Prerequisites

- Git
- Python 3.12
- Node.js 22 LTS (22.12 or later)
- Rust
- A C++17 compiler: Visual Studio Build Tools with the C++ workload on Windows, or Xcode Command Line Tools on macOS

You also need an audio output device. A game controller is optional.

### Setup

1. **Download the project.**

   ```sh
   git clone https://github.com/PhurichAmorn/Personalized-EV-Synthetic-Sound.git
   cd Personalized-EV-Synthetic-Sound
   ```

2. **Start the app.** The launcher installs the project's dependencies, builds the audio module and opens the app. The first start takes several minutes.

   Windows:

   ```powershell
   .\launch_windows.cmd
   ```

   macOS:

   ```sh
   ./launch.sh
   ```

3. **Choose what to drive with.** If asked, choose a language. Then choose:
   - **Simulator** for the full dashboard and built-in vehicle. Drive with W/S or a controller.
   - **BeamNG** (Windows) for a small overlay on top of the game. Follow [Use with BeamNG](#use-with-beamng) first.

### Troubleshooting

| Problem | What to do |
| --- | --- |
| A required tool is not found | Install the missing prerequisite, open a new terminal and start the app again. |
| The `.venv` uses the wrong Python version (macOS) | Delete the project's `.venv` folder, then run `./launch.sh` again. The Windows launcher recreates it for you. |
| The audio module does not build | Check that the C++ compiler is installed, then look for the first line containing `error`. |
| `EBUSY` or locked files (Windows) | Close other programs using the project folder, then run `.\launch_windows.cmd` again. It also stops leftover app processes. |
| Windows setup still fails | Run `.\launch_windows.cmd -Clean` to reinstall the frontend packages and rebuild the audio module. |

## Use with BeamNG

You can drive in BeamNG.drive while EV Sound Lab plays the sound and shows a small overlay on top of the game. A telemetry mod sends the vehicle's speed, pedals and motor data to the app.

You need BeamNG.drive 0.32 or later on the **same computer** as EV Sound Lab. Get the app running first, then follow the **[BeamNG setup tutorial](beamng/evsound_telemetry/README.md)**.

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

## Repository layout

```text
├── audio/                  # C++ synthesis engine and Python bindings
├── beamng/                 # BeamNG telemetry protocol mod
├── backend/                # Python simulator sidecar and input/audio services
├── desktop/                # React frontend and Tauri/Rust shell
├── docs/                   # Project guides, research, and BeamNG integration
├── experiment/             # Preference search and session management
├── simulation/             # Vehicle and powertrain model
├── tests/                  # Python and native engine tests
├── tools/                  # Development utilities
├── launch.sh               # macOS setup and app launcher
├── launch_windows.cmd      # Windows setup and app launcher
└── requirements.txt        # Python dependencies
```

## Documentation

See the [documentation guide](docs/README.md) for repository architecture, vehicle physics, interactive search, both sound-generation approaches, research findings, and BeamNG integration.

## License

MIT. See [LICENSE](LICENSE).
