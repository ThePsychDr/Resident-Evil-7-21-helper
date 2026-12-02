import unittest

from re7_21 import rules
from re7_21.rules import LOSS, TIE, WIN, outcome, table_effects


class OutcomeTest(unittest.TestCase):
    def test_closest_without_going_over_wins(self):
        self.assertEqual(outcome(20, 19), WIN)
        self.assertEqual(outcome(17, 21), LOSS)
        self.assertEqual(outcome(18, 18), TIE)

    def test_going_over_loses_to_a_side_that_did_not(self):
        self.assertEqual(outcome(22, 12), LOSS)
        self.assertEqual(outcome(5, 30), WIN)

    def test_both_over_the_lower_total_wins(self):
        self.assertEqual(outcome(23, 25), WIN)
        self.assertEqual(outcome(26, 22), LOSS)
        self.assertEqual(outcome(24, 24), TIE)

    def test_target_moves_with_go_for(self):
        self.assertEqual(outcome(18, 17, target=17), LOSS)
        self.assertEqual(outcome(24, 21, target=24), WIN)
        self.assertEqual(outcome(26, 27, target=27), LOSS)


class CardChoiceTest(unittest.TestCase):
    def test_best_card_is_highest_that_fits(self):
        self.assertEqual(rules.best_card(15, [2, 6, 7, 9]), 6)
        self.assertEqual(rules.best_card(15, [2, 6, 7, 9], target=24), 9)

    def test_best_card_when_everything_goes_over(self):
        self.assertEqual(rules.best_card(20, [3, 5, 9]), 3)
        self.assertIsNone(rules.best_card(20, []))

    def test_highest_card(self):
        self.assertEqual(rules.highest_card([4, 11, 2]), 11)

    def test_check_cards(self):
        rules.check_cards([1, 11, 5])
        with self.assertRaises(ValueError):
            rules.check_cards([3, 3])
        with self.assertRaises(ValueError):
            rules.check_cards([12])


class TableEffectsTest(unittest.TestCase):
    def test_base_bets_and_target(self):
        fx = table_effects([], [])
        self.assertEqual((fx.target, fx.player_bet, fx.dealer_bet), (21, 1, 1))
        self.assertTrue(fx.player_can_draw and fx.dealer_can_draw)

    def test_bet_up_raises_the_other_side(self):
        fx = table_effects(["BetUp_2p", "BetUp_1p"], ["PerfectDraw_p"])
        self.assertEqual(fx.dealer_bet, 1 + 2 + 1)
        self.assertEqual(fx.player_bet, 1 + 5)

    def test_shields_lower_your_own_bet_not_below_zero(self):
        self.assertEqual(table_effects(["BetDown_1"], ["BetUp_2"]).player_bet, 1 + 2 - 1)
        self.assertEqual(table_effects(["BetDown_2", "BetDown_1"], []).player_bet, 0)

    def test_special_bets(self):
        # Desire: half the victim's hand; Desire+: all of it
        self.assertEqual(table_effects([], ["Desire"], player_hand_size=5).player_bet, 1 + 2)
        self.assertEqual(table_effects([], ["Desire_p"], player_hand_size=5).player_bet, 1 + 5)
        self.assertEqual(table_effects([], ["Conjuring"]).dealer_bet, 2)
        self.assertEqual(table_effects([], ["BetUp_21"]).player_bet, 22)
        fx = table_effects(["Desperation"], [])
        self.assertEqual((fx.player_bet, fx.dealer_bet, fx.dealer_can_draw), (101, 101, False))

    def test_goal_blocks_and_escape(self):
        fx = table_effects(["Goal_24"], ["DeadSilence", "Destroy_pp", "Escape"])
        self.assertEqual(fx.target, 24)
        self.assertFalse(fx.player_can_draw)
        self.assertFalse(fx.player_can_trump)
        self.assertTrue(fx.dealer_escape)
        self.assertEqual(rules.damage(WIN, fx), (0, 0))
        self.assertEqual(rules.damage(LOSS, fx), (1, 0))


if __name__ == "__main__":
    unittest.main()
