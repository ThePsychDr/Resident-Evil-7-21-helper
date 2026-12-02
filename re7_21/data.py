"""Derived tables for the "21" card game (Banned Footage Vol. 2).

Everything here was read out of the game's own data files and transcribed by hand
into plain tables: the trump parameter table, the dealer and player trump pools,
the dealer AI settings and the scripted opening deals. No game files ship with this
project.

Each trump records which effect fields the data sets. Effects whose maths lives in
the game's code rather than its data (the SP_* types, Happiness) carry
`verified=False`; their text follows the in-game card text and should be checked in
game before anyone relies on the exact numbers.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

CARD_VALUES: Tuple[int, ...] = tuple(range(1, 12))  # one of each, 1..11, every round
DEFAULT_TARGET = 21


# --------------------------------------------------------------------------- trumps

@dataclass(frozen=True)
class Trump:
    id: int                   # ItemType enum value
    key: str                  # internal name (ItemType enum)
    name: str                 # name shown on the card in game
    text: str                 # what it does
    persists: bool            # stays on the table (TableStayTime -1) vs one-shot (0.5)
    bet_type: str = "NoUse"   # BetUp / MyBetDown / SP_*
    bet_num: int = 0
    draw_type: str = "NoUse"  # Normal / SP_PerfectDraw / SP_Gift / SP_Curse
    draw_no: int = 0
    remove_type: str = "NoUse"     # card removal: Remove (opponent's last face-up) / Return (own)
    item_remove: str = "NoUse"     # table-trump removal: Last / All / TableGoal / MyBetDown
    item_remove_num: int = 0
    hand_remove: str = "NoUse"     # hand-trump removal: Mine / MineHalf / YoursHalf / YoursAll
    hand_remove_num: int = 0
    exchange: bool = False
    goal: int = 0
    block_take: bool = False       # opponent can't draw cards while on the table
    block_item: bool = False       # opponent can't play trumps while on the table
    replace: bool = False          # draw a trump after each trump you play
    escape: bool = False
    force_round_end: bool = False
    mindshift_uses: int = 0        # trumps the victim must play to clear Mind Shift
    verified: bool = True          # False: effect size is in the game's code, not its data
    note: str = ""


def _t(id, key, name, text, persists, **kw) -> Trump:
    return Trump(id=id, key=key, name=name, text=text, persists=persists, **kw)


_TRUMP_LIST: List[Trump] = [
    _t(10, "BetUp_1p", "One-Up", "Opponent's bet +1 while on the table.", True,
       bet_type="BetUp", bet_num=1,
       note="Card text also says 'draw 1 trump card'; that part is not in the data."),
    _t(11, "BetUp_2", "Two-Up", "Opponent's bet +2 while on the table.", True,
       bet_type="BetUp", bet_num=2, note="Story-mode copy of Two-Up."),
    _t(12, "BetUp_2p", "Two-Up", "Opponent's bet +2 while on the table.", True,
       bet_type="BetUp", bet_num=2, note="Survival copy of Two-Up (same data as BetUp_2)."),
    _t(13, "BetUp_2x", "Two-Up+",
       "Remove your opponent's last face-up card from their hand. Opponent's bet +2 while on the table.", True,
       bet_type="BetUp", bet_num=2, remove_type="Remove"),
    _t(15, "BetDown_1", "Shield", "Your bet -1 while on the table.", True,
       bet_type="MyBetDown", bet_num=-1),
    _t(16, "BetDown_2", "Shield+", "Your bet -2 while on the table.", True,
       bet_type="MyBetDown", bet_num=-2),
    _t(20, "BetUp_21", "Twenty-One Up", "Opponent's bet +21 while on the table.", True,
       bet_type="SP_BetUp_21", verified=False,
       note="Special bet type; the +21 and any exactly-21 exception live in code. Check in game."),
    _t(30, "Draw_2", "2 Card", "Draw the 2 if it is still in the deck; otherwise nothing happens.", False,
       draw_type="Normal", draw_no=2),
    _t(31, "Draw_3", "3 Card", "Draw the 3 if it is still in the deck; otherwise nothing happens.", False,
       draw_type="Normal", draw_no=3),
    _t(32, "Draw_4", "4 Card", "Draw the 4 if it is still in the deck; otherwise nothing happens.", False,
       draw_type="Normal", draw_no=4),
    _t(33, "Draw_5", "5 Card", "Draw the 5 if it is still in the deck; otherwise nothing happens.", False,
       draw_type="Normal", draw_no=5),
    _t(34, "Draw_6", "6 Card", "Draw the 6 if it is still in the deck; otherwise nothing happens.", False,
       draw_type="Normal", draw_no=6),
    _t(35, "Draw_7", "7 Card", "Draw the 7 if it is still in the deck; otherwise nothing happens.", False,
       draw_type="Normal", draw_no=7),
    _t(36, "Draw_2p", "2 Card", "Draw the 2 if it is still in the deck; otherwise nothing happens.", False,
       draw_type="Normal", draw_no=2, note="Dealer-pool copy (same data as Draw_2)."),
    _t(37, "Draw_3p", "3 Card", "Draw the 3 if it is still in the deck; otherwise nothing happens.", False,
       draw_type="Normal", draw_no=3, note="Dealer-pool copy (same data as Draw_3)."),
    _t(38, "Draw_4p", "4 Card", "Draw the 4 if it is still in the deck; otherwise nothing happens.", False,
       draw_type="Normal", draw_no=4, note="Dealer-pool copy (same data as Draw_4)."),
    _t(39, "Draw_5p", "5 Card", "Draw the 5 if it is still in the deck; otherwise nothing happens.", False,
       draw_type="Normal", draw_no=5, note="Dealer-pool copy (same data as Draw_5)."),
    _t(40, "Draw_6p", "6 Card", "Draw the 6 if it is still in the deck; otherwise nothing happens.", False,
       draw_type="Normal", draw_no=6, note="Dealer-pool copy (same data as Draw_6)."),
    _t(41, "Draw_7p", "7 Card", "Draw the 7 if it is still in the deck; otherwise nothing happens.", False,
       draw_type="Normal", draw_no=7, note="Dealer-pool copy (same data as Draw_7)."),
    _t(45, "PerfectDraw", "Perfect Draw", "Draw the best card left in the deck.", False,
       draw_type="SP_PerfectDraw"),
    _t(46, "PerfectDraw_x", "Ultimate Draw", "Draw the best card left in the deck.", False,
       draw_type="SP_PerfectDraw", verified=False,
       note="Same data as Perfect Draw. The card text's extra trump draws are not in the data."),
    _t(47, "PerfectDraw_p", "Perfect Draw+",
       "Draw the best card left in the deck. Opponent's bet +5 while on the table.", True,
       bet_type="BetUp", bet_num=5, draw_type="SP_PerfectDraw"),
    _t(50, "Gift", "Love Your Enemy", "Your opponent draws the best card left in the deck for them.", False,
       draw_type="SP_Gift"),
    _t(51, "SPChange", "Trump Switch", "Discard 2 of your trumps at random, then draw 3 trumps.", False,
       hand_remove="Mine", hand_remove_num=2, verified=False,
       note="The discard is data; the number drawn is code-side."),
    _t(52, "SPChange_p", "Trump Switch+", "Discard 1 of your trumps at random, then draw 4 trumps.", False,
       hand_remove="Mine", hand_remove_num=1, verified=False,
       note="The discard is data; the number drawn is code-side."),
    _t(53, "Exchange", "Exchange", "Swap the last face-up cards drawn by you and your opponent.", False,
       exchange=True),
    _t(54, "Return", "Return", "Return your last face-up card to the deck.", False,
       remove_type="Return"),
    _t(55, "Remove", "Remove", "Remove your opponent's last face-up card from their hand.", False,
       remove_type="Remove",
       note="RemoveType 'Remove' vs 'Return'. Whether a removed card is dead or goes back to the "
            "deck is the one open card-flow question; see rules.REMOVED_CARDS_RETURN_TO_DECK."),
    _t(56, "Destroy", "Destroy", "Remove the last trump your opponent put on the table.", False,
       item_remove="Last", item_remove_num=1),
    _t(57, "Destroy_p", "Destroy+", "Remove every trump your opponent has on the table.", False,
       item_remove="All"),
    _t(58, "Destroy_pp", "Destroy++",
       "Remove every trump your opponent has on the table; they can't play trumps while this is on the table.",
       True, item_remove="All", block_item=True),
    _t(59, "Replace", "Harvest", "Draw a trump after each trump you play while this is on the table.", True,
       replace=True, verified=False,
       note="Internal name Replace (IsItemReplace). The English name is matched from the effect."),
    _t(60, "Desperation", "Desperation",
       "Both bets +100. Your opponent can't draw cards while this is on the table.", True,
       bet_type="SP_Desperation", block_take=True, verified=False,
       note="The draw block is data; the +100 is code-side."),
    _t(61, "ShieldAssault", "Shield Assault",
       "Remove 3 of your Shields from the table. Opponent's bet +3 while on the table.", True,
       bet_type="BetUp", bet_num=3, item_remove="MyBetDown", item_remove_num=3),
    _t(62, "ShieldAssault_p", "Shield Assault+",
       "Remove 2 of your Shields from the table. Opponent's bet +5 while on the table.", True,
       bet_type="BetUp", bet_num=5, item_remove="MyBetDown", item_remove_num=2),
    _t(63, "Happiness", "Happiness", "Both players draw 1 trump.", False, verified=False,
       note="Carries no effect fields at all; the effect is code-side."),
    _t(64, "MindShift", "Mind Shift",
       "Opponent loses half their trumps at round end unless they play 2 trumps this round.", True,
       hand_remove="YoursHalf", mindshift_uses=2),
    _t(65, "MindShift_p", "Mind Shift+",
       "Opponent loses all their trumps at round end unless they play 3 trumps this round.", True,
       hand_remove="YoursAll", mindshift_uses=3),
    _t(66, "Desire", "Desire", "Opponent's bet + half the trumps in their hand while on the table.", True,
       bet_type="SP_Desire", verified=False),
    _t(67, "Desire_p", "Desire+", "Opponent's bet + the trumps in their hand while on the table.", True,
       bet_type="SP_Desire_p", verified=False),
    _t(68, "Escape", "Escape", "If you lose while this is on the table, you take no damage.", True,
       escape=True),
    _t(69, "DeadSilence", "Dead Silence", "Your opponent can't draw cards while this is on the table.", True,
       block_take=True),
    _t(70, "Oblivion", "Oblivion", "Ends the round at once with no result; a new round starts.", True,
       force_round_end=True),
    _t(71, "Conjuring", "Conjure", "Draw 3 trumps. Your own bet +1 while on the table.", True,
       bet_type="SP_Conjuring", verified=False),
    _t(72, "BlackMagic", "Black Magic",
       "Discard half of your trumps. Draw the best card left in the deck. "
       "Opponent's bet +10 while on the table.", True,
       bet_type="BetUp", bet_num=10, draw_type="SP_PerfectDraw", hand_remove="MineHalf"),
    _t(73, "Curse", "Curse",
       "Discard 1 of your trumps. Your opponent draws the highest card left in the deck.", False,
       draw_type="SP_Curse", hand_remove="Mine", hand_remove_num=1),
    _t(80, "Goal_24", "Go for 24", "Closest to 24 wins while on the table. Replaces other Go For cards.", True,
       item_remove="TableGoal", goal=24),
    _t(81, "Goal_27", "Go for 27", "Closest to 27 wins while on the table. Replaces other Go For cards.", True,
       item_remove="TableGoal", goal=27),
    _t(82, "Goal_17", "Go for 17", "Closest to 17 wins while on the table. Replaces other Go For cards.", True,
       item_remove="TableGoal", goal=17),
]

TRUMPS: Dict[str, Trump] = {t.key: t for t in _TRUMP_LIST}
TRUMPS_BY_ID: Dict[int, Trump] = {t.id: t for t in _TRUMP_LIST}


def trump(key_or_name: str) -> Trump:
    """Look a trump up by internal key or in-game name (case-insensitive).

    In-game names shared by two keys (Two-Up, the N Card trumps) resolve to the
    lower id; the effects are identical.
    """
    if key_or_name in TRUMPS:
        return TRUMPS[key_or_name]
    want = _norm(key_or_name)
    for t in _TRUMP_LIST:
        if _norm(t.key) == want:
            return t
    for t in _TRUMP_LIST:
        if _norm(t.name) == want:
            return t
    for alias, key in _ALIASES.items():
        if _norm(alias) == want:
            return TRUMPS[key]
    raise KeyError(f"unknown trump: {key_or_name!r}")


def _norm(s: str) -> str:
    return "".join(ch for ch in s.lower() if ch.isalnum() or ch == "+")


# Names used by the v1 helper and common shorthand.
_ALIASES: Dict[str, str] = {
    "Shield Plus": "BetDown_2",
    "Two Up Plus": "BetUp_2x",
    "Perfect Draw Plus": "PerfectDraw_p",
    "Go 17": "Goal_17", "Go 24": "Goal_24", "Go 27": "Goal_27",
    "Conjuring": "Conjuring",
    "Gift": "Gift",
    "Replace": "Replace",
    "21 Up": "BetUp_21",
    "Destroy Plus": "Destroy_p",
    "Trump Switch Plus": "SPChange_p",
}


# --------------------------------------------------------------------- trump pools

# Draw pools used when a side is dealt a random trump. Entry order as stored.
POOLS: Dict[str, List[str]] = {
    "BankerTestTable": ["BetUp_2", "BetUp_2", "Draw_4", "Draw_4", "Draw_5", "Remove", "Remove", "BetUp_2"],
    "BankerTable_StorySaw": ["Destroy", "Destroy", "BetUp_2", "Remove", "Remove", "Goal_24"],
    "PlayerTestTable": ["BetUp_2", "BetUp_2", "Remove", "Remove", "Return", "Draw_3", "Draw_4", "Draw_5",
                        "Return"],
    "Survival_1_AttackerItemTable": ["BetUp_1p", "BetUp_1p", "BetUp_1p", "Draw_2p", "Draw_4p", "Draw_6p"],
    "Survival_11_AttackerWeekItemTable": ["BetUp_1p", "BetUp_21", "BetUp_21", "BetUp_2p", "Draw_4p",
                                          "Draw_6p"],
    "Survival_2_DefenceItemTable": ["BetDown_1"] * 7,
    "Survival_21": ["BetDown_1"] * 6 + ["BetUp_1p"] * 2,
    "Survival_3_TrickyItemTable": ["Desire", "Desire", "MindShift", "MindShift", "MindShift", "Return",
                                   "Happiness", "Happiness", "Happiness"],
    "Survival_4_MoldedItemTable": ["Conjuring", "Conjuring", "Curse", "Curse", "BetUp_2p", "BetUp_2p",
                                   "Goal_17", "Goal_17", "BlackMagic", "Curse", "BlackMagic", "Destroy_p"],
    "5_Attacker_p": ["BetUp_2p", "BetUp_2p", "Draw_2p", "Draw_3p", "Draw_4p", "Draw_5p", "BetUp_21",
                     "BetUp_2p", "BetUp_2p"],
    "6_Defence_p": ["BetDown_1", "BetDown_1", "BetDown_1", "BetDown_1", "ShieldAssault_p", "SPChange_p",
                    "BetUp_2p", "BetUp_2p", "BetDown_1", "BetDown_1"],
    "7_Tricky_p": ["Happiness", "Happiness", "Happiness", "Happiness", "MindShift_p", "MindShift_p",
                   "MindShift_p", "Desire_p", "Desire_p", "MindShift_p", "Goal_24"],
    "8_LassBoss": ["DeadSilence", "DeadSilence", "BetUp_2x", "BetUp_2x", "BetUp_2x", "PerfectDraw_x",
                   "PerfectDraw_x", "PerfectDraw_x", "PerfectDraw_p"],
    "9_Rare": ["Escape"],
    "Survival_PL_Table": (["BetUp_2p"] * 10 + ["Return"] * 4 + ["Remove"] * 4 + ["BetUp_2p"]
                          + ["BetDown_1"] * 3 + ["SPChange"] * 3 + ["Draw_2", "BetUp_2p", "Draw_3", "Draw_4",
                                                                   "Draw_5", "Draw_5", "Draw_6", "Draw_6",
                                                                   "Draw_7", "PerfectDraw", "PerfectDraw"]
                          + ["Destroy"] * 4),
}


def pool_odds(pool_name: str) -> Dict[str, float]:
    """Chance that one random draw from a pool is each trump."""
    pool = POOLS[pool_name]
    out: Dict[str, float] = {}
    for key in pool:
        out[key] = out.get(key, 0.0) + 1.0 / len(pool)
    return dict(sorted(out.items(), key=lambda kv: (-kv[1], kv[0])))


# ------------------------------------------------------------------ dealer settings

@dataclass(frozen=True)
class DealerSettings:
    """The dealer's hit/stand settings (one block per opponent in the game data)."""
    take_card_border: int          # BankerTakeCardBorder
    hand_good_border: int = 18     # BankerHandGoodBorder (18 for every opponent)
    chicken: bool = False          # IsBankerChicken
    player_good: Tuple[int, int] = (0, 21)   # PlayerHandGoodLow/HighBorder
    player_bad: Tuple[int, int] = (0, 21)    # PlayerHandBadLow/HighBorder


_PLAIN = dict(player_good=(0, 21), player_bad=(0, 21))
_SHARP = dict(player_good=(9, 13), player_bad=(5, 18))


@dataclass(frozen=True)
class Opponent:
    key: str
    name: str                 # how players know them
    mode: str                 # "story", "survival", "survival+" or "both"
    settings: DealerSettings
    pool: Optional[str]       # dealer trump pool
    opening_trumps: Tuple[str, ...] = ()
    note: str = ""


OPPONENTS: Dict[str, Opponent] = {o.key: o for o in [
    Opponent("story_r1", "Hoffman, story round 1 (fingers)", "story",
             DealerSettings(11, chicken=True, **_PLAIN), "BankerTestTable",
             note="Can open with a scripted deal; the helper spots it."),
    Opponent("story_r2", "Hoffman, story round 2 (shock)", "story",
             DealerSettings(14, **_SHARP), "BankerTestTable"),
    Opponent("story_r3", "Hoffman, story round 3 (saw)", "story",
             DealerSettings(14, **_SHARP), "BankerTable_StorySaw",
             note="Can open with a scripted deal; the helper spots it."),
    Opponent("attacker", "Tally Mark Hoffman (Attacker)", "survival",
             DealerSettings(11, **_PLAIN), "Survival_1_AttackerItemTable"),
    Opponent("attacker_w", "Tally Mark Hoffman, weak (Attacker_w)", "survival",
             DealerSettings(17, chicken=True, **_PLAIN), "Survival_11_AttackerWeekItemTable"),
    Opponent("defence", "Barbed Wire Hoffman (Defence)", "survival",
             DealerSettings(12, chicken=True, **_PLAIN), "Survival_2_DefenceItemTable"),
    Opponent("defence_strong", "Barbed Wire Hoffman, strong (Defence pool 21)", "survival",
             DealerSettings(12, chicken=True, **_PLAIN), "Survival_21",
             note="Its own settings block was not found; Defence settings are used."),
    Opponent("tricky", "Bloody Handprints Hoffman (Tricky)", "survival",
             DealerSettings(11, **_PLAIN), "Survival_3_TrickyItemTable"),
    Opponent("molded", "Molded Hoffman (Molded)", "both",
             DealerSettings(11, **_PLAIN), "Survival_4_MoldedItemTable",
             note="Survival boss and the Survival+ mid-boss."),
    Opponent("attacker_p", "Tally Mark Hoffman+ (Attacker_p)", "survival+",
             DealerSettings(14, **_SHARP), "5_Attacker_p"),
    Opponent("defence_p", "Barbed Wire Hoffman+ (Defence_p)", "survival+",
             DealerSettings(14, chicken=True, **_SHARP), "6_Defence_p"),
    Opponent("tricky_p", "Bloody Handprints Hoffman+ (Tricky_p)", "survival+",
             DealerSettings(14, **_SHARP), "7_Tricky_p"),
    Opponent("last_boss", "Undead Hoffman (LastBoss)", "survival+",
             DealerSettings(14, **_SHARP), "8_LassBoss",
             opening_trumps=("PerfectDraw_p", "DeadSilence", "PerfectDraw_x", "Oblivion")),
    Opponent("rare", "Mr. Big Head (Rare)", "survival+",
             DealerSettings(14, **_SHARP), "9_Rare",
             note="The special guest. Rolled by a lottery when the next opponent is picked, only deep in "
                  "a run: 10% in the Survival+ fight changer, 20% in the Survival scene after 6 wins."),
]}

PLAYER_POOLS = {"story": "PlayerTestTable", "survival": "Survival_PL_Table", "survival+": "Survival_PL_Table"}

# Starting HP as the v1 helper used them (fingers / shock rig). Editable in the CLI.
MODES: Dict[str, Dict[str, object]] = {
    "story": {"name": "Normal 21", "player_hp": 10, "opponent_hp": 10, "fights": 1},
    "survival": {"name": "Survival 21", "player_hp": 5, "opponent_hp": 5, "fights": 5},
    "survival+": {"name": "Survival+ 21", "player_hp": 10, "opponent_hp": 10, "fights": 10},
}


# ----------------------------------------------------------------- scripted deals

@dataclass(frozen=True)
class ScriptedOpening:
    player: Tuple[int, int]
    dealer: Tuple[int, int]
    story_round: int          # 1 = fingers, 3 = saw
    source: str               # which list it came from


# Story-mode deals the game places before shuffling the other 7 cards.
# Each list also has fully random entries (all -1), not repeated here.
SCRIPTED_OPENINGS: Tuple[ScriptedOpening, ...] = (
    # round-1 setup FSM (5 scripted entries + 2 random)
    ScriptedOpening((5, 6), (11, 4), 1, "round1_setup"),
    ScriptedOpening((11, 1), (8, 6), 1, "round1_setup"),
    ScriptedOpening((5, 6), (11, 3), 1, "round1_setup"),
    ScriptedOpening((11, 1), (8, 6), 1, "round1_setup"),
    ScriptedOpening((10, 9), (7, 11), 1, "round1_setup"),
    # story scene, finger block
    ScriptedOpening((5, 6), (11, 3), 1, "story_scene"),
    ScriptedOpening((11, 1), (8, 6), 1, "story_scene"),
    ScriptedOpening((2, 11), (8, 7), 1, "story_scene"),
    ScriptedOpening((9, 8), (6, 10), 1, "story_scene"),
    ScriptedOpening((10, 8), (7, 9), 1, "story_scene"),
    ScriptedOpening((2, 11), (8, 7), 1, "story_scene"),
    ScriptedOpening((7, 10), (5, 11), 1, "story_scene"),
    # story scene, saw block
    ScriptedOpening((1, 2), (4, 11), 3, "story_scene"),
)
ROUND1_SETUP_RANDOM_ENTRIES = 2   # the round-1 setup FSM also holds 2 all-random layouts
SAW_SCRIPTED_PRIOR = 0.5          # the saw block's share isn't decoded; an even prior


# ------------------------------------------------------------- achievement rewards

@dataclass(frozen=True)
class Reward:
    achievement: str
    count: int
    reward_type: str   # OpenItem = unlock a trump, AddDrawNum, AddBetNum, Everywhere
    trump: str


REWARDS: Tuple[Reward, ...] = (
    Reward("TotalWin", 5, "OpenItem", "Goal_24"),
    Reward("TotalWin", 15, "OpenItem", "BetUp_2x"),
    Reward("ContinuousPerfectWin", 2, "OpenItem", "BetDown_2"),
    Reward("TotalTwentyOne", 3, "AddDrawNum", "Exchange"),
    Reward("ContinuousTwentyOne", 3, "OpenItem", "Goal_27"),
    Reward("TotalUseItem", 10, "OpenItem", "Exchange"),
    Reward("OneRoundUseItem", 15, "OpenItem", "SPChange_p"),
    Reward("TotalRemove", 10, "OpenItem", "Destroy_p"),
    Reward("TotalRemove", 20, "OpenItem", "Destroy_pp"),
    Reward("BurstWin", 30, "AddDrawNum", "Destroy_pp"),
    Reward("ClearSurvival1", 10, "OpenItem", "PerfectDraw_p"),
    Reward("PerfectClearSurvival1", 50, "OpenItem", "PerfectDraw_x"),
    Reward("PerfectClearSurvival2", 4, "Everywhere", "PerfectDraw_x"),
    Reward("TotalWinSpecialGuest", 1, "AddDrawNum", "BetUp_1p"),
    Reward("TotalWinSpecialGuest", 2, "OpenItem", "Replace"),
)


# ----------------------------------------------------- dealer trump rules (authored)

@dataclass(frozen=True)
class DealerTrumpRule:
    opponent: str          # opponent key, or "story" for all three story rounds
    condition: str         # condition as authored in the dealer FSM
    trump: str             # trump the rule plays (only if the dealer holds it)
    paired_by: str = "block"  # "block": condition and trump sit in one action block;
                              # "neighbour": the trump check follows the condition


# The dealers' authored trump rules. "Unseen by the dealer" means the card is still in
# the deck or is your face-down card. Story rules come from the story common scene.
DEALER_TRUMP_RULES: Tuple[DealerTrumpRule, ...] = (
    DealerTrumpRule("story", "dealer total 13-16 and the 5 unseen by the dealer "
                             "(the item-use check file says 14-16)", "Draw_5"),
    DealerTrumpRule("story", "dealer total 14-16 and the 4 unseen by the dealer", "Draw_4"),
    DealerTrumpRule("story", "you have a bet-up trump on the table", "BetUp_2"),
    DealerTrumpRule("story", "you have a trump on the table and one of them is a bet-up", "Destroy"),
    DealerTrumpRule("story", "dealer total 22-24", "Goal_24"),
    DealerTrumpRule("story", "you stayed instead of taking a card", "Remove"),
    DealerTrumpRule("attacker", "dealer total <= 18 and the 3 unseen by the dealer", "Draw_3p", "neighbour"),
    DealerTrumpRule("attacker", "dealer total <= 17 and the 4 unseen by the dealer", "Draw_4p", "neighbour"),
    DealerTrumpRule("attacker_p", "dealer total <= 16 and the 5 unseen by the dealer", "Draw_5p", "neighbour"),
    DealerTrumpRule("attacker_p", "dealer total <= 17 and the 4 unseen by the dealer", "Draw_4p", "neighbour"),
    DealerTrumpRule("attacker_p", "dealer total <= 18 and the 3 unseen by the dealer", "Draw_3p", "neighbour"),
    DealerTrumpRule("attacker_p", "dealer total <= 19 and the 2 unseen by the dealer", "Draw_2p", "neighbour"),
    DealerTrumpRule("last_boss", "dealer total <= 16 and the 5 unseen by the dealer", "Draw_5p", "neighbour"),
    DealerTrumpRule("last_boss", "dealer total <= 17 and the 4 unseen by the dealer", "Draw_4p", "neighbour"),
)

# The first Survival fight deals the dealer's trumps from the story pool, whichever Hoffman it is.
SURVIVAL_FIRST_FIGHT_POOL = "BankerTestTable"


def dealer_rules(opponent_key: str) -> List[DealerTrumpRule]:
    """The authored trump rules that apply to one opponent."""
    return [r for r in DEALER_TRUMP_RULES
            if r.opponent == opponent_key or (r.opponent == "story" and opponent_key.startswith("story"))]
