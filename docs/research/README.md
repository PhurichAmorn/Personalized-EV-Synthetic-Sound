# Research guide

Start here to find the evidence behind the project. For how the app works now, see the [system docs](../README.md#start-here). Research findings and simulated results do not prove that drivers will prefer a sound.

## Status

- **Current:** results for the search used in the app.
- **Reference:** evidence and project findings. Not everything described is used in the app.
- **Mixed:** useful evidence alongside outdated plans or app details. Check the system docs for current behavior.
- **Archived:** results for older searches, kept as a record of what was tested.

## Sound

| Document | Status | Main takeaway |
| --- | --- | --- |
| [Sound design research](sound/sound_design_research.md) | Mixed | No sound or frequency range suits everyone. Measure preference separately from how clearly a sound communicates what the car is doing. Includes published evidence, OEM references, and project measurements and listening notes. |
| [GS personalization baseline](gs_personalization_baseline.md) | Mixed | Check the sound material and playback before personalizing them. The Sound Lab comparison it describes is no longer in the app. |

## Preference learning

| Document | Status | Main takeaway |
| --- | --- | --- |
| [Interactive preference research](preference/interactive_search_research.md) | Mixed | Covers ratings, pairwise choices and search methods. Published studies do not establish 15–20 comparisons as the best session length. Its character-first design was not implemented. |

## Literature review

| Document | Status | Main takeaway |
| --- | --- | --- |
| [Personalization approaches](literature_review/personalization_approaches.md) | Reference | Recommends preference-based search over a small set of controls, with comfort checks as limits rather than the goal. Its recommendations are not the current project plan. |
| [Supporting notes](literature_review/notes/) | Reference | [Preference learning](literature_review/notes/preference_learning_methods.md), [sound generation](literature_review/notes/sound_generation_techniques.md), [OEM practice](literature_review/notes/oem_ev_sound_practice.md) and [comfort](literature_review/notes/comfort_constraints.md). Some sources were only seen as abstracts or snippets; the notes say which. |

## Benchmarks

All of these benchmarks use simulated listeners. They do not show what real drivers prefer.

| Document | Status | Main takeaway |
| --- | --- | --- |
| [Best guess results](benchmarks/best_guess/benchmark_guess_results.md) | Current | Best guess found a top-10% sound more often than Building blocks at 17 and 30 pairs. EUBO scored higher than Best guess in the later pair-choice benchmark, but Best guess was kept after two test drives because EUBO narrowed its choices too quickly. Raw reports: [no bias](benchmarks/best_guess/benchmark_pairchoice_report_nobias.txt) and [favours new sounds](benchmarks/best_guess/benchmark_pairchoice_report_newbias.txt). |
| [Building blocks plan](benchmarks/archive/building_blocks/benchmark_blocks_plan.md) and [results](benchmarks/archive/building_blocks/benchmark_blocks_results.md) | Archived | None of the seven alternatives beat Building blocks by the margin set in advance. Its lead over random choices was modest and disappeared at 17 pairs with very noisy answers. |
| Longer Building blocks runs: [A](benchmarks/archive/building_blocks/benchmark_blocks_runA_long.md) and [A2](benchmarks/archive/building_blocks/benchmark_blocks_runA2_long.md) | Archived | Longer sessions did not increase the lead over random choices. Without answer noise, the lead disappeared. |
| [Source-search benchmark](benchmarks/archive/source_search_benchmark.md) | Archived | With the older sound pool, the search and random choices did not differ beyond run-to-run noise. |

Raw Building blocks reports are kept with their results in [`benchmarks/archive/building_blocks/`](benchmarks/archive/building_blocks/).

## Adding research

- Put each document in the folder that matches its topic, then add it here with its status and main takeaway.
- Include dates, sources and limits. Keep published findings separate from project interpretation.
- Keep benchmark plans, results and raw reports together. When results become outdated, add a note and move the files to `benchmarks/archive/`. Do not rewrite the original results.
