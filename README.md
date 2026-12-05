# Resident Evil 7: 21 helper

A rules-accurate simulator and odds engine for **21**, the card game in *Resident Evil 7: Biohazard,
Banned Footage Vol. 2*. Keep it open next to the game: enter the cards you can see and it tells you
your exact chances of winning, tying and losing if you draw or stay, what the dealer's face-down card
probably is, and what each of your trumps would do for you right now.

Version 2 is a rebuild. Every trump effect, trump pool, dealer setting and scripted deal now comes
from the game's own data files instead of internet sources and guesswork.

## Why it can't tell you the next card

The game shuffles with its engine-wide random number generator. That generator is seeded from the
clock when the game starts and is shared by well over a thousand other places in the game (enemy AI,
particles, item drops and more), so by the time a round starts nobody can know where it is. No
helper can predict the next card on any platform without reading the game's memory, and this one
doesn't try. What it does instead is play the rules exactly: every number below is computed from the
cards you can see.

## Quick start

Python 3.8 or newer, no other dependencies.

```bash
python re7_helper_latest.py
```

(`python -m re7_21` does the same.) Pick a mode and an opponent, enter your trumps if you like, then
each round enter your face-down card, your face-up card and the dealer's face-up card.

Commands during a round use the same letters as before:

| Key | What it does |
|---|---|
| `A` | Full analysis: dealer's likely face-down card, its final total if you stay, and every trump in your hand scored |
| `H 5` | You drew a 5 |
| `O 9` | The dealer drew a 9 |
| `S` | The dealer stayed |
| `P name` | You played a trump (e.g. `P Return`, `P 5 Card`, `P Go for 24`) |
| `I name` | The dealer played a trump |
| `W` | Edit your trump hand |
| `T` | Odds of the dealer's next trump, from its real pool |
| `U` | Undo the last entry |
| `D` | Round over: enter the dealer's face-down card (or the result) and HP updates |
| `N` / `Q` / `?` | Next round / leave the fight / help |

After you draw, tell the helper what the dealer did (`O` or `S`); the analysis appears at each of
your turns.

### What the analysis shows

```
 Target 21 | You 15 (face-down 7 + 8) | Dealer shows 9
 Bets: you 1, dealer 1
 Unseen: 1 2 3 4 5 6 10 11
 Dealer's face-down card: 3:16%  4:16%  5:16%  6:16%  10:16%  11:16%  1:1%  2:1%
 Next card: over 21 23.9% | exactly 21 11.9%
 DRAW  win  55.4%  tie   5.4%  lose  39.2%   EV +0.16 HP
 STAY  win  50.5%  tie  16.5%  lose  33.0%   EV +0.18 HP
 STOP  win  50.5%  tie  16.5%  lose  33.0%   EV +0.18 HP
 >> Best: STAY
```

- **DRAW**: take a card now, then keep playing the best way.
- **STAY**: pass this turn. The round only ends when both sides stay one after the other, so if the
  dealer draws you can still draw afterwards.
- **STOP**: stay now and never draw again.
- **EV** is the expected HP swing for the round: the dealer's bet if you win, minus your bet if you
  lose. Bet trumps change it, so the best play accounts for them.

The dealer's face-down card starts out equally likely to be any card you haven't seen. Each time the
dealer draws or stays, the helper checks which face-down cards fit that choice and updates (above, the
dealer stayed on a 9, which rules out a 1 or a 2 underneath: with either it would have drawn). Here
the dealer has stayed, so staying ends the round. In story rounds 1 and 3, if
your opening matches one of the game's scripted deals, the helper tells you the dealer's face-down
card outright.

## Other tools

```bash
python -m re7_21 tables                 # starting-total odds, first-draw bust odds, scripted deals, pools
python -m re7_21 simulate molded        # win/tie/loss for "draw until N" against one opponent
python -m re7_21 export-json            # every derived table as JSON, for your own tools
```

Or use the package directly:

```python
from re7_21 import odds
from re7_21.data import OPPONENTS

view = odds.View(player_cards=[7, 8], dealer_up=[9], player_hand=["Return", "BetUp_2p"])
a = odds.analyze(view, OPPONENTS["molded"].settings)
print(a.best, a.draw, a.stay)
for advice in odds.advise_trumps(view, OPPONENTS["molded"].settings):
    print(advice.name, advice.gain, advice.detail)
```

`re7_21.sim` plays whole rounds and fights with a seedable shuffle, and `re7_21.trumps` applies every
trump effect to a round. Tests: `python -m unittest discover -s tests`.

## The rules it plays

- Eleven cards, 1 to 11, one of each per round. Each side gets two: the first face-down, the second
  face-up. Every later card is drawn face-up.
- You act first. Each turn a side draws or stays; the round ends when both stay in a row. Going over
  doesn't end the round.
- Closest to the target (21, or 17/24/27 under a Go For card) without going over wins. If one side is
  over, it loses. If both are over, the lower total wins. Equal totals tie.
- The loser takes damage equal to their bet. Bets start at 1; trumps on the table raise or lower them.
- In story mode, rounds 1 (fingers) and 3 (saw) can open with a scripted deal: four cards are placed
  and only the other seven are shuffled.

## Trumps

All 49 trumps in the game, with what the game's data says they do. Effects marked * have their size
or extra behaviour in the game's code rather than its data, so the text follows the card in game.

| Trump | Internal | Effect | Lasts |
|---|---|---|---|
| One-Up | `BetUp_1p` | Opponent's bet +1 while on the table. | table |
| Two-Up | `BetUp_2` | Opponent's bet +2 while on the table. | table |
| Two-Up | `BetUp_2p` | Opponent's bet +2 while on the table. | table |
| Two-Up+ | `BetUp_2x` | Remove your opponent's last face-up card from their hand. Opponent's bet +2 while on the table. | table |
| Shield | `BetDown_1` | Your bet -1 while on the table. | table |
| Shield+ | `BetDown_2` | Your bet -2 while on the table. | table |
| Twenty-One Up | `BetUp_21` | Opponent's bet +21 while on the table. * | table |
| 2-7 Card | `Draw_2`..`Draw_7` | Draw that card if it is still in the deck; otherwise nothing happens. | once |
| 2-7 Card | `Draw_2p`..`Draw_7p` | The dealers' copies of the same cards. | once |
| Perfect Draw | `PerfectDraw` | Draw the best card left in the deck. | once |
| Ultimate Draw | `PerfectDraw_x` | Draw the best card left in the deck. * | once |
| Perfect Draw+ | `PerfectDraw_p` | Draw the best card left in the deck. Opponent's bet +5 while on the table. | table |
| Love Your Enemy | `Gift` | Your opponent draws the best card left in the deck for them. | once |
| Trump Switch | `SPChange` | Discard 2 of your trumps at random, then draw 3 trumps. * | once |
| Trump Switch+ | `SPChange_p` | Discard 1 of your trumps at random, then draw 4 trumps. * | once |
| Exchange | `Exchange` | Swap the last face-up cards drawn by you and your opponent. | once |
| Return | `Return` | Return your last face-up card to the deck. | once |
| Remove | `Remove` | Remove your opponent's last face-up card from their hand. | once |
| Destroy | `Destroy` | Remove the last trump your opponent put on the table. | once |
| Destroy+ | `Destroy_p` | Remove every trump your opponent has on the table. | once |
| Destroy++ | `Destroy_pp` | Remove every trump your opponent has on the table; they can't play trumps while this is on the table. | table |
| Harvest | `Replace` | Draw a trump after each trump you play while this is on the table. * | table |
| Desperation | `Desperation` | Both bets +100. Your opponent can't draw cards while this is on the table. * | table |
| Shield Assault | `ShieldAssault` | Remove 3 of your Shields from the table. Opponent's bet +3 while on the table. | table |
| Shield Assault+ | `ShieldAssault_p` | Remove 2 of your Shields from the table. Opponent's bet +5 while on the table. | table |
| Happiness | `Happiness` | Both players draw 1 trump. * | once |
| Mind Shift | `MindShift` | Opponent loses half their trumps at round end unless they play 2 trumps this round. | table |
| Mind Shift+ | `MindShift_p` | Opponent loses all their trumps at round end unless they play 3 trumps this round. | table |
| Desire | `Desire` | Opponent's bet + half the trumps in their hand while on the table. * | table |
| Desire+ | `Desire_p` | Opponent's bet + the trumps in their hand while on the table. * | table |
| Escape | `Escape` | If you lose while this is on the table, you take no damage. | table |
| Dead Silence | `DeadSilence` | Your opponent can't draw cards while this is on the table. | table |
| Oblivion | `Oblivion` | Ends the round at once with no result; a new round starts. | table |
| Conjure | `Conjuring` | Draw 3 trumps. Your own bet +1 while on the table. * | table |
| Black Magic | `BlackMagic` | Discard half of your trumps. Draw the best card left in the deck. Opponent's bet +10 while on the table. | table |
| Curse | `Curse` | Discard 1 of your trumps. Your opponent draws the highest card left in the deck. | once |
| Go for 17 / 24 / 27 | `Goal_17` / `Goal_24` / `Goal_27` | Closest to 17 / 24 / 27 wins while on the table. Replaces other Go For cards. | table |

"Your" means whoever plays the card. When the dealer plays Curse or Black Magic, the discard comes out
of the dealer's own hand.

"Best card" means the highest card that keeps you at or under the target; if every card would put you
over, the lowest one.

## Opponents

Each opponent's hit/stand settings and trump pool, straight from the game's data. The pool percentages
are the chance that one random trump the dealer gets is that card.

| Opponent | Always draws under | Always stays from | In between | Trump pool |
|---|---|---|---|---|
| Hoffman, story round 1 (fingers) | 11 | 18 | stays | Two-Up 38%, 4 Card 25%, Remove 25%, 5 Card 12% |
| Hoffman, story round 2 (shock) | 14 | 18 | draws if it's safe | Two-Up 38%, 4 Card 25%, Remove 25%, 5 Card 12% |
| Hoffman, story round 3 (saw) | 14 | 18 | draws if it's safe | Destroy 33%, Remove 33%, Two-Up 17%, Go for 24 17% |
| Tally Mark Hoffman (Attacker) | 11 | 18 | draws if it's safe | One-Up 50%, 2 Card 17%, 4 Card 17%, 6 Card 17% |
| Tally Mark Hoffman, weak | 17 | 18 | stays | Twenty-One Up 33%, One-Up 17%, Two-Up 17%, 4 Card 17%, 6 Card 17% |
| Barbed Wire Hoffman (Defence) | 12 | 18 | stays | Shield 100% |
| Barbed Wire Hoffman, strong | 12 | 18 | stays | Shield 75%, One-Up 25% |
| Bloody Handprints Hoffman (Tricky) | 11 | 18 | draws if it's safe | Happiness 33%, Mind Shift 33%, Desire 22%, Return 11% |
| Molded Hoffman | 11 | 18 | draws if it's safe | Curse 25%, Two-Up 17%, Black Magic 17%, Conjure 17%, Go for 17 17%, Destroy+ 8% |
| Tally Mark Hoffman+ (Survival+) | 14 | 18 | draws if it's safe | Two-Up 44%, Twenty-One Up 11%, 2-5 Card 11% each |
| Barbed Wire Hoffman+ (Survival+) | 14 | 18 | stays | Shield 60%, Two-Up 20%, Trump Switch+ 10%, Shield Assault+ 10% |
| Bloody Handprints Hoffman+ (Survival+) | 14 | 18 | draws if it's safe | Happiness 36%, Mind Shift+ 36%, Desire+ 18%, Go for 24 9% |
| Undead Hoffman (final boss) | 14 | 18 | draws if it's safe | Two-Up+ 33%, Ultimate Draw 33%, Dead Silence 22%, Perfect Draw+ 11% |
| Mr. Big Head (special guest) | 14 | 18 | draws if it's safe | Escape 100% |

The final boss opens with Perfect Draw+, Dead Silence, Ultimate Draw and Oblivion. Mr. Big Head shows
up through a lottery when the next opponent is chosen, only deep in a run (10% in Survival+, 20% in
Survival after six wins). The first Survival fight deals the dealer's trumps from the story pool,
whichever Hoffman it is.

Press `T` in a fight for the dealer's pool and, where the game defines them, the rules for when it
plays a trump. Story Hoffman, for example, plays 5 Card on a total of 13 to 16 while the 5 is still
unseen, Go for 24 on 22 to 24, and Remove when you stay.

The settings themselves are exact, and so is how the game rates the dealer's next card each turn: the
share of the cards left in the deck that would keep it at or under the target. It counts the real
deck, as if the dealer had seen your face-down card. Which numbers the draw decision itself reads
isn't decoded yet, so the decision between the two borders is a model: "draws if it's safe" means
at least 80% of the deck is safe, the game's own threshold for a good next card. The decoded code
compares the borders raw, so the helper keeps them fixed under Go For cards; what a Go For card really
does to them is unverified. The helper's numbers depend on this model only between the borders, and
`re7_21/dealer.py` has the switches.

## What changed from v1

If you used the previous version:

- **Same command, same letters.** `python re7_helper_latest.py` still starts it, and A/H/O/I/P/W/D
  still mean what they did. New: `S` (dealer stayed), `T` (dealer trump odds), `U` (undo).
- **Opponents come from the game data.** Their hit/stand settings and trump pools are the game's own;
  v1's per-opponent numbers were estimates. Several were off: every dealer is satisfied at 18, and
  the take-card borders are 11, 12, 14 or 17.
- **The dealer's face-down card counts.** While the dealer was still drawing, v1 estimated its final
  total from the face-up cards alone. v2 tracks the face-down card as a probability and narrows it
  down from the dealer's choices.
- **Exact odds instead of weights.** v1 ranked trumps with fixed utility weights. v2 plays each trump
  out and reports the exact change in your chances and expected HP.
- **Trump fixes.** All 49 trumps are in, including ones v1 didn't have (Twenty-One Up, Desperation,
  Shield Assault+, Harvest and the rest). Curse and Black Magic discard the dealer's own trumps, not
  yours. Ultimate Draw's extra trump draws aren't in the data, so they're marked unverified.
- **Story mode.** The story opponent is Hoffman (v1 said Lucas), with its real round-by-round
  settings, and the scripted deals in rounds 1 and 3 are recognised.
- **Not carried over:** the challenge tracker and the Survival+ variant prompts by sack markings.
  v1 is still in `legacy/re7_helper_v1.py` if you want them.

## Still to confirm in game

- Where a card goes after Remove or Two-Up+. The helper takes it out of play for the round: cards in
  the game's code carry a "removed" flag, which fits a dead card better than one shuffled back.
  `rules.REMOVED_CARDS_RETURN_TO_DECK` switches the whole helper over if play shows otherwise.
- How the dealer decides between its two borders (see Opponents).
- The round rules in "The rules it plays" (both over: the lower total wins; bets start at 1; which
  card Perfect Draw takes when every card would put you over) come from play and the v1 helper, not
  from decoded data.
- Ultimate Draw's trump draws, Happiness, and the exact size of the * effects in the trump table.
- How often a story round uses a scripted deal rather than a random one, and which dealer card is
  face-up in a scripted deal (the helper weighs both).

## Credits

Game data decoded from my own copy of the game; no game files are included here, only tables of the
values. Thanks to alphazolam's RE_RSZ templates, which made the RE7 data files readable.

Not affiliated with or endorsed by Capcom. Resident Evil is a trademark of Capcom.

If you build on this, please give credit.

Free forever — if this saved you a Survival+ run, you can leave a tip on [Ko-fi](https://ko-fi.com/thepsychdr).
