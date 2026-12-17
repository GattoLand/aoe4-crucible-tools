from contextlib import redirect_stderr, redirect_stdout
import io
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

import start_here
from crucible_farm import arguments, main as farm_main, run_batch, show_progress
from src import console_ui as ui
from src.farm import Match


class GuidedMenuTests(unittest.TestCase):
    def setUp(self):
        for name, target in (("run_game", "start_here.run_game"),
                             ("editor", "start_here.crucible_editor.main"),
                             ("practice", "start_here.verify_recovery.main")):
            mock = patch(target, return_value=0)
            setattr(self, name, mock.start())
            self.addCleanup(mock.stop)

    def menu(self, *answers):
        output = io.StringIO()
        with patch("builtins.input", side_effect=answers), redirect_stdout(output):
            self.assertEqual(start_here.main(), 0)
        return output.getvalue()

    def test_open_exit_cancel_and_back_never_touch_the_game(self):
        menu = self.menu("0")
        self.assertNotIn("START A BATCH", menu)
        self.assertIn("1   Start at the first Boon", menu)
        self.assertIn("2   Continue from a previous win", menu)
        self.assertIn("3   Check the game screen", menu)
        output = self.menu("12", "1", "q", "1", "", "", "20", "cancel", "0")
        self.assertIn("Choose a listed number", output)
        self.assertIn("--runs 20", output)
        self.assertIn("Cancelled", output)
        self.run_game.assert_not_called()
        self.editor.assert_not_called()
        self.practice.assert_not_called()

    def test_q_at_the_final_prompt_does_not_start_or_resume(self):
        for action in ("1", "2"):
            self.menu(action, "", "", "20", "q", "0")
        self.run_game.assert_not_called()
        self.editor.assert_not_called()
        self.practice.assert_not_called()

    def test_check_is_read_only(self):
        output = self.menu("3", "", "", "", "0")
        self.assertNotIn("READY TO", output)
        self.assertIn("1/2   PLAY MODE", output)
        self.assertIn("2/2   MEDAL", output)
        self.assertNotIn("3/3   WINS", output)
        self.run_game.assert_called_once()
        args = arguments(self.run_game.call_args.args[0])
        self.assertTrue(args.check and args.background)
        self.assertFalse(args.probe_scar or args.backup or args.from_debrief)

    def test_start_defaults_are_one_background_gold_with_no_backup(self):
        output = self.menu("", "", "", "", "", "0")
        self.assertIn("START A BATCH", output)
        self.assertIn("1 NEW WIN ", output)
        self.assertIn("Use at your own risk.", output)
        self.assertIn("Account restrictions", output)
        self.assertIn("https://store.steampowered.com/subscriber_agreement/#4", output)
        self.assertIn("AoE4 EULA", output)
        self.assertIn("https://store.steampowered.com/eula/1466860_eula_0", output)
        self.assertIn("No save backup", output)
        self.assertIn("Play continues while you watch.", output)
        self.assertNotIn("Switch away to resume", output)
        self.run_game.assert_called_once()
        args = arguments(self.run_game.call_args.args[0])
        self.assertEqual((args.runs, args.medal), (1, "gold"))
        self.assertTrue(args.background)
        self.assertFalse(args.wait_for_focus or args.from_debrief or args.backup or args.pause_when_viewing)

    def test_resume_validates_count_and_passes_only_additional_wins(self):
        output = self.menu("2", "3", "2", "zero", "0", "-2", "3", "", "0")
        self.assertEqual(output.count("Enter a whole number"), 3)
        self.assertIn("READY TO CONTINUE", output)
        self.assertIn("AoE4 EULA", output)
        self.assertIn("https://store.steampowered.com/eula/1466860_eula_0", output)
        self.assertIn("3 MORE WINS", output)
        self.assertIn("Victory screen", output)
        self.run_game.assert_called_once()
        args = arguments(self.run_game.call_args.args[0])
        self.assertTrue(args.from_debrief and args.wait_for_focus)
        self.assertFalse(args.background)
        self.assertEqual((args.runs, args.medal), (3, "bronze"))

    def test_foreground_and_diamond_are_explicit(self):
        self.menu("1", "2", "3", "2", "", "0")
        args = arguments(self.run_game.call_args.args[0])
        self.assertFalse(args.background or args.wait_for_focus)
        self.assertEqual((args.runs, args.medal), (2, "diamond"))

    def test_save_actions_never_run_a_game(self):
        self.menu("4", "5", "0")
        self.run_game.assert_not_called()
        self.editor.assert_called_once_with(["locate"])
        self.practice.assert_called_once_with([])


class ConfirmationTests(unittest.TestCase):
    def test_summary_and_keys_are_together_before_start_and_resume(self):
        for action, verb, count, screen in [
            ("1", "Start", "25 NEW WINS", "First Boon"),
            ("2", "Continue", "25 MORE WINS", "Victory screen"),
        ]:
            answers = iter(["1", "1", "25", "q"])
            out = io.StringIO()

            def answer(prompt):
                print(prompt)
                return next(answers)

            with self.subTest(action=action), redirect_stdout(out), patch("builtins.input", answer), \
                    patch("start_here.run_game") as run, self.assertRaises(start_here.Back):
                start_here.run_wizard(action)
            run.assert_not_called()
            summary = out.getvalue().split("READY TO " + verb.upper(), 1)[1]
            for label in (count, "Background", "Gold I", screen, "No save backup", "F12"):
                self.assertIn(label, summary)
            self.assertTrue(summary.rstrip().endswith(f"[Enter] {verb}    [Q] Go back >"))

    def test_narrow_and_standard_box_borders_stay_aligned(self):
        for columns in (36, 40, 58, 80, 120):
            for unicode_box in (False, True):
                with self.subTest(columns=columns, unicode=unicode_box):
                    summary = start_here.batch_summary("Switch away during matches", "diamond", 100,
                                                       True, columns=columns, unicode_box=unicode_box)
                    rows = summary.splitlines()
                    self.assertEqual(len(set(map(len, rows))), 1)
                    self.assertLess(len(rows[0]), columns)
                    self.assertIn("100 MORE WINS", summary)
                    self.assertEqual(rows[0][0], "╔" if unicode_box else "+")
                    self.assertEqual(rows[-1][-1], "╝" if unicode_box else "+")
                    if not unicode_box:
                        self.assertTrue(summary.isascii())


class SectionTests(unittest.TestCase):
    def test_input_sections_review_and_command_are_in_order(self):
        answers = iter(["", "1", "", "30", "q", "0"])
        output = io.StringIO()

        def answer(prompt):
            value = next(answers)
            print(prompt + value)
            return value

        with redirect_stdout(output), patch("builtins.input", answer), patch("start_here.run_game") as run:
            start_here.main()
        run.assert_not_called()
        text = output.getvalue()
        labels = ["PLAY  --", "TOOLS  --", "Choose an option [1]", "1/3   PLAY MODE",
                  "Mode [1] >", "2/3   MEDAL", "Medal [1] >", "3/3   WINS", "Number of wins [1] >",
                  "REVIEW", "BEFORE YOU START", "EQUIVALENT COMMAND", "--runs 30",
                  "READY TO START", "30 NEW WINS", "[Enter] Start"]
        positions = [text.index(label) for label in labels]
        self.assertEqual(sorted(positions), positions)
        self.assertNotIn("\033", text)

    def test_compact_mode_choices_wrap_inside_a_narrow_terminal(self):
        out = io.StringIO()
        with redirect_stdout(out), patch("src.console_ui.shutil.get_terminal_size",
                                        return_value=os.terminal_size((40, 25))):
            ui.section("1/3   PLAY MODE")
            ui.option("1", "Background", "Watch AoE IV or switch apps.")
            ui.option("2", "Foreground", "Stay in the game. Leave the controls idle.")
        self.assertLess(max(map(len, out.getvalue().splitlines())), 40)
        self.assertIn("Watch AoE IV or switch apps.", out.getvalue())

    def test_no_color_and_noninteractive_fallback(self):
        with patch.object(ui, "VT", True), patch("sys.stdout.isatty", return_value=True), \
                patch.dict(os.environ, {"NO_COLOR": "1"}):
            self.assertNotIn("\033", ui.prompt("Mode [1]"))
        out = io.StringIO()
        with redirect_stdout(out), patch.object(ui, "VT", True):
            ui.next_page()
            ui.section("TOOLS")
        self.assertNotIn("\033", out.getvalue())

    def test_warnings_and_unchecked_debrief_stay_visible(self):
        out = io.StringIO()
        with redirect_stdout(out):
            show_progress("AoE IV is in front. Input paused.")
            show_progress("The current SCAR rule may still be active.")
            show_progress("Run 1/1 won at 6,809 trigger score with 1 side objectives "
                          "in 68.2s from the Boon to the logged win (debrief not checked).")
        text = out.getvalue()
        for label in ("Input paused", "may still be active", "1 side objective", "debrief was not checked"):
            self.assertIn(label, text)

    def test_map_is_visible_on_every_run_even_in_a_narrow_window(self):
        for width in (40, 72):
            out = io.StringIO()
            with redirect_stdout(out), patch.object(ui, "width", return_value=width):
                show_progress("Run 111/150 aiming for Gold I on Forest Lords.")
            self.assertIn("RUN 111 OF 150", out.getvalue())
            self.assertIn("Forest Lords", out.getvalue())
            self.assertLessEqual(max(map(len, out.getvalue().splitlines())), width + 2)

    def test_progress_groups_runs_and_keeps_diagnostics_in_log(self):
        out = io.StringIO()
        farm = Mock(background_only=True, wait_for_focus=False, waited_for_input=False)
        detail = "Posted Choose Later to the background game at client (1190, 1117)."

        def simulate(*args, **kwargs):
            farm.report("Run 1/1 aiming for Gold I.")
            farm.report(detail)
            farm.report("Run 1/1 won at 6,809 trigger score with 2 side objectives "
                        "in 69.0s from the Boon to the debrief.")
            return 69.0, 0.0

        farm.run.side_effect = simulate
        with TemporaryDirectory() as tmp, redirect_stdout(out):
            run_batch(farm, 1, Path(tmp), client_size=(1920, 1080))
            log = (Path(tmp) / "farm.log").read_text(encoding="utf-8")
            self.assertIn(detail, log)
            self.assertIn("Initial client size 1920x1080.", log)
        text = out.getvalue()
        for label in ("LIVE PROGRESS", "RUN 1 OF 1", "WON", "6,809", "69.0s", "BATCH COMPLETE"):
            self.assertIn(label, text)
        self.assertNotIn(detail, text)


class LauncherReloadTests(unittest.TestCase):
    def test_each_action_reads_the_current_runner_from_the_launcher_folder(self):
        with TemporaryDirectory(prefix="launcher test ") as tmp, patch("start_here.ROOT", Path(tmp)):
            root = Path(tmp)
            script = root / "crucible_farm.py"
            for marker in ["first", "updated"]:
                script.write_text(
                    "from pathlib import Path\nimport sys\n"
                    "assert sys.argv[1:] == ['run', '--background', '--check']\n"
                    f"Path('loaded.txt').write_text('{marker}')\n", encoding="utf-8")
                self.assertEqual(start_here.run_game(["run", "--background", "--check"]), 0)
                self.assertEqual((root / "loaded.txt").read_text(), marker)


class ScreenCheckTests(unittest.TestCase):
    def test_background_focus_policy_applies_before_attaching(self):
        for flags, expected in (([], False), (["--pause-when-viewing"], True)):
            with self.subTest(flags=flags), patch("crucible_farm.os") as system, \
                    patch("src.farm_background.BackgroundGame") as controller, \
                    redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                system.name = "nt"
                game = controller.return_value.__enter__.return_value

                def attach():
                    self.assertIs(game.pause_when_viewing, expected)
                    raise OSError("Simulated end of check")

                game.attach.side_effect = attach
                self.assertEqual(farm_main(["run", "--check", "--background", *flags]), 1)
                game.attach.assert_called_once()
                game.click.assert_not_called()

    def test_screen_check_reports_only_a_visible_boon_or_verified_replay(self):
        for won, visible, status, expected in [
            (None, True, 0, "Confirmed the solo Custom match"),
            (True, True, 0, "Play Again is visible"),
            (True, False, 1, "Play Again is not visible"),
        ]:
            with self.subTest(won=won, visible=visible), patch("crucible_farm.os") as system, \
                    patch("src.farm_background.BackgroundGame") as controller, \
                    patch("crucible_farm.ScarLog") as scar:
                system.name = "nt"
                game = controller.return_value.__enter__.return_value
                game.background_only = True
                game.bounds.return_value = (0, 0, 2560, 1440)
                game.visible.return_value = visible
                token = "abc012345678"
                match = Match(number=1, difficulty=7, custom=True, solo=True, conqueror_disabled=True,
                              mission="Daimyo Dynamics", boon_event=True, started=bool(won), won=won)
                replies = {(token, "PROBE"): "true", (token, "ARM"): "6800", (token, "FINISH"): "6809 2"}
                scar.return_value = Mock(match=match, loading=False, failed=False, receipts=replies if won else {})
                output = io.StringIO()
                with redirect_stdout(output), redirect_stderr(output):
                    result = farm_main(["run", "--check", "--background", "--medal", "gold", "--log", "sample"])
                self.assertEqual(result, status)
                self.assertIn(expected, output.getvalue())
                if won:
                    game.check_capture.assert_called_once_with()
                else:
                    game.check_capture.assert_called_once_with(boon=True)
                game.open_console.assert_not_called()
                game.click.assert_not_called()
                game.command.assert_not_called()


@unittest.skipUnless(os.name == "nt", "The double-click launcher is for Windows")
class WindowsLauncherTests(unittest.TestCase):
    def test_practice_from_another_directory(self):
        launcher = Path(__file__).resolve().parents[1] / "Start Here.cmd"
        with TemporaryDirectory() as cwd:
            result = subprocess.run([os.environ.get("COMSPEC", "cmd.exe"), "/d", "/c", str(launcher)],
                                    input="5\n0\n", cwd=cwd, text=True, capture_output=True,
                                    errors="replace", timeout=30)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("Working-copy recovery passed", result.stdout)
            self.assertIn("4/4  Verified the rollback copy", result.stdout)
            self.assertEqual(list(Path(cwd).iterdir()), [])
