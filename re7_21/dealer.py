"""The dealer's hit/stand model.

The game gives every opponent a block of settings (see data.DealerSettings): a
take-card border, a good-hand border of 18 for everyone, a "chicken" flag and two
ranges for reading the player's face-up cards. The settings are exact, and so are
the numbers the game works out each turn before the dealer decides:

* its total (removed cards don't count)
* the share of the cards left in the deck that would keep it at or under the target.
  The game counts the real deck, as if the dealer had seen your face-down card.
* a "good hand" rating: 2 from a total of 18 up, otherwise 1 if that share is at
  least 80%, otherwise 0

Which of those the decision reads is not decoded yet, so the decision below is a
model with the code's own numbers:

* over the target: stay
* under the take-card border: always draw
* at or over the good-hand border: always stay
* in between: a chicken dealer stays; any other dealer draws when at least
  GRAY_ZONE_SAFE_SHARE of the deck is safe (80%, the game's own "good next card"
  threshold; as untested a choice for the decision as any other, so it is a switch)

In the decoded code the borders are compared raw; what a Go For card does to them is
unverified. SHIFT_BORDERS_WITH_TARGET moves them with the target instead. The
player-hand ranges are not used yet.
"""

from __future__ import annotations

from typing import Iterable

from .data import DEFAULT_TARGET, DealerSettings

GRAY_ZONE_SAFE_SHARE = 0.8
SHIFT_BORDERS_WITH_TARGET = False


def wants_card(settings: DealerSettings, dealer_total: int, player_visible_total: int,
               deck: Iterable[int], target: int = DEFAULT_TARGET) -> bool:
    """True if the dealer draws at this point.

    deck: the cards still in the deck (not the player's face-down card).
    """
    if dealer_total > target:
        return False
    shift = target - DEFAULT_TARGET if SHIFT_BORDERS_WITH_TARGET else 0
    if dealer_total < settings.take_card_border + shift:
        return True
    if dealer_total >= settings.hand_good_border + shift:
        return False
    if settings.chicken:
        return False
    deck = list(deck)
    if not deck:
        return False
    safe = sum(1 for c in deck if dealer_total + c <= target)
    return safe / len(deck) >= GRAY_ZONE_SAFE_SHARE


def describe(settings: DealerSettings) -> str:
    s = settings
    zone = ("stays" if s.chicken else
            f"draws when at least {round(GRAY_ZONE_SAFE_SHARE * 100)}% of the deck is safe")
    return (f"always draws under {s.take_card_border}, always stays from {s.hand_good_border}; "
            f"in between it {zone}" + (" (chicken)" if s.chicken else ""))
