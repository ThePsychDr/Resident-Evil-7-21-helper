import contextlib
import io
import json
import unittest

from re7_21 import cli


def run(lines):
    feed = iter(lines)

    def fake_input(prompt=""):
        try:
            return next(feed)
        except StopIteration:
            raise EOFError

    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        try:
            cli.interactive(fake_input)
        except cli.Quit:
            pass
    return out.getvalue()


class InteractiveTest(unittest.TestCase):
    def test_survival_round(self):
        text = run(["2", "1", "Return", "", "7", "8", "9",       # mode, opponent, trumps, cards
                    "A", "H 2", "S", "P Return", "O 10", "U",    # play
                    "D", "4", "q", "q"])
        self.assertIn("Best:", text)
        self.assertIn("Your trumps (EV change", text)
        self.assertIn("Dealer's turn", text)
        self.assertIn("Damage:", text)

    def test_first_survival_fight_uses_story_pool(self):
        text = run(["2", "1", "", "q", "q"])
        self.assertIn("first Survival fight deals the dealer's trumps from the story pool", text)
        self.assertIn("next random trump from its pool (8 entries)", text)   # the story pool, not 6

    def test_dealer_rules_shown(self):
        text = run(["1", "3", "", "q", "q"])
        self.assertIn("When it plays them", text)
        self.assertIn("dealer total 22-24", text)

    def test_story_scripted_opening(self):
        text = run(["1", "1", "", "5", "6", "11", "q", "q"])
        self.assertIn("scripted story opening", text)

    def test_tables_and_simulation(self):
        text = run(["5", "6", "3", "q"])
        self.assertIn("Two-card starting totals", text)
        self.assertIn("'draw until N'", text)

    def test_bad_input_is_retried(self):
        text = run(["9", "4", "1", "", "x", "12", "7", "7", "8",   # repeated 7 -> asked again
                    "7", "8", "9", "Z", "q", "q"])
        self.assertIn("Pick one of", text)
        self.assertIn("Enter card numbers", text)
        self.assertIn("Unknown command", text)

    def test_seen_card_rejected_in_draw_trump_and_finish_round(self):
        text = run(["4", "4", "", "7", "8", "9",
                    "P Perfect Draw", "7", "6",
                    "I Curse", "8", "",
                    "D", "7", "5", "q", "q"])
        self.assertIn("repeated: [7]", text)
        self.assertIn("repeated: [8]", text)
        self.assertNotIn("Can't analyze", text)
        self.assertIn("You 21 vs dealer 14 (target 21): you win", text)

    def test_unknown_trump_and_bad_card_args_reported(self):
        text = run(["4", "4", "", "7", "8", "9",
                    "P Two-Upp", "",
                    "I Bogus", "",
                    "H 99", "H abc", "O 12",
                    "q", "q"])
        self.assertIn("Unknown trump 'Two-Upp'", text)
        self.assertIn("Unknown trump 'Bogus'", text)
        self.assertIn("card 99 is not 1-11", text)
        self.assertIn("not a card number (1-11): 'abc'", text)
        self.assertIn("card 12 is not 1-11", text)

    def test_oblivion_starts_new_round_for_both_sides(self):
        text = run(["4", "4", "", "7", "8", "9",
                    "I Oblivion", "2", "3", "4",
                    "P Oblivion", "5", "6", "10",
                    "q", "q"])
        self.assertNotIn("Use N for the next round", text)
        self.assertEqual(text.count("Starting a new round."), 2)
        self.assertIn("You 11 (face-down 5 + 6) | Dealer shows 10", text)

    def test_stayed_analysis_note_and_totals(self):
        text = run(["2", "1", "5 Card", "Go for 24", "",
                    "7", "8", "9", "P 5 Card", "n", "P Go for 24", "S", "A", "q", "q"])
        self.assertIn("Dealer already stayed: STAY ends the round now", text)
        self.assertIn("final total: 14:100%", text)

    def test_player_shield_assault_curse_and_destroy_pp_block(self):
        text = run(["4", "9", "Shield", "Shield", "Shield", "Shield Assault", "Curse", "Oblivion", "",
                    "7", "8", "9",
                    "P Shield", "P Shield", "P Shield",
                    "P Shield Assault",
                    "P Curse", "11",
                    "I Destroy++",
                    "P Oblivion",
                    "q", "q"])
        self.assertIn("Table: you [Shield Assault]  dealer []", text)
        self.assertIn("Bets: you 1, dealer 4", text)
        self.assertIn("Dealer shows 20 (9 + 11)", text)
        self.assertIn("You can't play trumps while Destroy++ is on the dealer's table.", text)
        self.assertNotIn("Starting a new round.", text)

    def test_subprompt_cancel_single_card_and_empty_undo(self):
        text = run(["4", "4", "", "7", "8", "9",
                    "U",
                    "H 2 3", "O 4 5",
                    "H", "q",
                    "O", "q",
                    "P Perfect Draw", "q",
                    "D", "q",
                    "D", "", "c",
                    "H 6",
                    "q", "q"])
        self.assertIn("Nothing to undo.", text)
        self.assertEqual(text.count(">> Best:"), 1)   # U on empty history did not reprint analysis
        self.assertEqual(text.count("enter 1 card per turn"), 2)
        self.assertEqual(text.count("Cancelled."), 5)
        self.assertIn("You're on 21.", text)          # still in the same round after cancelling

    def test_output_fits_100_column_terminal(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            cli.print_tables()
        for line in out.getvalue().splitlines():
            self.assertLessEqual(len(line), 100, line)
        text = run(["4", "9", "Shield", "Shield Assault", "Love Your Enemy", "",
                    "7", "8", "9", "T", "A", "I Destroy++", "q", "q"])
        for line in text.splitlines():
            self.assertLessEqual(len(line), 100, line)

    def test_return_belief_draw_block_and_trump_noop_messages(self):
        # Turn-1 P Return and I Return must not put the returned card into the dealer's hidden belief
        text = run(["4", "12", "",
                    "9", "10", "6",
                    "P Return", "A",
                    "P Return",
                    "H 5", "I Return", "A",
                    "P Remove", "P Exchange", "P Destroy",
                    "P 5 Card",
                    "I Dead Silence", "P 4 Card", "P Perfect Draw", "A",
                    "W", "-Oblivion", "",
                    "N", "7", "8", "9", "I Return",
                    "q", "q"])
        # After turn-1 P Return of 10 and turn-1 I Return of 9, neither may appear as dealer face-down
        hidden_lines = [ln for ln in text.splitlines() if "Dealer's face-down card:" in ln]
        self.assertGreaterEqual(len(hidden_lines), 2)
        self.assertNotIn("10:", hidden_lines[0])
        self.assertNotIn("9:", hidden_lines[-1])
        self.assertNotIn("4:100%", text)
        self.assertIn("no face-up card to return", text)
        self.assertIn("dealer has no face-up card to remove", text)
        self.assertIn("needs a face-up card on both sides", text)
        self.assertIn("dealer has no trumps on the table", text)
        self.assertIn("the 5 is already out; nothing happened", text)
        self.assertIn("blocked: you can't draw while the dealer's draw-block trump is on the table", text)
        self.assertIn("Oblivion is not in your hand.", text)
        for ln in text.splitlines():
            self.assertLessEqual(len(ln), 100, ln)

    def test_interactive_seen_card_cancel_empty_deck_and_inline_done(self):
        text = run(["4", "4", "", "7", "8", "9",
                    "H", "7", "q",
                    "O", "8", "q",
                    "D 7", "D 99", "D 4",
                    "1", "2", "3",
                    "H 4", "O 5", "H 6", "O 7", "H 8", "O 9", "H 10",
                    "H 11", "O 11", "A",
                    "D 11",
                    "7", "8", "9", "D w",
                    "q", "q"])
        self.assertEqual(text.count("Cancelled."), 2)
        self.assertIn("You 15 vs dealer 13 (target 21): you win", text)
        self.assertEqual(text.count("No cards left in the deck"), 2)
        self.assertNotIn("Can't analyze", text)
        self.assertIn("You 31 vs dealer 35 (target 21): you win", text)
        self.assertIn("HP: you 10, dealer 7", text)


class CommandLineTest(unittest.TestCase):
    def test_export_json(self):
        data = json.loads(cli.export_json())
        self.assertEqual(len(data["trumps"]), 49)
        self.assertIn("8_LassBoss", data["pools"])

    def test_tables_command(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(cli.main(["tables"]), 0)
        self.assertIn("Scripted story openings", out.getvalue())


if __name__ == "__main__":
    unittest.main()
