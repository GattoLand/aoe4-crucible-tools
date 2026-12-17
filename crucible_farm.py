"""Desktop launcher for repeatable solo Custom Crucible runs."""

import argparse
import os
from pathlib import Path
import re
import sys
from uuid import uuid4

from src import console_ui as ui
from src.capture import create_capture, utc_now
from src.discovery import profile_files, select_profile
from src.farm import Farm, FarmError, MEDALS, MISSIONS, ScarLog, find_scar_log, mission_label, scar_commands


ROOT = Path(__file__).resolve().parent


def positive_integer(value):
    try:
        number = int(value)
    except ValueError:
        number = 0
    if number < 1:
        raise argparse.ArgumentTypeError("Use a positive run count.")
    return number


def arguments(argv):
    maps = ", ".join(map(mission_label, MISSIONS))
    parser = argparse.ArgumentParser(description=f"Solo Custom Crucible maps include {maps}.")
    commands = parser.add_subparsers(dest="action", required=True)
    run = commands.add_parser("run", help="automate game inputs and repeat the requested number of runs")
    mode = run.add_mutually_exclusive_group()
    mode.add_argument("--runs", type=positive_integer, default=1)
    mode.add_argument("--check", action="store_true", help="verify the starting screen without sending input")
    mode.add_argument("--probe-scar", action="store_true",
                      help="test the console shortcut and log replies without starting the match")
    mode.add_argument("--receipt", action="store_true",
                      help="save the visible reward table of a verified background win without sending input")
    run.add_argument("--wait-for-focus", action="store_true",
                     help="allow switching away during a running match, then wait for AoE IV before replay")
    run.add_argument("--from-debrief", action="store_true",
                     help="start from a confirmed farming win and play only the additional runs requested")
    run.add_argument("--background", action="store_true",
                     help="target only the game window, even while you watch or switch apps")
    run.add_argument("--pause-when-viewing", action="store_true",
                     help="with --background, wait for another app to be in front before sending input")
    run.add_argument("--log", type=Path, help="path to the current game session's scarlog file")
    run.add_argument("--backup", action="store_true",
                     help="create one verified save backup before the batch (off by default)")
    run.add_argument("--backup-dir", type=Path, help="enable the backup and save it in this directory")
    run.add_argument("--profile", help="Windows profile path or Steam ID for an optional backup")
    code = commands.add_parser("commands", help="print the SCAR commands for a manual run")
    for command in (run, code):
        command.add_argument("--medal", choices=MEDALS, default="diamond")
        command.add_argument("--rate", type=int, choices=(64, 128, 256), default=256)
    args = parser.parse_args(argv)
    if args.action == "run" and args.from_debrief and (args.check or args.probe_scar):
        parser.error("--from-debrief is for additional runs only")
    if args.action == "run" and args.background and args.wait_for_focus:
        parser.error("--background cannot be combined with --wait-for-focus")
    if args.action == "run" and args.pause_when_viewing and not args.background:
        parser.error("--pause-when-viewing requires --background")
    if args.action == "run" and args.receipt and (not args.background or args.from_debrief):
        parser.error("--receipt requires --background and cannot start a replay")
    return args


def prepare_backup(args):
    if not args.backup and args.backup_dir is None:
        return None
    label = utc_now().strftime("before-farm-%Y%m%dT%H%M%S%fZ")
    try:
        profile = select_profile(args.profile)
        backup = create_capture(args.backup_dir or ROOT / "backups", label, "backup", profile_files(profile))
    except PermissionError as error:
        raise FarmError("Cannot access the backup or save files. Check permissions or use "
                        f"--backup-dir with a writable folder. {error}") from error
    print(f"Verified backup saved to {backup}", flush=True)
    return backup


def show_progress(message):
    """Format familiar milestones, leaving unknown messages and warnings visible."""
    if start := re.fullmatch(r"Run (\d+)/(\d+) aiming for (.+?)(?: on (.+))?\.", message):
        title = f"RUN {start[1]} OF {start[2]}   /   {start[3]}"
        if start[4] and len(title) + 7 + len(start[4]) <= ui.width():
            ui.section(title + "   /   " + start[4])
        else:
            ui.section(title)
            if start[4]:
                ui.note(start[4])
        ui.note("Preparing the match.")
    elif win := re.fullmatch(r"Run \d+/\d+ won at ([\d,]+) trigger score with (\d+) side objectives "
                             r"in ([\d.]+s) from the Boon to (.+)\.", message):
        print("    " + ui.style("WON", "1;32") + f"   {win[3]}   |   Score {win[1]}   |   "
              f"{win[2]} side objective{'s' if win[2] != '1' else ''}", flush=True)
        if win[4] != "the debrief":
            ui.note("The game logged a win. The debrief was not checked.")
    elif message.startswith(("Posted ", "Background capture:", "Choose Later detected ",
                             "Background SCAR opened.", "Background SCAR closed.",
                             "First Boon confirmed for the next run.", "New Crucible load confirmed.")):
        # Exact coordinates, sample counts and acknowledgements stay in the log.
        return
    elif message.startswith("Clicked Play Again."):
        ui.note("Loading the next match.")
    elif message.startswith("Clicked Play at ") and "attempt 1/" in message:
        return
    else:
        ui.note(message, warning="Input paused" in message or "may still be active" in message)


def run_batch(farm, runs, backup=None, *, from_debrief=False, client_size=None):
    if backup is None:
        folder = ROOT / "logs"
        folder.mkdir(exist_ok=True)
        path = folder / utc_now().strftime("farm-%Y%m%dT%H%M%S%fZ.log")
    else:
        path = backup / "farm.log"
    ui.field("Session log", path.relative_to(ROOT) if path.is_relative_to(ROOT) else path)
    with path.open("x", encoding="utf-8") as stream:
        def report(message, *, display=True):
            print(f"{utc_now().isoformat()} {message}", file=stream, flush=True)
            if display:
                show_progress(message)

        farm.report = report
        report("Runner 2026-12-16.2.", display=False)
        if client_size:
            report(f"Initial client size {client_size[0]}x{client_size[1]}.", display=False)
        if farm.background_only is True:
            farm.desktop.report = report
            policy = ("Input pauses while watching AoE IV." if getattr(farm.desktop, "pause_when_viewing", False) is True
                      else "Input continues while watching AoE IV.")
            report(f"Background mode. {policy} Hold F12 to stop.", display=False)
        ui.section("LIVE PROGRESS")
        try:
            game_seconds, replay_seconds = farm.run(runs, from_debrief=from_debrief)
        except (FarmError, OSError, ValueError, KeyboardInterrupt) as error:
            print(f"{utc_now().isoformat()} Stopped. {str(error) or 'Interrupted'}", file=stream, flush=True)
            if farm.possibly_armed:
                report("The current SCAR rule may still be active. To cancel, enter CrucibleFarm_Stop() in SCAR.")
            raise
        ui.section("BATCH COMPLETE")
        ui.field("Wins", f"{runs} of {runs}")
        if farm.wait_for_focus or farm.waited_for_input is True:
            report(f"Done. Logged {runs} {'win' if runs == 1 else 'wins'} in "
                   f"{game_seconds + replay_seconds:.1f}s including any focus waits. "
                   "Check the game's debrief for points.")
            return
        if runs > 1:
            game_mean = game_seconds / runs
            replay_mean = replay_seconds / (runs - 1)
            report(f"Batch took {game_seconds + replay_seconds:.1f}s. "
                   f"Average match {game_mean:.1f}s, average replay {replay_mean:.1f}s. "
                   f"Estimate {game_mean + replay_mean:.1f}s per win including one replay.")
        report("Done. The last debrief shows your earned points and balance.")


def main(argv=None):
    args = arguments(argv)
    try:
        if args.action == "commands":
            print("\n".join(scar_commands(args.medal, uuid4().hex[:12], args.rate)))
            return 0
        if os.name != "nt":
            raise FarmError("The automatic desktop runner requires Windows.")
        from src.farm_windows import WindowsGame

        title = ("SCREEN CHECK" if args.check else "REWARD RECEIPT" if args.receipt
                 else "SCAR CHECK" if args.probe_scar else "CRUCIBLE SESSION")
        mode = "Background" if args.background else "Switch away" if args.wait_for_focus else "Foreground"
        ui.heading(title, f"{mode}  /  {args.medal.title()} I")
        if args.background:
            from src.farm_background import BackgroundGame
            controller = BackgroundGame
            if args.pause_when_viewing:
                ui.note("Keep another app in front. Viewing AoE IV pauses input.")
            elif args.check or args.receipt:
                ui.note("Keep AoE IV open and unminimized. No game input will be sent.")
            else:
                ui.note("Watch AoE IV or use another app. Keep the game unminimized.")
                ui.note("Input continues while you watch. Leave the game controls alone.")
        else:
            controller = WindowsGame
            screen = "the previous farming win's debrief" if args.from_debrief else "the first Boon in solo Custom"
            ui.note(f"Switch to {screen} with SCAR closed.")
        if not (args.check or args.receipt):
            ui.note("Hold F12 to stop the runner.")
        ui.section("GAME WINDOW")
        with controller() as desktop:
            if args.background:
                desktop.pause_when_viewing = args.pause_when_viewing
            desktop.attach()
            _, _, width, height = desktop.bounds()
            ui.field("Client size", f"{width} x {height}")
            log_path = args.log or find_scar_log()
            log = ScarLog(log_path, session_start_ns=desktop.session_start_ns)
            farm = Farm(desktop, log, args.medal, args.rate, wait_for_focus=args.wait_for_focus)
            if args.background and (args.receipt or args.from_debrief):
                desktop.check_capture()
            if args.receipt:
                farm.poll()
                token = farm.finished_run()
                folder = ROOT / "reports"
                folder.mkdir(exist_ok=True)
                receipt = folder / f"reward-{token}.png"
                desktop.save_receipt(receipt)
                ui.field(f"{mission_label(log.match.mission)} reward table", receipt)
                return 0
            if args.check:
                ui.section("MATCH CHECK")
                log.update()
                if args.background and log.match.won:
                    desktop.check_capture()
                    farm.finished_run()
                    if not desktop.visible("replay"):
                        raise FarmError("The last win is logged, but Play Again is not visible. "
                                        "Return to the results screen or start a fresh solo Custom match.")
                    ui.note(f"Confirmed a {args.medal.title()} I win on {mission_label(log.match.mission)}. "
                            "Play Again is visible. You can continue from this win.")
                    return 0
                ui.note("Looking for the first Boon. Keep Choose Later visible and SCAR closed.")
            if args.from_debrief:
                farm.poll()
                farm.finished_run()
                if (not args.background and not desktop.debrief_uncovered()) or not desktop.visible("replay"):
                    raise FarmError("Return to the unobstructed victory debrief before resuming.")
            else:
                farm.wait_for(lambda: farm.ready(0), 20, "Could not verify the first Boon and matching live log.")
            if args.check:
                if args.background:
                    desktop.check_capture(boon=True)
                ui.note(f"Confirmed the solo Custom match on {mission_label(farm.log.match.mission)} and first Boon.")
                return 0
            if args.probe_scar:
                farm.probe()
                ui.note("SCAR opened, confirmed the match and medal, and closed. No run was armed.")
                return 0
            backup = prepare_backup(args)
            if args.wait_for_focus:
                ui.note("Keep AoE IV in front during setup, Play Again and loading. "
                        "Switch away only once the match clock is running.")
            run_batch(farm, args.runs, backup, from_debrief=args.from_debrief, client_size=(width, height))
    except (FarmError, OSError, ValueError) as error:
        print("\n  " + ui.style("RUNNER STOPPED", "1;33"), file=sys.stderr)
        print("    " + str(error), file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("Crucible farm stopped.", file=sys.stderr)
        return 130
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
