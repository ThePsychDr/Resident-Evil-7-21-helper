"""Seedable simulator for rounds, fights and Survival runs.

The shuffle here is Python's own random module, not the game's. The game's deck
can't be reproduced (its shuffle draws from a clock-seeded stream shared with the
rest of the game), so the simulator plays the rules instead: the same deal, turn
order, dealer model, bets and trump effects as the odds engine, over as many rounds
as you like.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional, Sequence

from . import dealer as dealer_model
from . import odds, rules, trumps
from .data import CARD_VALUES, OPPONENTS, Opponent, ScriptedOpening

# A player policy sees an odds.View and returns "draw" or "stay".
Policy = Callable[[odds.View], str]


def threshold_policy(stay_at: int) -> Policy:
    """Draw while your total is under `stay_at` (and you aren't over the target)."""
    def policy(view: odds.View) -> str:
        target = view.effects().target
        return "draw" if view.player_total < min(stay_at, target + 1) else "stay"
    return policy


def engine_policy(noise: float = odds.DEFAULT_DEALER_NOISE) -> Policy:
    """Play the odds engine's best move every turn (slow; for small runs)."""
    def policy(view: odds.View, settings=None) -> str:
        return odds.analyze(view, settings).best
    policy.needs_settings = True
    return policy


@dataclass
class RoundResult:
    result: int                 # rules.WIN / TIE / LOSS from the player's side; None if void
    player_total: int
    dealer_total: int
    target: int
    player_damage: int
    dealer_damage: int
    void: bool
    log: List[str] = field(default_factory=list)


def deal(rng: random.Random, opening: Optional[ScriptedOpening] = None) -> trumps.Round:
    """Shuffle and deal two cards each (face-down first).

    A scripted opening places its four cards first and shuffles the other seven;
    the dealer's first scripted card is taken as its face-down card.
    """
    deck = list(CARD_VALUES)
    rng.shuffle(deck)
    if opening is not None:
        for c in opening.player + opening.dealer:
            deck.remove(c)
        player = rules.Side(cards=list(opening.player))
        dealer = rules.Side(cards=list(opening.dealer))
    else:
        player = rules.Side(cards=[deck.pop(), None])
        dealer = rules.Side(cards=[deck.pop(), None])
        player.cards[1] = deck.pop()
        dealer.cards[1] = deck.pop()
    return trumps.Round(player=player, dealer=dealer, deck=deck)


def player_view(rnd: trumps.Round, belief: Optional[odds.Belief], dealer_stayed: bool) -> odds.View:
    return odds.View(player_cards=list(rnd.player.cards), dealer_up=rnd.dealer.cards[1:],
                     dead=list(rnd.dead), player_table=list(rnd.player.table),
                     dealer_table=list(rnd.dealer.table), player_hand=list(rnd.player.trumps),
                     dealer_hand_size=len(rnd.dealer.trumps), dealer_stayed_last=dealer_stayed,
                     belief=belief)


def play_round(rng: random.Random, opponent: Opponent, policy: Policy,
               rnd: Optional[trumps.Round] = None, opening: Optional[ScriptedOpening] = None,
               track_belief: bool = False, noise: float = 0.0) -> RoundResult:
    """Play one round to the end.

    rnd: a round already dealt (and maybe with trumps played); otherwise a fresh deal.
    track_belief: keep the player's belief about the dealer's face-down card up to
    date from what the player sees (needed by engine_policy, costs time).
    """
    rnd = rnd or deal(rng, opening)
    settings = opponent.settings
    belief = None
    if track_belief:
        belief = player_view(rnd, None, False).hidden_belief()
    passes = 0
    dealer_stayed = False
    turn = "player"
    while passes < 2 and not rnd.void:
        if turn == "player":
            view = player_view(rnd, belief, dealer_stayed)
            if getattr(policy, "needs_settings", False):
                want = policy(view, settings)
            else:
                want = policy(view)
            if want == "draw" and rnd.can_draw("player"):
                card = rnd.deck.pop()
                rnd.player.cards.append(card)
                if belief is not None:
                    belief = odds.observe_card(belief, card)
                passes = 0
            else:
                passes += 1
            turn = "dealer"
        else:
            fx = rnd.effects()
            wants = (rnd.can_draw("dealer") and
                     dealer_model.wants_card(settings, rnd.dealer.total, rnd.player.visible_total,
                                             rnd.deck, fx.target))
            if belief is not None:
                belief = odds.observe_dealer_action(belief, wants, player_view(rnd, belief, False),
                                                    settings, noise=max(noise, 1e-6))
            if wants:
                card = rnd.deck.pop()
                rnd.dealer.cards.append(card)
                if belief is not None:
                    belief = odds.observe_card(belief, card)
                passes = 0
                dealer_stayed = False
            else:
                passes += 1
                dealer_stayed = True
            turn = "player"

    trumps.end_of_round(rnd, rng)
    fx = rnd.effects()
    if rnd.void:
        return RoundResult(None, rnd.player.total, rnd.dealer.total, fx.target, 0, 0, True, rnd.log)
    result = rules.outcome(rnd.player.total, rnd.dealer.total, fx.target)
    pd, dd = rules.damage(result, fx)
    return RoundResult(result, rnd.player.total, rnd.dealer.total, fx.target, pd, dd, False, rnd.log)


@dataclass
class FightResult:
    won: bool
    player_hp: int
    opponent_hp: int
    rounds: int


def play_fight(rng: random.Random, opponent: Opponent, policy: Policy, player_hp: int,
               opponent_hp: int, max_rounds: int = 200) -> FightResult:
    """Rounds against one opponent until someone runs out of HP (cards and bets only)."""
    rounds = 0
    while player_hp > 0 and opponent_hp > 0 and rounds < max_rounds:
        r = play_round(rng, opponent, policy)
        player_hp -= r.player_damage
        opponent_hp -= r.dealer_damage
        rounds += 1
    return FightResult(opponent_hp <= 0 < player_hp, max(player_hp, 0), max(opponent_hp, 0), rounds)


@dataclass
class Summary:
    rounds: int
    win: float
    tie: float
    loss: float
    avg_player_damage: float
    avg_dealer_damage: float


def summarize(results: Sequence[RoundResult]) -> Summary:
    played = [r for r in results if not r.void]
    n = len(played) or 1
    return Summary(
        rounds=len(played),
        win=sum(r.result == rules.WIN for r in played) / n,
        tie=sum(r.result == rules.TIE for r in played) / n,
        loss=sum(r.result == rules.LOSS for r in played) / n,
        avg_player_damage=sum(r.player_damage for r in played) / n,
        avg_dealer_damage=sum(r.dealer_damage for r in played) / n,
    )


def compare_thresholds(opponent_key: str, thresholds: Sequence[int] = range(12, 21),
                       rounds: int = 20000, seed: int = 1) -> Dict[int, Summary]:
    """Win/tie/loss for 'draw until N' policies against one opponent (cards only)."""
    opponent = OPPONENTS[opponent_key]
    out = {}
    for n in thresholds:
        rng = random.Random(seed)
        out[n] = summarize([play_round(rng, opponent, threshold_policy(n)) for _ in range(rounds)])
    return out
