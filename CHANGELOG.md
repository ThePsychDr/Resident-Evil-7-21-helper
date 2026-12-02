# Changelog

## Unreleased

### Fixed

- Draw trumps (`P`/`I`) and round end (`D`) now reject cards that are already in play instead of corrupting the round state or miscalculating HP.
- `A` (`dealer_final_distribution`) now stops at the dealer's current total when the dealer has already stayed (`S`), and the analysis note reflects that staying ends the round immediately.
- Unknown trump names on `P`/`I`/`W` and invalid card numbers on `H`/`O` now report what was rejected instead of silently re-prompting, and `Oblivion` starts the next round cleanly for both sides with an accurate message.
- Player `Shield Assault` / `Shield Assault+` now removes Shields from your table (both in play and in `A` advice), `P Curse` prompts for the card given to the dealer, `Destroy++` blocks trump plays consistently, and `A` now scores `Escape`, `Dead Silence`, `Curse`, and `Oblivion`.
- Typing `q` (or cancel) at mid-round sub-prompts (`H`, `O`, `D`, `P`, `I`) now cancels the command instead of leaving the fight, `H`/`O` reject multi-card typos, and `U` no longer reprints the full analysis when there is nothing to undo.
- Opponent menus, `tables`, `T` pool/rules output, and `A` full analysis now wrap cleanly to fit a 100x30 terminal window.
- `Return` (`P Return`, `I Return`, and `A` trump advice) no longer treats the returned card as a possible dealer face-down card; draw trumps under `Dead Silence`/`Desperation` or an empty deck no longer prompt or corrupt dealer belief; no-op trumps and `W -name` for an unheld trump now report what happened.
- Interactive `H`/`O` prompts now reject already-seen cards inside the sub-prompt (so `q` cancels instead of leaving the fight), `H`/`O` reject draws when only the dealer's face-down card remains, and `D` accepts inline card or `w`/`l`/`t` arguments.
- Fixed `sim.engine_policy()` calling `odds.analyze()` with an extra argument (`TypeError`).

## v2.0.0 (2026-10-31)

A rebuild as a rules-accurate simulator and odds engine. The data behind it (trump effects, trump
pools, dealer settings, scripted deals) now comes from the game's own files.

**Why not a next-card predictor.** The shuffle uses the game's engine-wide random number generator,
seeded from the clock at startup and shared with the rest of the game, so the next card can't be known
from outside the game on any platform. v2 plays the rules exactly instead.

### New

- Exact odds of winning, tying and losing for drawing now, passing this turn, or stopping for good,
  with the expected HP swing for each (bets included).
- The dealer's face-down card is tracked as a probability and narrowed down from what the dealer does.
- Story rounds 1 and 3's scripted opening deals are recognised; a match names the dealer's face-down
  card.
- Every trump in your hand is played out and scored by the exact change in your odds and expected HP.
- The dealer's next-trump odds from its real pool, and the game's own rules for when it plays them
  (`T`).
- All 49 trumps, with what the data says each one does.
- Real hit/stand settings for every opponent, including story rounds 1-3, the Survival+ variants, the
  final boss and Mr. Big Head.
- The dealer model uses the game's own turn numbers: it rates its next card over the real deck (as if
  it had seen your face-down card). Between its borders it draws at the game's 80% "good next card"
  threshold, and it compares the borders raw as the decoded code does. Both are switches, since the
  decision itself and what Go For cards do to the borders are not decoded yet.
- `S` (dealer stayed) and `U` (undo) commands.
- `python -m re7_21 tables`, `simulate <opponent>` and `export-json`.
- A seedable simulator for rounds and fights, and a test suite.

### Changed

- The code is now a package (`re7_21/`); `re7_helper_latest.py` starts it, so the old command still
  works.
- Trump descriptions follow the data: Curse and Black Magic discard the dealer's own trumps; Remove
  and Two-Up+ take the opponent's last face-up card; Ultimate Draw's extra trump draws are marked
  unverified.
- The story-mode opponent is Hoffman, with separate settings for each of the three rounds.

### Fixed

- While the dealer was still drawing, its final total ignored its face-down card.
- Dealer settings were estimates; every dealer is now satisfied at 18 with its real take-card border.

### Removed

- The challenge tracker, saved progress and the Survival+ variant prompts by sack markings. v1 is kept
  in `legacy/` with its rule table.

### Known open questions

- Where a removed card goes (out of play, as v1 and v2 assume, or back into the deck): one switch in
  `re7_21/rules.py`.
- Which of its turn numbers the dealer's draw decision reads; between its two borders the helper uses
  a stated model, with switches in `re7_21/dealer.py`.
