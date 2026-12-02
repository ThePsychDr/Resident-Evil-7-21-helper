import math
import random
import unittest

from re7_21 import odds, rules, sim, trumps
from re7_21.data import CARD_VALUES, OPPONENTS
from re7_21.odds import View

ATTACKER = OPPONENTS["attacker"].settings
STORY_R1 = OPPONENTS["story_r1"].settings
BOSS = OPPONENTS["last_boss"].settings


def total(o: odds.Outcome) -> float:
    return o.win + o.tie + o.loss


def dealt(rng, player, dealer_up, dead=()):
    """A round with fixed visible cards and a random dealer face-down card."""
    deck = [c for c in CARD_VALUES if c not in list(player) + [dealer_up] + list(dead)]
    rng.shuffle(deck)
    hidden = deck.pop()
    return trumps.Round(player=rules.Side(cards=list(player)), dealer=rules.Side(cards=[hidden, dealer_up]),
                        deck=deck, dead=list(dead))


class NextCardTest(unittest.TestCase):
    def test_uniform_over_unseen(self):
        v = View(player_cards=[7, 8], dealer_up=[9])
        b = v.hidden_belief()
        nxt = odds.next_card_odds(v.unseen(), b)
        self.assertEqual(sorted(nxt), [1, 2, 3, 4, 5, 6, 10, 11])
        for p in nxt.values():
            self.assertAlmostEqual(p, 1 / 8)

    def test_known_face_down_card_cannot_be_drawn(self):
        v = View(player_cards=[7, 8], dealer_up=[9], belief={10: 1.0})
        nxt = odds.next_card_odds(v.unseen(), v.hidden_belief())
        self.assertAlmostEqual(nxt[10], 0.0)
        self.assertAlmostEqual(nxt[11], 1 / 7)

    def test_bust_odds(self):
        a = odds.analyze(View(player_cards=[7, 8], dealer_up=[9]), ATTACKER)
        self.assertAlmostEqual(a.bust_if_draw, 2 / 8)       # 10 or 11
        self.assertAlmostEqual(a.exact_if_draw, 1 / 8)      # the 6


class AnalysisTest(unittest.TestCase):
    def test_outcomes_are_distributions(self):
        for cards, up in (([7, 8], [9]), ([2, 3], [1]), ([10, 11], [6]), ([1, 5], [11, 4])):
            a = odds.analyze(View(player_cards=cards, dealer_up=up), ATTACKER)
            for o in (a.stay, a.draw, a.stand):
                self.assertAlmostEqual(total(o), 1.0, places=9)
            self.assertAlmostEqual(sum(a.dealer_final_if_stay.values()), 1.0, places=9)

    def test_best_play_beats_fixed_policies(self):
        v = View(player_cards=[4, 9], dealer_up=[7])
        a = odds.analyze(v, ATTACKER)
        best = max(a.stay.ev, a.draw.ev)
        for stop_at in range(12, 22):
            fixed = odds.evaluate_policy(v, ATTACKER, lambda pt, *_: "draw" if pt < stop_at else "stay")
            self.assertGreaterEqual(best + 1e-9, fixed.ev, stop_at)

    def test_twenty_one_should_not_draw(self):
        a = odds.analyze(View(player_cards=[10, 11], dealer_up=[5]), ATTACKER)
        self.assertEqual(a.best, "stay")
        self.assertAlmostEqual(a.bust_if_draw, 1.0)

    def test_stay_ends_round_after_dealer_stayed(self):
        v = View(player_cards=[9, 10], dealer_up=[8], dealer_stayed_last=True)
        a = odds.analyze(v, ATTACKER)
        self.assertEqual(a.stay, a.stand)

    def test_dealer_final_if_stay_stops_when_dealer_already_stayed(self):
        v = View(player_cards=[7, 8], dealer_up=[9], player_table=["Goal_24"],
                 dealer_stayed_last=True, belief={5: 1.0})
        a = odds.analyze(v, ATTACKER)
        self.assertEqual(a.dealer_final_if_stay, {14: 1.0})
        self.assertAlmostEqual(a.stay.win, 1.0)
        v2 = View(player_cards=[7, 8], dealer_up=[9], dealer_stayed_last=True, belief={1: 0.25, 4: 0.75})
        self.assertEqual(odds.dealer_final_distribution(v2, ATTACKER), {10: 0.25, 13: 0.75})

    def test_bets_scale_ev(self):
        v = View(player_cards=[9, 10], dealer_up=[8])
        base = odds.analyze(v, ATTACKER)
        raised = odds.analyze(View(player_cards=[9, 10], dealer_up=[8], player_table=["BetUp_2"]), ATTACKER)
        self.assertEqual(raised.dealer_bet, 3)
        self.assertAlmostEqual(raised.stand.ev, 3 * base.stand.win - base.stand.loss)

    def test_dead_silence_blocks_drawing(self):
        a = odds.analyze(View(player_cards=[2, 3], dealer_up=[9], dealer_table=["DeadSilence"]), BOSS)
        self.assertIsNone(a.draw)
        self.assertEqual(a.best, "stay")


class ExactMatchesSimulationTest(unittest.TestCase):
    """The exact search and the simulator implement the same rules."""

    def check(self, settings_key, player, up, stop_at, n=40000, seed=11):
        opp = OPPONENTS[settings_key]
        exact = odds.evaluate_policy(View(player_cards=player, dealer_up=[up]), opp.settings,
                                     lambda pt, *_: "draw" if pt < stop_at else "stay")
        rng = random.Random(seed)
        pol = sim.threshold_policy(stop_at)
        s = sim.summarize([sim.play_round(rng, opp, pol, rnd=dealt(rng, player, up)) for _ in range(n)])
        for got, want in ((s.win, exact.win), (s.tie, exact.tie), (s.loss, exact.loss)):
            se = math.sqrt(max(want * (1 - want), 1e-6) / n)
            self.assertLess(abs(got - want), 4.5 * se + 1e-9, (settings_key, got, want))

    def test_gray_zone_dealer(self):
        self.check("tricky", [7, 8], 9, 17)

    def test_chicken_dealer(self):
        self.check("defence", [3, 9], 6, 16)

    def test_sharp_dealer(self):
        self.check("last_boss", [2, 10], 4, 18)

    def test_dealer_final_distribution_matches(self):
        opp = OPPONENTS["attacker_p"]
        v = View(player_cards=[6, 10], dealer_up=[3])
        dist = odds.dealer_final_distribution(v, opp.settings)
        rng = random.Random(3)
        n = 30000
        counts = {}
        for _ in range(n):
            r = sim.play_round(rng, opp, lambda view: "stay", rnd=dealt(rng, [6, 10], 3))
            counts[r.dealer_total] = counts.get(r.dealer_total, 0) + 1
        for t, p in dist.items():
            se = math.sqrt(max(p * (1 - p), 1e-6) / n)
            self.assertLess(abs(counts.get(t, 0) / n - p), 4.5 * se, t)


class BeliefTest(unittest.TestCase):
    def test_dealer_staying_low_is_unlikely(self):
        v = View(player_cards=[7, 8], dealer_up=[9])
        b = odds.observe_dealer_action(v.hidden_belief(), False, v, ATTACKER)
        # under the take border (11) the dealer always draws, so a stay on 9 rules out a face-down 1
        self.assertLess(b[1], 0.01)
        self.assertGreater(b[10] + b[11], b[2] + b[3])
        self.assertAlmostEqual(sum(b.values()), 1.0)

    def test_contradiction_keeps_a_belief(self):
        v = View(player_cards=[7, 8], dealer_up=[9], belief={1: 1.0})
        b = odds.observe_dealer_action(v.hidden_belief(), False, v, ATTACKER, noise=0.0)
        self.assertEqual(b, {1: 1.0})

    def test_observed_card_leaves_the_belief(self):
        b = odds.observe_card({1: 0.5, 2: 0.25, 3: 0.25}, 1)
        self.assertEqual(b, {2: 0.5, 3: 0.5})

    def test_scripted_opening(self):
        b, notes = odds.opening_belief([5, 6], 11)
        self.assertGreater(b[3] + b[4], 0.95)
        self.assertTrue(notes)
        b, notes = odds.opening_belief([5, 6], 3)     # 3 face-up: the face-down card would be 11
        self.assertGreater(b[11], 0.9)

    def test_saw_round_deal(self):
        b, notes = odds.opening_belief([1, 2], 4, story_round=3)
        self.assertGreater(b[11], 0.95)
        b, notes = odds.opening_belief([1, 2], 4, story_round=1)   # not a round-1 deal
        self.assertFalse(notes)

    def test_no_scripted_match_is_uniform(self):
        b, notes = odds.opening_belief([2, 9], 4)
        self.assertFalse(notes)
        self.assertEqual(len(b), 8)
        for w in b.values():
            self.assertAlmostEqual(w, 1 / 8)


class TrumpWhatIfTest(unittest.TestCase):
    def test_draw_specific_card(self):
        v = View(player_cards=[7, 9], dealer_up=[2], player_hand=["Draw_5"])
        adv = odds.trump_what_if(v, "Draw_5", ATTACKER)
        self.assertIsNotNone(adv.outcome)
        self.assertGreater(adv.gain, 0)        # 21 most of the time
        self.assertIn("dealer's face-down card", adv.detail)

    def test_draw_card_already_out(self):
        v = View(player_cards=[5, 9], dealer_up=[2], player_hand=["Draw_5"])
        self.assertIsNone(odds.trump_what_if(v, "Draw_5", ATTACKER).outcome)

    def test_return_and_goal(self):
        v = View(player_cards=[9, 8, 10], dealer_up=[6], player_hand=["Return", "Goal_27"])
        ret = odds.trump_what_if(v, "Return", ATTACKER)
        self.assertGreater(ret.gain, 0.5)      # 27 -> 17
        goal = odds.trump_what_if(v, "Goal_27", ATTACKER)
        self.assertGreater(goal.gain, 0.5)     # 27 becomes a perfect total

    def test_remove_takes_dealer_card_out(self):
        v = View(player_cards=[9, 10], dealer_up=[11, 3], player_hand=["Remove"])
        adv = odds.trump_what_if(v, "Remove", ATTACKER)
        self.assertIsNotNone(adv.outcome)
        self.assertIn("3", adv.detail)

    def test_advice_is_sorted(self):
        v = View(player_cards=[9, 8, 10], dealer_up=[6], player_hand=["Happiness", "Return", "BetUp_1p"])
        gains = [a.gain for a in odds.advise_trumps(v, ATTACKER)]
        known = [g for g in gains if g is not None]
        self.assertEqual(known, sorted(known, reverse=True))
        self.assertIsNone(gains[-1])

    def test_shield_assault_removes_shields_in_what_if(self):
        v = View(player_cards=[7, 8], dealer_up=[9],
                 player_table=["BetDown_1", "BetDown_1", "BetDown_1"],
                 dealer_table=["BetUp_2"],
                 player_hand=["ShieldAssault", "ShieldAssault_p"])
        sa = odds.trump_what_if(v, "ShieldAssault", ATTACKER)
        self.assertIn("Removes 3 Shields", sa.detail)
        self.assertIn("you 3 / dealer 4", sa.detail)
        expected = odds.analyze(View(player_cards=[7, 8], dealer_up=[9],
                                     player_table=["ShieldAssault"], dealer_table=["BetUp_2"],
                                     player_hand=["ShieldAssault_p"]), ATTACKER)
        exp_best = expected.draw if expected.best == "draw" else expected.stay
        self.assertAlmostEqual(sa.outcome.ev, exp_best.ev)

        sap = odds.trump_what_if(v, "ShieldAssault_p", ATTACKER)
        self.assertIn("Removes 2 Shields", sap.detail)
        self.assertIn("you 2 / dealer 6", sap.detail)

    def test_escape_dead_silence_curse_and_oblivion_scored(self):
        v = View(player_cards=[9, 8, 6], dealer_up=[10],
                 player_hand=["Escape", "DeadSilence", "Curse", "Oblivion"])
        base = odds.analyze(v, ATTACKER)
        base_best = base.draw if base.best == "draw" and base.draw is not None else base.stay

        esc = odds.trump_what_if(v, "Escape", ATTACKER)
        self.assertIsNotNone(esc.outcome)
        self.assertGreater(esc.gain, 0.5)

        ds = odds.trump_what_if(View(player_cards=[7, 8], dealer_up=[9], player_hand=["DeadSilence"]),
                                "DeadSilence", BOSS)
        self.assertIsNotNone(ds.outcome)
        self.assertGreater(ds.gain, 0.0)

        curse = odds.trump_what_if(View(player_cards=[7, 8], dealer_up=[9], player_hand=["Curse"]),
                                   "Curse", ATTACKER)
        self.assertIsNotNone(curse.outcome)
        self.assertIn("highest card", curse.detail)

        blocked_curse = odds.trump_what_if(View(player_cards=[7, 8], dealer_up=[9],
                                                player_table=["DeadSilence"], player_hand=["Curse"]),
                                           "Curse", ATTACKER)
        self.assertIsNone(blocked_curse.outcome)

        obl = odds.trump_what_if(v, "Oblivion", ATTACKER)
        self.assertIsNotNone(obl.outcome)
        self.assertAlmostEqual(obl.outcome.ev, 0.0)
        self.assertAlmostEqual(obl.gain, -base_best.ev)

    def test_return_keeps_returned_card_out_of_dealer_belief(self):
        v = View(player_cards=[9, 10], dealer_up=[6], player_hand=["Return"])
        init_belief = v.hidden_belief()
        self.assertNotIn(10, init_belief)
        adv = odds.trump_what_if(v, "Return", OPPONENTS["tricky_p"].settings)
        expected = odds.analyze(View(player_cards=[9], dealer_up=[6], belief=init_belief),
                                OPPONENTS["tricky_p"].settings)
        exp_best = expected.draw if expected.best == "draw" else expected.stay
        self.assertAlmostEqual(adv.outcome.ev, exp_best.ev)
        # Returning with belief=None would have polluted belief with 10 and given a different EV
        buggy = odds.analyze(View(player_cards=[9], dealer_up=[6]), OPPONENTS["tricky_p"].settings)
        self.assertNotAlmostEqual(adv.outcome.ev, buggy.draw.ev, places=2)

        # Two-Up+ with no dealer face-up card still scores its +2 bet
        v_empty = View(player_cards=[9, 10], dealer_up=[], player_hand=["BetUp_2x"])
        tup = odds.trump_what_if(v_empty, "BetUp_2x", ATTACKER)
        self.assertIsNotNone(tup.outcome)
        self.assertIn("dealer 3", tup.detail)


class ReaderTablesTest(unittest.TestCase):
    def test_opening_totals(self):
        t = odds.opening_total_odds()
        self.assertAlmostEqual(sum(t.values()), 1.0)
        self.assertEqual(min(t), 3)
        self.assertEqual(max(t), 21)
        self.assertAlmostEqual(t[3], 2 / 110)

    def test_opening_bust(self):
        b = odds.opening_bust_odds()
        self.assertEqual(b[10], 0.0)                  # 11 is the highest card
        self.assertAlmostEqual(b[21], 1.0)
        values = [b[t] for t in sorted(b)]
        self.assertEqual(values, sorted(values))      # never falls as the total rises


if __name__ == "__main__":
    unittest.main()
