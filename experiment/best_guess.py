"""Best guess vs might-be-better: the app's search session (policy source-blocks-guess-v1). See docs/system/interactive_algorithm.md.

Stand-alone since 2026-11-30. Until then GuessBlocks inherited from BlockDiscovery and five older searches (now in
experiment/legacy/source_search.py); the methods it used were copied here unchanged in behaviour, so a session plays the same pairs and
exports the same record (checked against the old chain, 2026-11-30: same seeds and answers gave identical pairs, snapshots and exports).

Pair 1: the same sound Rising vs Evolving (when no motion is given); the choice sets the motion. Every later pair: A = the model's best guess
(highest posterior mean of a Bayesian Bradley-Terry model over block features, among every sound that passes the safe-area table), B = the
sound one Thompson sample of the taste likes best, clearly different from A, never a pair already played. The winner of the first pair after the motion choice is the
evaluation baseline (Both good / Neither: one of the two at random, kept for the session); the model's #1 among the sounds heard is the final sound."""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from datetime import datetime, timezone
import hashlib, itertools, json, math, random, threading
import numpy as np
from experiment import sound_blocks as sb
from experiment.source_render_queue import SourceRenderer

# Record fields kept from the older searches so exported sessions keep the same shape (snapshot and export).
MAX_COMPARISONS = 14
PLAYOFF_PAIRS = 6
SHORTLIST = 5  # ranked sounds kept at the end
BT_PRIOR = 3  # final list: virtual even games vs a neutral sound per sound, so one lucky win does not lead
SHARE = {'A': 1., 'B': 0., 'equal': .5, 'good': .5, 'neither': .5}  # win share of the first sound; Both good / Neither say nothing about which is better
ABSOLUTE = {'good': 1., 'neither': 0.}  # ...but they do say both are better / worse than a neutral sound
FEATURE_L2 = 1.  # prior precision of every feature weight
BLOCK_MOTION = ('glass', 'pure', 'bell', 'moody')  # starts tried, in order, for the Rising vs Evolving pair
BLOCK_BRIGHT_STEP = .15  # acum: a start that fails the table at its brightness is tried darker in these steps
BLOCK_PER_TOP = 2  # final list: at most two sounds with the same top texture
GUESS_MIN_GAP = .5  # octave-band gap a pair needs (another top texture or pitch always counts as different). ponytail: a guess between
# .35 (heard in quiet listening, 2026-11-21) and pairs reported as "slight difference" while driving (.45-.49, 2026-11-27); check by ear in BeamNG
BRIGHTNESS_GRID = (.25, .4, .55, .7, .85)
_ONE_HOT = (('body', tuple(sb.BODIES)), ('top', tuple(sb.TOPS)), ('level', tuple(sb.TOP_LEVELS)), ('mix', tuple(f'{t}+{p}' for t, ps in sb.PARTNERS.items() for p in ps)),
            ('buzz', (2,)), ('chord', ('on',)), ('bell', (True,)), ('vowel', (True,)))
BLOCK_FEATURE_NAMES = [f'{k}={v}' for k, vs in _ONE_HOT for v in vs] + ['pitch', 'pitch^2', 'brightness', 'brightness^2']


def block_features(sound):
    s = sb.full(sound); s['mix'] = f"{s['top']}+{s['partner']}" if s['partner'] else None; zp = (s['pitch'] - 2) / 2; zb = (s['brightness'] - .5) / .2
    return np.array([float(s[k] == v) for k, vs in _ONE_HOT for v in vs] + [zp, zp * zp, zb, zb * zb])


def bt_strengths(items, rows, prior=1.):
    """Bradley-Terry strengths (MM, Hunter 2004) from choice rows; equal = half a win each. Every item also plays one virtual even game
    against a neutral item of strength 1, so unplayed or unbeaten items stay finite (prior: how many such games)."""
    index = {ident: i for i, ident in enumerate(items)}; n = len(items)
    if not n: return {}
    wins = np.zeros((n, n)); neutral_wins = np.full(n, .5 * prior); neutral_games = np.full(n, float(prior))
    for row in rows:
        a, b = row['pair']
        if a not in index or b not in index: continue
        share = SHARE[row['choice']]
        wins[index[a], index[b]] += share; wins[index[b], index[a]] += 1 - share
        if row['choice'] in ABSOLUTE:  # Both good: each beats the neutral item; Neither: each loses to it
            for i in (index[a], index[b]): neutral_games[i] += 1; neutral_wins[i] += ABSOLUTE[row['choice']]
    games = wins + wins.T; total = wins.sum(1) + neutral_wins; strength = np.ones(n)
    for _ in range(200): strength = total / ((games / (strength[:, None] + strength[None, :])).sum(1) + neutral_games / (strength + 1))
    return {ident: float(strength[index[ident]]) for ident in items}


def fit_bayes(X, y, n, prior_var=1 / FEATURE_L2):
    """Bayesian Bradley-Terry: logistic regression on feature differences with a N(0, prior_var) prior on every weight, Laplace
    approximation. Mean = the MAP weights; covariance = inverse Hessian at the MAP (unheard settings keep the prior spread)."""
    X = np.array(X, dtype=float).reshape(-1, n); y = np.array(y, dtype=float); w = np.zeros(n); l2 = 1 / prior_var
    for _ in range(25):
        p = 1 / (1 + np.exp(-X @ w)); g = X.T @ (p - y) + l2 * w; H = (X * (p * (1 - p))[:, None]).T @ X + l2 * np.eye(n)
        w -= np.linalg.solve(H, g)
    p = 1 / (1 + np.exp(-X @ w)); H = (X * (p * (1 - p))[:, None]).T @ X + l2 * np.eye(n)
    return w, np.linalg.inv(H)


class GuessBlocks:
    """Best guess vs might-be-better (agreed 2026-11-27): no starts, no champion, no refinement, no phases."""
    policy = 'source-blocks-guess-v1'
    SUMMARIES = ('Best guess', 'Might be better (Thompson sample)')  # candidate origin of A and B
    answers = ('A', 'B', 'good', 'neither')
    feature_names = BLOCK_FEATURE_NAMES
    motion_pair_count = 1  # one Rising vs Evolving pair when no motion is given
    explore = .5  # Thompson sample spread (1 = full posterior, 0 = posterior mean)
    adaptive = 24  # 30 comparisons after the motion choice (6 + 24; 31 screens with it), since 2026-11-29: the pair-choice benchmark found +.07
    # top-10% for 30 pairs over 20 (+.035 for 20 over 17). The motion choice is shown apart (SourceSearch.tsx) and not counted.
    motion, motion_pairs, space, roles = 'rise', 0, None, None  # before the first start (the bridge takes a snapshot at launch)
    steps = property(lambda s: 6 + s.adaptive)  # comparisons after the motion pair (6: the Building blocks opening length it replaced)

    def __init__(self, renderer=None, table_path=sb.TABLE):
        self.renderer = renderer or SourceRenderer(); self.executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix='source-discovery')
        self.lock = threading.RLock(); self.table_path = table_path; self.table = None; self.pool_meta = None
        self.epoch = 0; self.active = False; self.busy = False; self.error = ''; self.candidates = {}; self.pair = []; self.history = []; self.tried = set()
        self.quarantine = []; self.final = None; self.rng = random.Random(); self.completed = 0; self.selected = None; self.auditions = []; self.plays = []
        self.excluded = set(); self.hearing_context = None; self.diversity_skips = []; self.finalists = []; self.stage = 'discovery'; self.playoff_history = []
        self.pair_mode = 'rating'; self.rating = None; self.comment = ''

    # ---- session commands (backend/bridge.py)
    def close(self):
        self.epoch += 1
        if hasattr(self.renderer, 'close'): self.renderer.close()
        self.executor.shutdown(wait=False, cancel_futures=True)

    def start(self, motion=None):
        """motion None: pair 1 is the same sound Rising vs Evolving and the listener's choice sets it (Both good / Neither keep Rising)."""
        if motion not in (None, 'rise', 'evolving'): raise ValueError('Choose Rising or Evolving')
        with self.lock:
            if self.busy: raise ValueError('Wait for source preparation to finish')
            self.space = None; self.roles = None; self.ids = []
            self.table = sb.load_table(self.table_path)  # ponytail: no table yet (sweep not run): sounds play unchecked, marked in the export
            self.pool_meta = {'source': 'sound_blocks', 'limits': (self.table or {}).get('limits')}
            self.motion = motion or 'rise'; self.motion_pairs = 0 if motion else self.motion_pair_count; self.pairs = self.motion_pairs + self.steps
            self.epoch += 1; self.active = True; self.error = ''; self.candidates = {}; self.pair = []; self.history = []; self.tried = set(); self.quarantine = []
            self.completed = 0; self.final = None; self.selected = None; self.auditions = []; self.plays = []; self.excluded = set(); self.hearing_context = None
            self.diversity_skips = []; self.finalists = []; self.stage = 'discovery'; self.playoff_history = []; self.pair_mode = 'rating'; self.rating = None; self.comment = ''
            self.seed = random.SystemRandom().randrange(2**31); self.rng = random.Random(self.seed)
            self._prepare()
            # The pool (every allowed sound and its features, ~2 s) is built in the background while the motion pair plays: built on the
            # answer, it held the backend's thread, so telemetry froze and the C++ sound stuck on the last car state (2026-12-03).
            self.spaces = {m: self.executor.submit(self._space, m) for m in ((motion,) if motion else ('rise', 'evolving'))}

    def heard(self, ident, context=None):
        with self.lock:
            if ident not in self.candidates: raise ValueError('Unknown source candidate')
            self.selected = ident
            if context is not None and not isinstance(context, dict): raise ValueError('Invalid audition context')
            if context and context.get('candidateId', ident) != ident: raise ValueError('Audition source does not match candidate')
            if context and context.get('volume', 1) <= .001: raise ValueError('Listening volume is muted')
            condition = tuple((context or {}).get(key) for key in ['input', 'style', 'response', 'volume', 'spatial'])
            if self.hearing_context != condition: self.tried.clear(); self.hearing_context = condition
            self.auditions.append({'id': ident, 'context': context or {}, 'time': datetime.now(timezone.utc).isoformat()})
            if ident in self.pair: self.tried.add(ident)

    def played(self, ident):
        """Every press of a pair's A/B button (heard() logs only listening while driving with the volume up; 2026-11-20)."""
        with self.lock:
            if ident not in self.candidates: raise ValueError('Unknown source candidate')
            self.plays.append({'id': ident, 'pair': self.completed + 1, 'time': datetime.now(timezone.utc).isoformat()})

    def feedback(self, ratings=None, context=None, choice=None):
        """A pair answer: A, B, Both good or Neither (ratings: unused, kept for the bridge's call)."""
        with self.lock:
            if not self.active or self.busy or self.stage != 'discovery' or len(self.pair) != 2: raise ValueError('No ready candidate pair')
            if choice not in self.answers: raise ValueError('Choose one of: ' + ', '.join(self.answers))
            if not isinstance(context, (dict, type(None))): raise ValueError('Invalid audition context')
            if context and (context.get('input') not in ('live', 'simulated') or context.get('style') not in ('steady', 'rise', 'evolving')): raise ValueError('Invalid audition context')
            pair = self.pair.copy(); winner = {'A': pair[0], 'B': pair[1]}.get(choice)
            self.history.append({'pair': pair, 'rating_source': 'choice', 'choice': choice, 'winner': winner, 'ratings_by_candidate': {},
                                 'origin_by_candidate': self._origin_text(pair), 'context': context or {}, 'time': datetime.now(timezone.utc).isoformat()})
            self._after_pair()

    def finish(self, ident=None):
        with self.lock:
            if ident is not None and ident not in self.finalists: raise ValueError('Choose one of the ranked finalists')
            if self.active and self.stage == 'discovery' and self.history: self._rank_finalists()
            self.active = False; self.pair = []; self.stage = 'done' if self.finalists else self.stage; self.final = ident; self.epoch += 1; self.busy = False
            if hasattr(self.renderer, 'cancel'): self.renderer.cancel()

    def end(self):
        """Leave early: stop here without ranking finalists or concluding (the comparisons so far stay in the record)."""
        with self.lock:
            self.active = False; self.pair = []; self.epoch += 1; self.busy = False
            if hasattr(self.renderer, 'cancel'): self.renderer.cancel()

    def rate(self, rating, comment=''):
        """Final questions: satisfaction with the chosen sound, 1 (not at all) to 7 (extremely), plus one optional free-text answer."""
        with self.lock:
            if not self.final: raise ValueError('Choose your final sound first')
            if isinstance(rating, bool) or not isinstance(rating, int) or not 1 <= rating <= 7: raise ValueError('Rate from 1 to 7')
            if not isinstance(comment, str): raise ValueError('Comments must be text')
            self.rating = rating; self.comment = comment.strip()[:2000]

    def snapshot(self):
        with self.lock:
            def public(ident):
                c = self.candidates[ident]
                return {k: c[k] for k in ['id', 'label', 'recipe', 'urls', 'traces'] if k in c}
            return {'active': self.active, 'busy': self.busy, 'error': self.error, 'completed': self.completed, 'pair': [public(x) for x in self.pair], 'heard': list(self.tried),
                    'selected': self.selected, 'final': self.final, 'finalists': [dict(public(x), **self._finalist_summary(x, strength)) for x, strength in self._bt_order()],
                    'stage': self.stage, 'step': self.completed + len(self.playoff_history), 'totalSteps': getattr(self, 'pairs', 20), 'motionPairs': getattr(self, 'motion_pairs', 0),
                    'playoffDone': len(self.playoff_history), 'playoffTotal': PLAYOFF_PAIRS, 'quarantined': len(self.quarantine), 'policy': self.policy,
                    'checkpoint': self.stage != 'discovery', 'pairMode': self.pair_mode, 'maxComparisons': MAX_COMPARISONS, 'rating': self.rating}

    def export(self):
        with self.lock:
            data = deepcopy({'format': 'ev-source-discovery-v3', 'policy': self.policy, 'seed': getattr(self, 'seed', None), 'history': self.history, 'auditions': self.auditions,
                             'plays': self.plays, 'final': self.final, 'final_rating': self.rating, 'final_comment': self.comment,
                             'finalists': [dict(id=ident, **self._finalist_summary(ident, strength)) for ident, strength in self._bt_order()],
                             'playoff_history': self.playoff_history, 'preference_model': None, 'candidates': self.candidates, 'quarantine': self.quarantine,
                             'diversity_skips': self.diversity_skips, 'note': None})
        weights = self._weights(); strengths = self._strengths(); mean, cov = self._posterior(); rows = self._choices()
        data['preference_model'] = {'version': 'bayes-bt-map-2', 'candidate_strengths': strengths, 'feature_weights': {n: round(float(v), 3) for n, v in zip(self.feature_names, weights)},
                                    'utilities': {i: round(self._utility(i), 3) for i in strengths}, 'feature_sd': {n: round(float(v), 3) for n, v in zip(self.feature_names, np.sqrt(np.diag(cov)))}}
        ranking = [[i, round(v, 4)] for i, v in sorted(self._bt_strength().items(), key=lambda x: -x[1])]
        data.update(motion=self.motion, pool={k: self.pool_meta.get(k) for k in ('created', 'source', 'limits')} if self.pool_meta else None,
                    champion=None, champion_starts=[], confirmation=None, ranking={'inherited': ranking, 'plain': deepcopy(ranking)})
        data['repeats'] = []
        liked = {i for r in rows[self.motion_pairs:] for i in ([r['winner']] if r['winner'] else r['pair'] if r['choice'] == 'good' else [])}
        data['liked'] = [{'id': i, 'sound': self._sound(i), 'label': self.candidates[i]['label']} for i in liked]
        data['table'] = {'checked': bool(self.table), 'created': (self.table or {}).get('created'), 'updated': (self.table or {}).get('updated')}
        first = rows[self.motion_pairs:][:1]
        data['evaluation'] = {'baseline': self.baseline(), 'baseline_by': ('driver' if first[0]['winner'] else 'random') if first else None, 'final': self.finalists[0] if self.finalists else None}
        data['note'] = ('Best guess vs might-be-better (2026-11-27). Pair 1 Rising vs Evolving on the Glass start (Both good or Neither keep Rising). '
            f'Then every pair: A = the best guess (highest posterior mean of a Bayesian Bradley-Terry model over {len(BLOCK_FEATURE_NAMES)} block features, '
            f'among all {len(self.space or ())} sounds that pass the safe-area table), B = the sound one Thompson sample of the taste '
            f'(half spread) likes best, clearly different from A (another top texture or pitch, or octave-band gap >= {GUESS_MIN_GAP}), never a pair already played. '
            'No starts, no champion, no phases. Both good / Neither: equal, and both beat / lose to a neutral sound. Podium: heard sounds by posterior mean, '
            'a sound that never won left out, clearly different, at most 2 per top texture. evaluation: baseline = winner of the first pair after the motion choice (baseline_by driver), or after Both good / Neither one of the two at random from the seed (baseline_by random); final = podium #1. '
            'Each answered pair row has roles (id -> guess / explore) for that pair; a candidate\'s origin is only the role of its first pair.')
        return data

    def baseline(self):
        """The starting sound, before any learning: the winner of the first pair after the motion pair. Both good / Neither: one of the two at
        random, from the saved seed, so later answers cannot change it (until 2026-11-30 it was the model's higher at each save). Its own
        generator, so the session's pairs stay the same."""
        rows = self._choices()[self.motion_pairs:]
        if not rows: return None
        r = rows[0]; return r['winner'] or random.Random(f'baseline-{self.seed}').choice(r['pair'])

    # ---- pairs
    def _after_pair(self):
        """The answered pair's roles go into its history row (roles: id -> 'guess' / 'explore'): a sound keeps the origin of its first pair, so
        a sound that came in as a challenger and later returned as the best guess was labelled 'explore' in the record."""
        if self.roles and set(self.roles) == set(self.history[-1]['pair']): self.history[-1]['roles'] = dict(self.roles)
        self.completed += 1
        if self.completed >= self.pairs:  # rank, then the evaluation and the final sound
            self._rank_finalists(); self.stage = 'done'; self.active = False; self.pair = []; self.busy = False
            return
        self._prepare()

    def _prepare(self):
        """Pick the next pair at once (no rendering): the pair _proposals sets in self.rematch, in random order."""
        self.busy = False; self.error = ''; self.tried.clear(); self.selected = None; self.rematch = None
        self._proposals()
        if not self.rematch: self.error = 'Could not form a new pair: every nearby sound was already heard. Finish to see your shortlist.'; self.pair = []; return
        pair = list(self.rematch); self.rng.shuffle(pair); self.pair = pair; self.pair_mode = 'choice'

    def _proposals(self):
        mp = self.motion_pairs
        if mp and self.completed == 0:  # the first start that passes in both motions: the same sound Rising vs Evolving
            names = {'rise': 'Rising', 'evolving': 'Evolving'}; starts = dict(self._starts()); self.motion_sets = []
            for name in BLOCK_MOTION:
                pair = [self._add_block(starts[name], 'motion', f'Motion: {names[m]} ({name})', m) for m in ('rise', 'evolving')]
                if None not in pair: self.motion_sets.append(pair)
                if len(self.motion_sets) == mp: break
            self.motion_pairs = mp = len(self.motion_sets); self.pairs = mp + self.steps
            if not mp: self.motion = 'rise'; return self._proposals()
            self.rematch = self.motion_sets[0]; return
        if mp and self.completed < mp: self.rematch = self.motion_sets[self.completed]; return
        rows = self._choices()
        if mp and self.completed == mp: self._set_motion(rows[:mp])
        if self.space is None: self._build_space()
        self.ok = np.array([i not in self.excluded for i in self.ids]); self.met = {frozenset(r['pair']) for r in rows}
        self.tie = np.array([self.rng.random() for _ in self.ids]) * 1e-9  # before any answer every sound is equal: a random one
        a, b = self._pick()
        if a is None or b is None: return
        self.rematch = [self._add(self.space[a], {'kind': 'guess', 'summary': self.SUMMARIES[0]}), self._add(self.space[b], {'kind': 'explore', 'summary': self.SUMMARIES[1]})]
        self.roles = {self.rematch[0]: 'guess', self.rematch[1]: 'explore'}

    def _pick(self):
        """A = best guess (posterior mean), B = best under one Thompson sample. Benchmark arms (tools/benchmark_blocks.py) override this."""
        a = self._first(self.X @ self._weights()); self._sample()
        return a, self._partner(a, self.X @ self._w_sample)

    def _first(self, score):
        """Index of the playable sound with the highest score."""
        return max((k for k in range(len(self.ids)) if self.ok[k]), key=lambda k: score[k] + self.tie[k], default=None)

    def _partner(self, a, score):
        """Index of the highest-scoring sound that can be played against a: another sound, clearly different, not a pair already played."""
        if a is None: return None
        return next((k for k in np.argsort(-(score + self.tie)) if k != a and self.ok[k] and frozenset((self.ids[a], self.ids[k])) not in self.met
                     and self._clear(self.space[a], self.space[k])), None)

    def _clear(self, a, b):
        return a['blocks']['top'] != b['blocks']['top'] or a['blocks']['pitch'] != b['blocks']['pitch'] or not self.table or self._gap(a, b) >= GUESS_MIN_GAP

    def _set_motion(self, rows):
        """The motion that won more of the Rising vs Evolving pairs; a tie, Both good or Neither keep Rising."""
        won = [self.candidates[r['winner']]['recipe']['motion'] for r in rows if r['winner']]
        self.motion = 'evolving' if won.count('evolving') > won.count('rise') else 'rise'

    # ---- sounds
    def _all_sounds(self, motion=None):
        """Every sound the safe-area table allows (body x top x partner x level x pitch x brightness step x synth knobs, each distinct sound
        once), as the benchmark's ground truth (sb.pool / tools/benchmark_blocks.py truth()). Scored in full each pair: a finite space this
        small is normally scored in full."""
        out, seen = [], set()
        sounds = ({'body': body, 'top': top, 'level': level, 'pitch': pitch, 'brightness': br, 'partner': partner, **knobs}
                  for body, top, level, pitch, br in itertools.product(sb.BODIES, sb.TOPS, sb.TOP_LEVELS, range(len(sb.PITCHES)), BRIGHTNESS_GRID)
                  for partner in (None, *sb.PARTNERS.get(top, ())) for knobs in sb.knob_settings(top))
        for s in sounds:
            r = self._recipe(s, motion)
            if r and (k := sb.key(r['blocks']) + f"|{r['blocks']['brightness']}") not in seen: seen.add(k); out.append(r)
        return out

    def _space(self, motion):
        space = self._all_sounds(motion)
        return space, np.array([self._features(r) for r in space]), [self._id(r) for r in space]

    def _build_space(self):
        future = getattr(self, 'spaces', {}).get(self.motion)
        self.space, self.X, self.ids = future.result() if future else self._space(self.motion)

    def _recipe(self, sound, motion=None):
        """Block sound -> live recipe, or None when the table says it fails the drive check. Brightness becomes the low-pass that the
        table measured for it; the sound keeps the brightness actually reached (it may stop at the texture's limit)."""
        s = sb.full(sound); motion = motion or self.motion
        if self.table:
            entry = sb.nearest_entry(self.table, s); cutoff = sb.cutoff_for(entry, s['brightness'])
            if not sb.safe(entry, cutoff, ('rise',)): return None  # Rising decides for both motions: Evolving's F fails come from its own stage loop
            s['brightness'] = round(sb.sharpness_at(entry, cutoff), 2)
        else: cutoff = round(2000 * 4 ** ((s['brightness'] - .5) / .4))  # rough: about 0.10 acum per 1.4x
        voice, fx = sb.build(s, cutoff)
        if self.table: fx['gain'] = sb.gain_for(self.table, entry, cutoff)  # loudness matched (block_loudness.py); 1 until the table has loudness
        return {'version': 5, 'kind': 'map', 'seed': 0, 'motion': motion, 'cell': sb.key(s), 'voice': voice, 'fx': fx, 'blocks': s, 'label': sb.describe(s), 'checked': bool(self.table)}

    def _starts(self): return [(name, {**sb.DEFAULT, **s}) for name, s in sb.STARTS.items()]

    def _add_block(self, sound, kind, summary, motion=None):
        """A start that fails at its brightness is tried darker, down to 0.25 acum, before it is left out."""
        for b in (sound['brightness'], *[round(sound['brightness'] - BLOCK_BRIGHT_STEP * k, 2) for k in range(1, 4)]):
            r = self._recipe({**sound, 'brightness': b}, motion)
            if r: return self._add(r, {'kind': kind, 'summary': summary})
        return None

    def _add(self, recipe, origin):
        ident = self._id(recipe)
        if ident not in self.candidates: self.candidates[ident] = {'id': ident, 'label': self._label(recipe), 'recipe': recipe, 'urls': [], 'traces': {}, 'origin': origin}
        return ident

    def _id(self, recipe):  # motion in the key only when Evolving, so Rising ids stay as in the older sessions
        return hashlib.sha256(json.dumps([recipe.get('voice', recipe.get('plain')), recipe['fx']] + ([recipe['motion']] if recipe.get('motion') == 'evolving' else []), sort_keys=True).encode()).hexdigest()[:32]

    def _gap(self, a, b):
        """Octave-band gap between two block recipes, from the table's measured spectra (nearest entries, at each one's low-pass point).
        ponytail: a combination the sweep did not measure uses its nearest entry, so its gap is an estimate; two that share an entry
        measure 0 and are never offered against each other."""
        ea, eb = sb.nearest_entry(self.table, a['blocks']), sb.nearest_entry(self.table, b['blocks'])
        return sb.gap(ea['bands'][sb.point(a['fx']['tone'])], eb['bands'][sb.point(b['fx']['tone'])])

    def _features(self, recipe): return block_features(recipe['blocks'])
    def _label(self, recipe): return recipe['label'] + (' · Evolving' if recipe['motion'] == 'evolving' else '')
    def _sound(self, ident): return self.candidates[ident]['recipe']['blocks']

    def _distinct(self, a, b):
        """Clearly different: another top, or a strong change (body, top level, synth knob, or pitch 8+ semitones). One pitch step and the
        space do not count (2026-11-22)."""
        x, y = self._sound(a), self._sound(b)
        return x['top'] != y['top'] or x.get('partner') != y.get('partner') or x['body'] != y['body'] or x['level'] != y['level'] or any(x[k] != y[k] for k in ('buzz', 'chord', 'bell', 'vowel')) \
            or abs(x['pitch'] - y['pitch']) >= 2

    def _origin_text(self, pair):
        before = {i for row in self.history for i in row['pair']}
        return {i: (f"Returning: {self.candidates[i].get('origin', {}).get('summary', '')}" if i in before else self.candidates[i].get('origin', {}).get('summary', '')) for i in pair}

    # ---- model
    def _choices(self): return [row for row in self.history if row.get('rating_source') == 'choice']
    def _ranking_rows(self): return self._choices()[self.motion_pairs:]

    def _posterior(self):
        """Mean and covariance of the feature weights (fit_bayes), refitted after every choice."""
        rows = self._choices()
        if getattr(self, '_post', (None,))[0] != len(rows):
            f = lambda i: self._features(self.candidates[i]['recipe']); X, y = [], []
            for r in rows:
                a, b = f(r['pair'][0]), f(r['pair'][1]); X.append(a - b); y.append(SHARE[r['choice']])
                if r['choice'] in ABSOLUTE: X += [a, b]; y += [ABSOLUTE[r['choice']]] * 2
            self._post = (len(rows), *fit_bayes(X, y, len(self.feature_names)))
        return self._post[1], self._post[2]

    def _weights(self): return self._posterior()[0]
    def _sd(self, ident): f = self._features(self.candidates[ident]['recipe']); return float(np.sqrt(f @ self._posterior()[1] @ f))
    def _utility(self, ident): return float(self._features(self.candidates[ident]['recipe']) @ self._weights())

    def _sample(self):
        """Thompson sampling: one plausible taste drawn from the posterior (spread scaled by explore)."""
        mean, cov = self._posterior(); rng = np.random.default_rng(self.rng.randrange(2**32))
        self._w_sample = rng.multivariate_normal(mean, cov * self.explore**2, method='cholesky') if self.explore else mean

    def _strengths(self):
        heard = list(dict.fromkeys(i for row in self.history for i in row['pair']))
        return bt_strengths(heard, self._choices())

    def _bt_strength(self):
        """Bradley-Terry strengths from the answers alone, over the heard sounds in the chosen motion."""
        rows = self._ranking_rows()
        heard = [i for i in dict.fromkeys(i for r in rows for i in r['pair']) if self.candidates[i]['recipe']['motion'] == self.motion]
        return bt_strengths(heard, rows, prior=BT_PRIOR)

    def _bt_order(self):
        strength = self._bt_strength(); return [(i, strength.get(i, 1.)) for i in self.finalists]

    def _rank_finalists(self):
        """Podium: the heard sounds (in the chosen motion) by posterior mean, never one that lost every time, each clearly different, at most
        BLOCK_PER_TOP per top texture."""
        rows = self._ranking_rows(); heard = [i for i in dict.fromkeys(i for r in rows for i in r['pair']) if self.candidates[i]['recipe']['motion'] == self.motion]
        won = {i for r in rows for i in ([r['winner']] if r['winner'] else r['pair'] if r['choice'] == 'good' else [])}
        ranked = sorted(heard, key=lambda i: (i in won, self._utility(i)), reverse=True); self.finalists = []
        for i in ranked:
            if sum(self._sound(j)['top'] == self._sound(i)['top'] for j in self.finalists) < BLOCK_PER_TOP and all(self._distinct(i, j) for j in self.finalists): self.finalists.append(i)
            if len(self.finalists) == SHORTLIST: break

    def _finalist_summary(self, ident, strength):
        rows = [row for row in self._choices() if ident in row['pair']]
        wins = sum(1. if row['winner'] == ident else .5 if row['choice'] in ('equal', 'good') else 0. for row in rows)
        return {'strength': strength, 'wins': wins, 'games': len(rows), 'score': 1 + 6 / (1 + math.exp(-self._utility(ident))), 'ratingCount': 0,
                'utility': round(self._utility(ident), 3), 'sd': round(self._sd(ident), 3)}
