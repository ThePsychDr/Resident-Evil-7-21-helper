import unittest

from re7_21 import dealer
from re7_21.data import OPPONENTS

ATTACKER = OPPONENTS["attacker"].settings      # draws under 11, stays from 18, not chicken
DEFENCE = OPPONENTS["defence"].settings        # draws under 12, chicken


class DealerModelTest(unittest.TestCase):
    def test_borders(self):
        self.assertTrue(dealer.wants_card(ATTACKER, 10, 0, [11]))       # under the take border: always
        self.assertFalse(dealer.wants_card(ATTACKER, 18, 0, [1, 2]))    # 18 up: always stays
        self.assertFalse(dealer.wants_card(ATTACKER, 23, 0, [1]))       # over the target
        self.assertFalse(dealer.wants_card(DEFENCE, 13, 0, [1, 2]))     # chicken in between

    def test_safe_share_counts_the_deck_only(self):
        # 15 with 1, 2, 3, 4, 10 left: 4 of 5 safe = 80%, so it draws. Counting a face-down 11
        # as unseen too would make it 4 of 6 and a stay; the game counts the real deck.
        self.assertTrue(dealer.wants_card(ATTACKER, 15, 0, [1, 2, 3, 4, 10]))
        self.assertFalse(dealer.wants_card(ATTACKER, 15, 0, [1, 2, 3, 10, 11]))   # 3 of 5

    def test_threshold_is_the_games_80_percent(self):
        self.assertEqual(dealer.GRAY_ZONE_SAFE_SHARE, 0.8)

    def test_borders_stay_raw_under_go_for(self):
        self.assertFalse(dealer.wants_card(ATTACKER, 18, 0, [1, 2], target=24))
        self.assertTrue(dealer.wants_card(ATTACKER, 10, 0, [9, 10], target=17))
        old = dealer.SHIFT_BORDERS_WITH_TARGET
        try:
            dealer.SHIFT_BORDERS_WITH_TARGET = True
            self.assertTrue(dealer.wants_card(ATTACKER, 18, 0, [1, 2], target=24))
        finally:
            dealer.SHIFT_BORDERS_WITH_TARGET = old


if __name__ == "__main__":
    unittest.main()
