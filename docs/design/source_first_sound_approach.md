# Source-first sound approach

## Purpose and status

This guide sets the design goals, current choices and open questions for the browser sound path. That path starts with the sound material, then plays it continuously and changes it with vehicle data.

**Status:** in use. Personalize sound and the Rising / Evolving modes on the dashboard and BeamNG overlay use this path. Since 2026-12-02 it plays through the C++ stem player instead of Web Audio (see Sound behavior). The native procedural engine remains a separate baseline. For current behavior, see [Sound behavior](../system/sound_behavior.md#browser-source-path). For how sounds are chosen, see [Interactive algorithm](../system/interactive_algorithm.md).

## Sound goals

Create an original, clean and distinctive EV cabin sound that stays pleasant during continuous driving.

- Keep a stable low foundation and blend related mid/high layers smoothly.
- Use smooth pitch or tonal changes to communicate speed and driver intent.
- Create depth through tone and restrained space, without persistent warble or excessive echo.
- Keep pulsing, detuning and other periodic movement low unless a listening comparison supports more.
- Make acceleration and regeneration distinguishable without overwhelming the continuous sound.
- Keep road, wind, rain, speech and recording noise out of the sound material.

These are project listening goals, not OEM settings or universal comfort limits. OEM sounds may guide the general character and vehicle response. Do not present the result as an OEM reproduction or exact calibration. See [Sound design research](../research/sound/sound_design_research.md) for evidence and limits.

## Current design choices

These choices are used in the app. Their use does not show that they are the best options.

| Part | Choice |
| --- | --- |
| Sound material | Original synthesized loops. Personalized sounds combine building blocks in layers; the app also has a separate standard sound |
| Playback | Continuous granular playback |
| Vehicle response | Vehicle data controls pitch, level and tone. Listeners can choose Rising or Evolving motion |
| Personalization | Listeners choose a motion first. They then compare complete building-block sounds using that motion, not individual grain settings |

Treat the pedal-response curve as a separate choice from the sound's character.

## Evaluation principles

- Where possible, test sound material, playback, vehicle response and personalization separately. When comparing vehicle response, use the same sound and a repeatable drive. The parts can be tuned together afterward.
- Keep the chosen motion fixed for all comparisons after the motion choice.
- Match loudness when comparing sound character or vehicle response.
- Evaluate preference separately from how clearly the sound communicates vehicle state, comfort and fatigue.
- Passing signal checks does not prove that a sound is pleasant.

## Open questions

- Which building-block differences can listeners reliably hear while driving?
- Which vehicle-response curves communicate clearly without causing distracting movement or hiding the sound's character?
- Does the sound stay pleasant and useful during longer drives?

Do not treat these questions as settled without a suitable listening comparison or study.
