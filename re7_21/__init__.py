"""Rules-accurate simulator and odds engine for the "21" card game in
Resident Evil 7: Banned Footage Vol. 2.

Modules:
    data    derived tables (trump effects, trump pools, dealer settings, scripted deals)
    rules   scoring, outcomes, bets, card-draw rules
    trumps  trump effects applied to a round
    dealer  the dealer's hit/stand model
    odds    exact odds and best play from what you can see
    sim     seedable round/match simulator
    cli     the interactive companion (python -m re7_21)
"""

__version__ = "2.0.0"
