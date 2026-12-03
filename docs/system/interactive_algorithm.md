# Interactive algorithm

## Purpose

Personalize sound helps a listener find an EV sound they like by comparing complete sounds while driving. Choosing one complete sound over another does not show which part of it caused the preference.

This guide covers the current search, **Best guess** (`experiment/best_guess.py`, `GuessBlocks`, policy `source-blocks-guess-v1`). It is the only search the app can start. Update this guide when the search, feedback, sound choices, saved data or evaluation changes. The code is authoritative for exact values. Earlier searches and the reasons for changing them are in [Search history](../research/preference/search_history.md).

## Session

1. **Motion choice:** compare the same sound with Rising and Evolving motion. The chosen motion is used for the rest of the session. The app normally uses the Glass start. If it fails the sound checks, the app tries darker versions, then the Pure, Bell synth and Moody starts. If none pass, it skips this step and uses Rising.
2. **30 comparisons:** choose **A**, **B**, **Both good** or **Neither** for each pair. The motion choice is not counted as one of the 30.
3. **Blind test:** rate the first choice and the final sound without knowing which is which.
4. **Final sound:** the app reveals the final sound, then asks how satisfied the listener is (1–7), with an optional comment.

The app shows only two choices in the motion step. The backend also accepts Both good or Neither and keeps Rising in either case.

**Listening:** listeners must hear both sounds before they can answer, including in the motion choice. A sound counts as heard after it plays for about 1.2 seconds while the car is responding to the driver (power or regeneration) and the app volume is not muted. Time while BeamNG is disconnected does not count. The app shows ✓ on each sound that has been heard. Replaying a sound or pausing the session keeps its ✓, and each new pair starts again. This rule is enforced in the app screen, not the backend, so simulated sessions can answer directly.

**There is no required speed.** The app suggests accelerating from 0 to 140 km/h with each sound, but this is optional. It records each press of Play, when each sound is heard (`auditions`), and the highest speed reached with each sound. In older records, listeners may have answered without hearing both sounds.

**Pausing or ending:** a paused session can be resumed only while the app stays open. **End** stops the session and keeps the answers so far, but there is no final sound, blind test or final rating. There is no option to finish early and still get a final sound.

## Sounds

`experiment/sound_blocks.py` creates each sound from building blocks. `desktop/src/mapVoice.ts` and `stackVoice.ts` turn them into the sound the listener hears.

| Choice | Options |
| --- | --- |
| Body | Soft, Blocks, Electric or Glass |
| Top texture, on the three upper layers | Glass, Electric, Blocks, Plain, Synth, Bell synth or Moody |
| Second texture, on the highest layer only | None, or an allowed mix for that top texture |
| Top level | Soft, medium or strong |
| Pitch | Five steps of 4 semitones, about 47–119 Hz |
| Brightness | Five target levels; some sounds cannot reach every level |
| Synth options, for Synth and Bell synth tops | Buzz (off or strong), minor chord, bell and vowel (each on or off) |

Every sound has four layers, large space and no added vibrato. Moody uses fixed synth settings with a minor chord and slightly detuned copies. A sound can have only one synth voice, so Synth, Bell synth and Moody cannot be mixed with each other.

### Sound checks

`experiment/sound_blocks_table.json` contains measurements made by `tools/sound_map/block_sweep.py` and `block_loudness.py`. It is used as follows:

- **Allowed sounds:** a sound is used only if its table entry passes the Rising drive check. This Rising check is also used for Evolving sessions. With the current table, **15,614 sounds** are allowed for either motion.
- **Table kept for the study:** the table was checked with an older tool that played the reverb 6 dB too low (fixed in `tools/sound_map/drive.py` on 2026-12-03). A re-check through the C++ player at the correct level reads pulsing slightly higher and would change the pool, so the table is unchanged: every session uses the same sounds and playback gains as P01-P04.
- **Brightness:** the table is used to set the low-pass filter for each brightness target. The sound records the brightness estimated from the table. The check uses the nearest measured filter point at or above the setting, so the app does not assume that a brighter sound is safe.
- **Loudness:** playback gain is based on measured loudness, with changes limited to 12 dB in either direction.
- **Unmeasured combinations:** these use the closest measured entry, so their checks, brightness, loudness and differences are estimates.
- **Missing table:** sounds still play, but they are unchecked and not loudness-matched. The saved record sets `table.checked` to `false`.

These limits are project engineering choices based on limited listening. They do not guarantee comfort or safe listening levels.

## How pairs are chosen

**Model:** Best guess uses Bayesian Bradley-Terry. It is a logistic model with a normal prior on each weight and a Laplace approximation. It uses 31 features: one for each non-numeric choice or allowed mix, plus pitch, brightness and their squares. Squared values allow a middle pitch or brightness to be preferred. The model updates after every answer and scores every allowed sound for each pair.

| Answer | Effect on the model |
| --- | --- |
| A or B | The chosen sound is preferred to the other |
| Both good | The two sounds are equal, and both are better than a neutral sound |
| Neither | The two sounds are equal, and both are worse than a neutral sound |

**Each pair contains:**

- **Best guess:** the sound with the highest predicted preference (posterior mean). Ties are broken at random. Until the model has learned a preference, this makes its first best guess random. A or B in the motion choice does not teach it one, because both motions use the same building blocks.
- **Might be better:** the highest-scoring sound that can be paired with the best guess, using one Thompson sample of the listener's possible taste. Sampling uses half the model's spread, which means one quarter of its covariance.

The app randomly assigns these sounds to **Sound A** and **Sound B**. A/B buttons do not show which sound is the model's best guess. Saved `roles` identify them as `guess` and `explore`.

**Pair rules:**

- The same pair is never used twice, but a sound can return in a different pair.
- The sounds must differ in top texture or pitch. If both are the same, their octave-band gap must be at least 0.5. This gap is an estimate that still needs to be checked by ear while driving. If there is no table, the gap is not checked.
- There are no fixed starting sounds after the motion choice, and there are no separate search phases or fine-tuning stages.

Early choices vary more because the model knows little. Later choices usually narrow as it learns. This is a result of the model, not a separate rule.

## Final sound and blind test

**Final sound:** after the last comparison, the app ranks the sounds heard with the chosen motion by predicted preference and selects the highest. Sounds that won or received Both good rank above all others. A sound that did neither can be selected only if every sound did neither. The app does not show the ranking before the blind test, because that could affect the ratings.

**Baseline:** the winner of the first comparison after the motion choice. After Both good or Neither, one of the two sounds is picked at random using the session's saved seed. **The baseline stays the same for the whole session**, and the random pick does not affect which pairs are played. The record's `baseline_by` value is `driver` or `random`. Following Neither, the baseline is a sound the listener rejected. Keep these sessions in the main analysis, then repeat it without them.

Records without `baseline_by` use the older rule: after Both good or Neither, later answers could change the baseline. Do not combine these older records with new study data.

**Test** (`experiment/evaluation.py`):

- The baseline and final sound are shown as Sound A and Sound B. Their sides are counterbalanced using saved evaluations.
- The listener can switch freely while driving. Both sounds must be played before they can be rated.
- The listener rates each sound from 1 to 7: "How much would you like this sound in your car?" (1 dislike very much, 4 neutral, 7 like very much).
- If the baseline and final sound are the same, the test still runs and the record sets `same_sound` to `true`.

This adapts the evaluation in Fukumoto (2026), *A Cross-modal Interactive Genetic Algorithm for Aroma Blending and Parametric Musical Melody Generation*, IJAE ([doi: 10.5057/ijae.IJAE-D-26-00011](https://doi.org/10.5057/ijae.IJAE-D-26-00011)). That study compared the best results from generations 0 and 9 on another day. Its test was single-blind, with each result presented twice in a counterbalanced order. It used a two-tailed Wilcoxon signed-rank test.

| | Paper | This app |
| --- | --- | --- |
| Baseline | Best of 8 | Choice from 2, so easier to beat |
| Test day | Different day | Right after the session |
| Presentations and ratings | Each result presented twice | Free switching; one rating per sound |

The final sound may have been heard more often, so familiarity may affect its rating. This test can compare the final sound with the first choice. It cannot show that personalization caused the difference or that Best guess is better than another search. **The Wilcoxon analysis across participants has not been built.**

## Saved data

`experiment/source_history.py` saves sessions to `experiment_data/source_history/` after each answer and when a session ends, its final sound is set or final questions are answered. Blind-test ratings are saved when submitted. Sessions without any answers are not saved. These files are local and not tracked in git. Later session saves keep blind-test ratings, but **rerating the same session replaces them**.

Records include:

- **Session:** policy, random seed, motion, participant or test label, researcher note, and whether the Simulator or BeamNG was used
- **Vehicle:** the car selected in the app and any changes. BeamNG does not send the car's name, so this may not be the car driven; see [Supported car](../integrations/beamng_audio_integration.md#supported-car).
- **Sounds and model:** sound recipes, learned feature weights and uncertainty, rankings, and sound-check status
- **Answers:** pairs, choices, `roles`, listening details, highest speed for each sound played, and presses of Play
- **Results:** final sound, final rating and comment; and the baseline, how it was chosen (`baseline_by`), final sound, sides, ratings and presses of Play for the blind test

In each pair, use `roles` to identify the best guess. A sound's `origin` only describes its role when it first appeared. Some fields kept from older searches, such as `champion` and `playoff_history`, are empty in Best guess records.

## Evidence and limits

- **Session length:** 30 comparisons were chosen using simulated listeners. The simulation does not include tiredness, and published research does not establish this as the best length. See [Best guess results](../research/benchmarks/best_guess/benchmark_guess_results.md).
- **Choice of search:** another method, EUBO, scored higher with simulated listeners. Best guess was kept after two test drives because EUBO quickly narrowed to one top texture. See [Search history](../research/preference/search_history.md#best-pair-search).
- **Preference:** simulated listeners have a fixed taste. Real listeners may still be deciding what they like.
- **Model:** it adds the effects of separate features. Apart from the allowed texture mixes, it does not learn how combinations of features work together.
- **Simulator and BeamNG:** their lift-off behavior can differ, which may affect the sound. Do not combine their sessions as if conditions were the same. See [Vehicle physics](vehicle_physics.md#simulator-and-beamng).
- **Incomplete sessions:** sessions ended early have no blind-test result. Decide how to handle them before collecting study data, and report how many there are.

For published evidence on interactive search, see [Interactive preference research](../research/preference/interactive_search_research.md).
