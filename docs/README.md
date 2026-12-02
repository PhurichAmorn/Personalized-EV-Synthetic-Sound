# Documentation guide

These documents help developers, researchers, and AI agents understand the project's goal, behavior contracts, current methods, and research basis. They are durable guides, not a change log. Read the relevant guide before changing a system layer; use source code for exact current implementation values.

## Start here

| Document | What it covers | Use it when |
| --- | --- | --- |
| [Project architecture](system/project_architecture.md) | Repository ownership, runtime flow, and boundaries between UI, backend, physics, search, and audio | Locating a feature or changing data flow/layer ownership |
| [Vehicle physics](system/vehicle_physics.md) | Intended vehicle and pedal behavior, limits, and calibration caveats | Changing acceleration, coasting, braking, or regeneration |
| [Interactive algorithm](system/interactive_algorithm.md) | The current Best guess session: sounds, pair choices, final sound, blind test, saved data and limits | Changing comparisons, sound choices, evaluation or session records |
| [Sound behavior](system/sound_behavior.md) | Native procedural C++ method (the baseline themes) and the source path (C++ stem player) | Changing either sound path or the rule for which one plays |
| [Source-first sound approach](design/source_first_sound_approach.md) | Goals, current design choices, evaluation principles and open questions for the browser sound path | Planning or evaluating changes to the sound used by Personalize sound and Rising / Evolving |

## Research and integration references

- [Research guide](research/README.md): start here for sound and preference research, the literature review, and current and archived benchmarks. Lists the status and main takeaway of each document.
- [BeamNG integration](integrations/beamng_audio_integration.md): how BeamNG vehicle data reaches the overlay and desktop sound, how it is used, the supported car and current limits. Includes a link to the setup tutorial.

The repository [README](../README.md) covers setup and technology stack. Tauri is the current desktop UI; no migration-status document is maintained.

## How to read and update these documents

- **Design intent** says what a method should achieve and what constraints matter.
- **Implementation snapshot** briefly describes how the current app realizes that intent. Code is authoritative for exact values and control flow.
- **Research finding** summarizes what a cited paper, standard, manufacturer, or supplied audio sample supports. It must also state important limits.
- **Proposal** describes a method that has not been implemented. Never present it as current system behavior.

Do not update a guide for every code, UI, or tuning edit. Update it when a stable outcome, behavioral contract, layer boundary, research conclusion, or implementation status changes enough to affect future work. Keep experimental details in code, session records, or a focused analysis rather than growing these guides into a chronological diary.

Generated files under `artifacts/` are disposable outputs, not canonical requirements. Prefer the maintained guides and cited research above; recreate outputs with their documented tools when needed.
