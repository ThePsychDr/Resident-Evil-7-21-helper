import unittest

from re7_21 import data
from re7_21.data import OPPONENTS, POOLS, TRUMPS, TRUMPS_BY_ID, trump

ITEM_TYPE_IDS = [10, 11, 12, 13, 15, 16, 20, 30, 31, 32, 33, 34, 35, 36, 37, 38, 39, 40, 41, 45, 46, 47,
                 50, 51, 52, 53, 54, 55, 56, 57, 58, 59, 60, 61, 62, 63, 64, 65, 66, 67, 68, 69, 70, 71, 72,
                 73, 80, 81, 82]

ENUMS = {
    "bet_type": {"NoUse", "BetUp", "MyBetDown", "SP_Desperation", "SP_BetUp_21", "SP_Desire", "SP_Desire_p",
                 "SP_Conjuring"},
    "draw_type": {"NoUse", "Normal", "SP_PerfectDraw", "SP_Gift", "SP_Curse"},
    "remove_type": {"NoUse", "Remove", "Return"},
    "item_remove": {"NoUse", "Last", "All", "TableGoal", "MyBetDown"},
    "hand_remove": {"NoUse", "Mine", "MineHalf", "Yours", "YoursHalf", "YoursAll"},
}


class TrumpTableTest(unittest.TestCase):
    def test_one_entry_per_item_type(self):
        self.assertEqual(len(TRUMPS), 49)
        self.assertEqual(sorted(TRUMPS_BY_ID), ITEM_TYPE_IDS)

    def test_enum_values_are_known(self):
        for t in TRUMPS.values():
            for fld, allowed in ENUMS.items():
                self.assertIn(getattr(t, fld), allowed, f"{t.key}.{fld}")

    def test_spot_checks_against_the_parameter_table(self):
        self.assertEqual((TRUMPS["Remove"].remove_type, TRUMPS["Return"].remove_type), ("Remove", "Return"))
        two_up_plus = TRUMPS["BetUp_2x"]
        self.assertEqual((two_up_plus.bet_type, two_up_plus.bet_num, two_up_plus.remove_type),
                         ("BetUp", 2, "Remove"))
        self.assertEqual((TRUMPS["BetDown_1"].bet_num, TRUMPS["BetDown_2"].bet_num), (-1, -2))
        bm = TRUMPS["BlackMagic"]
        self.assertEqual((bm.bet_num, bm.draw_type, bm.hand_remove), (10, "SP_PerfectDraw", "MineHalf"))
        self.assertEqual((TRUMPS["Curse"].draw_type, TRUMPS["Curse"].hand_remove_num), ("SP_Curse", 1))
        self.assertEqual((TRUMPS["MindShift"].mindshift_uses, TRUMPS["MindShift_p"].mindshift_uses), (2, 3))
        self.assertEqual((TRUMPS["ShieldAssault"].bet_num, TRUMPS["ShieldAssault"].item_remove_num), (3, 3))
        self.assertEqual((TRUMPS["ShieldAssault_p"].bet_num, TRUMPS["ShieldAssault_p"].item_remove_num), (5, 2))
        self.assertTrue(TRUMPS["Destroy_pp"].block_item and TRUMPS["DeadSilence"].block_take)
        self.assertEqual([TRUMPS[k].goal for k in ("Goal_17", "Goal_24", "Goal_27")], [17, 24, 27])
        self.assertEqual([TRUMPS[f"Draw_{n}"].draw_no for n in range(2, 8)], list(range(2, 8)))

    def test_one_shot_and_lasting_trumps(self):
        self.assertFalse(TRUMPS["Remove"].persists)
        self.assertFalse(TRUMPS["Draw_5"].persists)
        self.assertTrue(TRUMPS["BetUp_1p"].persists)
        self.assertTrue(TRUMPS["DeadSilence"].persists)
        self.assertTrue(TRUMPS["PerfectDraw_p"].persists)   # its bet-up stays

    def test_lookup_by_key_name_and_alias(self):
        self.assertEqual(trump("Remove").key, "Remove")
        self.assertEqual(trump("two-up+").key, "BetUp_2x")
        self.assertEqual(trump("Go for 24").key, "Goal_24")
        self.assertEqual(trump("5 card").key, "Draw_5")
        self.assertEqual(trump("Love Your Enemy").key, "Gift")
        self.assertEqual(trump("Shield Plus").key, "BetDown_2")
        with self.assertRaises(KeyError):
            trump("Not A Trump")


class PoolTest(unittest.TestCase):
    SIZES = {"BankerTestTable": 8, "BankerTable_StorySaw": 6, "PlayerTestTable": 9,
             "Survival_1_AttackerItemTable": 6, "Survival_11_AttackerWeekItemTable": 6,
             "Survival_2_DefenceItemTable": 7, "Survival_21": 8, "Survival_3_TrickyItemTable": 9,
             "Survival_4_MoldedItemTable": 12, "5_Attacker_p": 9, "6_Defence_p": 10, "7_Tricky_p": 11,
             "8_LassBoss": 9, "9_Rare": 1, "Survival_PL_Table": 40}

    def test_pool_sizes(self):
        self.assertEqual({k: len(v) for k, v in POOLS.items()}, self.SIZES)

    def test_pool_entries_are_trumps(self):
        for name, pool in POOLS.items():
            for key in pool:
                self.assertIn(key, TRUMPS, name)

    def test_player_pool_counts(self):
        pl = POOLS["Survival_PL_Table"]
        self.assertEqual(pl.count("BetUp_2p"), 12)
        self.assertEqual((pl.count("Return"), pl.count("Remove"), pl.count("Destroy")), (4, 4, 4))
        self.assertEqual(pl.count("PerfectDraw"), 2)

    def test_pool_odds_sum_to_one(self):
        for name in POOLS:
            self.assertAlmostEqual(sum(data.pool_odds(name).values()), 1.0)
        self.assertEqual(data.pool_odds("9_Rare"), {"Escape": 1.0})


class OpponentTest(unittest.TestCase):
    def test_opponents_use_known_pools(self):
        for o in OPPONENTS.values():
            self.assertIn(o.pool, POOLS)
            for k in o.opening_trumps:
                self.assertIn(k, TRUMPS)

    def test_dealer_settings(self):
        self.assertEqual({o.settings.hand_good_border for o in OPPONENTS.values()}, {18})
        borders = {k: (o.settings.take_card_border, o.settings.chicken) for k, o in OPPONENTS.items()}
        self.assertEqual(borders["story_r1"], (11, True))
        self.assertEqual(borders["attacker_w"], (17, True))
        self.assertEqual(borders["defence"], (12, True))
        self.assertEqual(borders["last_boss"], (14, False))
        self.assertEqual(borders["defence_p"], (14, True))

    def test_scripted_openings_are_valid_deals(self):
        for o in data.SCRIPTED_OPENINGS:
            cards = list(o.player) + list(o.dealer)
            self.assertEqual(len(set(cards)), 4)
            self.assertTrue(all(1 <= c <= 11 for c in cards))

    def test_dealer_rules(self):
        for r in data.DEALER_TRUMP_RULES:
            self.assertIn(r.trump, TRUMPS)
            self.assertTrue(r.opponent == "story" or r.opponent in OPPONENTS, r.opponent)
        story = [r.trump for r in data.dealer_rules("story_r3")]
        self.assertEqual(story, ["Draw_5", "Draw_4", "BetUp_2", "Destroy", "Goal_24", "Remove"])
        self.assertEqual(data.dealer_rules("story_r1"), data.dealer_rules("story_r3"))
        self.assertEqual(data.dealer_rules("rare"), [])
        self.assertIn(data.SURVIVAL_FIRST_FIGHT_POOL, POOLS)

    def test_rewards_reference_trumps(self):
        self.assertEqual(len(data.REWARDS), 15)
        for r in data.REWARDS:
            self.assertIn(r.trump, TRUMPS)


if __name__ == "__main__":
    unittest.main()
