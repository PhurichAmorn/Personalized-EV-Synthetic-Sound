import random
import unittest

from experiment.best_guess import GuessBlocks


class GuessBlocksTest(unittest.TestCase):
    session = GuessBlocks

    def test_full_session(self):
        """The motion pair, then 30 pairs with a simulated listener who likes low pitch: every pair is two different sounds, the podium and the evaluation are filled."""
        d = self.session(renderer=lambda r: None); d.start(); rng = random.Random(0); pairs = []
        while d.active:
            self.assertEqual(len(d.pair), 2, d.error)
            a, b = (d.candidates[i]['recipe'] for i in d.pair); pairs.append(frozenset(d.pair))
            self.assertNotEqual(d.pair[0], d.pair[1])
            if len(pairs) > 1: self.assertTrue(d._clear(a, b))
            d.feedback(choice=rng.choice(('A', 'B')) if len(pairs) == 1 else 'A' if a['blocks']['pitch'] <= b['blocks']['pitch'] else 'B')
        self.assertEqual(len(pairs), 31); self.assertEqual(len(set(pairs)), 31)  # no pair played twice
        data = d.export(); ev = data['evaluation']; heard = {i for r in data['history'] for i in r['pair']}
        self.assertIn(ev['baseline'], heard); self.assertEqual(ev['final'], d.finalists[0])
        self.assertTrue(all(sorted(r['roles'].values()) == ['explore', 'guess'] and set(r['roles']) == set(r['pair']) for r in data['history'][1:]))  # every pair after the motion pair
        self.assertLessEqual(d._sound(ev['final'])['pitch'], 1)  # the model learned the taste
        d.close()

    def test_pool_is_built_in_the_background_during_the_motion_pair(self):
        # Built on the motion answer, it held the backend's thread for seconds: telemetry froze and the sound stuck (2026-12-03).
        d = self.session(renderer=lambda r: None); self.addCleanup(d.close); d.start()
        built = {m: f.result() for m, f in d.spaces.items()}
        d.feedback(choice='A')
        self.assertIs(d.space, built[d.motion][0])  # the answer used the pool built while the pair played
        self.assertTrue(all(r['motion'] == d.motion for r in d.space))

    def first_comparison(self, choice):
        d = self.session(renderer=lambda r: None); self.addCleanup(d.close)
        d.start(); d.feedback(choice='A'); d.feedback(choice=choice)  # motion choice, then the first comparison
        return d, d.history[1]['pair']

    def test_baseline_is_the_drivers_choice(self):
        for choice, side in (('A', 0), ('B', 1)):
            d, pair = self.first_comparison(choice)
            self.assertEqual(d.baseline(), pair[side])
            self.assertEqual(d.export()['evaluation']['baseline_by'], 'driver')

    def test_later_answers_never_change_a_random_baseline(self):
        for choice in ('good', 'neither'):
            d, pair = self.first_comparison(choice); first = d.baseline(); answered = list(d.history)
            for n, liked in ((10, 0), (11, 1)):  # many later answers for one sound, then for the other (different counts: the model is cached by count)
                d.history = answered + [{'pair': pair, 'rating_source': 'choice', 'choice': 'AB'[liked], 'winner': pair[liked]}] * n
                self.assertGreater(d._utility(pair[liked]), d._utility(pair[1 - liked]))  # the model now prefers this sound
                self.assertEqual(d.baseline(), first, choice)
            self.assertEqual(d.export()['evaluation']['baseline_by'], 'random')

    def test_random_baseline_uses_the_saved_seed_and_can_be_either_sound(self):
        d, pair = self.first_comparison('good'); picks = []
        for d.seed in range(30):
            picks.append(d.baseline()); self.assertEqual(d.baseline(), picks[-1])
        self.assertEqual(set(picks), set(pair))


if __name__ == '__main__':
    unittest.main()
