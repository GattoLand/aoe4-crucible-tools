from contextlib import redirect_stderr
import io
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from crucible_farm import arguments
from src.farm import Farm, FarmError, Match
from src.farm_background import (
    BackgroundGame, game_confinement, mouse_lock_setting, shortcut_events,
    WM_CHAR, WM_LBUTTONDOWN, WM_LBUTTONUP, WM_MOUSEMOVE,
)
from src.farm_windows import BOON_SAMPLE, CONSOLE_SAMPLE, STABLE_SAMPLE, WindowsGame, find_button


def boon_frame(*bands, top=1313, bottom=1394):
    """Synthetic buttons on the reference grid, with a caption across the fill."""
    def sample(points):
        return [0x7D590A if top <= y <= bottom and any(a <= x <= b for a, b in bands)
                and not 1346 <= y <= 1361 else 0x110804 for x, y in points]
    return sample


SINGLE = boon_frame((1442, 1630), top=1300, bottom=1380)
SPLIT = boon_frame((1334, 1522), (1550, 1738))
REPLAY = [0x7D590A] * 8


def captured_boon(layout=SPLIT, glow=0):
    return ([0x888888] * (len(CONSOLE_SAMPLE) - 1) + [0x777777 + glow]
            + list(range(len(STABLE_SAMPLE))) + layout(BOON_SAMPLE))


class BackgroundTests(unittest.TestCase):
    def setUp(self):
        self.game = BackgroundGame.__new__(BackgroundGame)
        self.game.session = Mock(window=101, position=WindowsGame.position)
        self.game.session.minimized.return_value = False
        self.game.session.foreground.return_value = 222
        self.game.cursor_confined = Mock(return_value=False)
        self.game.post = Mock(return_value=True)
        self.game.console_confirmed = False
        self.game.report = Mock()
        self.game.bounds = Mock(return_value=(0, 0, 2560, 1440))
        delay = patch("src.farm_background.time.sleep")
        delay.start()
        self.addCleanup(delay.stop)

    def tearDown(self):
        for name in ("move_cursor", "send_input", "inject", "send_events", "click",
                     "command", "toggle_console", "sample"):
            getattr(self.game.session, name).assert_not_called()

    def test_background_is_flexible_by_default_and_strict_is_opt_in(self):
        self.assertFalse(arguments(["run"]).background)
        args = arguments(["run", "--background", "--runs", "2"])
        self.assertTrue(args.background)
        self.assertFalse(args.pause_when_viewing)
        self.assertTrue(arguments(["run", "--background", "--pause-when-viewing"]).pause_when_viewing)
        for options in (["--background", "--wait-for-focus"], ["--receipt"],
                        ["--pause-when-viewing"],
                        ["--receipt", "--background", "--runs", "2"],
                        ["--receipt", "--background", "--from-debrief"]):
            with self.subTest(options=options), redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                arguments(["run", *options])

    def test_mouseclamp_is_only_read_as_a_boolean(self):
        with TemporaryDirectory() as tmp:
            config = Path(tmp) / "My Games" / "Age of Empires IV" / "configuration_system.lua"
            config.parent.mkdir(parents=True)
            for text, expected in (("true", True), ("false", False), ("function()", None)):
                data = '{ setting = "mouseclamp",\n variantBool = ' + text + ', }'
                config.write_text(data, encoding="utf-8")
                self.assertIs(mouse_lock_setting([Path(tmp)]), expected)
                self.assertEqual(config.read_text(encoding="utf-8"), data)

    def test_clip_comparison_accepts_negative_virtual_screen_origin(self):
        desk = (-1920, 0, 3840, 2160)
        game = (10, 50, 2570, 1490)
        self.assertFalse(game_confinement(desk, desk, game))
        self.assertFalse(game_confinement(desk, desk, desk))
        self.assertTrue(game_confinement(game, desk, game))
        self.assertTrue(game_confinement((14, 54, 2568, 1488), desk, game))
        self.assertFalse(game_confinement((-1920, 0, 0, 1080), desk, game))

    def test_no_window_messages_if_front_minimized_clipped_or_session_changed(self):
        self.game.pause_when_viewing = True
        for active, minimized, clipped in [(0, False, False), (101, False, False),
                                           (222, True, False), (222, False, True)]:
            self.game.session.foreground.return_value = active
            self.game.session.minimized.return_value = minimized
            self.game.cursor_confined.return_value = clipped
            with self.assertRaises(FarmError):
                self.game.send(WM_MOUSEMOVE, 0, 0)
        self.game.session.check_session.side_effect = FarmError("changed")
        with self.assertRaisesRegex(FarmError, "changed"):
            self.game.send(WM_MOUSEMOVE, 0, 0)
        self.game.post.assert_not_called()

    def test_default_can_start_in_front_or_without_an_active_window(self):
        game = self.game
        game.find_window = Mock(return_value=101)
        game.session.game_process.return_value = 900
        for active in (101, 0, None, 222):
            with self.subTest(active=active), patch("src.farm_background.mouse_lock_setting", return_value=False), \
                    patch("src.farm_background.ui.field"):
                game.last_view = None
                game.session.foreground.return_value = active
                game.post.reset_mock()
                game.attach()
                self.assertIsNone(game.blocked_reason())
                game.sample = Mock(return_value=REPLAY)
                game.click("replay")
                self.assertEqual([c.args[:2] for c in game.post.call_args_list],
                                 [(101, WM_MOUSEMOVE), (101, WM_LBUTTONDOWN), (101, WM_LBUTTONUP)])
        self.assertEqual(game.pause_count, 0)

    def test_default_still_blocks_minimized_clipped_and_replaced_windows(self):
        for active in (101, 0, 222):
            self.game.session.foreground.return_value = active
            self.game.session.minimized.return_value = True
            with self.assertRaisesRegex(FarmError, "minimized"):
                self.game.send(WM_MOUSEMOVE, 0, 0)
            self.game.session.minimized.return_value = False
            self.game.cursor_confined.return_value = True
            with self.assertRaisesRegex(FarmError, "confined"):
                self.game.send(WM_MOUSEMOVE, 0, 0)
        self.game.session.check_session.side_effect = FarmError("changed")
        with self.assertRaisesRegex(FarmError, "changed"):
            self.game.send(WM_MOUSEMOVE, 0, 0)
        self.game.post.assert_not_called()

    def test_restore_can_resume_directly_into_the_game(self):
        game = self.game
        game.session.foreground.return_value = 101
        game.on_resume = Mock()
        minimized = iter([True, True, True])
        game.session.minimized.side_effect = lambda hwnd: next(minimized, False)
        game.send(WM_MOUSEMOVE, 0, 0)
        game.on_resume.assert_called_once()
        self.assertIn("Restore the game", game.report.call_args_list[0].args[0])
        game.post.assert_called_once_with(101, WM_MOUSEMOVE, 0, 0)

    def test_stale_boon_capture_never_sends_a_shortcut(self):
        self.game.sample = Mock(return_value=captured_boon())
        with self.assertRaisesRegex(FarmError, "not updating"):
            self.game.open_console()
        self.assertEqual(self.game.sample.call_count, 4)
        self.game.post.assert_not_called()

    def test_capture_rejects_changed_layout_before_scar(self):
        self.game.sample = Mock(side_effect=[captured_boon(), captured_boon(SINGLE, 1)])
        with self.assertRaisesRegex(FarmError, "Choose Later changed"):
            self.game.open_console()
        self.game.post.assert_not_called()

    def test_read_only_boon_check_allows_slow_updates_and_identifies_both_layouts(self):
        for layout, label in [(SPLIT, "on the left"), (SINGLE, "in the center")]:
            with self.subTest(label=label):
                self.game.sample = Mock(side_effect=[captured_boon(layout)] * 3
                                        + [captured_boon(layout, 2)])
                before = self.game.check_capture(boon=True)
                self.assertEqual(len(before), len(CONSOLE_SAMPLE) + len(STABLE_SAMPLE))
                self.assertIn(label, self.game.report.call_args.args[0])
                self.assertIn("97 samples", self.game.report.call_args_list[-2].args[0])
                self.game.post.assert_not_called()

    def test_static_result_screen_does_not_require_an_animated_chest(self):
        self.game.sample = Mock(return_value=list(range(97)))
        self.game.check_capture()
        self.assertEqual(self.game.sample.call_count, 2)
        self.game.post.assert_not_called()

    def test_only_target_receives_shortcut_and_console_line(self):
        self.game.sample = Mock(side_effect=[captured_boon(), captured_boon(glow=1)] + [[]] * 5)
        with patch("src.farm_background.overlay_change", side_effect=[1, 1, -1, -1]):
            self.game.open_console()
            self.game.command("print(42)")
            self.game.close_console()
        events = [c.args for c in self.game.post.call_args_list]
        self.assertTrue(all(target == 101 for target, *_ in events))
        self.assertEqual([e[1:] for e in events[:6]], list(shortcut_events()))
        self.assertEqual([e[2] for e in events[:6]], [16, 18, 192, 192, 18, 16])
        self.assertEqual([e[1] for e in events[:6]], [0x100, 0x104, 0x104, 0x105, 0x105, 0x101])
        self.assertEqual("".join(chr(e[2]) for e in events if e[1] == WM_CHAR), "print(42)")
        self.assertFalse(self.game.console_confirmed)

    def test_bare_alt_would_confine_pointer_but_shift_covers_both_alt_events(self):
        held = set()

        def post(handle, code, key, bits):
            if code in (0x100, 0x104):
                held.add(key)
            else:
                held.remove(key)
            self.assertFalse(0x12 in held and 0x10 not in held)
            return True

        self.game.post.side_effect = post
        self.game.cursor_confined.side_effect = lambda: held == {0x12}
        self.game.post_shortcut()
        self.assertEqual(held, set())
        self.game.report.assert_not_called()

    def test_clip_after_alt_releases_both_modifiers_and_reports_setting_accurately(self):
        self.game.lock_saved = False
        self.game.clip_size = "2560x1440"
        self.game.cursor_confined.side_effect = lambda: self.game.post.call_count == 2
        with self.assertRaisesRegex(FarmError, "2560x1440.*already OFF"):
            self.game.post_shortcut()
        sent = [e.args[2] for e in self.game.post.call_args_list]
        self.assertEqual(sent, [16, 18, 18, 16])
        self.assertNotIn("Turn off", str(self.game.report.call_args_list))

    def test_stop_after_modifier_pairs_only_previous_press(self):
        self.game.session.check_session.side_effect = [None, FarmError("F12")]
        with self.assertRaisesRegex(FarmError, "F12"):
            self.game.post_shortcut()
        self.assertEqual([e.args[1:3] for e in self.game.post.call_args_list],
                         [(0x100, 16), (0x101, 16)])
        self.game.session.verify_window.assert_called_once()

    def test_focus_change_prevents_even_cleanup_from_reaching_foreground(self):
        self.game.pause_when_viewing = True
        self.game.session.foreground.side_effect = [222, 101, 101]
        with self.assertRaisesRegex(FarmError, "in front"):
            self.game.post_shortcut()
        self.assertEqual(self.game.post.call_count, 1)

    def test_switch_during_typing_resumes_exactly_once_after_stable_return(self):
        game = self.game
        game.on_resume = Mock()
        game.console_confirmed = True
        game.closed_sample = [0x888888] * len(CONSOLE_SAMPLE) + [0] * len(STABLE_SAMPLE)
        game.sample = Mock(return_value=[0x444444] * len(CONSOLE_SAMPLE) + [0] * len(STABLE_SAMPLE))
        # Three characters, foreground, transient task switcher, no window,
        # foreground again, then a stable return to another app.
        focus = iter([222] * 3 + [101, 555, 0, 101] + [222] * 4)
        game.session.foreground.side_effect = lambda: next(focus, 222)
        game.command("print(42)")
        self.assertEqual(game.post.call_count, 11)
        self.assertEqual("".join(chr(c.args[2]) for c in game.post.call_args_list
                                 if c.args[1] == WM_CHAR), "print(42)")
        game.on_resume.assert_called_once()
        self.assertEqual(game.sample.call_count, 2)
        self.assertEqual(game.pause_count, 1)

    def test_pause_stops_before_sending_text_to_closed_console_or_changed_match(self):
        game = self.game
        game.console_confirmed = True
        game.closed_sample = [0] * (len(CONSOLE_SAMPLE) + len(STABLE_SAMPLE))
        game.sample = Mock(return_value=game.closed_sample)
        for changed in [False, True]:
            game.last_view = "other"
            log = Mock(loading=False, failed=False, match=Match(number=3, boon_event=True))
            Farm(game, log, "gold", 256)
            if changed:
                log.update.side_effect = lambda: setattr(log.match, "started", True)
            focus = iter([101])
            game.session.foreground.side_effect = lambda: next(focus, 222)
            with self.assertRaisesRegex(FarmError, "match changed" if changed else "no longer visible"):
                game.command("print(42)")
            game.post.assert_not_called()

    def test_foreground_wait_still_honors_stop_and_process_identity(self):
        self.game.pause_when_viewing = True
        for reason in ("F12", "process changed"):
            self.game.on_resume = Mock()
            self.game.session.foreground.return_value = 101
            self.game.session.check_session.side_effect = [None, None, FarmError(reason)]
            with self.assertRaisesRegex(FarmError, reason):
                self.game.send(WM_MOUSEMOVE, 0, 0)
            self.game.post.assert_not_called()
            self.game.on_resume.assert_not_called()

    def test_switch_preserves_paired_releases_and_does_not_change_window(self):
        game = self.game
        focus = iter([222, 222, 222, 101, 0])
        game.session.foreground.side_effect = lambda: next(focus, 101)
        game.post_shortcut()
        self.assertEqual([call.args for call in game.post.call_args_list],
                         [(101, *event) for event in shortcut_events()])
        game.session.verify_window.assert_called()

    def test_shortcut_waits_for_background_before_releasing_keys(self):
        game = self.game
        game.pause_when_viewing = True
        game.on_resume = Mock()
        focus = iter([222, 222, 222, 101, 101, 0])
        game.session.foreground.side_effect = lambda: next(focus, 222)
        game.post_shortcut()
        game.on_resume.assert_called_once()
        self.assertEqual([c.args[1:] for c in game.post.call_args_list], list(shortcut_events()))

    def test_changed_debrief_blocks_replay_even_if_the_button_looks_the_same(self):
        game = self.game
        log = Mock(loading=False, failed=False, match=Match(number=1, started=True, won=True))
        log.update.side_effect = lambda: setattr(log, "match", Match(number=2, started=True, won=True))
        Farm(game, log, "gold", 256)
        game.sample = Mock(return_value=REPLAY)
        focus = iter([222, 101])
        game.session.foreground.side_effect = lambda: next(focus, 222)
        with self.assertRaisesRegex(FarmError, "match changed"):
            game.click("replay")
        self.assertEqual([e.args[1] for e in game.post.call_args_list], [WM_MOUSEMOVE])

    def test_button_verified_again_after_switch_just_before_mouse_down(self):
        game = self.game
        game.on_resume = Mock()
        focus = iter([222, 222, 101])
        game.session.foreground.side_effect = lambda: next(focus, 222)
        game.sample = Mock(side_effect=[REPLAY, REPLAY, [0] * 8])
        with self.assertRaisesRegex(FarmError, "changed"):
            game.click("replay")
        game.on_resume.assert_called_once()
        self.assertEqual([e.args[1] for e in game.post.call_args_list], [WM_MOUSEMOVE])

    def test_replay_retry_requires_both_result_buttons_and_original_log_at_press(self):
        for missing in range(3):
            frames = [REPLAY] * 3
            frames[missing] = REPLAY[:4] + [0] * 4
            self.game.sample = Mock(side_effect=frames)
            self.assertFalse(self.game.retry_replay(lambda: True))
        self.game.sample = Mock(return_value=REPLAY)
        self.assertFalse(self.game.retry_replay(Mock(side_effect=[True, False])))
        self.assertTrue(all(call.args[1] == WM_MOUSEMOVE for call in self.game.post.call_args_list))

    def test_one_ambiguous_frame_retries_only_observation(self):
        self.game.sample = Mock(return_value=[])
        with patch("src.farm_background.overlay_change", side_effect=[-1, 0, -1, -1]):
            self.assertTrue(self.game.toggle(-1))
        self.assertEqual(self.game.post.call_count, 6)
        self.assertEqual(self.game.sample.call_count, 5)

    def test_no_text_without_positively_confirmed_console(self):
        self.game.sample = Mock(side_effect=[captured_boon(), captured_boon(glow=1)] + [[]] * 8)
        with self.assertRaises(FarmError):
            self.game.open_console()
        with self.assertRaises(FarmError):
            self.game.command("print(42)")
        self.assertEqual(self.game.post.call_count, 6)
        self.assertFalse(any(c.args[1] == WM_CHAR for c in self.game.post.call_args_list))

    def test_client_messages_do_not_follow_the_desktop_cursor(self):
        self.game.sample = SINGLE
        self.game.click("boon")
        self.game.sample = Mock(return_value=REPLAY)
        self.game.click("replay")
        self.game.sample.return_value = [0] * 8
        with patch("src.farm_background.find_play_button", return_value=(374, 1150)):
            self.assertEqual(self.game.try_play(), (374, 1150))
        events = [c.args for c in self.game.post.call_args_list]
        for i, (x, y) in enumerate([(1280, 1117), (325, 1312), (312, 958)]):
            pt = x | y << 16
            self.assertEqual(events[3*i:3*i+3], [
                (101, WM_MOUSEMOVE, 0, pt), (101, WM_LBUTTONDOWN, 1, pt), (101, WM_LBUTTONUP, 0, pt)])

    def test_choose_later_with_reroll_targets_the_left_button_at_client_scale(self):
        self.game.sample = SPLIT
        for width, height, expected_x in [(1280, 720, 595), (1920, 1080, 892),
                                          (2560, 1440, 1190), (3840, 2160, 1785)]:
            with self.subTest(width=width):
                self.game.post.reset_mock()
                self.game.bounds.return_value = (0, 0, width, height)
                self.assertTrue(self.game.visible("boon"))
                self.game.click("boon")
                point = expected_x | round(1340 * height / 1728) << 16
                self.assertEqual([c.args for c in self.game.post.call_args_list], [
                    (101, WM_MOUSEMOVE, 0, point), (101, WM_LBUTTONDOWN, 1, point),
                    (101, WM_LBUTTONUP, 0, point)])

    def test_boon_rejects_incomplete_or_conflicting_rows(self):
        for sample in (boon_frame(), boon_frame((1334, 1522)), boon_frame((1550, 1738)),
                       boon_frame((0, 3072)), boon_frame((1442, 1630), bottom=1330),
                       lambda points: [SPLIT([p])[0] if p[1] < 1340 else SINGLE([p])[0]
                                       for p in points]):
            self.game.sample = sample
            self.assertFalse(self.game.visible("boon"))
            with self.assertRaises(FarmError):
                self.game.click("boon")
        self.game.post.assert_not_called()

    def test_boon_layout_must_survive_hover_in_both_modes(self):
        self.game.sample = Mock(side_effect=[SPLIT(BOON_SAMPLE), SINGLE(BOON_SAMPLE)])
        with self.assertRaisesRegex(FarmError, "changed"):
            self.game.click("boon")
        self.assertEqual([c.args[1] for c in self.game.post.call_args_list], [WM_MOUSEMOVE])
        game = WindowsGame.__new__(WindowsGame)
        game.move_to_button = Mock()
        game.click_mouse = Mock()
        game.sample = Mock(side_effect=[SPLIT(BOON_SAMPLE)] * 2 + [SINGLE(BOON_SAMPLE)])
        with self.assertRaisesRegex(FarmError, "changed"):
            game.click("boon")
        game.move_to_button.assert_called_once_with((1428, 1340))
        game.click_mouse.assert_not_called()

    def test_one_wide_centered_button_keeps_the_center_target(self):
        self.assertEqual(find_button(boon_frame((1334, 1738)), "boon"), (1536, 1340))

    def test_blue_map_visible_between_hovered_choose_later_and_reroll(self):
        # Observed fill and gap colors at the top of the 1440p Boon panel.
        top = [0x28212c, 0xb99661, 0xb99661, 0x351807, 0x391a09,
               0x55270e, 0x7d590a, 0x7d590a, 0x1e2329]
        pixels = SPLIT(BOON_SAMPLE)
        pixels[9:18] = top
        self.assertEqual(find_button(lambda points: pixels, "boon"), (1428, 1340))

    def test_blue_gap_across_both_bands_is_distinct_from_uniform_button_fill(self):
        def scene(points):
            return [0x401e09 if abs(x - 1536) <= 6 else c
                    for (x, y), c in zip(points, SPLIT(points))]

        self.game.sample = scene
        self.game.click("boon")
        self.assertEqual(self.game.post.call_args.args[-1] & 0xffff, 1190)

    def test_stale_button_or_rejected_post_stops_without_fallback(self):
        self.game.sample = Mock(side_effect=[REPLAY, [0] * 8])
        with self.assertRaisesRegex(FarmError, "changed"):
            self.game.click("replay")
        self.assertEqual(self.game.post.call_count, 1)
        self.game.post.return_value = False
        with self.assertRaisesRegex(FarmError, "declined"):
            self.game.send(WM_MOUSEMOVE, 0, 0)

    def test_clip_on_mouse_down_allows_paired_release_only_to_same_inactive_game(self):
        self.game.pause_when_viewing = True
        self.game.sample = SINGLE
        self.game.cursor_confined.side_effect = lambda: self.game.post.call_count >= 2
        self.game.click("boon")
        self.assertEqual(self.game.post.call_args.args[:2], (101, WM_LBUTTONUP))
        self.game.sample = Mock(return_value=REPLAY)
        with self.assertRaisesRegex(FarmError, "confined"):
            self.game.click("replay")
        self.game.session.foreground.return_value = 101
        with self.assertRaisesRegex(FarmError, "in front"):
            self.game.send(WM_LBUTTONUP, 0, 1)
        self.assertEqual(self.game.post.call_count, 3)
