"""Interactive companion for playing 21 alongside the game.

Run:  python re7_helper_latest.py      (or: python -m re7_21)

Commands in a round use the same letters as v1:
  A analyze   H you drew   O dealer drew   S dealer stayed   I dealer played a trump
  P you played a trump   W edit your trumps   T dealer trump odds   U undo
  D round done   N new round   Q leave the fight   ? help
"""

from __future__ import annotations

import argparse
import copy
import json
import sys
import textwrap
from dataclasses import asdict
from typing import Callable, Dict, List, Optional

from . import __version__, dealer, odds, rules, sim
from .data import (DEALER_TRUMP_RULES, MODES, OPPONENTS, PLAYER_POOLS, POOLS, REWARDS, SCRIPTED_OPENINGS,
                   SURVIVAL_FIRST_FIGHT_POOL, TRUMPS, Opponent, dealer_rules, pool_odds, trump)

WIDTH = 64
MAX_LINE = 96


# ------------------------------------------------------------------------ input

class Quit(Exception):
    pass


class Back(Exception):
    """The user typed q at a prompt: leave the current fight."""


class Cancel(Exception):
    """The user cancelled a mid-round sub-prompt."""


def ask(prompt: str, input_fn: Callable[[str], str] = input) -> str:
    try:
        return input_fn(prompt).strip()
    except EOFError:
        raise Quit()


def ask_cards(prompt: str, n: Optional[int] = None, allow_empty: bool = False,
              seen: Optional[List[int]] = None, cancel_exc=Back, input_fn=input) -> List[int]:
    hint = "q to cancel" if cancel_exc is Cancel else "q to leave the fight"
    while True:
        raw = ask(prompt, input_fn)
        if not raw and allow_empty:
            return []
        if raw.lower() in ("q", "quit"):
            raise cancel_exc()
        try:
            cards = [int(x) for x in raw.replace(",", " ").split()]
        except ValueError:
            print(f"  Enter card numbers 1-11 ({hint}).")
            continue
        try:
            rules.check_cards(cards)
            if n is not None and len(cards) != n:
                raise ValueError(f"enter {n} card{'s' if n != 1 else ''}")
            if seen:
                rules.check_cards(list(seen) + cards)
            return cards
        except ValueError as e:
            print(f"  {e}")


def ask_choice(prompt: str, options: Dict[str, str], input_fn=input) -> str:
    for k, label in options.items():
        print(f"  {k}) {label}")
    while True:
        raw = ask(prompt, input_fn).lower()
        if raw in options:
            return raw
        print("  Pick one of: " + ", ".join(options))


def ask_trump(prompt: str, input_fn=input) -> Optional[str]:
    while True:
        raw = ask(prompt, input_fn)
        if not raw:
            return None
        try:
            return trump(raw).key
        except KeyError:
            print(_wrap(f"Unknown trump {raw!r}. Type its name as on the card "
                        "(e.g. 'Two-Up', '5 Card', 'Go for 24'), or blank to cancel."))


def pct(p: float) -> str:
    return f"{p * 100:5.1f}%"


def line(ch: str = "-") -> str:
    return ch * WIDTH


def _wrap(text: str, initial: str = "  ", subsequent: Optional[str] = None) -> str:
    sub = initial if subsequent is None else subsequent
    return textwrap.fill(text, width=MAX_LINE, initial_indent=initial, subsequent_indent=sub,
                         break_long_words=False, break_on_hyphens=False)


def _short_dealer(s: dealer.DealerSettings) -> str:
    zone = "chicken" if s.chicken else f"safe >={round(dealer.GRAY_ZONE_SAFE_SHARE * 100)}%"
    return f"draws <{s.take_card_border}, stays {s.hand_good_border}+ ({zone})"


# ------------------------------------------------------------------- round state

class RoundTracker:
    """What the player knows during a round, with undo."""

    def __init__(self, opponent: Opponent, hand: List[str]):
        self.opponent = opponent
        self.view = odds.View(player_cards=[], dealer_up=[], player_hand=list(hand))
        self.history: List[odds.View] = []
        self.pool: Optional[str] = None      # overrides the opponent's pool (Survival fight 1)

    def push(self) -> None:
        self.history.append(copy.deepcopy(self.view))

    def undo(self) -> bool:
        if not self.history:
            return False
        self.view = self.history.pop()
        return True

    def belief(self) -> odds.Belief:
        return self.view.hidden_belief()

    def set_belief(self, b: odds.Belief) -> None:
        self.view.belief = b

    def card_seen(self, card: int) -> None:
        self.view.belief = odds.observe_card(self.belief(), card)

    def dealer_acted(self, drew: bool) -> None:
        self.view.belief = odds.observe_dealer_action(self.belief(), drew, self.view, self.opponent.settings)


# --------------------------------------------------------------------- printing

def show_analysis(rt: RoundTracker, full: bool = False) -> None:
    v = rt.view
    try:
        a = odds.analyze(v, rt.opponent.settings)
    except ValueError as e:
        print(f"  Can't analyze: {e}")
        return
    print(line())
    hidden, ups = v.player_cards[0], v.player_cards[1:]
    print(f" Target {a.target} | You {a.player_total} (face-down {hidden}"
          + (" + " + " + ".join(map(str, ups)) if ups else "") + ")"
          + f" | Dealer shows {v.dealer_visible}"
          + (f" ({' + '.join(map(str, v.dealer_up))})" if len(v.dealer_up) > 1 else ""))
    print(f" Bets: you {a.player_bet}, dealer {a.dealer_bet}"
          + (f" | Out of play: {' '.join(map(str, v.dead))}" if v.dead else ""))
    if v.player_table or v.dealer_table:
        tbl = ("Table: you [" + ", ".join(TRUMPS[k].name for k in v.player_table) + "]  dealer ["
               + ", ".join(TRUMPS[k].name for k in v.dealer_table) + "]")
        print(_wrap(tbl, initial=" ", subsequent="        "))
    print(" Unseen: " + " ".join(map(str, a.unseen)))
    even = 1.0 / len(a.unseen) if a.unseen else 0.0
    uniform = (len(a.hidden) == len(a.unseen) and
               all(abs(a.hidden.get(c, 0.0) - even) < 0.005 for c in a.unseen))
    if not uniform or full:
        top = sorted(a.hidden.items(), key=lambda kv: -kv[1])
        print(" Dealer's face-down card: " + "  ".join(f"{c}:{w * 100:.0f}%" for c, w in top if w >= 0.005))
    if a.draw is not None:
        print(f" Next card: over {a.target} {pct(a.bust_if_draw).strip()} | exactly {a.target} "
              f"{pct(a.exact_if_draw).strip()}")
    rows = [("DRAW", a.draw), ("STAY", a.stay), ("STOP", a.stand)]
    for label, o in rows:
        if o is not None:
            print(f" {label}  win {pct(o.win)}  tie {pct(o.tie)}  lose {pct(o.loss)}   EV {o.ev:+.2f} HP")
    if v.dealer_stayed_last:
        print("       (Dealer already stayed: STAY ends the round now)")
    else:
        print("       (STAY = pass this turn, you may still draw later; STOP = never draw again)")
    print(f" >> Best: {a.best.upper()}")
    for n in a.notes:
        print(_wrap(f"! {n}", initial=" ", subsequent="   "))
    if full:
        dist = a.dealer_final_if_stay
        over = sum(p for t, p in dist.items() if t > a.target)
        print(f" If you stay, dealer goes over {a.target}: {pct(over).strip()}")
        totals = "  ".join(f"{t}:{p * 100:.0f}%" for t, p in dist.items() if p >= 0.01)
        print(_wrap(f"final total: {totals}", initial="   ", subsequent="                "))
        if v.player_hand:
            print(" Your trumps (EV change if played now, then best play):")
            for adv in odds.advise_trumps(v, rt.opponent.settings):
                gain = "   n/a" if adv.gain is None else f"{adv.gain:+.2f}"
                print(_wrap(f"{gain}  {adv.name}: {adv.detail}", initial="   ", subsequent="           "))
    print(line())


def show_dealer_trump_odds(opponent: Opponent, pool: Optional[str] = None) -> None:
    pool = pool or opponent.pool
    if not pool:
        print("  No pool recorded for this opponent.")
        return
    print(f"  {opponent.name}: next random trump from its pool ({len(POOLS[pool])} entries)")
    for key, p in pool_odds(pool).items():
        prefix = f"   {pct(p)}  {TRUMPS[key].name:<16} "
        print(_wrap(TRUMPS[key].text, initial=prefix, subsequent=" " * len(prefix)))
    if opponent.opening_trumps:
        print(_wrap("Opens with: " + ", ".join(TRUMPS[k].name for k in opponent.opening_trumps),
                    initial="  ", subsequent="    "))
    rules_ = dealer_rules(opponent.key)
    if rules_:
        print("  When it plays them (the game's own rules, if it holds the card):")
        for r in rules_:
            prefix = f"   {TRUMPS[r.trump].name:<16} "
            print(_wrap(r.condition, initial=prefix, subsequent=" " * len(prefix)))


def show_help() -> None:
    print(__doc__.split("Commands in a round", 1)[1].split("\n", 1)[1])


# ---------------------------------------------------------------- trump effects

def apply_player_trump(rt: RoundTracker, key: str, input_fn=input) -> None:
    v, t = rt.view, TRUMPS[key]
    fx = v.effects()
    notes: List[str] = []
    if key in v.player_hand:
        v.player_hand.remove(key)
    if t.draw_type == "Normal":
        n = t.draw_no
        if not fx.player_can_draw:
            notes.append("blocked: you can't draw while the dealer's draw-block trump is on the table")
        elif n not in v.unseen():
            notes.append(f"the {n} is already out; nothing happened")
        elif len(v.unseen()) <= 1:
            rt.set_belief({n: 1.0})
            notes.append(f"no cards left in the deck, so the dealer's face-down card is the {n}")
        else:
            got = ask_choice(f"  Did you get the {n}? ",
                             {"y": "yes", "n": "no, nothing happened", "c": "cancel"}, input_fn)
            if got == "c":
                raise Cancel()
            if got == "y":
                v.player_cards.append(n)
                rt.card_seen(n)
            else:
                rt.set_belief({n: 1.0})
                print(f"  So the dealer's face-down card is the {n}.")
    elif t.draw_type == "SP_PerfectDraw":
        if not fx.player_can_draw:
            notes.append("draw blocked while the dealer's draw-block trump is on the table")
        elif len(v.unseen()) <= 1:
            notes.append("no cards left in the deck")
        else:
            seen = v.player_cards + v.dealer_up + v.dead
            c = ask_cards("  Which card did you get? (blank if none, q to cancel) ", 1, allow_empty=True,
                          seen=seen, cancel_exc=Cancel, input_fn=input_fn)
            if c:
                v.player_cards.append(c[0])
                rt.card_seen(c[0])
    elif t.draw_type in ("SP_Gift", "SP_Curse"):
        if not fx.dealer_can_draw:
            notes.append("draw blocked while your draw-block trump is on the table")
        elif len(v.unseen()) <= 1:
            notes.append("no cards left in the deck")
        else:
            seen = v.player_cards + v.dealer_up + v.dead
            c = ask_cards("  Which card did the dealer get? (blank if none, q to cancel) ", 1, allow_empty=True,
                          seen=seen, cancel_exc=Cancel, input_fn=input_fn)
            if c:
                v.dealer_up.append(c[0])
                rt.card_seen(c[0])
    if t.remove_type == "Return":
        if len(v.player_cards) > 1:
            rt.set_belief(rt.belief())
            v.player_cards.pop()
        else:
            notes.append("no face-up card to return")
    elif t.remove_type == "Remove":
        if v.dealer_up:
            if rules.REMOVED_CARDS_RETURN_TO_DECK:
                rt.set_belief(rt.belief())
            card = v.dealer_up.pop()
            if not rules.REMOVED_CARDS_RETURN_TO_DECK:
                v.dead.append(card)
        else:
            notes.append("dealer has no face-up card to remove")
    if t.exchange:
        if len(v.player_cards) > 1 and v.dealer_up:
            v.player_cards[-1], v.dealer_up[-1] = v.dealer_up[-1], v.player_cards[-1]
        else:
            notes.append("needs a face-up card on both sides")
    if t.goal:
        v.player_table[:] = [k for k in v.player_table if not TRUMPS[k].goal]
        v.dealer_table[:] = [k for k in v.dealer_table if not TRUMPS[k].goal]
    if t.item_remove == "Last":
        if v.dealer_table:
            v.dealer_table.pop()
        else:
            notes.append("dealer has no trumps on the table")
    elif t.item_remove == "All":
        if v.dealer_table:
            v.dealer_table.clear()
        elif not t.persists:
            notes.append("dealer has no trumps on the table")
    elif t.item_remove == "MyBetDown":
        for _ in range(t.item_remove_num):
            shields = [i for i, k in enumerate(v.player_table) if TRUMPS[k].bet_type == "MyBetDown"]
            if not shields:
                break
            v.player_table.pop(shields[-1])
    if t.persists and not t.force_round_end:
        v.player_table.append(key)
    msg = f"Played {t.name}." + (f" ({'; '.join(notes)})" if notes else "")
    print(_wrap(msg, initial="  ", subsequent="    "))
    if t.force_round_end:
        print("  Oblivion: the round is cancelled with no result. Starting a new round.")


def apply_dealer_trump(rt: RoundTracker, key: str, input_fn=input) -> None:
    v, t = rt.view, TRUMPS[key]
    fx = v.effects()
    seen = v.player_cards + v.dealer_up + v.dead
    if t.draw_type in ("Normal", "SP_PerfectDraw"):
        can = fx.dealer_can_draw and len(v.unseen()) > 1
        if can and (t.draw_type != "Normal" or t.draw_no in v.unseen()):
            c = ask_cards("  Which card did the dealer get? (blank if none, q to cancel) ", 1, allow_empty=True,
                          seen=seen, cancel_exc=Cancel, input_fn=input_fn)
            if c:
                v.dealer_up.append(c[0])
                rt.card_seen(c[0])
    elif t.draw_type in ("SP_Curse", "SP_Gift"):
        if fx.player_can_draw and len(v.unseen()) > 1:
            c = ask_cards("  Which card were you given? (blank if none, q to cancel) ", 1, allow_empty=True,
                          seen=seen, cancel_exc=Cancel, input_fn=input_fn)
            if c:
                v.player_cards.append(c[0])
                rt.card_seen(c[0])
    if t.remove_type == "Return" and v.dealer_up:
        rt.set_belief(rt.belief())
        v.dealer_up.pop()
    elif t.remove_type == "Remove" and len(v.player_cards) > 1:
        if rules.REMOVED_CARDS_RETURN_TO_DECK:
            rt.set_belief(rt.belief())
        card = v.player_cards.pop()
        if not rules.REMOVED_CARDS_RETURN_TO_DECK:
            v.dead.append(card)
    if t.exchange and len(v.player_cards) > 1 and v.dealer_up:
        v.player_cards[-1], v.dealer_up[-1] = v.dealer_up[-1], v.player_cards[-1]
    if t.goal:
        v.player_table[:] = [k for k in v.player_table if not TRUMPS[k].goal]
        v.dealer_table[:] = [k for k in v.dealer_table if not TRUMPS[k].goal]
    if t.item_remove == "Last" and v.player_table:
        v.player_table.pop()
    elif t.item_remove == "All":
        v.player_table.clear()
    elif t.item_remove == "MyBetDown":
        for _ in range(t.item_remove_num):
            shields = [i for i, k in enumerate(v.dealer_table) if TRUMPS[k].bet_type == "MyBetDown"]
            if shields:
                v.dealer_table.pop(shields[-1])
    if t.persists and not t.force_round_end:
        v.dealer_table.append(key)
    v.dealer_hand_size = max(0, v.dealer_hand_size - 1)
    print(_wrap(f"Dealer played {t.name}: {t.text}", initial="  ", subsequent="    "))
    if t.force_round_end:
        print("  Oblivion: the round is cancelled with no result. Starting a new round.")


# ------------------------------------------------------------------- the round

def start_round(rt: RoundTracker, story_round: int, input_fn=input) -> None:
    v = rt.view
    while True:
        (hidden,) = ask_cards("  Your face-down card: ", 1, input_fn=input_fn)
        (up,) = ask_cards("  Your face-up card: ", 1, input_fn=input_fn)
        (dup,) = ask_cards("  Dealer's face-up card: ", 1, input_fn=input_fn)
        try:
            rules.check_cards([hidden, up, dup])
            break
        except ValueError as e:
            print(f"  {e}")
    v.player_cards, v.dealer_up, v.dead = [hidden, up], [dup], []
    v.player_table, v.dealer_table = [], []
    v.dealer_stayed_last = False
    v.belief = None
    rt.history.clear()
    if story_round:
        b, notes = odds.opening_belief([hidden, up], dup, story_round)
        v.belief = b
        for n in notes:
            print(f"  * {n}")


def round_loop(rt: RoundTracker, hp: Dict[str, int], story_round: int, input_fn=input) -> str:
    """Run one round. Returns 'next', 'quit'."""
    try:
        return _round_loop(rt, hp, story_round, input_fn)
    except Back:
        return "quit"


def _round_loop(rt: RoundTracker, hp: Dict[str, int], story_round: int, input_fn=input) -> str:
    start_round(rt, story_round, input_fn)
    show_analysis(rt)
    while True:
        raw = ask("[A/H/O/S/I/P/W/T/U/D/N/Q/?] > ", input_fn)
        if not raw:
            continue
        cmd, _, arg = raw.partition(" ")
        cmd = cmd.upper()
        v = rt.view
        if cmd == "?":
            show_help()
        elif cmd == "A":
            show_analysis(rt, full=True)
        elif cmd == "H":
            if len(v.unseen()) <= 1:
                print("  No cards left in the deck (only the dealer's face-down card remains).")
                continue
            arg = arg.strip()
            if arg:
                try:
                    cards = _parse_cards_arg(arg)
                except ValueError as e:
                    print(f"  {e}")
                    continue
            else:
                seen = v.player_cards + v.dealer_up + v.dead
                try:
                    cards = ask_cards("  Card you drew (blank or q to cancel): ", 1,
                                      allow_empty=True, seen=seen, cancel_exc=Cancel, input_fn=input_fn)
                except Cancel:
                    print("  Cancelled.")
                    continue
                if not cards:
                    continue
            rt.push()
            if _add(rt, cards, "player"):
                v.dealer_stayed_last = False
                fx = v.effects()
                over = f" - over {fx.target}" if v.player_total > fx.target else ""
                print(f"  You're on {v.player_total}{over}. Dealer's turn: O <card> if it draws, S if it stays.")
            else:
                rt.undo()
        elif cmd == "O":
            if len(v.unseen()) <= 1:
                print("  No cards left in the deck (only the dealer's face-down card remains).")
                continue
            arg = arg.strip()
            if arg:
                try:
                    cards = _parse_cards_arg(arg)
                except ValueError as e:
                    print(f"  {e}")
                    continue
            else:
                seen = v.player_cards + v.dealer_up + v.dead
                try:
                    cards = ask_cards("  Card the dealer drew (blank or q to cancel): ", 1,
                                      allow_empty=True, seen=seen, cancel_exc=Cancel, input_fn=input_fn)
                except Cancel:
                    print("  Cancelled.")
                    continue
                if not cards:
                    continue
            rt.push()
            try:
                rules.check_cards(v.player_cards + v.dealer_up + v.dead + cards)
            except ValueError as e:
                print(f"  {e}")
                rt.undo()
                continue
            rt.dealer_acted(True)
            _add(rt, cards, "dealer")
            v.dealer_stayed_last = False
            show_analysis(rt)
        elif cmd == "S":
            rt.push()
            rt.dealer_acted(False)
            v.dealer_stayed_last = True
            print("  Dealer stayed. If you stay too, the round ends.")
            show_analysis(rt)
        elif cmd in ("I", "P"):
            arg = arg.strip()
            if arg:
                try:
                    key: Optional[str] = trump(arg).key
                except KeyError:
                    print(_wrap(f"Unknown trump {arg!r}. Type its name as on the card "
                                "(e.g. 'Two-Up', '5 Card', 'Go for 24'), or blank to cancel."))
                    key = ask_trump("  Trump: ", input_fn)
            else:
                key = ask_trump("  Trump: ", input_fn)
            if key:
                fx = v.effects()
                if cmd == "P" and not fx.player_can_trump:
                    print("  You can't play trumps while Destroy++ is on the dealer's table.")
                    continue
                if cmd == "I" and not fx.dealer_can_trump:
                    print("  The dealer can't play trumps while Destroy++ is on your table.")
                    continue
                rt.push()
                try:
                    if cmd == "P":
                        apply_player_trump(rt, key, input_fn)
                    else:
                        apply_dealer_trump(rt, key, input_fn)
                except Cancel:
                    rt.undo()
                    print("  Cancelled.")
                    continue
                if TRUMPS[key].force_round_end:
                    return "next"
                show_analysis(rt)
        elif cmd == "W":
            edit_hand(rt.view.player_hand, input_fn)
        elif cmd == "T":
            show_dealer_trump_odds(rt.opponent, rt.pool)
        elif cmd == "U":
            if rt.undo():
                print("  Undone.")
                show_analysis(rt)
            else:
                print("  Nothing to undo.")
        elif cmd == "D":
            if finish_round(rt, hp, input_fn, arg=arg.strip()):
                return "next"
        elif cmd == "N":
            return "next"
        elif cmd == "Q":
            return "quit"
        else:
            print("  Unknown command. ? for help.")


def _parse_cards_arg(arg: str) -> List[int]:
    try:
        cards = [int(x) for x in arg.replace(",", " ").split()]
    except ValueError:
        raise ValueError(f"not a card number (1-11): {arg.strip()!r}")
    rules.check_cards(cards)
    if len(cards) != 1:
        raise ValueError("enter 1 card per turn")
    return cards


def _add(rt: RoundTracker, cards: List[int], who: str) -> bool:
    v = rt.view
    try:
        rules.check_cards(v.player_cards + v.dealer_up + v.dead + cards)
    except ValueError as e:
        print(f"  {e}")
        return False
    for c in cards:
        (v.player_cards if who == "player" else v.dealer_up).append(c)
        rt.card_seen(c)
    return True


def finish_round(rt: RoundTracker, hp: Dict[str, int], input_fn=input, arg: str = "") -> bool:
    v = rt.view
    fx = v.effects()
    seen = v.player_cards + v.dealer_up + v.dead
    manual: Optional[str] = None
    raw: List[int] = []
    if arg:
        low = arg.lower()
        if low in ("w", "l", "t"):
            manual = low
        else:
            try:
                raw = _parse_cards_arg(arg)
                rules.check_cards(seen + raw)
            except ValueError as e:
                print(f"  {e}")
                return False
    else:
        try:
            raw = ask_cards("  Dealer's face-down card (blank for manual result, q to cancel): ", 1,
                            allow_empty=True, seen=seen, cancel_exc=Cancel, input_fn=input_fn)
        except Cancel:
            print("  Cancelled.")
            return False
    if raw:
        dealer_total = v.dealer_visible + raw[0]
        result = rules.outcome(v.player_total, dealer_total, fx.target)
        print(f"  You {v.player_total} vs dealer {dealer_total} (target {fx.target}): "
              + {rules.WIN: "you win", rules.LOSS: "you lose", rules.TIE: "tie"}[result])
    else:
        if manual is None:
            r = ask_choice("  Result? ", {"w": "win", "l": "loss", "t": "tie", "c": "cancel"}, input_fn)
            if r == "c":
                print("  Cancelled.")
                return False
            manual = r
        result = {"w": rules.WIN, "l": rules.LOSS, "t": rules.TIE}[manual]
    pd, dd = rules.damage(result, fx)
    hp["player"] -= pd
    hp["opponent"] -= dd
    print(f"  Damage: you -{pd}, dealer -{dd}.  HP: you {hp['player']}, dealer {hp['opponent']}")
    return True


def edit_hand(hand: List[str], input_fn=input) -> None:
    print(_wrap("Your trumps: " + (", ".join(TRUMPS[k].name for k in hand) or "(none)"),
                initial="  ", subsequent="    "))
    print("  Type a trump to add it, '-name' to remove one, blank to finish.")
    while True:
        raw = ask("  > ", input_fn)
        if not raw:
            return
        remove = raw.startswith("-")
        try:
            key = trump(raw[1:] if remove else raw).key
        except KeyError:
            name = raw[1:].strip() if remove else raw
            print(f"  Unknown trump {name!r}.")
            continue
        if remove:
            if key in hand:
                hand.remove(key)
            else:
                print(f"  {TRUMPS[key].name} is not in your hand.")
                continue
        else:
            hand.append(key)
        print(_wrap("Now: " + (", ".join(TRUMPS[k].name for k in hand) or "(none)"),
                    initial="  ", subsequent="    "))


# ------------------------------------------------------------------- the fights

def choose_opponent(mode: str, input_fn=input) -> Optional[Opponent]:
    allowed = {"story": ("story",), "survival": ("survival", "both"), "survival+": ("survival+", "both"),
               "free": ("story", "survival", "survival+", "both")}[mode]
    opts = [o for o in OPPONENTS.values() if o.mode in allowed]
    if mode == "survival+":
        opts += [o for o in OPPONENTS.values() if o.mode == "survival"]   # early fights can repeat these
    menu = {str(i + 1): f"{o.name} - {_short_dealer(o.settings)}" for i, o in enumerate(opts)}
    menu["b"] = "back"
    pick = ask_choice("Opponent: ", menu, input_fn)
    return None if pick == "b" else opts[int(pick) - 1]


def run_fights(mode: str, input_fn=input) -> None:
    info = MODES.get(mode, MODES["survival+"])
    hp = {"player": int(info["player_hp"]), "opponent": int(info["opponent_hp"])}
    hand: List[str] = []
    fight = 0
    while True:
        fight += 1
        print(line("="))
        print(f" {info['name'] if mode != 'free' else 'Free play'} - fight {fight} | your HP {hp['player']}")
        opponent = choose_opponent(mode, input_fn)
        if opponent is None:
            return
        hp["opponent"] = int(info["opponent_hp"])
        if opponent.note:
            print(_wrap(f"Note: {opponent.note}", initial="  ", subsequent="        "))
        first_survival = mode == "survival" and fight == 1
        if first_survival:
            print("  Note: the first Survival fight deals the dealer's trumps from the story pool.")
        rt_pool = SURVIVAL_FIRST_FIGHT_POOL if first_survival else None
        show_dealer_trump_odds(opponent, rt_pool)
        if not hand:
            print("  Enter your starting trumps (optional).")
            edit_hand(hand, input_fn)
        story_round = {"story_r1": 1, "story_r3": 3}.get(opponent.key, 0)
        rt = RoundTracker(opponent, hand)
        rt.pool = rt_pool
        while hp["player"] > 0 and hp["opponent"] > 0:
            print(line("="))
            print(f" New round vs {opponent.name} | HP you {hp['player']} / dealer {hp['opponent']}")
            if round_loop(rt, hp, story_round, input_fn) == "quit":
                return
            hand[:] = rt.view.player_hand
        if hp["player"] <= 0:
            print("  You're out of HP. Run over.")
            return
        print(f"  {opponent.name} is down.")
        if mode == "story" or (mode in MODES and fight >= int(info["fights"])):
            print("  Mode complete.")
            return


# ---------------------------------------------------------------- tables & sims

def print_tables() -> None:
    print(line("="))
    print(" Two-card starting totals (random deal)")
    for t, p in odds.opening_total_odds().items():
        print(f"   {t:>2}: {pct(p)}")
    print(line())
    print(" Chance your first draw goes over 21, by starting total (random deal)")
    for t, p in odds.opening_bust_odds().items():
        print(f"   {t:>2}: {pct(p)}")
    print(line())
    print(" Scripted story openings (your cards / dealer's cards)")
    seen = set()
    for o in SCRIPTED_OPENINGS:
        k = (o.player, o.dealer)
        if k not in seen:
            seen.add(k)
            rnd = {1: "round 1, fingers", 3: "round 3, saw"}[o.story_round]
            print(f"   {o.player[0]:>2} + {o.player[1]:<2} / {o.dealer[0]:>2} + {o.dealer[1]:<2}  ({rnd})")
    print(line())
    print(" Dealer settings and trump pools")
    for o in OPPONENTS.values():
        print(f"   {o.name}:")
        print(_wrap(dealer.describe(o.settings), initial="      ", subsequent="      "))
        if o.pool:
            odds_txt = ", ".join(f"{TRUMPS[k].name} {p * 100:.0f}%" for k, p in pool_odds(o.pool).items())
            print(_wrap(f"pool: {odds_txt}", initial="      ", subsequent="            "))
    print(line("="))


def print_simulation(opponent_key: str, rounds: int, seed: int) -> None:
    o = OPPONENTS[opponent_key]
    print(f" {o.name}: 'draw until N' over {rounds} rounds each (cards and bets only)")
    print("    N    win    tie   lose")
    for n, s in sim.compare_thresholds(opponent_key, rounds=rounds, seed=seed).items():
        print(f"   {n:>2}  {pct(s.win)} {pct(s.tie)} {pct(s.loss)}")


def export_json() -> str:
    return json.dumps({
        "version": __version__,
        "trumps": [asdict(t) for t in sorted(TRUMPS.values(), key=lambda t: t.id)],
        "pools": POOLS,
        "opponents": {k: {"name": o.name, "mode": o.mode, "settings": asdict(o.settings), "pool": o.pool,
                          "opening_trumps": list(o.opening_trumps), "note": o.note} for k, o in OPPONENTS.items()},
        "player_pools": PLAYER_POOLS,
        "scripted_openings": [asdict(o) for o in SCRIPTED_OPENINGS],
        "dealer_trump_rules": [asdict(r) for r in DEALER_TRUMP_RULES],
        "survival_first_fight_pool": SURVIVAL_FIRST_FIGHT_POOL,
        "rewards": [asdict(r) for r in REWARDS],
        "removed_cards_return_to_deck": rules.REMOVED_CARDS_RETURN_TO_DECK,
    }, indent=2)


# ------------------------------------------------------------------------- main

def interactive(input_fn=input) -> None:
    print(line("="))
    print(f" RE7 '21' helper v{__version__} - odds engine and simulator")
    print(" The deck can't be predicted; every number here comes from the cards you can see.")
    while True:
        print(line("="))
        pick = ask_choice("Mode: ", {"1": "Normal 21 (story)", "2": "Survival 21", "3": "Survival+ 21",
                                     "4": "Free play (any opponent)", "5": "Tables",
                                     "6": "Simulate 'draw until N'", "q": "quit"}, input_fn)
        if pick == "q":
            return
        if pick == "5":
            print_tables()
        elif pick == "6":
            o = choose_opponent("free", input_fn)
            if o:
                print_simulation(o.key, 5000, 1)
        else:
            run_fights({"1": "story", "2": "survival", "3": "survival+", "4": "free"}[pick], input_fn)


def main(argv: Optional[List[str]] = None) -> int:
    p = argparse.ArgumentParser(prog="re7_21", description="Odds engine and simulator for RE7's 21.")
    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = p.add_subparsers(dest="cmd")
    sub.add_parser("tables", help="print the reference tables")
    s = sub.add_parser("simulate", help="compare 'draw until N' policies against one opponent")
    s.add_argument("opponent", choices=sorted(OPPONENTS))
    s.add_argument("--rounds", type=int, default=20000)
    s.add_argument("--seed", type=int, default=1)
    sub.add_parser("export-json", help="print the derived tables as JSON")
    args = p.parse_args(argv)
    try:
        if args.cmd == "tables":
            print_tables()
        elif args.cmd == "simulate":
            print_simulation(args.opponent, args.rounds, args.seed)
        elif args.cmd == "export-json":
            print(export_json())
        else:
            interactive()
    except (Quit, KeyboardInterrupt):
        print()
    return 0


if __name__ == "__main__":
    sys.exit(main())
