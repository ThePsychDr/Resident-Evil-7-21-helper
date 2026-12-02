"""Core rules of a round of 21.

A round uses the eleven cards 1-11, one of each. Each side gets two cards: the first
is face-down (only its owner sees it), the second face-up. Every later card is drawn
face-up. The player acts first; each turn a side draws a card or stays, and the round
ends when both sides stay one after the other. Going over the target does not end the
round. Closest to the target without going over wins; if both go over, the lower
total wins; equal totals tie. The loser takes damage equal to their bet.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterable, List, Optional, Sequence, Tuple

from .data import CARD_VALUES, DEFAULT_TARGET, TRUMPS

# Where a card taken by Remove / Two-Up+ goes. The data names the removal type
# "Remove" (as opposed to Return, which sends your own card back to the deck), and
# the v1 helper treats removed cards as out of play for the rest of the round.
# Set True to model removed cards going back into the deck instead. In the game's code a
# removed card carries an isRemoved flag: the dealer's total skips such cards, but the
# deck share it rates its next card by and your face-up total don't check the flag.
REMOVED_CARDS_RETURN_TO_DECK = False

BASE_BET = 1

WIN, TIE, LOSS = 1, 0, -1


def outcome(player_total: int, dealer_total: int, target: int = DEFAULT_TARGET) -> int:
    """WIN, TIE or LOSS from the player's side."""
    p_bust = player_total > target
    d_bust = dealer_total > target
    if p_bust and d_bust:
        # both over: the lower total (smaller overshoot) wins
        if player_total < dealer_total:
            return WIN
        if player_total > dealer_total:
            return LOSS
        return TIE
    if p_bust:
        return LOSS
    if d_bust:
        return WIN
    if player_total > dealer_total:
        return WIN
    if player_total < dealer_total:
        return LOSS
    return TIE


def best_card(total: int, deck: Iterable[int], target: int = DEFAULT_TARGET) -> Optional[int]:
    """The card Perfect Draw (and Love Your Enemy, for the other side) takes.

    The highest card that keeps the total at or under the target; if every card
    goes over, the lowest card.
    """
    deck = list(deck)
    if not deck:
        return None
    fits = [c for c in deck if total + c <= target]
    return max(fits) if fits else min(deck)


def highest_card(deck: Iterable[int]) -> Optional[int]:
    """The card Curse forces on its victim."""
    deck = list(deck)
    return max(deck) if deck else None


# ------------------------------------------------------------------ table effects

@dataclass
class TableEffects:
    target: int
    player_bet: int
    dealer_bet: int
    player_can_draw: bool
    dealer_can_draw: bool
    player_can_trump: bool
    dealer_can_trump: bool
    player_escape: bool
    dealer_escape: bool


def _bet_on_opponent(key: str, victim_hand_size: int) -> int:
    t = TRUMPS[key]
    if t.bet_type == "BetUp":
        return t.bet_num
    if t.bet_type == "SP_BetUp_21":
        return 21
    if t.bet_type == "SP_Desire":
        return victim_hand_size // 2
    if t.bet_type == "SP_Desire_p":
        return victim_hand_size
    return 0


def _bet_on_self(key: str) -> int:
    t = TRUMPS[key]
    if t.bet_type == "MyBetDown":
        return t.bet_num            # stored negative
    if t.bet_type == "SP_Conjuring":
        return 1
    return 0


def table_effects(player_table: Sequence[str], dealer_table: Sequence[str],
                  player_hand_size: int = 0, dealer_hand_size: int = 0) -> TableEffects:
    """Target, bets and blocks that follow from the trumps on both tables."""
    target = DEFAULT_TARGET
    for key in list(player_table) + list(dealer_table):
        if TRUMPS[key].goal:
            target = TRUMPS[key].goal
    desperation = any(TRUMPS[k].bet_type == "SP_Desperation" for k in list(player_table) + list(dealer_table))

    player_bet = BASE_BET
    player_bet += sum(_bet_on_opponent(k, player_hand_size) for k in dealer_table)
    player_bet += sum(_bet_on_self(k) for k in player_table)
    dealer_bet = BASE_BET
    dealer_bet += sum(_bet_on_opponent(k, dealer_hand_size) for k in player_table)
    dealer_bet += sum(_bet_on_self(k) for k in dealer_table)
    if desperation:
        player_bet += 100
        dealer_bet += 100

    return TableEffects(
        target=target,
        player_bet=max(0, player_bet),
        dealer_bet=max(0, dealer_bet),
        player_can_draw=not any(TRUMPS[k].block_take for k in dealer_table),
        dealer_can_draw=not any(TRUMPS[k].block_take for k in player_table),
        player_can_trump=not any(TRUMPS[k].block_item for k in dealer_table),
        dealer_can_trump=not any(TRUMPS[k].block_item for k in player_table),
        player_escape=any(TRUMPS[k].escape for k in player_table),
        dealer_escape=any(TRUMPS[k].escape for k in dealer_table),
    )


def damage(result: int, fx: TableEffects) -> Tuple[int, int]:
    """(damage to player, damage to dealer) for a finished round."""
    if result == WIN:
        return 0, (0 if fx.dealer_escape else fx.dealer_bet)
    if result == LOSS:
        return (0 if fx.player_escape else fx.player_bet), 0
    return 0, 0


def unseen_cards(seen: Iterable[int]) -> List[int]:
    """Cards not in `seen` (seen may include dead cards)."""
    seen = set(seen)
    return [c for c in CARD_VALUES if c not in seen]


def check_cards(cards: Iterable[int]) -> None:
    """Raise ValueError unless the cards are distinct values 1-11."""
    cards = list(cards)
    for c in cards:
        if c not in CARD_VALUES:
            raise ValueError(f"card {c} is not 1-11")
    if len(set(cards)) != len(cards):
        dupes = sorted({c for c in cards if cards.count(c) > 1})
        raise ValueError(f"each card exists once per round; repeated: {dupes}")


@dataclass
class Side:
    """One side of a round with full information (used by the simulator)."""
    cards: List[int] = field(default_factory=list)    # cards[0] is face-down
    table: List[str] = field(default_factory=list)    # trumps on the table, oldest first
    trumps: List[str] = field(default_factory=list)   # trumps in hand
    pool: Optional[str] = None                         # where this side's new trumps come from
    played_this_round: int = 0

    @property
    def total(self) -> int:
        return sum(self.cards)

    @property
    def visible_total(self) -> int:
        return sum(self.cards[1:])

    @property
    def face_up(self) -> List[int]:
        return self.cards[1:]
