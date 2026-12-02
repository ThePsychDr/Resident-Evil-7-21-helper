"""Trump effects on a round with full information (the simulator's view)."""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from typing import List

from . import rules
from .data import POOLS, TRUMPS


@dataclass
class Round:
    player: rules.Side
    dealer: rules.Side
    deck: List[int]                     # remaining cards; the next card is deck[-1]
    dead: List[int] = field(default_factory=list)
    void: bool = False                  # ended by Oblivion: no result
    log: List[str] = field(default_factory=list)

    def side(self, who: str) -> rules.Side:
        return self.player if who == "player" else self.dealer

    def other(self, who: str) -> rules.Side:
        return self.dealer if who == "player" else self.player

    def effects(self) -> rules.TableEffects:
        return rules.table_effects(self.player.table, self.dealer.table,
                                   len(self.player.trumps), len(self.dealer.trumps))

    def can_draw(self, who: str) -> bool:
        fx = self.effects()
        allowed = fx.player_can_draw if who == "player" else fx.dealer_can_draw
        return allowed and bool(self.deck)

    def take(self, who: str, card: int) -> bool:
        """Move a named card from the deck to a side. False if it isn't in the deck."""
        if card not in self.deck:
            return False
        self.deck.remove(card)
        self.side(who).cards.append(card)
        return True


def draw_trumps(rng: random.Random, side: rules.Side, n: int) -> List[str]:
    """Deal n random trumps from the side's pool into its hand."""
    if not side.pool or n <= 0:
        return []
    got = [rng.choice(POOLS[side.pool]) for _ in range(n)]
    side.trumps.extend(got)
    return got


def _discard(rng: random.Random, side: rules.Side, n: int) -> None:
    for _ in range(min(n, len(side.trumps))):
        side.trumps.pop(rng.randrange(len(side.trumps)))


def play(rnd: Round, who: str, key: str, rng: random.Random) -> str:
    """Play trump `key` for `who` ("player" or "dealer") and return what happened."""
    t = TRUMPS[key]
    me, them = rnd.side(who), rnd.other(who)
    other = "dealer" if who == "player" else "player"
    fx = rnd.effects()
    if not (fx.player_can_trump if who == "player" else fx.dealer_can_trump):
        return f"{who} can't play trumps (Destroy++)"
    if key in me.trumps:
        me.trumps.remove(key)
    me.played_this_round += 1
    notes = []

    # costs paid from your own hand
    if t.hand_remove == "Mine":
        _discard(rng, me, t.hand_remove_num)
    elif t.hand_remove == "MineHalf":
        _discard(rng, me, len(me.trumps) // 2)

    # table trumps removed
    if t.item_remove == "Last" and them.table:
        notes.append(f"destroyed {TRUMPS[them.table.pop()].name}")
    elif t.item_remove == "All" and them.table:
        notes.append("destroyed " + ", ".join(TRUMPS[k].name for k in them.table))
        them.table.clear()
    elif t.item_remove == "TableGoal":
        me.table[:] = [k for k in me.table if not TRUMPS[k].goal]
        them.table[:] = [k for k in them.table if not TRUMPS[k].goal]
    elif t.item_remove == "MyBetDown":
        for _ in range(t.item_remove_num):
            shields = [i for i, k in enumerate(me.table) if TRUMPS[k].bet_type == "MyBetDown"]
            if not shields:
                break
            me.table.pop(shields[-1])

    # card effects
    target = rnd.effects().target
    if t.remove_type == "Return" and len(me.cards) > 1:
        card = me.cards.pop()
        rnd.deck.append(card)
        rng.shuffle(rnd.deck)
        notes.append(f"returned {card} to the deck")
    elif t.remove_type == "Remove" and len(them.cards) > 1:
        card = them.cards.pop()
        if rules.REMOVED_CARDS_RETURN_TO_DECK:
            rnd.deck.append(card)
            rng.shuffle(rnd.deck)
        else:
            rnd.dead.append(card)
        notes.append(f"removed {other}'s {card}")
    if t.exchange and len(me.cards) > 1 and len(them.cards) > 1:
        me.cards[-1], them.cards[-1] = them.cards[-1], me.cards[-1]
        notes.append("swapped last face-up cards")

    if t.draw_type == "Normal" and rnd.can_draw(who):
        notes.append(f"drew {t.draw_no}" if rnd.take(who, t.draw_no) else f"{t.draw_no} not in deck")
    elif t.draw_type == "SP_PerfectDraw" and rnd.can_draw(who):
        card = rules.best_card(me.total, rnd.deck, target)
        rnd.take(who, card)
        notes.append(f"drew best card {card}")
    elif t.draw_type == "SP_Gift" and rnd.can_draw(other):
        card = rules.best_card(them.total, rnd.deck, target)
        rnd.take(other, card)
        notes.append(f"{other} drew best card {card}")
    elif t.draw_type == "SP_Curse" and rnd.can_draw(other):
        card = rules.highest_card(rnd.deck)
        rnd.take(other, card)
        notes.append(f"{other} drew highest card {card}")

    # trump draws that live in code (card text)
    if key == "SPChange":
        draw_trumps(rng, me, 3)
    elif key == "SPChange_p":
        draw_trumps(rng, me, 4)
    elif key == "Conjuring":
        draw_trumps(rng, me, 3)
    elif key == "Happiness":
        draw_trumps(rng, me, 1)
        draw_trumps(rng, them, 1)

    if t.force_round_end:
        rnd.void = True
        notes.append("round cancelled")
    if t.persists:
        me.table.append(key)

    # Harvest: a trump back for each trump played
    if any(TRUMPS[k].replace for k in me.table) and key != "Replace":
        draw_trumps(rng, me, 1)
    # Mind Shift on the other table clears once enough trumps are played
    for k in list(them.table):
        if TRUMPS[k].mindshift_uses and me.played_this_round >= TRUMPS[k].mindshift_uses:
            them.table.remove(k)
            notes.append(f"cleared {TRUMPS[k].name}")

    msg = f"{who} played {t.name}" + (": " + "; ".join(notes) if notes else "")
    rnd.log.append(msg)
    return msg


def end_of_round(rnd: Round, rng: random.Random) -> None:
    """Mind Shift penalties that are still on the table when the round ends."""
    for who in ("player", "dealer"):
        me, them = rnd.side(who), rnd.other(who)
        for k in them.table:
            t = TRUMPS[k]
            if t.hand_remove == "YoursHalf":
                _discard(rng, me, len(me.trumps) // 2)
            elif t.hand_remove == "YoursAll":
                me.trumps.clear()
