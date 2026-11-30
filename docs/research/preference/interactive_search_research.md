# Interactive preference research

## Scope

This note compares methods that use listener feedback to generate or select the next sound or music candidate. It focuses on interactive evolutionary computation (IEC/IGA), pairwise Gaussian-process preference learning, preferential Bayesian optimization (PBO), and related hybrids. Character vocabulary may describe candidates, but preference feedback guides search. It is a research reference, not a description of the app's search. For that, see [Interactive algorithm](../../system/interactive_algorithm.md).

## Method comparison

| Method | Listener input | Search mechanism | Strength | Main risk here |
| --- | --- | --- | --- | --- |
| IEC / interactive GA | Rates or selects several generated candidates, often once per generation | Select, mutate, recombine, and retain high-fitness candidates | Supports broad candidate diversity and recombination where quality is hard to encode | Repeated rating causes fatigue; strong selection can converge early or lose alternate character families |
| Pairwise GP preference learning | Chooses preferred sound from a pair; may allow equal/neither | Infers latent preference over candidate features from pairwise comparisons | Natural, low-burden choice; can generalize to untested candidates when features/kernel are useful | Poor features or kernel mislead predictions; model alone does not ensure broad exploration |
| Preferential Bayesian optimization | Compares pairs selected by an acquisition rule | Uses GP uncertainty and predicted preference to choose informative or promising comparisons | Spends limited feedback strategically | Standard optimization may focus on one predicted best region too soon for character discovery |
| Multi-attribute preference BO / menu methods | Compares candidates represented by several outcome attributes | Models uncertainty in attribute trade-offs and returns a diverse menu | Retains several plausible choices instead of assuming one estimate identifies the only winner | Needs trustworthy candidate attributes and more complex modeling |
| Surrogate-assisted / continuous IEC | Rates or selects candidates; may split work across sessions | Adds constraints, surrogate predictions, or staged evaluation to reduce direct human scoring | Keeps evolutionary search while reducing fatigue or enabling longer runs | Added machinery; gains depend on surrogate/fitness matching listener preference |
| RL-based co-exploration | Works with agent while exploring sound controls | Learns useful exploration actions or parameter moves | Can help skilled sound designers explore high-dimensional interfaces | Not the simplest fit for a short, bounded preference session; reward and interaction design are substantial |

**Terms:** GA (genetic algorithm) is an optimization family. IEC means a human supplies evaluation used by evolutionary computation; IGA is an interactive genetic algorithm. GP preference learning models choices. PBO adds a rule for choosing subsequent comparisons. Recipe awareness describes candidate constraints/proposal rules; by itself, it is not a distinct preference-learning model.

## Evidence from music and sound studies

- **Music composition with IGA:** Unehara, Ebihara, and Onisawa encode melody properties in chromosomes, generate 200 chromosomes, filter these to 20 candidates with musical-rule fitness, then ask the user to evaluate them. Their paper reports that objective fitness filtering reduced human evaluation fatigue. Useful for this project: screen candidates before asking listeners, instead of exposing arbitrary parameter combinations.
- **Sound synthesis with interactive evolution:** Dahlstedt describes repeatedly selecting preferred synthesized sound objects from genetically bred populations to explore large synthesis spaces. Listener guides aesthetic search without programming every sound-engine parameter.
- **IEC across multiple days:** Fukumoto and Hanada's CEIEC study explicitly targets evaluation fatigue. Sixteen participants selected bright sign sounds over two days of 15 generations each, then rated sounds from generations 0, 14, and 29 on day three. The highest-rated tested sound came from generation 29. This shows many evolutionary rounds can be spread over time; it does not establish that one 15–20-pair session is enough or necessary.
- **Pairwise GP for music preference:** Jensen, Saez Gallego, and Larsen model pairwise music choices with GP priors. Their small dataset had 10 participants evaluate 30 tracks in three genres; reported leave-one-out pairwise prediction accuracy was 74% versus 50% random. Evidence for modeling comparisons over audio features, not proof of a good online sound-generation policy.
- **PBO:** González et al. formulate search where objective values are unavailable and only pairwise duels can be queried. A GP models latent preference; acquisition functions choose later duels. Their experiments show assumed correlations between candidates strongly affect how many comparisons search needs. This is general PBO research, not an EV or music listener trial.
- **Multi-attribute preference BO:** Astudillo and Frazier model pairwise preferences over attribute vectors and account for utility uncertainty. Their method returns a menu of designs instead of treating one estimated utility function as certain. This matches the goal of preserving multiple character options during exploration.
- **Music generation with BO:** A 2025 human-in-the-loop music-generation pilot tested ROMBO with 16 participants and compared BO-selected samples with random samples. The protocol capped sessions at 30 minutes and rated 64 generated samples, including initial and later optimization samples. The authors report that optimization helped users find/refine favorites and reduced time spent on uninteresting queries. This differs from our analytic synthesizer and pairwise interface; 64 samples is not a recommended EV session length.
- **Sound-design co-exploration:** Scurto et al.'s Co-Explorer studies investigate agents helping professional sound designers navigate high-dimensional parameter interfaces. This is a creative co-design workflow, not evidence that deep RL is best for a listener's bounded EV-character search.

## Final ranking by pairwise comparison

An older source-discovery search ended with a round-robin of four finalists ordered by Bradley-Terry, instead of ranking by mean 1–7 rating. Best guess has no final round: its final sound is the model's highest-ranked sound among those heard, excluding any that never won or received a Both good answer if another sound did. These published findings and limits informed the older final round:

- Absolute scores separate perceptually close stimuli poorly; ranking-by-elimination and pairwise tests were proposed for this case in TTS evaluation ([Lakshminarayana et al. 2023](https://audiolabs-erlangen.de/resources/2023-SSW-MOSVSRANK); [Rethinking MUSHRA](https://arxiv.org/html/2411.12719v2)). Listening-test results are better treated as relative ([AES e-lib 14393](https://www.aes.org/e-lib/browse.cfm?elib=14393)). These are speech-quality studies, not EV sound preference.
- Paired comparison lowers fatigue in interactive evolutionary computation; tournament selection converges slowly for lack of information ([Takagi & Pallez](https://arxiv.org/pdf/0909.2091)). Simulated-user results.
- Bradley-Terry aggregation of pairwise labels is standard; a full round-robin is one "standard trial" ([Hybrid-MST](https://arxiv.org/pdf/1810.08851); [ASAP](https://discovery.ucl.ac.uk/id/eprint/10095672/)). The older final round did not use active pair selection: at four items the full round-robin is only six pairs.
- Preference-GP and preferential Bayesian optimization also learn from pairwise choices ([Brochu et al. 2007](https://proceedings.nips.cc/paper_files/paper/2007/file/b6a1085a27ab7bff7550f8a3bd017df8-Paper.pdf); [Koyama et al. 2017](https://koyama.xyz/project/sequential_line_search/)).
- Best-worst scaling was more reliable than rating scales at small budgets ([Kiritchenko & Mohammad 2017](https://arxiv.org/pdf/1712.01765)), in sentiment annotation. Considered, not adopted.

Project interpretation: six choices from one listener give a coarse order. Whether that final round improved agreement with later listening was not tested.

## Project interpretation

These are project interpretations, not published findings.

### Current search

Best guess learns from pairwise choices with a Bayesian Bradley-Terry model over building-block features. It compares the sound with the highest predicted preference with one chosen by Thompson sampling. This is related to preference-based optimization, but uses a linear model instead of a Gaussian process. [Benchmark results](../benchmarks/best_guess/benchmark_guess_results.md) use simulated listeners and do not show what real drivers prefer.

The older Evolutionary, GP preference + BO and Recipe-aware searches cannot be started in the app. "Evolutionary" was inspired by IEC. A standard genetic algorithm also needs a population, generations, selection, and crossover or mutation. "Recipe-aware" used fixed rules and was not a separate learned model.

### Comparing search methods fairly

To claim **which search method learns preferences better**, use the same feedback type, available sounds, starting sounds, sound limits and number of comparisons. If both the feedback and search differ, the study compares complete experiences, not just algorithms. Name both differences and do not claim that one algorithm won.

A search should also be judged by more than how well it predicts the next choice. Other outcomes include satisfaction with the final sound, whether the search reaches different preferred sounds, and listener effort.

### Session length and model limits

- The published studies here do not establish one best number of comparisons. Best guess uses 30, based on simulated listeners who do not get tired. Letting listeners stop early can reduce effort.
- A whole-sound choice does not show which feature caused the preference.
- A GP length scale is not a reliable percentage of how much a feature matters, especially with related controls or few comparisons.
- Sound-processing settings, how much a control must change to be heard, and how much a listener cares about that change are three different things. Only the last is a preference learned from listener choices.

## References

- Unehara, M., Ebihara, T., & Onisawa, T. (2001). [The Composition System Reflecting User's Feeling](https://doi.org/10.5057/jjske2001.1.2_66). *Journal of Japan Society of Kansei Engineering*, 1(2), 66–72.
- Dahlstedt, P. (2001). [Creating and Exploring Huge Parameter Spaces: Interactive Evolution as a Tool for Sound Generation](https://research.chalmers.se/en/publication/59128). *Proceedings of the International Computer Music Conference*, 235–242.
- Fukumoto, M., & Hanada, Y. (2017). [A Proposal for Continuous Evaluation-based Interactive Evolutionary Computation](https://doi.org/10.5687/sss.2017.211). *ISCIE Symposium on Stochastic Systems Theory and Its Applications*, 211–215.
- Jensen, B. S., Saez Gallego, J., & Larsen, J. (2012). [A Predictive Model of Music Preference Using Pairwise Comparisons](https://dihana.cps.unizar.es/proceedings/ICASSP/2012/pdfs/0001977.pdf). *ICASSP*, 1977–1980.
- González, J., Dai, Z., Damianou, A., & Lawrence, N. D. (2017). [Preferential Bayesian Optimization](https://proceedings.mlr.press/v70/gonzalez17a.html). *ICML / Proceedings of Machine Learning Research*, 70, 1282–1291.
- Astudillo, R., & Frazier, P. (2020). [Multi-attribute Bayesian optimization with interactive preference learning](https://proceedings.mlr.press/v108/astudillo20a.html). *AISTATS / Proceedings of Machine Learning Research*, 108, 4496–4507.
- Scurto, H., Van Kerrebroeck, B., Caramiaux, B., & Bevilacqua, F. (2021). [Designing Deep Reinforcement Learning for Human Parameter Exploration](https://doi.org/10.1145/3414472). *ACM Transactions on Computer-Human Interaction*, 28(1).
- Marcos Gil, M., Mur Labadía, L., & Martínez-Cantín, R. (2025). [Random rotational embedding Bayesian optimization for human-in-the-loop personalized music generation](https://pmc.ncbi.nlm.nih.gov/articles/PMC12637961/). *Peer-reviewed pilot study*. See methods and limitations before comparing its results to this project.
