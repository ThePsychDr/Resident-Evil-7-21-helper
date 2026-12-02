import random
import unittest

from re7_21 import rules, sim, trumps
from re7_21.data import CARD_VALUES, OPPONENTS, ScriptedOpening


def make_round(player, dealer, deck, dead=()):
    return trumps.Round(player=rules.Side(cards=list(player)), dealer=rules.Side(cards=list(dealer)),
                        deck=list(deck), dead=list(dead))


class DealTest(unittest.TestCase):
    def test_random_deal(self):
        rnd = sim.deal(random.Random(1))
        cards = rnd.player.cards + rnd.dealer.cards + rnd.deck
        self.assertEqual(sorted(cards), list(CARD_VALUES))
        self.assertEqual((len(rnd.player.cards), len(rnd.dealer.cards), len(rnd.deck)), (2, 2, 7))

    def test_scripted_deal(self):
        rnd = sim.deal(random.Random(1), ScriptedOpening((5, 6), (11, 4), 1, "test"))
        self.assertEqual(rnd.player.cards, [5, 6])
        self.assertEqual(rnd.dealer.cards, [11, 4])
        self.assertEqual(sorted(rnd.deck), [1, 2, 3, 7, 8, 9, 10])

    def test_seeded_runs_repeat(self):
        a = [sim.play_round(random.Random(7), OPPONENTS["molded"], sim.threshold_policy(17)).dealer_total
             for _ in range(3)]
        self.assertEqual(len(set(a)), 1)


class RoundTest(unittest.TestCase):
    def test_results_follow_the_rules(self):
        rng = random.Random(2)
        for _ in range(300):
            r = sim.play_round(rng, OPPONENTS["tricky"], sim.threshold_policy(16))
            self.assertEqual(r.result, rules.outcome(r.player_total, r.dealer_total, r.target))
            self.assertEqual(r.player_damage, 1 if r.result == rules.LOSS else 0)
            self.assertEqual(r.dealer_damage, 1 if r.result == rules.WIN else 0)

    def test_dealer_draws_under_its_border(self):
        rng = random.Random(4)
        for _ in range(300):
            r = sim.play_round(rng, OPPONENTS["attacker_w"], lambda v: "stay")
            self.assertTrue(r.dealer_total >= 17, r.dealer_total)

    def test_fight_runs_to_zero(self):
        f = sim.play_fight(random.Random(5), OPPONENTS["attacker"], sim.threshold_policy(17), 5, 5)
        self.assertTrue(f.player_hp == 0 or f.opponent_hp == 0)

    def test_threshold_comparison(self):
        out = sim.compare_thresholds("defence", thresholds=[15, 17], rounds=500)
        for s in out.values():
            self.assertAlmostEqual(s.win + s.tie + s.loss, 1.0)

    def test_engine_policy_runs_rounds(self):
        rng = random.Random(7)
        for _ in range(5):
            r = sim.play_round(rng, OPPONENTS["molded"], sim.engine_policy(), track_belief=True)
            self.assertIn(r.result, (rules.WIN, rules.TIE, rules.LOSS))
            self.assertEqual(r.result, rules.outcome(r.player_total, r.dealer_total, r.target))


class TrumpEffectTest(unittest.TestCase):
    def setUp(self):
        self.rng = random.Random(0)

    def test_draw_named_card(self):
        rnd = make_round([7, 8], [1, 9], [2, 4, 5])
        trumps.play(rnd, "player", "Draw_5", self.rng)
        self.assertEqual(rnd.player.cards, [7, 8, 5])
        trumps.play(rnd, "player", "Draw_6", self.rng)   # not in the deck
        self.assertEqual(rnd.player.cards, [7, 8, 5])

    def test_return_and_remove(self):
        rnd = make_round([7, 8, 6], [1, 9, 3], [2, 4, 5])
        trumps.play(rnd, "player", "Return", self.rng)
        self.assertEqual(rnd.player.cards, [7, 8])
        self.assertIn(6, rnd.deck)
        trumps.play(rnd, "player", "Remove", self.rng)
        self.assertEqual(rnd.dealer.cards, [1, 9])
        self.assertEqual(rnd.dead, [3])
        self.assertNotIn(3, rnd.deck)

    def test_two_up_plus_removes_and_raises(self):
        rnd = make_round([7, 8], [1, 9, 3], [2, 4, 5])
        trumps.play(rnd, "dealer", "BetUp_2x", self.rng)
        self.assertEqual(rnd.player.cards, [7])
        self.assertEqual(rnd.effects().player_bet, 3)

    def test_exchange(self):
        rnd = make_round([7, 8], [1, 9], [2])
        trumps.play(rnd, "player", "Exchange", self.rng)
        self.assertEqual((rnd.player.cards, rnd.dealer.cards), ([7, 9], [1, 8]))

    def test_perfect_draw_and_gift_and_curse(self):
        rnd = make_round([7, 8], [1, 9], [2, 4, 6, 11])
        trumps.play(rnd, "player", "PerfectDraw", self.rng)
        self.assertEqual(rnd.player.cards[-1], 6)         # 15 + 6 = 21
        trumps.play(rnd, "player", "Gift", self.rng)
        self.assertEqual(rnd.dealer.cards[-1], 11)        # 10 + 11 = 21
        trumps.play(rnd, "dealer", "Curse", self.rng)
        self.assertEqual(rnd.player.cards[-1], 4)         # highest left

    def test_destroy_and_goals(self):
        rnd = make_round([7, 8], [1, 9], [2])
        trumps.play(rnd, "dealer", "Goal_17", self.rng)
        trumps.play(rnd, "dealer", "BetUp_1p", self.rng)
        self.assertEqual(rnd.effects().target, 17)
        trumps.play(rnd, "player", "Goal_24", self.rng)  # replaces the dealer's Go for 17
        self.assertEqual(rnd.effects().target, 24)
        self.assertEqual(rnd.dealer.table, ["BetUp_1p"])
        trumps.play(rnd, "player", "Destroy", self.rng)
        self.assertEqual(rnd.dealer.table, [])

    def test_shield_assault_spends_shields(self):
        rnd = make_round([7, 8], [1, 9], [2])
        rnd.dealer.table = ["BetDown_1", "BetDown_1", "BetDown_1", "BetDown_1"]
        trumps.play(rnd, "dealer", "ShieldAssault", self.rng)
        self.assertEqual(rnd.dealer.table, ["BetDown_1", "ShieldAssault"])
        self.assertEqual(rnd.effects().player_bet, 4)

    def test_dead_silence_blocks_draws(self):
        rnd = make_round([7, 8], [1, 9], [2, 5])
        trumps.play(rnd, "dealer", "DeadSilence", self.rng)
        self.assertFalse(rnd.can_draw("player"))
        trumps.play(rnd, "player", "Draw_5", self.rng)
        self.assertEqual(rnd.player.cards, [7, 8])
        r = sim.play_round(self.rng, OPPONENTS["last_boss"], lambda v: "draw", rnd=rnd)
        self.assertEqual(r.player_total, 15)

    def test_oblivion_voids_the_round(self):
        rnd = make_round([7, 8], [1, 9], [2, 5])
        trumps.play(rnd, "dealer", "Oblivion", self.rng)
        r = sim.play_round(self.rng, OPPONENTS["last_boss"], lambda v: "stay", rnd=rnd)
        self.assertTrue(r.void)
        self.assertEqual((r.player_damage, r.dealer_damage), (0, 0))

    def test_mind_shift(self):
        rnd = make_round([7, 8], [1, 9], [2])
        rnd.player.trumps = ["BetUp_2p", "Return", "Remove", "Destroy"]
        trumps.play(rnd, "dealer", "MindShift", self.rng)
        trumps.end_of_round(rnd, self.rng)
        self.assertEqual(len(rnd.player.trumps), 2)       # lost half

        rnd = make_round([7, 8], [1, 9], [2, 3])
        rnd.player.trumps = ["BetUp_2p", "BetUp_2p", "Remove", "Destroy"]
        trumps.play(rnd, "dealer", "MindShift", self.rng)
        trumps.play(rnd, "player", "BetUp_2p", self.rng)
        trumps.play(rnd, "player", "BetUp_2p", self.rng)
        self.assertNotIn("MindShift", rnd.dealer.table)   # two plays cleared it
        trumps.end_of_round(rnd, self.rng)
        self.assertEqual(len(rnd.player.trumps), 2)

    def test_escape(self):
        rnd = make_round([10, 11], [1, 9], [2])
        trumps.play(rnd, "dealer", "Escape", self.rng)
        r = sim.play_round(self.rng, OPPONENTS["rare"], lambda v: "stay", rnd=rnd)
        if r.result == rules.WIN:
            self.assertEqual(r.dealer_damage, 0)

    def test_trump_draws_come_from_the_pool(self):
        side = rules.Side(pool="9_Rare")
        trumps.draw_trumps(self.rng, side, 3)
        self.assertEqual(side.trumps, ["Escape"] * 3)


if __name__ == "__main__":
    unittest.main()
