"""Exact odds and best play from the player's seat.

The deck can't be predicted (the shuffle shares the game's clock-seeded random number
stream with the rest of the game), so this module works from what you can see: your
two cards, the dealer's face-up cards and any cards out of play. The dealer's
face-down card is one of the cards you haven't seen; the engine keeps a belief over
which one it is and updates it as the round goes on (cards that show up can't be it,
and the dealer's draws and stays say something about its total).

From that belief it searches every way the rest of the round can go, with the dealer
following the model in `dealer.py`, and returns the chance to win, tie and lose plus
the expected HP swing for drawing and for staying.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from functools import lru_cache
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

from . import dealer as dealer_model
from . import rules
from .data import (CARD_VALUES, DEFAULT_TARGET, ROUND1_SETUP_RANDOM_ENTRIES, SAW_SCRIPTED_PRIOR,
                   SCRIPTED_OPENINGS,
                   TRUMPS, DealerSettings)

Belief = Dict[int, float]

# When you tell the helper the dealer drew or stayed, allow this much chance that the
# dealer did the opposite of what the model says, so one wrong call by the model
# can't rule a card out completely. The look-ahead itself plays the model exactly.
DEFAULT_DEALER_NOISE = 0.03


@dataclass(frozen=True)
class Outcome:
    win: float
    tie: float
    loss: float
    ev: float          # expected HP swing: +dealer bet on a win, -your bet on a loss

    def __add__(self, other: "Outcome") -> "Outcome":
        return Outcome(self.win + other.win, self.tie + other.tie, self.loss + other.loss, self.ev + other.ev)

    def scale(self, k: float) -> "Outcome":
        return Outcome(self.win * k, self.tie * k, self.loss * k, self.ev * k)


ZERO = Outcome(0.0, 0.0, 0.0, 0.0)


@dataclass
class View:
    """Everything the player can see at their decision point."""
    player_cards: List[int]                 # [face-down, face-up, ...]
    dealer_up: List[int]                    # the dealer's face-up cards, oldest first
    dead: List[int] = field(default_factory=list)       # cards out of play this round
    player_table: List[str] = field(default_factory=list)
    dealer_table: List[str] = field(default_factory=list)
    player_hand: List[str] = field(default_factory=list)  # your trumps (for Desire and advice)
    dealer_hand_size: int = 0
    dealer_stayed_last: bool = False        # the dealer stayed on its last turn
    belief: Optional[Belief] = None         # dealer face-down card; None = uniform over unseen

    def check(self) -> None:
        rules.check_cards(self.player_cards + self.dealer_up + self.dead)
        if len(self.player_cards) < 1:
            raise ValueError("enter at least your face-down card")

    @property
    def player_total(self) -> int:
        return sum(self.player_cards)

    @property
    def player_visible(self) -> int:
        return sum(self.player_cards[1:])

    @property
    def dealer_visible(self) -> int:
        return sum(self.dealer_up)

    def unseen(self) -> List[int]:
        return rules.unseen_cards(self.player_cards + self.dealer_up + self.dead)

    def effects(self) -> rules.TableEffects:
        return rules.table_effects(self.player_table, self.dealer_table,
                                   len(self.player_hand), self.dealer_hand_size)

    def hidden_belief(self) -> Belief:
        unseen = self.unseen()
        if self.belief is None:
            return {c: 1.0 / len(unseen) for c in unseen} if unseen else {}
        return normalise({c: w for c, w in self.belief.items() if c in unseen})


def normalise(b: Belief) -> Belief:
    s = sum(w for w in b.values() if w > 0)
    if s <= 0:
        return {}
    return {c: w / s for c, w in sorted(b.items()) if w > 0}


# ----------------------------------------------------------------- belief updates

def observe_card(belief: Belief, card: int) -> Belief:
    """A card turned up somewhere else, so it isn't the dealer's face-down card."""
    return normalise({c: w for c, w in belief.items() if c != card})


def observe_dealer_action(belief: Belief, drew: bool, view: View, settings: DealerSettings,
                          noise: float = DEFAULT_DEALER_NOISE) -> Belief:
    """Update the belief after the dealer draws or stays (before any card it draws)."""
    fx = view.effects()
    if not fx.dealer_can_draw and not drew:
        return dict(belief)        # it had no choice; nothing learned
    unseen = view.unseen()
    out = {}
    for h, w in belief.items():
        deck_size = len(unseen) - 1
        total = view.dealer_visible + h
        wants = (deck_size > 0 and
                 dealer_model.wants_card(settings, total, view.player_visible, _deck(unseen, h), fx.target))
        if total > fx.target:
            p = 1.0 if wants == drew else 0.0     # a dealer over the target never draws
        else:
            p = (1 - noise) if wants == drew else noise
        out[h] = w * p
    b = normalise(out)
    return b if b else dict(belief)


def opening_belief(player_cards: Sequence[int], dealer_up_card: int, story_round: int = 1,
                   p_scripted: Optional[float] = None) -> Tuple[Belief, List[str]]:
    """Belief over the dealer's face-down card at the start of a story round.

    Story rounds 1 (fingers) and 3 (saw) can open with a scripted deal. If your two
    cards and the dealer's face-up card match one, the face-down card is almost
    certainly that deal's other dealer card. p_scripted is the prior chance the
    round is scripted; the default for round 1 is the round-1 setup's share of
    scripted layouts (5 of 7), for the saw round an even 50%.
    """
    openings = [o for o in SCRIPTED_OPENINGS if o.story_round == story_round]
    if p_scripted is None:
        if story_round == 1:
            n_scripted = sum(1 for o in openings if o.source == "round1_setup")
            p_scripted = n_scripted / (n_scripted + ROUND1_SETUP_RANDOM_ENTRIES)
        else:
            p_scripted = SAW_SCRIPTED_PRIOR if openings else 0.0
    mine = sorted(player_cards[:2])
    seen = set(player_cards[:2]) | {dealer_up_card}
    unseen = [c for c in CARD_VALUES if c not in seen]

    # random deal: every unseen card equally likely; the chance of exactly this view
    # is 1 / (orderings of 3 named cards among 11) -- the same for every hidden card
    p_view_random = 1.0
    for k in range(3):
        p_view_random /= (len(CARD_VALUES) - k)
    p_view_random *= 2  # your two cards in either order
    weights: Belief = {c: (1 - p_scripted) * p_view_random / len(unseen) for c in unseen}

    notes: List[str] = []
    distinct = {(tuple(sorted(o.player)), o.dealer) for o in openings}
    matches = []
    for player, dealer_pair in sorted(distinct):
        if list(player) != mine:
            continue
        for face_up, face_down in ((dealer_pair[1], dealer_pair[0]), (dealer_pair[0], dealer_pair[1])):
            if face_up == dealer_up_card and face_down in unseen:
                matches.append(face_down)
    if matches:
        each = p_scripted / len(distinct) / 2   # which deal, and which dealer card faces up
        for h in matches:
            weights[h] = weights.get(h, 0.0) + each
        notes.append(f"Matches a scripted story opening: the dealer's face-down card is most likely "
                     f"{' or '.join(str(h) for h in sorted(set(matches)))}.")
    return normalise(weights), notes


# ---------------------------------------------------------------------- the search

@dataclass(frozen=True)
class _Ctx:
    target: int
    player_bet: int
    dealer_bet: int
    player_can_draw: bool
    dealer_can_draw: bool
    player_escape: bool
    dealer_escape: bool
    settings: DealerSettings
    optimise: bool              # False: follow `policy` instead of choosing


def _deck(unseen: Iterable[int], hidden: int) -> List[int]:
    """The real deck when the dealer's face-down card is `hidden`: every card you haven't seen but that one.
    The game's dealer rates its next card over this deck, as if it had seen your face-down card."""
    return [c for c in unseen if c != hidden]


def _terminal(ctx: _Ctx, pt: int, dv: int, belief: Tuple[Tuple[int, float], ...]) -> Outcome:
    out = ZERO
    for h, w in belief:
        r = rules.outcome(pt, dv + h, ctx.target)
        if r == rules.WIN:
            out = out + Outcome(w, 0, 0, w * (0 if ctx.dealer_escape else ctx.dealer_bet))
        elif r == rules.LOSS:
            out = out + Outcome(0, 0, w, -w * (0 if ctx.player_escape else ctx.player_bet))
        else:
            out = out + Outcome(0, w, 0, 0)
    return out


def _key(belief: Belief) -> Tuple[Tuple[int, float], ...]:
    return tuple((c, round(w, 12)) for c, w in sorted(belief.items()))


class _Search:
    def __init__(self, ctx: _Ctx, policy=None):
        self.ctx = ctx
        self.policy = policy
        self.memo: Dict[tuple, Tuple[Outcome, Optional[str]]] = {}
        self.wants: Dict[tuple, bool] = {}

    def dealer_wants(self, total: int, pv: int, dealer_unseen: frozenset) -> bool:
        key = (total, pv, dealer_unseen)
        if key not in self.wants:
            self.wants[key] = dealer_model.wants_card(self.ctx.settings, total, pv, dealer_unseen,
                                                      self.ctx.target)
        return self.wants[key]

    # player to act
    def player(self, pt: int, pv: int, dv: int, unseen: frozenset, belief, dealer_stayed: bool):
        key = ("P", pt, pv, dv, unseen, belief, dealer_stayed)
        if key in self.memo:
            return self.memo[key]
        stay = self._stay(pt, pv, dv, unseen, belief, dealer_stayed)
        options = {"stay": stay}
        if self.ctx.player_can_draw and len(unseen) >= 2:
            options["draw"] = self._draw(pt, pv, dv, unseen, belief)
        if self.ctx.optimise:
            choice = max(options, key=lambda a: (round(options[a].ev, 12), options[a].win, a == "stay"))
        else:
            want = self.policy(pt, pv, dv, unseen, dict(belief))
            choice = want if want in options else "stay"
        result = (options[choice], choice)
        self.memo[key] = result
        return result

    def _stay(self, pt, pv, dv, unseen, belief, dealer_stayed) -> Outcome:
        if dealer_stayed:
            return _terminal(self.ctx, pt, dv, belief)
        return self.dealer(pt, pv, dv, unseen, belief, player_stayed=True)

    def _draw(self, pt, pv, dv, unseen, belief) -> Outcome:
        out = ZERO
        n = len(unseen) - 1
        for c in sorted(unseen):
            p_c = sum(w for h, w in belief if h != c) / n
            if p_c <= 0:
                continue
            nb = _key(normalise({h: w for h, w in belief if h != c}))
            o = self.dealer(pt + c, pv + c, dv, unseen - {c}, nb, player_stayed=False)
            out = out + o.scale(p_c)
        return out

    # dealer to act
    def dealer(self, pt, pv, dv, unseen: frozenset, belief, player_stayed: bool) -> Outcome:
        key = ("D", pt, pv, dv, unseen, belief, player_stayed)
        if key in self.memo:
            return self.memo[key][0]
        ctx = self.ctx
        deck_size = len(unseen) - 1
        p_draw: Dict[int, float] = {}
        for h, w in belief:
            if not ctx.dealer_can_draw or deck_size <= 0:
                p_draw[h] = 0.0
                continue
            p_draw[h] = 1.0 if self.dealer_wants(dv + h, pv, unseen - {h}) else 0.0
        mass_draw = sum(w * p_draw[h] for h, w in belief)
        mass_stay = 1.0 - mass_draw
        out = ZERO
        if mass_draw > 1e-15:
            b_draw = normalise({h: w * p_draw[h] for h, w in belief})
            for c in sorted(unseen):
                p_c = sum(w for h, w in b_draw.items() if h != c) / deck_size
                if p_c <= 0:
                    continue
                nb = _key(normalise({h: w for h, w in b_draw.items() if h != c}))
                o, _ = self.player(pt, pv, dv + c, unseen - {c}, nb, dealer_stayed=False)
                out = out + o.scale(mass_draw * p_c)
        if mass_stay > 1e-15:
            b_stay = _key(normalise({h: w * (1 - p_draw[h]) for h, w in belief}))
            if player_stayed:
                o = _terminal(ctx, pt, dv, b_stay)
            else:
                o, _ = self.player(pt, pv, dv, unseen, b_stay, dealer_stayed=True)
            out = out + o.scale(mass_stay)
        self.memo[key] = (out, None)
        return out


def _ctx(view: View, settings: DealerSettings, optimise: bool) -> _Ctx:
    fx = view.effects()
    return _Ctx(target=fx.target, player_bet=fx.player_bet, dealer_bet=fx.dealer_bet,
                player_can_draw=fx.player_can_draw, dealer_can_draw=fx.dealer_can_draw,
                player_escape=fx.player_escape, dealer_escape=fx.dealer_escape,
                settings=settings, optimise=optimise)


# ---------------------------------------------------------------------- analysis

@dataclass
class Analysis:
    target: int
    player_total: int
    unseen: List[int]
    hidden: Belief                       # dealer face-down card
    next_card: Dict[int, float]          # your next draw
    bust_if_draw: float
    exact_if_draw: float                 # chance the next card lands exactly on target
    stay: Outcome                        # stay this turn, then play on well
    draw: Optional[Outcome]              # draw now, then play on well (None: you can't draw)
    stand: Outcome                       # stay this turn and every later turn
    best: str                            # "draw" or "stay"
    dealer_final_if_stay: Dict[int, float]
    player_bet: int
    dealer_bet: int
    notes: List[str] = field(default_factory=list)


def next_card_odds(unseen: Sequence[int], belief: Belief) -> Dict[int, float]:
    """Chance each card is your next draw: any unseen card that isn't the dealer's."""
    n = len(unseen) - 1
    if n <= 0:
        return {}
    return {c: sum(w for h, w in belief.items() if h != c) / n for c in sorted(unseen)}


def analyze(view: View, settings: DealerSettings) -> Analysis:
    view.check()
    fx = view.effects()
    unseen = view.unseen()
    belief = view.hidden_belief()
    if not belief:
        raise ValueError("no card is left for the dealer's face-down card; check the cards entered")
    ctx = _ctx(view, settings, optimise=True)
    search = _Search(ctx)
    u = frozenset(unseen)
    bkey = _key(belief)
    pt, pv, dv = view.player_total, view.player_visible, view.dealer_visible
    stay = search._stay(pt, pv, dv, u, bkey, view.dealer_stayed_last)
    draw = search._draw(pt, pv, dv, u, bkey) if (fx.player_can_draw and len(u) >= 2) else None
    best = "draw" if draw is not None and (round(draw.ev, 12), draw.win) > (round(stay.ev, 12), stay.win) else "stay"

    nxt = next_card_odds(unseen, belief)
    notes: List[str] = []
    if not fx.player_can_draw:
        notes.append("You can't draw while the dealer's draw-block trump is on the table.")
    if pt > fx.target:
        notes.append(f"You are over {fx.target}. Return or Exchange can pull your last card back.")
    return Analysis(
        target=fx.target, player_total=pt, unseen=unseen, hidden=belief, next_card=nxt,
        bust_if_draw=sum(p for c, p in nxt.items() if pt + c > fx.target),
        exact_if_draw=sum(p for c, p in nxt.items() if pt + c == fx.target),
        stay=stay, draw=draw, best=best,
        stand=evaluate_policy(view, settings, lambda *_: "stay"),
        dealer_final_if_stay=dealer_final_distribution(view, settings),
        player_bet=fx.player_bet, dealer_bet=fx.dealer_bet, notes=notes,
    )


def evaluate_policy(view: View, settings: DealerSettings, policy) -> Outcome:
    """Exact outcome when you follow `policy` instead of the best play.

    policy(player_total, player_visible, dealer_visible, unseen, belief) -> "draw" | "stay"
    """
    ctx = _ctx(view, settings, optimise=False)
    search = _Search(ctx, policy)
    o, _ = search.player(view.player_total, view.player_visible, view.dealer_visible,
                         frozenset(view.unseen()), _key(view.hidden_belief()), view.dealer_stayed_last)
    return o


def dealer_final_distribution(view: View, settings: DealerSettings) -> Dict[int, float]:
    """The dealer's final total if you stay now and keep staying."""
    fx = view.effects()
    unseen = view.unseen()
    belief = view.hidden_belief()
    if view.dealer_stayed_last:
        out: Dict[int, float] = {}
        for h, w in belief.items():
            t = view.dealer_visible + h
            out[t] = out.get(t, 0.0) + w
        return dict(sorted(out.items()))
    pv = view.player_visible
    out = {}

    @lru_cache(maxsize=None)
    def walk(dt: int, deck: frozenset):
        dist: Dict[int, float] = {}
        if not (fx.dealer_can_draw and deck and dealer_model.wants_card(settings, dt, pv, deck, fx.target)):
            return {dt: 1.0}
        for c in deck:
            for t, p in walk(dt + c, deck - {c}).items():
                dist[t] = dist.get(t, 0.0) + p / len(deck)
        return dist

    for h, w in belief.items():
        deck = frozenset(c for c in unseen if c != h)
        for t, p in walk(view.dealer_visible + h, deck).items():
            out[t] = out.get(t, 0.0) + w * p
    return dict(sorted(out.items()))


# ---------------------------------------------------------------- trump what-ifs

@dataclass
class TrumpAdvice:
    key: str
    name: str
    outcome: Optional[Outcome]     # best play after using it (None: no card/bet effect to score)
    gain: Optional[float]          # EV change versus not using it
    detail: str


def _after_cards(view: View, settings: DealerSettings, worlds: List[Tuple[float, View]]) -> Outcome:
    """Weighted mix of the best play from several possible resulting views."""
    total = ZERO
    for w, v in worlds:
        if w <= 0:
            continue
        a = analyze(v, settings)
        best = a.draw if a.best == "draw" and a.draw is not None else a.stay
        total = total + best.scale(w)
    return total


def trump_what_if(view: View, key: str, settings: DealerSettings) -> TrumpAdvice:
    """Score playing your trump `key` right now, then playing on well."""
    t = TRUMPS[key]
    base = analyze(view, settings)
    base_best = base.draw if base.best == "draw" and base.draw is not None else base.stay
    belief = view.hidden_belief()
    unseen = view.unseen()
    fx = view.effects()
    hand_after = list(view.player_hand)
    if key in hand_after:
        hand_after.remove(key)

    def done(o: Optional[Outcome], detail: str) -> TrumpAdvice:
        return TrumpAdvice(key, t.name, o, None if o is None else o.ev - base_best.ev, detail)

    if not fx.player_can_trump:
        return done(None, "You can't play trumps right now (Destroy++ is on the dealer's table).")

    worlds: List[Tuple[float, View]] = []
    if t.draw_type == "Normal":
        n = t.draw_no
        if not fx.player_can_draw:
            return done(None, "Blocked: you can't draw while the dealer's draw-block trump is on the table.")
        if n not in unseen:
            return done(None, f"The {n} is already out, so nothing would happen.")
        p_dealer_has = belief.get(n, 0.0)
        miss = replace(view, player_hand=hand_after, belief={n: 1.0})
        hit_b = normalise({h: w for h, w in belief.items() if h != n})
        hit = replace(view, player_cards=view.player_cards + [n], player_hand=hand_after, belief=hit_b)
        worlds = [(1 - p_dealer_has, hit), (p_dealer_has, miss)] if hit_b else [(1.0, miss)]
        detail = (f"Draws the {n} (total {view.player_total + n})"
                  + (f"; {p_dealer_has:.0%} chance it is the dealer's face-down card and nothing happens"
                     if p_dealer_has > 0 else ""))
    elif t.draw_type == "SP_PerfectDraw":
        if not fx.player_can_draw:
            return done(None, "Blocked: you can't draw while the dealer's draw-block trump is on the table.")
        groups: Dict[int, Belief] = {}
        for h, w in belief.items():
            c = rules.best_card(view.player_total, [x for x in unseen if x != h], fx.target)
            if c is not None:
                groups.setdefault(c, {})[h] = w
        if not groups:
            return done(None, "No cards left in the deck.")
        table = view.player_table + ([key] if t.persists else [])
        for c, b in groups.items():
            worlds.append((sum(b.values()), replace(view, player_cards=view.player_cards + [c],
                                                    player_table=table, player_hand=hand_after,
                                                    belief=normalise(b))))
        cards = ", ".join(f"{c} ({sum(b.values()):.0%})" for c, b in sorted(groups.items()))
        detail = f"Takes the best card: {cards}"
    elif t.draw_type == "SP_Gift":
        if not fx.dealer_can_draw:
            return done(None, "Blocked: the dealer can't draw while your draw-block trump is on the table.")
        groups = {}
        for h, w in belief.items():
            c = rules.best_card(view.dealer_visible + h, [x for x in unseen if x != h], fx.target)
            if c is not None:
                groups.setdefault(c, {})[h] = w
        if not groups:
            return done(None, "No cards left in the deck.")
        for c, b in groups.items():
            worlds.append((sum(b.values()), replace(view, dealer_up=view.dealer_up + [c], player_hand=hand_after,
                                                    belief=normalise({h: w for h, w in b.items() if h != c}))))
        detail = "Gives the dealer its best card (useful when every card left pushes it over)"
    elif t.draw_type == "SP_Curse":
        if not fx.dealer_can_draw:
            return done(None, "Blocked: the dealer can't draw while your draw-block trump is on the table.")
        groups = {}
        for h, w in belief.items():
            c = rules.highest_card([x for x in unseen if x != h])
            if c is not None:
                groups.setdefault(c, {})[h] = w
        if not groups:
            return done(None, "No cards left in the deck.")
        for c, b in groups.items():
            worlds.append((sum(b.values()), replace(view, dealer_up=view.dealer_up + [c], player_hand=hand_after,
                                                    belief=normalise({h: w for h, w in b.items() if h != c}))))
        cards = ", ".join(f"{c} ({sum(b.values()):.0%})" for c, b in sorted(groups.items()))
        detail = f"Forces the dealer to draw the highest card: {cards}"
    elif t.remove_type == "Return":
        if len(view.player_cards) < 2:
            return done(None, "No face-up card to return.")
        last = view.player_cards[-1]
        worlds = [(1.0, replace(view, player_cards=view.player_cards[:-1], player_hand=hand_after,
                                belief=belief))]
        detail = f"Sends your {last} back to the deck (total {view.player_total - last})"
    elif t.remove_type == "Remove":
        if not view.dealer_up:
            if not t.persists:
                return done(None, "The dealer has no face-up card to remove.")
            worlds = [(1.0, replace(view, player_table=view.player_table + [key], player_hand=hand_after))]
            after = worlds[0][1].effects()
            detail = (f"No dealer face-up card to remove; bets become you {after.player_bet} / "
                      f"dealer {after.dealer_bet}")
        else:
            last = view.dealer_up[-1]
            dead = view.dead if rules.REMOVED_CARDS_RETURN_TO_DECK else view.dead + [last]
            table = view.player_table + ([key] if t.persists else [])
            worlds = [(1.0, replace(view, dealer_up=view.dealer_up[:-1], dead=dead, player_table=table,
                                    player_hand=hand_after, belief=belief))]
            detail = f"Takes the dealer's {last} off its hand"
    elif t.exchange:
        if len(view.player_cards) < 2 or not view.dealer_up:
            return done(None, "Needs a face-up card on both sides.")
        mine, theirs = view.player_cards[-1], view.dealer_up[-1]
        worlds = [(1.0, replace(view, player_cards=view.player_cards[:-1] + [theirs],
                                dealer_up=view.dealer_up[:-1] + [mine], player_hand=hand_after))]
        detail = f"Swaps your {mine} for the dealer's {theirs} (total {view.player_total - mine + theirs})"
    elif t.goal:
        table = [k for k in view.player_table if not TRUMPS[k].goal] + [key]
        dtable = [k for k in view.dealer_table if not TRUMPS[k].goal]
        worlds = [(1.0, replace(view, player_table=table, dealer_table=dtable, player_hand=hand_after))]
        detail = f"Target becomes {t.goal}"
    elif t.item_remove in ("Last", "All"):
        if not view.dealer_table:
            return done(None, "The dealer has no trumps on the table.")
        dtable = view.dealer_table[:-1] if t.item_remove == "Last" else []
        table = view.player_table + ([key] if t.persists else [])
        worlds = [(1.0, replace(view, dealer_table=dtable, player_table=table, player_hand=hand_after))]
        gone = view.dealer_table[-1:] if t.item_remove == "Last" else view.dealer_table
        detail = "Removes " + ", ".join(TRUMPS[k].name for k in gone)
    elif t.item_remove == "MyBetDown":
        table = list(view.player_table)
        removed = 0
        for _ in range(t.item_remove_num):
            shields = [i for i, k in enumerate(table) if TRUMPS[k].bet_type == "MyBetDown"]
            if not shields:
                break
            table.pop(shields[-1])
            removed += 1
        table.append(key)
        worlds = [(1.0, replace(view, player_table=table, player_hand=hand_after))]
        after = worlds[0][1].effects()
        rem = f"Removes {removed} Shield{'s' if removed != 1 else ''}; b" if removed else "B"
        detail = f"{rem}ets become you {after.player_bet} / dealer {after.dealer_bet}"
    elif t.bet_type in ("BetUp", "MyBetDown") or t.bet_type.startswith("SP_"):
        worlds = [(1.0, replace(view, player_table=view.player_table + [key], player_hand=hand_after))]
        after = worlds[0][1].effects()
        detail = f"Bets become you {after.player_bet} / dealer {after.dealer_bet}"
    elif t.escape:
        worlds = [(1.0, replace(view, player_table=view.player_table + [key], player_hand=hand_after))]
        detail = "No damage if you lose this round"
    elif t.block_take:
        worlds = [(1.0, replace(view, player_table=view.player_table + [key], player_hand=hand_after))]
        detail = "Stops the dealer from drawing cards"
    elif t.force_round_end:
        return done(ZERO, "Cancels the round with no result (EV 0.00)")
    else:
        return done(None, "No effect on this round's cards or bets.")

    return done(_after_cards(view, settings, worlds), detail)


def advise_trumps(view: View, settings: DealerSettings) -> List[TrumpAdvice]:
    """Score every distinct trump in your hand, best first."""
    seen = set()
    out = []
    for key in view.player_hand:
        if key in seen:
            continue
        seen.add(key)
        out.append(trump_what_if(view, key, settings))
    return sorted(out, key=lambda a: (a.gain is None, -(a.gain or 0.0)))


# -------------------------------------------------------------- tables for readers

def opening_total_odds() -> Dict[int, float]:
    """Chance of each two-card starting total (random deal)."""
    out: Dict[int, float] = {}
    n = len(CARD_VALUES)
    for a in CARD_VALUES:
        for b in CARD_VALUES:
            if a != b:
                out[a + b] = out.get(a + b, 0.0) + 1.0 / (n * (n - 1))
    return dict(sorted(out.items()))


def opening_bust_odds(target: int = DEFAULT_TARGET) -> Dict[int, float]:
    """Chance the first draw goes over the target, by starting total.

    Averages over every random deal with that starting total: your two cards, the
    dealer's face-up card, its face-down card and the card you draw.
    """
    hits: Dict[int, float] = {}
    counts: Dict[int, float] = {}
    for a in CARD_VALUES:
        for b in CARD_VALUES:
            if b == a:
                continue
            for up in CARD_VALUES:
                if up in (a, b):
                    continue
                rest = [c for c in CARD_VALUES if c not in (a, b, up)]
                # the dealer's face-down card is one of `rest`; your draw is another
                bust = sum(1 for c in rest if a + b + c > target) / len(rest)
                hits[a + b] = hits.get(a + b, 0.0) + bust
                counts[a + b] = counts.get(a + b, 0.0) + 1
    return {t: hits[t] / counts[t] for t in sorted(hits)}
