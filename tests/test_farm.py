from contextlib import redirect_stdout
import io
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from crucible_farm import arguments, prepare_backup, run_batch
from src.farm import Farm, FarmError, MEDALS, MISSIONS, PLAY_ATTEMPTS, ScarLog, probe_command, scar_commands
from src.farm_background import (BackgroundGame, WM_CHAR, WM_KEYUP, WM_LBUTTONUP, WM_MOUSEMOVE,
                                 WM_SYSKEYDOWN)
from src.farm_windows import (BOON_SAMPLE, CONSOLE_SAMPLE, DOT_SAMPLE, STABLE_SAMPLE, WindowsGame, find_play_button,
                              looks_like_button, overlay_change)


def start_match(log, *, coop=False, difficulty=7, mission="Lost Desert"):
    for message in (
        f"Difficulty - Test ({difficulty})",
        "Conqueror - Disabled",
        "Custom - Enabled",
        f"Coop - {'Enabled' if coop else 'Disabled'}",
        f"------------- {mission} starting with Test difficulty ({difficulty}) -------------",
        "Rogue unpaused at 14",
    ):
        log.consume(message)


class FakeDesktop:
    def __init__(self, log):
        self.log = log
        self.screen = "boon"
        self.console = False
        self.inputs = []
        self.commands = []
        self.skip_def = None
        self.probe_result = "true"
        self.loading_event = True
        self.replay_mission = None
        self.ignore_play = 0
        self.token = None
        self.focused = True

    def check_session(self):
        pass

    def is_foreground(self):
        return self.focused

    def debrief_uncovered(self):
        assert self.focused
        return True

    def check(self):
        if not self.focused:
            raise FarmError("The game lost focus. Farming stopped.")

    def visible(self, button):
        assert self.focused
        return self.screen == button

    def click(self, button):
        assert self.visible(button) and not self.console
        self.inputs.append(button)
        if button == "boon":
            self.log.consume("Main Objective Started")
            self.log.consume(f"CF_FINISH {self.token} {self.score} 2")
            self.log.consume("Game_EndSP. Win: true")
            self.screen = "replay"
        elif button == "replay":
            self.screen = "loading"
            if self.loading_event:
                self.log.consume("Registering module Rogue")

    def try_play(self):
        assert self.focused
        if self.screen == "loading":
            assert not self.console
            self.inputs.append("loading")
            if self.ignore_play:
                self.ignore_play -= 1
            else:
                start_match(self.log, mission=self.replay_mission or self.log.match.mission)
                self.screen = "boon"
            return 374, 1150

    def open_console(self):
        assert self.focused
        self.inputs.append("open console")
        self.console = True

    def close_console(self):
        assert self.focused
        self.inputs.append("close console")
        self.console = False

    def command(self, command):
        assert self.focused and self.console
        self.commands.append(command)
        if command.startswith('print("CF_PING '):
            self.token = command.split()[1].strip('")')
            self.log.consume(f"CF_PING {self.token} 15")
        if command.startswith('print("CF_PROBE '):
            self.log.consume(f"CF_PROBE {self.token} {self.probe_result}")
        if stop := re.search(r'CrucibleFarmRun.token=="([a-f0-9]+)"', command):
            self.log.consume(f"CF_STOP {stop[1]}")
        if ack := re.search(r'print\("(CF_DEF [a-f0-9]+ (\d+))"\)$', command):
            if int(ack[2]) != self.skip_def:
                self.log.consume(ack[1])
        if command.startswith('CrucibleFarm_Start('):
            medal = command.split('"')[1]
            self.score = {"bronze": 2414, "gold": 6809, "diamond": 19220}[medal]
            self.log.consume(f"CF_ARM {self.token} {MEDALS[medal]}")


class FarmTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "scarlog.txt"
        self.path.touch()
        self.log = ScarLog(self.path)
        self.desktop = FakeDesktop(self.log)
        self.messages = []
        self.farm = Farm(self.desktop, self.log, "diamond", 256, self.messages.append)
        # Make simulated timeouts deterministic without actual desktop waits.
        clock = patch("src.farm.time")
        self.addCleanup(clock.stop)
        fake = clock.start()
        fake.monotonic.side_effect = (i / 10 for i in range(100000))

    def test_two_runs_use_replay_once_and_stop_at_the_last_debrief(self):
        start_match(self.log)
        self.farm.run(2)
        self.assertEqual(self.desktop.inputs, [
            "open console", "close console", "boon", "replay", "loading",
            "open console", "close console", "boon",
        ])
        self.assertEqual(self.desktop.screen, "replay")
        self.assertEqual(self.log.match.number, 2)
        self.assertIn("Run 2/2 won at 19,220", self.messages[-1])

    def test_default_background_batch_keeps_a_log_without_touching_save_files(self):
        root = self.path.parent
        args = arguments(["run", "--runs", "5", "--medal", "gold", "--background"])
        self.desktop.background_only = args.background
        self.desktop.blocked_reason = Mock(return_value=None)
        farm = Farm(self.desktop, self.log, args.medal, args.rate)
        start_match(self.log, mission="Daimyo Dynamics")
        with patch("crucible_farm.ROOT", root), patch("crucible_farm.select_profile") as profile, \
                patch("crucible_farm.create_capture") as capture, redirect_stdout(io.StringIO()):
            run_batch(farm, args.runs, prepare_backup(args))
        profile.assert_not_called()
        capture.assert_not_called()
        self.assertFalse((root / "backups").exists())
        log, = (root / "logs").glob("farm-*.log")
        self.assertIn("Run 5/5 won", log.read_text(encoding="utf-8"))

    def test_twenty_background_gold_runs_with_foreground_visits_during_setup_and_replay(self):
        self.simulate_focus_visits(pause_when_viewing=True)

    def test_twenty_gold_runs_continue_while_viewing_in_default_background_mode(self):
        self.simulate_focus_visits(pause_when_viewing=False)

    def simulate_focus_visits(self, *, pause_when_viewing):
        # Drive the real background message and timer paths using a simulated game.
        start_match(self.log, mission="Daimyo Dynamics")
        game = BackgroundGame.__new__(BackgroundGame)
        game.pause_when_viewing = pause_when_viewing
        game.console_confirmed = False
        game.report = self.messages.append
        game.bounds = lambda: (0, 0, 2560, 1440)
        game.cursor_confined = lambda: False

        def sample(points):
            if points == CONSOLE_SAMPLE + STABLE_SAMPLE + BOON_SAMPLE:
                markers = sample(CONSOLE_SAMPLE + STABLE_SAMPLE)
                markers[-4:] = [1, 2, 3, 4]
                markers[12] += round(now * 100) % 64
                return markers + sample(BOON_SAMPLE)
            if points == CONSOLE_SAMPLE + STABLE_SAMPLE:
                return ([0x444444 if self.desktop.console else 0x888888]
                        * len(CONSOLE_SAMPLE) + [0] * len(STABLE_SAMPLE))
            if points == BOON_SAMPLE:
                split = self.log.match.number % 2
                return [0x7D590A if self.desktop.screen == "boon" and
                        (14 <= abs(x - 1536) <= 202 if split else abs(x - 1536) < 95)
                        else 0 for x, y in points]
            return [0x7D590A if self.desktop.screen == "replay" else 0] * len(points)

        game.sample = sample
        now = until = 0.0
        line = ""
        visits = set()
        while_watching = set()

        def sleep(seconds):
            nonlocal now
            now += seconds

        def visit(phase, duration):
            nonlocal until
            if phase not in visits:
                visits.add(phase)
                until = now + duration

        game.session = SimpleNamespace(window=101, position=WindowsGame.position,
                                       foreground=lambda: 101 if now < until else 222,
                                       minimized=lambda hwnd: False, verify_window=lambda: None,
                                       check_session=lambda: None)

        def post(hwnd, message, key, detail):
            nonlocal line
            self.assertEqual(hwnd, 101)
            if pause_when_viewing:
                self.assertGreaterEqual(now, until, "Message sent while inspecting the game")
            elif now < until:
                if message == WM_CHAR:
                    while_watching.add("setup")
                elif message == WM_LBUTTONUP:
                    while_watching.add(self.desktop.screen)
            if message == WM_SYSKEYDOWN and key == 0xC0:
                if self.desktop.console:
                    self.desktop.close_console()
                else:
                    self.desktop.open_console()
            elif message == WM_CHAR:
                line += chr(key)
            elif message == WM_KEYUP and key == 13:
                self.desktop.command(line)
                if line.endswith(f'CF_DEF {self.desktop.token} 3")'):
                    visit("setup", 60)
                line = ""
            elif message == WM_MOUSEMOVE:
                visit(self.desktop.screen, 130)
            elif message == WM_LBUTTONUP:
                if self.desktop.screen == "boon":
                    self.assertEqual(detail & 0xffff, 1190 if self.log.match.number % 2 else 1280)
                if self.desktop.screen == "loading":
                    self.desktop.try_play()
                else:
                    self.desktop.click(self.desktop.screen)
            return True

        game.post = post
        farm = Farm(game, self.log, "gold", 256, self.messages.append)
        with patch("src.farm_background.time") as clock, patch("src.farm.time", clock), \
                patch("src.farm_background.find_play_button", return_value=(374, 1150)):
            clock.monotonic.side_effect = lambda: now
            clock.sleep.side_effect = sleep
            farm.run(20)
        self.assertEqual(visits, {"setup", "boon", "replay", "loading"})
        if pause_when_viewing:
            self.assertEqual(game.pause_count, 4)
            self.assertGreaterEqual(farm.paused_seconds, 450)
        else:
            self.assertEqual(while_watching, {"setup", "boon", "replay", "loading"})
            self.assertLess(farm.paused_seconds, 3)
            self.assertFalse(any("Input paused" in line for line in self.messages))
        self.assertEqual(self.desktop.inputs.count("replay"), 19)
        self.assertEqual(self.desktop.inputs.count("loading"), 19)
        self.assertEqual(self.desktop.inputs.count("boon"), 20)
        self.assertEqual(len(self.desktop.commands), 20 * (2 + len(scar_commands("gold", "ab"))))
        self.assertIn("Run 20/20 won", self.messages[-1])

    def test_background_scar_ack_can_arrive_after_a_long_view(self):
        start_match(self.log)
        self.desktop.background_only = True
        farm = Farm(self.desktop, self.log, "gold", 256)
        now = 0.0

        def check():
            nonlocal now
            if not now:
                now += 90
                self.desktop.on_resume(90)
            now += 0.25
            if now >= 91:
                self.log.consume("CF_DEF abc 3")

        self.desktop.check = check
        with patch("src.farm.time.monotonic", side_effect=lambda: now):
            self.assertEqual(farm.wait_for(lambda: self.log.receipts.get(("abc", "DEF")),
                                           5, "Missing reply"), "3")
        self.assertTrue(farm.waited_for_input)

    def test_backup_is_opt_in_with_default_or_custom_location(self):
        root = self.path.parent
        source = root / "sample-save"
        source.write_bytes(b"test save")
        for options, folder in ((["--backup"], root / "backups"),
                                (["--backup-dir", str(root / "custom")], root / "custom")):
            with self.subTest(options=options), patch("crucible_farm.ROOT", root), \
                    patch("crucible_farm.select_profile"), redirect_stdout(io.StringIO()), \
                    patch("crucible_farm.profile_files", return_value={"datastore/rogue_mode.rlc": source}):
                backup = prepare_backup(arguments(["run", *options]))
                self.assertEqual(backup.parent, folder.resolve())
                self.assertEqual((backup / "files/datastore/rogue_mode.rlc").read_bytes(), b"test save")
                self.assertTrue((backup / "manifest.json").is_file())

    def test_batch_times_count_only_the_transitions_played(self):
        for runs, expected in ((1, None), (3, "Batch took 270.0s. Average match 70.0s, "
                                         "average replay 30.0s. Estimate 100.0s per win")):
            with self.subTest(runs=runs), TemporaryDirectory() as tmp:
                farm = Mock(wait_for_focus=False)
                farm.run.return_value = (70.0 * runs, 30.0 * (runs - 1))
                with redirect_stdout(io.StringIO()):
                    run_batch(farm, runs, Path(tmp))
                log = (Path(tmp) / "farm.log").read_text(encoding="utf-8")
                if expected:
                    self.assertIn(expected, log)
                else:
                    self.assertNotIn("average replay", log)

    def test_wait_for_focus_is_opt_in_and_cannot_bypass_setup_guards(self):
        self.assertFalse(arguments(["run"]).wait_for_focus)
        self.assertTrue(arguments(["run", "--wait-for-focus"]).wait_for_focus)
        start_match(self.log)
        self.desktop.focused = False
        self.farm.wait_for_focus = True
        with self.assertRaisesRegex(FarmError, "lost focus"):
            self.farm.run(1)
        self.assertEqual(self.desktop.inputs, [])

    def test_focus_waits_for_same_game_and_finishes_last_run_in_background_on_all_maps(self):
        for mission in MISSIONS:
            with self.subTest(mission=mission):
                log = ScarLog(self.path)
                start_match(log, mission=mission)
                desktop = FakeDesktop(log)
                messages = []
                farm = Farm(desktop, log, "gold", 256, messages.append, wait_for_focus=True)
                original_click = desktop.click
                away = 0

                def click(button):
                    nonlocal away
                    original_click(button)
                    if button == "boon":
                        desktop.focused = False
                        # Model a finish and victory landing in separate log polls.
                        log.match.won = None
                        del log.receipts[desktop.token, "FINISH"]
                    if button == "replay":
                        self.assertGreaterEqual(away, 300)

                def update():
                    nonlocal away
                    if desktop.focused:
                        return
                    away += 1
                    if away in (10, 310):
                        log.consume(f"CF_FINISH {desktop.token} 6809 2")
                    if away in (20, 320):
                        log.consume("Game_EndSP. Win: true")
                    if away == 300:  # Longer than the foreground debrief timeout.
                        desktop.focused = True

                desktop.click = click
                log.update = update
                farm.run(2)
                self.assertEqual(away, 321)
                self.assertEqual(desktop.inputs, [
                    "open console", "close console", "boon", "replay", "loading",
                    "open console", "close console", "boon",
                ])
                self.assertIn("debrief not checked", messages[-1])
                self.assertEqual(sum("Waiting for AoE IV" in m for m in messages), 1)
                self.assertFalse(farm.possibly_armed)

    def test_new_load_scar_error_or_stop_during_focus_wait_blocks_replay(self):
        for event in ("Registering module Rogue", "Difficulty - Other (7)", "SCAR Fatal", "F12", "lost receipt"):
            with self.subTest(event=event):
                log = ScarLog(self.path)
                start_match(log)
                desktop = FakeDesktop(log)

                def report(message):
                    if "Match started" in message:
                        desktop.focused = False
                    if "Waiting for AoE IV" in message:
                        if event == "F12":
                            desktop.check_session = Mock(side_effect=FarmError("Stopped with F12."))
                        elif event == "lost receipt":
                            log.receipts.clear()
                        else:
                            log.consume(event)
                        if event != "F12":
                            desktop.focused = True

                with self.assertRaises(FarmError):
                    Farm(desktop, log, "gold", 256, report, wait_for_focus=True).run(2)
                self.assertEqual(desktop.inputs, ["open console", "close console", "boon"])

    def test_occluded_debrief_waits_without_sampling_then_replays_once(self):
        start_match(self.log)
        self.farm.wait_for_focus = True
        self.desktop.debrief_uncovered = Mock(side_effect=[False] * 300 + [True] * 25)
        self.farm.run(2)
        self.assertEqual(self.desktop.inputs.count("replay"), 1)
        self.assertEqual(sum("Waiting for AoE IV" in m for m in self.messages), 1)
        self.assertIn("Run 2/2 won", self.messages[-1])

    def test_background_waits_without_input_and_tracks_win_during_final_focus_change(self):
        # Reproduce the live stop between the second CF_FINISH and Game_EndSP.
        start_match(self.log, mission="Daimyo Dynamics")
        desktop = self.desktop
        desktop.background_only = True
        blocked = 0
        original_click = desktop.click

        def click(button):
            nonlocal blocked
            original_click(button)
            if button == "boon":
                self.log.match.won = None
                desktop.focused = False  # No input or pixel sampling permitted.
                blocked = 0

        def reason():
            nonlocal blocked
            if desktop.focused:
                return None
            blocked += 1
            if blocked == 12:
                self.log.consume("Game_EndSP. Win: true")
            if self.log.match.number == 2:
                return "Windows has no active window."
            if blocked >= 250:
                desktop.focused = True
                return None
            return "The pointer is confined to the game."

        desktop.click = click
        desktop.blocked_reason = reason
        farm = Farm(desktop, self.log, "gold", 256, self.messages.append)
        farm.run(2)
        self.assertEqual(desktop.inputs.count("replay"), 1)
        self.assertEqual(desktop.inputs.count("loading"), 1)
        self.assertEqual(desktop.inputs.count("boon"), 2)
        self.assertIn("Run 2/2 won", self.messages[-1])
        self.assertIn("debrief not checked", self.messages[-1])
        self.assertFalse(farm.possibly_armed)
        self.assertTrue(any("free cursor" in m for m in self.messages))

    def test_background_does_not_clear_a_failed_win_as_success(self):
        start_match(self.log, mission="Daimyo Dynamics")
        self.farm.possibly_armed = True
        self.log.consume("CF_FINISH abcdef012345 6809 2")
        self.assertFalse(self.farm.result("abcdef012345", 1))
        self.assertFalse(self.farm.possibly_armed)
        self.log.consume("Game_EndSP. Win: false")
        with self.assertRaisesRegex(FarmError, "confirmed farming finish"):
            self.farm.result("abcdef012345", 1)

    def test_resume_rechecks_previous_win_and_counts_only_the_remaining_runs(self):
        start_match(self.log, mission="Sea Raiders")
        self.farm.medal = "gold"
        self.farm.run(1)
        self.desktop.inputs.clear()
        self.farm.run(1, from_debrief=True)
        self.assertEqual(self.desktop.inputs, ["replay", "loading", "open console", "close console", "boon"])
        self.assertEqual(self.log.match.number, 2)
        self.assertIn("Run 1/1 won", self.messages[-1])
        self.assertTrue(any("Recovery replay" in s for s in self.messages))

    def test_resume_rejects_mismatched_medal_and_unconfirmed_win_before_input(self):
        start_match(self.log)
        self.farm.run(1)
        self.desktop.inputs.clear()
        self.farm.medal = "gold"
        with self.assertRaisesRegex(FarmError, "selected medal"):
            self.farm.run(1, from_debrief=True)
        self.farm.medal = "diamond"
        del self.log.receipts[self.desktop.token, "PROBE"]
        with self.assertRaisesRegex(FarmError, "selected medal"):
            self.farm.run(1, from_debrief=True)
        self.log.receipts.clear()
        with self.assertRaisesRegex(FarmError, "completed solo"):
            self.farm.run(1, from_debrief=True)
        self.assertEqual(self.desktop.inputs, [])

    def test_background_session_check_rejects_closed_window_or_changed_pid(self):
        desktop = WindowsGame.__new__(WindowsGame)
        desktop.window, desktop.pid = 1, 202
        desktop.key_state = Mock(return_value=0)
        desktop.window_pid = Mock(return_value=0)
        with self.assertRaisesRegex(FarmError, "process changed"):
            desktop.check_session()
        desktop.window_pid = Mock(return_value=1)
        with self.assertRaisesRegex(FarmError, "process changed"):
            desktop.check_session()
        desktop.key_state.return_value = 0x8000
        with self.assertRaisesRegex(FarmError, "F12"):
            desktop.check_session()

    def test_background_win_needs_no_debrief_and_does_not_estimate_replay_speed(self):
        start_match(self.log)
        self.farm.wait_for_focus = True
        click = self.desktop.click

        def switch_after_boon(button):
            click(button)
            self.desktop.focused = False

        self.desktop.click = switch_after_boon
        with redirect_stdout(io.StringIO()):
            run_batch(self.farm, 1, self.path.parent)
        log = (self.path.parent / "farm.log").read_text(encoding="utf-8")
        self.assertIn("debrief not checked", log)
        self.assertIn("including any focus waits", log)
        self.assertNotIn("Estimate", log)
        self.assertNotIn("replay", self.desktop.inputs)

    def test_coop_is_rejected_before_the_first_input(self):
        start_match(self.log, coop=True)
        with self.assertRaisesRegex(FarmError, "solo Custom"):
            self.farm.run(1)
        self.assertEqual(self.desktop.inputs, [])

    def test_thunder_and_trumpets_replays_with_explicit_scar_map_check(self):
        start_match(self.log, mission="Thunder & Trumpets")
        self.farm.medal = "gold"
        self.farm.run(2)
        probes = [c for c in self.desktop.commands if c.startswith('print("CF_PROBE ')]
        self.assertEqual(len(probes), 2)
        for line in probes:
            self.assertIn('mission_name=="Thunder & Trumpets"', line)
            self.assertLessEqual(len(line), 475)
        self.assertEqual(self.desktop.inputs.count("loading"), 1)
        self.assertIn("Run 2/2 won at 6,809", self.messages[-1])

    def test_unsupported_mission_never_opens_scar(self):
        start_match(self.log, mission="Another Desert")
        with self.assertRaisesRegex(FarmError, "Unsupported map"):
            self.farm.run(1)
        self.assertEqual(self.desktop.inputs, [])
        with self.assertRaises(ValueError):
            probe_command("gold", "abc123def456", 15, "Another Desert")

    def test_all_maps_have_scoped_short_probes_and_correct_replay(self):
        for mission in MISSIONS:
            with self.subTest(mission=mission):
                self.assertIn(f'["{mission}"]=', scar_commands("gold", "123456abcdef")[0])
                for medal in MEDALS:
                    probe = probe_command(medal, "123456abcdef", 0xFFFFFFFF, mission)
                    self.assertLessEqual(len(probe), 475)
                    self.assertIn(f'mission_name=="{mission}"', probe)
                start_match(self.log, mission=mission)
                self.desktop.screen = "boon"
                self.farm.medal = "gold"
                self.farm.run(2)
                self.assertEqual(self.log.match.mission, mission)
                self.assertIn("Run 2/2 won at 6,809", self.messages[-1])
                if mission == "Scottish Isthmus":
                    self.assertTrue(any("Invasion on the Isthmus" in msg for msg in self.messages))

    def test_recovery_is_scoped_to_pending_token_and_only_while_frozen(self):
        start_match(self.log)
        self.log.consume("CF_ARM deadbeef1234 6800")
        self.farm.probe()
        self.assertNotIn(("deadbeef1234", "STOP"), self.log.receipts)
        self.farm.run(1)
        self.assertIn(("deadbeef1234", "STOP"), self.log.receipts)
        stop, = [c for c in self.desktop.commands if "CrucibleFarmRun.token" in c]
        self.assertIn('CrucibleFarmRun.token=="deadbeef1234"', stop)
        self.assertIn('World_GetGameTicks()==15', stop)
        self.assertIn('states.game.second==0', stop)

    def test_dark_terrain_console_with_bright_log_text(self):
        # Brightness deltas from Thunder & Trumpets closing the overlay at 1440p.
        deltas = [3,13,5,9,-77,-206,0,2,-155,3,4,4,14,47,41,-4,11,42,45,16,3,14,47,8,0,0,0,0]
        deltas[24:24] = [0] * len(DOT_SAMPLE)
        before = [max(0,-d) * 0x010101 for d in deltas]
        after = [max(0,d) * 0x010101 for d in deltas]
        self.assertEqual(overlay_change(before, after), -1)
        self.assertEqual(overlay_change(after, before), 1)
        self.assertEqual(overlay_change(before, before[:12] + after[12:]), 0)

    def test_coastline_overlay_with_five_visible_terrain_samples(self):
        deltas = [1,1,-1,5,-65,-203,2,5,-154,6,10,7,10,47,41,5,3,42,45,9,6,12,16,3,0,0,0,0]
        deltas[24:24] = [0] * len(DOT_SAMPLE)
        before = [max(0, -d) * 0x010101 for d in deltas]
        after = [max(0, d) * 0x010101 for d in deltas]
        self.assertEqual(overlay_change(before, after), -1)
        self.assertEqual(overlay_change(after, before), 1)
        self.assertEqual(overlay_change(before, before[:12] + after[12:]), 0)
        self.assertEqual(overlay_change(before, after[:12] + before[12:]), 0)
        self.assertEqual(overlay_change(before, after[:-1] + [0xffffff]), 0)

    def test_forest_console_needs_independent_boon_markers(self):
        # Forest Lords terrain and chest on opening, with simulated progress dots.
        deltas = [243,-1,2,2,80,-6,-8,-1,-6,-1,-6,0,0,-47,-41,-6,-32,-42,-45,-5,-2,-44,-24,-1]
        deltas += [-35] * len(DOT_SAMPLE) + [0] * len(STABLE_SAMPLE)
        before = [max(0, -d) * 0x010101 for d in deltas]
        after = [max(0, d) * 0x010101 for d in deltas]
        self.assertEqual(overlay_change(before, after), 1)
        self.assertEqual(overlay_change(after, before), -1)
        self.assertEqual(overlay_change(before, after[:24] + before[24:]), 0)
        self.assertEqual(overlay_change(before, before[:24] + after[24:]), 0)
        self.assertEqual(overlay_change(before, after[:-1]), 0)

    def test_dark_daimyo_console_close_uses_chest_and_dots_over_animation(self):
        # Measured terrain and markers with two simulated fading highlights.
        deltas = [-4, -4, -4, -4, -99, -217, -4, -4, -123, 3, -4, -4,
                  2, 47, 41, 6, -11, 42, 45, 0, -3, -20, 13, -3]
        deltas += [46] * len(DOT_SAMPLE) + [0] * len(STABLE_SAMPLE)
        opened = [max(0, -d) * 0x010101 for d in deltas]
        closed = [max(0, d) * 0x010101 for d in deltas]
        self.assertEqual(overlay_change(opened, closed), -1)
        self.assertEqual(overlay_change(closed, opened), 1)
        self.assertEqual(overlay_change(opened, closed[:-1] + [0xffffff]), 0)

    def test_replay_rejects_a_different_supported_mission(self):
        start_match(self.log, mission="Thunder & Trumpets")
        self.desktop.replay_mission = "Lost Desert"
        with self.assertRaisesRegex(FarmError, "map changed"):
            self.farm.run(2)
        self.assertEqual(self.desktop.inputs.count("open console"), 1)

    def test_diamond_requires_absurd(self):
        start_match(self.log, difficulty=6)
        with self.assertRaisesRegex(FarmError, "Absurd"):
            self.farm.run(1)
        self.assertEqual(self.desktop.inputs, [])

    def test_restart_at_frozen_boon_stops_old_rule_before_arming_once(self):
        start_match(self.log, mission="Daimyo Dynamics")
        self.log.consume("CF_ARM 0123456789ab 6800")
        farm = Farm(self.desktop, self.log, "gold", 256, self.messages.append)
        farm.run(1)
        self.assertIn('CrucibleFarmRun.token=="0123456789ab"', self.desktop.commands[1])
        self.assertIn("CrucibleFarm_Stop()", self.desktop.commands[1])
        self.assertIn(("0123456789ab", "STOP"), self.log.receipts)
        self.assertEqual(sum(c.startswith("CrucibleFarm_Start(") for c in self.desktop.commands), 1)
        self.assertEqual(self.desktop.inputs, ["open console", "close console", "boon"])
        self.assertIn("Run 1/1 won", self.messages[-1])

    def test_seventh_boon_can_reappear_after_five_seconds_without_extra_input(self):
        start_match(self.log, mission="Daimyo Dynamics")
        self.desktop.background_only = True
        self.desktop.blocked_reason = Mock(return_value=None)
        farm = Farm(self.desktop, self.log, "gold", 256, self.messages.append)
        visible = self.desktop.visible
        now = 0
        closed_at = None

        def screen(button):
            nonlocal closed_at
            if button == "boon" and self.desktop.inputs.count("close console") == 7:
                if closed_at is None:
                    closed_at = now
                if now - closed_at < 7:
                    return False
            return visible(button)

        def advance(duration):
            nonlocal now
            now += duration

        self.desktop.visible = screen
        with patch("src.farm.time") as clock:
            clock.monotonic.side_effect = lambda: now
            clock.sleep.side_effect = advance
            farm.run(13)
        self.assertEqual(self.desktop.inputs.count("boon"), 13)
        self.assertEqual(self.desktop.inputs.count("open console"), 13)
        self.assertEqual(self.desktop.inputs.count("close console"), 13)
        self.assertEqual(sum("Waiting for Choose Later" in m for m in self.messages), 1)
        self.assertIn("Run 13/13 won", self.messages[-1])

    def test_missing_boon_after_scar_does_not_click_or_rearm(self):
        start_match(self.log)
        close = self.desktop.close_console

        def missing_boon():
            close()
            self.desktop.screen = "obscured"

        self.desktop.close_console = missing_boon
        with self.assertRaisesRegex(FarmError, "No click sent"):
            self.farm.run(1)
        self.assertEqual(self.desktop.inputs, ["open console", "close console"])
        self.assertTrue(self.farm.possibly_armed)

    def test_after_scar_changed_match_or_rule_prevents_even_a_visible_boon_click(self):
        for event in ("Registering module Rogue", "Main Objective Started",
                      "CF_STOP 123456abcdef", "CF_FINISH 123456abcdef 6809 2", "Coop - Enabled"):
            with self.subTest(event=event):
                start_match(self.log)
                self.log.consume("CF_ARM 123456abcdef 19200")
                self.log.consume(event)
                with self.assertRaisesRegex(FarmError, "No Choose Later click sent"):
                    self.farm.wait_for_armed_boon("123456abcdef", self.log.match.number)
                self.assertEqual(self.desktop.inputs, [])

    def test_probe_returns_to_the_same_boon_without_arming_or_clicking(self):
        start_match(self.log)
        self.farm.probe()
        self.assertEqual(self.desktop.inputs, ["open console", "close console"])
        self.assertEqual(len(self.desktop.commands), 2)
        self.assertTrue(all(c.startswith('print("CF_') for c in self.desktop.commands))
        self.assertIn("World_GetGameTicks()==15", self.desktop.commands[1])
        self.assertIn("states.game.second==0", self.desktop.commands[1])
        self.assertNotIn("Game_IsPaused()", self.desktop.commands[1])
        self.assertFalse(self.log.match.started)

    def test_failed_probe_stops_before_setup(self):
        start_match(self.log)
        self.desktop.probe_result = "false"
        with self.assertRaisesRegex(FarmError, "could not verify"):
            self.farm.run(2)
        self.assertEqual(len(self.desktop.commands), 2)
        self.assertEqual(self.desktop.inputs, ["open console", "close console"])

    def test_probe_rejects_invalid_tick_before_generating_lua(self):
        for tick in (-1, 2**32, True, None, "15", 15.5):
            with self.subTest(tick=tick), self.assertRaises(ValueError):
                probe_command("bronze", "deadbeef1234", tick)

    def test_already_open_console_requires_confirmed_reopening(self):
        for second_change in (1, 0, -1):
            with self.subTest(second_change=second_change):
                desktop = WindowsGame.__new__(WindowsGame)
                desktop.toggle_console = Mock(side_effect=[-1, second_change])
                if second_change == 1:
                    desktop.open_console()
                else:
                    with self.assertRaisesRegex(FarmError, "No text sent"):
                        desktop.open_console()
                self.assertEqual(desktop.toggle_console.call_count, 2)

    def test_missing_command_receipt_prevents_arming_and_records_stop(self):
        start_match(self.log)
        self.desktop.skip_def = 3
        with redirect_stdout(io.StringIO()):
            with self.assertRaisesRegex(FarmError, "setup command 3"):
                run_batch(self.farm, 2, self.path.parent)
        self.assertIn("Stopped. SCAR did not confirm setup command 3",
                      (self.path.parent / "farm.log").read_text(encoding="utf-8"))
        self.assertFalse(any(c.startswith("CrucibleFarm_Start(") for c in self.desktop.commands))
        self.assertEqual(self.desktop.inputs, ["open console"])

    def test_replay_will_not_click_a_loading_lookalike_without_new_log_event(self):
        start_match(self.log)
        self.desktop.loading_event = False
        with self.assertRaisesRegex(FarmError, "next run"):
            self.farm.run(2)
        self.assertNotIn("loading", self.desktop.inputs)
        self.assertEqual(self.desktop.inputs.count("boon"), 1)

    def test_focus_change_after_play_again_recovers_the_same_win_once(self):
        # Reproduce Forest Lords at 1080p: the first click reached Windows,
        # but the result stayed open. Focus changed 0.30 s after mouse-up.
        start_match(self.log, mission="Forest Lords")
        self.farm.medal = "gold"
        self.farm.run(1)
        last_token = self.desktop.token
        game = BackgroundGame.__new__(BackgroundGame)
        game.console_confirmed = False
        game.report = self.messages.append
        game.bounds = lambda: (0, 0, 1920, 1080)
        game.cursor_confined = lambda: False
        game.sample = lambda points: [0x7D590A if self.desktop.screen == "replay" else 0] * len(points)
        game.visible = self.desktop.visible
        game.try_play = self.desktop.try_play
        game.open_console = self.desktop.open_console
        game.close_console = self.desktop.close_console
        game.command = self.desktop.command
        game.click = lambda key: (BackgroundGame.click(game, key) if key == "replay"
                                  else self.desktop.click(key))
        now = 0.0
        clicks = []

        def sleep(seconds):
            nonlocal now
            now += seconds

        def foreground():
            return 101 if clicks and 0.30 <= now - clicks[0] < 3.20 else 222

        def post(hwnd, message, key, point):
            self.assertEqual((hwnd, foreground()), (101, 222))
            self.assertEqual((point & 0xffff, point >> 16), (244, 984))
            if message == WM_LBUTTONUP:
                clicks.append(now)
                if len(clicks) == 2:
                    self.desktop.click("replay")
            return True

        game.post = post
        game.session = SimpleNamespace(window=101, position=WindowsGame.position, foreground=foreground,
                                       minimized=lambda hwnd: False, verify_window=lambda: None,
                                       check_session=lambda: None)
        farm = Farm(game, self.log, "gold", 256, self.messages.append)
        with patch("src.farm_background.time") as clock, patch("src.farm.time", clock):
            clock.monotonic.side_effect = lambda: now
            clock.sleep.side_effect = sleep
            farm.run(1, from_debrief=True)
        self.assertEqual(len(clicks), 2)
        self.assertEqual(game.pause_count, 2)  # Into the game and back out.
        self.assertLess(farm.paused_seconds, 1.0)
        self.assertGreaterEqual(clicks[1] - clicks[0], 30 + farm.paused_seconds)
        self.assertEqual(self.desktop.inputs.count("loading"), 1)
        self.assertNotEqual(last_token, self.desktop.token)
        self.assertEqual(self.log.match.number, 2)
        self.assertEqual(sum("Retried Play Again" in m for m in self.messages), 1)

    def background_with_missed_replay(self):
        start_match(self.log, mission="Forest Lords")
        desktop = self.desktop
        desktop.background_only = True
        desktop.blocked_reason = lambda: None
        original = desktop.click

        def ignore_replay(button):
            if button == "replay":
                desktop.inputs.append("replay")
            else:
                original(button)

        def retry(same_win):
            if desktop.visible("replay") and same_win():
                desktop.click("replay")
                return True
            return False

        desktop.click = ignore_replay
        desktop.retry_replay = Mock(side_effect=retry)
        return Farm(desktop, self.log, "gold", 256, self.messages.append)

    def test_missed_replay_is_bounded_and_reports_remaining_count(self):
        farm = self.background_with_missed_replay()
        with self.assertRaisesRegex(FarmError, "No new Crucible load"):
            farm.run(150)
        self.assertEqual(self.desktop.inputs.count("replay"), 2)
        self.desktop.retry_replay.assert_called_once()
        self.assertEqual(self.desktop.inputs.count("boon"), 1)
        self.assertIn("149", self.messages[-1])
        self.assertFalse(farm.awaiting_load)

    def test_150_wins_with_missed_replay_after_win_111(self):
        farm = self.background_with_missed_replay()
        tokens = set()
        missed = False

        def click(button):
            nonlocal missed
            if button == "boon":
                tokens.add(self.desktop.token)
            if button == "replay" and self.log.match.number == 111 and not missed:
                missed = True
                self.desktop.inputs.append(button)
                self.desktop.on_resume(3.216)
                return
            FakeDesktop.click(self.desktop, button)

        self.desktop.click = click
        farm.run(150)
        self.desktop.retry_replay.assert_called_once()
        self.assertEqual(len(tokens), 150)
        self.assertEqual(self.desktop.inputs.count("replay"), 150)
        self.assertEqual(self.desktop.inputs.count("loading"), 149)
        self.assertEqual(self.desktop.inputs.count("boon"), 150)
        self.assertEqual(self.desktop.screen, "replay")
        self.assertIn("Run 150/150 won", self.messages[-1])

    def test_replay_refuses_another_valid_win_in_the_same_log(self):
        farm = self.background_with_missed_replay()

        def change_token(same_win):
            self.log.receipts = {("0123456789ab", kind): value
                                 for (_, kind), value in self.log.receipts.items()}
            same_win()

        self.desktop.retry_replay.side_effect = change_token
        with self.assertRaisesRegex(FarmError, "previous win changed"):
            farm.run(2)
        self.assertEqual(self.desktop.inputs.count("replay"), 1)
        self.assertNotIn("loading", self.desktop.inputs)

    def test_delayed_load_while_checking_replay_does_not_repeat_click(self):
        farm = self.background_with_missed_replay()

        def delayed_load(same_win):
            self.desktop.screen = "loading"
            self.log.consume("Registering module Rogue")
            self.assertFalse(same_win())
            return False

        self.desktop.retry_replay.side_effect = delayed_load
        farm.run(2)
        self.assertEqual(self.desktop.inputs.count("replay"), 1)
        self.assertEqual(self.desktop.inputs.count("loading"), 1)
        self.assertIn("Run 2/2 won", self.messages[-1])

    def test_missed_play_click_retries_and_completes_five_gold_runs(self):
        start_match(self.log)
        self.farm.medal = "gold"
        self.desktop.ignore_play = 1
        self.farm.run(5)
        self.assertEqual(self.desktop.inputs.count("replay"), 4)
        self.assertEqual(self.desktop.inputs.count("loading"), 5)
        self.assertEqual(self.desktop.inputs.count("boon"), 5)
        self.assertEqual(self.log.match.number, 5)
        self.assertTrue(any("attempt 2/3" in line for line in self.messages))
        self.assertIn("Run 5/5 won at 6,809", self.messages[-1])

    def test_permanently_ignored_play_is_bounded_and_diagnosed(self):
        start_match(self.log)
        self.desktop.ignore_play = 999
        with self.assertRaisesRegex(FarmError, f"Play received {PLAY_ATTEMPTS}"):
            self.farm.run(2)
        self.assertEqual(self.desktop.inputs.count("loading"), PLAY_ATTEMPTS)
        self.assertEqual(self.desktop.inputs.count("open console"), 1)

    def test_failed_play_detection_and_missing_boon_have_distinct_timeouts(self):
        start_match(self.log)
        self.log.consume("Registering module Rogue")
        self.desktop.screen = "no button"
        with self.assertRaisesRegex(FarmError, "no stable Play"):
            self.farm.next_match(1)
        self.desktop.screen = "loading"
        self.log.consume("Difficulty - Absurd (7)")
        with self.assertRaisesRegex(FarmError, "match initialized"):
            self.farm.next_match(1)
        self.assertEqual(self.desktop.inputs, [])

    def test_after_click_no_retry_if_button_disappears_during_slow_load(self):
        start_match(self.log)
        self.log.consume("Registering module Rogue")
        self.desktop.screen = "loading"
        self.desktop.ignore_play = 1
        polls = 0

        def delayed_boon():
            nonlocal polls
            if self.desktop.inputs:
                self.desktop.screen = "loading progress"
                polls += 1
                if polls == 60:
                    start_match(self.log)
                    self.desktop.screen = "boon"

        self.log.update = delayed_boon
        self.assertEqual(self.farm.next_match(1), 2)
        self.assertEqual(self.desktop.inputs, ["loading"])

    def test_play_detection_follows_shifted_buttons_and_rejects_lookalikes(self):
        def scene(*rectangles):
            return lambda points: [
                0x338BD0 if any(x1 <= x <= x2 and y1 <= y <= y2
                                for x1, y1, x2, y2 in rectangles) else 0x221C1A
                for x, y in points
            ]

        for y in (932, 1154, 1174, 1219, 1380):
            with self.subTest(y=y):
                x, center = find_play_button(scene((176, y - 44, 575, y + 44)))
                self.assertEqual(x, 374)
                self.assertLessEqual(abs(center - y), 8)
        for sample in (scene(), scene((180, 1155, 653, 1161)),
                       scene((176, 1110, 350, 1190)), scene((0, 1110, 800, 1190)),
                       scene((176, 910, 575, 990), (176, 1110, 575, 1190))):
            self.assertIsNone(find_play_button(sample))

    def test_play_click_requires_stable_geometry_and_uses_the_scaled_center(self):
        for positions, should_click in (((1154, 1154, 1154), True),
                                        ((1154, 1234, 1234), False),
                                        ((1154, 1154, None), False)):
            with self.subTest(positions=positions):
                desktop = WindowsGame.__new__(WindowsGame)
                desktop.bounds = lambda: (50, 25, 1920, 1080)
                desktop.window = 100
                desktop.window_at = Mock(return_value=100)
                desktop.root_window = Mock(return_value=100)
                desktop.move_cursor = Mock(return_value=True)
                desktop.inject = Mock()
                frames = iter(positions)
                center = next(frames)

                def sample(points):
                    return [0x338BD0 if center and 176 <= x <= 575 and abs(y - center) <= 44
                            else 0x221C1A for x, y in points]

                def next_frame(seconds):
                    nonlocal center
                    center = next(frames)

                desktop.sample = sample
                with patch("src.farm_windows.time.sleep", side_effect=next_frame):
                    result = desktop.try_play()
                if should_click:
                    self.assertLessEqual(abs(result[1] - 1154), 8)
                    desktop.move_cursor.assert_called_once_with(284, 25 + round(result[1] * 1080 / 1728))
                    desktop.inject.assert_called_once()
                else:
                    self.assertIsNone(result)
                    desktop.inject.assert_not_called()

    def test_repeated_batch_requires_fresh_tokens_and_stops_after_last_win(self):
        start_match(self.log)
        self.farm.run(50)
        tokens = [c.split()[1] for c in self.desktop.commands if "CF_PING" in c]
        self.assertEqual(len(set(tokens)), 50)
        for step in ("open console", "close console", "boon"):
            self.assertEqual(self.desktop.inputs.count(step), 50)
        for step in ("replay", "loading"):
            self.assertEqual(self.desktop.inputs.count(step), 49)
        self.assertEqual(self.desktop.screen, "replay")

    def test_prior_session_or_replaced_log_stops_before_input(self):
        old = ScarLog(self.path, session_start_ns=self.path.stat().st_mtime_ns + 1000000000)
        with self.assertRaisesRegex(FarmError, "predates"):
            old.update()
        self.log.update()
        new = self.path.with_suffix(".new")
        new.write_bytes(b"01:00:00.000   Main Objective Started\n")
        new.replace(self.path)
        with self.assertRaisesRegex(FarmError, "replaced"):
            self.log.update()

    def test_unconfirmed_shortcut_never_types_or_clicks(self):
        start_match(self.log)
        self.desktop.open_console = lambda: WindowsGame.open_console(self.desktop)
        self.desktop.toggle_console = Mock(return_value=0)
        with self.assertRaisesRegex(FarmError, "No text sent"):
            self.farm.run(2)
        self.assertEqual(self.desktop.commands, [])
        self.assertEqual(self.desktop.inputs, [])

    def test_unconfirmed_console_close_never_clicks_choose_later(self):
        start_match(self.log)
        self.desktop.close_console = lambda: WindowsGame.close_console(self.desktop)
        self.desktop.toggle_console = Mock(return_value=0)
        with redirect_stdout(io.StringIO()):
            with self.assertRaisesRegex(FarmError, "SCAR closed"):
                run_batch(self.farm, 2, self.path.parent)
        self.assertIn("CrucibleFarm_Stop()", (self.path.parent / "farm.log").read_text(encoding="utf-8"))
        self.assertNotIn("boon", self.desktop.inputs)

    def test_keyboard_chunks_preserve_exact_lua_and_one_return(self):
        desktop = WindowsGame.__new__(WindowsGame)
        sent = []
        desktop.inject = lambda *events: sent.append([(e.data.key.scan, e.data.key.flags) for e in events])
        command = probe_command("diamond", "deadbeef1234", 15)
        with patch("src.farm_windows.time.sleep"):
            desktop.command(command)
        self.assertLessEqual(max(map(len, sent)), 96)
        self.assertEqual(sent[-1], [(0x1C, 8), (0x1C, 10)])
        self.assertEqual([entry for chunk in sent[:-1] for entry in chunk],
                         [(ord(c), flag) for c in command for flag in (4, 6)])

    def test_stop_or_unexpected_score_never_counts_as_a_win(self):
        start_match(self.log)
        self.log.consume("CF_STOP abc123")
        with self.assertRaisesRegex(FarmError, "stopped"):
            self.farm.result("abc123", 1)
        self.log.consume("Game_EndSP. Win: true")
        for details in ("19500 2", "9000 1", "19205 4", "invalid"):
            self.log.consume("CF_FINISH abcd " + details)
            with self.assertRaisesRegex(FarmError, "finish"):
                self.farm.result("abcd", 1)

    def test_f12_focus_loss_or_minimize_stops_before_sending_input(self):
        for f12, foreground, minimized in ((0x8000, 1, False), (0, 2, False), (0, 1, True)):
            with self.subTest(f12=f12, foreground=foreground, minimized=minimized):
                desktop = WindowsGame.__new__(WindowsGame)
                desktop.window = 1
                desktop.key_state = Mock(return_value=f12)
                desktop.foreground = Mock(return_value=foreground)
                desktop.minimized = Mock(return_value=minimized)
                desktop.send_events = Mock()
                with self.assertRaises(FarmError):
                    desktop.inject()
                desktop.send_events.assert_not_called()

    def test_loss_or_win_without_our_finish_stops_the_loop(self):
        start_match(self.log)
        for outcome in ("false", "true"):
            self.log.consume(f"Game_EndSP. Win: {outcome}")
            with self.assertRaisesRegex(FarmError, "confirmed farming finish"):
                self.farm.result("abc123", 1)

    def test_receipts_are_not_parsed_until_the_whole_line_arrives(self):
        self.path.write_bytes(b'01:00:00.000   CF_ARM abc123 192')
        self.log.update()
        self.assertEqual(self.log.receipts, {})
        with self.path.open("ab") as stream:
            stream.write(b'00\r\n01:00:01.000   print("CF_FINISH abc123 19200 2")\r\n')
        self.log.update()
        self.assertEqual(self.log.receipts, {("abc123", "ARM"): "19200"})

    def test_lua_is_emitted_in_short_single_commands(self):
        commands = scar_commands("diamond", "abc123")
        self.assertEqual(commands[-1], 'CrucibleFarm_Start("diamond","abc123",256)')
        self.assertTrue(all("\n" not in command and len(command) <= 475 for command in commands))
        for medal in MEDALS:
            token = "abc123def456"
            checked = scar_commands(medal, token, confirm=True)
            self.assertTrue(all(len(command) <= 475 for command in checked + [probe_command(medal, token, 0xFFFFFFFF)]))
            for i, definition in enumerate(checked[:-1], 1):
                self.assertIn(f'print("CF_DEF {token} {i}")', definition)

    def test_screen_checks_reject_unchanged_overlay_and_random_pixels(self):
        def gray(value):
            return value * 0x010101

        before = [gray(160)] * (len(CONSOLE_SAMPLE) + len(STABLE_SAMPLE))
        open_console = [gray(110)] * len(CONSOLE_SAMPLE) + before[-len(STABLE_SAMPLE):]
        self.assertEqual(overlay_change(before, before), 0)
        self.assertEqual(overlay_change(before, open_console), 1)
        self.assertEqual(overlay_change(open_console, before), -1)
        self.assertFalse(looks_like_button([gray(240)] * 4))
        self.assertTrue(looks_like_button([0x71491A] * 3 + [gray(240)]))
        self.assertFalse(looks_like_button([0x71491A] * 4, warm=True))
        self.assertTrue(looks_like_button([0x338BD0] * 4, warm=True))


if __name__ == "__main__":
    unittest.main()
