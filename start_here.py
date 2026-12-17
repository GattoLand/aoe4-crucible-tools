"""Guided Windows launcher. Opening the menu sends no game input."""

import argparse
from pathlib import Path
import subprocess
import sys
import textwrap

import crucible_editor
import crucible_farm
from src import console_ui as ui
from tools import verify_recovery


ROOT = Path(__file__).resolve().parent


def run_game(args):
    """A long-lived menu must not reuse game modules loaded before an update."""
    command = [sys.executable, "-E", "-S", "-B", "-u", str(ROOT / "crucible_farm.py"), *args]
    return subprocess.run(command, cwd=ROOT).returncode


def show_menu():
    ui.heading("AGE OF EMPIRES IV  /  CRUCIBLE TOOLS", "Menu 2026-12-17.1")
    ui.section("PLAY")
    ui.option("1", "Start at the first Boon")
    ui.option("2", "Continue from a previous win")
    ui.section("TOOLS")
    ui.option("3", "Check the game screen (read only)")
    ui.option("4", "Find my save files")
    ui.option("5", "Practice backup and restore with sample files")
    print()
    ui.option("0", "Exit")


MODES = {
    "1": ("Background", ["--background"]),
    "2": ("Foreground", []),
    "3": ("Switch away", ["--wait-for-focus"]),
}
MEDALS = {"1": "gold", "2": "bronze", "3": "diamond"}


class Back(Exception):
    """Return to the menu before invoking a command."""


def ask(prompt):
    answer = input(prompt).strip()
    if answer.lower() == "q":
        raise Back
    return answer


def choose(prompt, options, default):
    while True:
        answer = ask(prompt) or default
        if answer in options:
            return answer
        ui.note("Choose a listed number or type Q to go back.", warning=True)


def batch_summary(mode, medal, runs, resume, *, columns, unicode_box):
    """Keep the full selection together, even in a narrow console."""
    # Leave a column free so Windows does not wrap the right border.
    width = max(18, min(66, columns - 7))
    tl, tr, ml, mr, bl, br, side, edge, rule = (
        "╔╗╟╢╚╝║═─" if unicode_box else "++++++|=-"
    )
    divider = ml + rule * (width + 4) + mr
    lines = [tl + edge * (width + 4) + tr]

    def row(text):
        for line in textwrap.wrap(text, width):
            lines.append(f"{side}  {line:<{width}}  {side}")

    title = "READY TO CONTINUE" if resume else "READY TO START"
    count = f"{runs} {'MORE' if resume else 'NEW'} WIN{'S' if runs != 1 else ''}"
    if len(title) + len(count) + 2 <= width:
        row(title + count.rjust(width - len(title)))
    else:
        row(title)
        row(count)
    lines.append(divider)
    row(f"Mode         {mode}")
    row(f"Medal        {medal.title()} I")
    row("Start from   " + ("Victory screen" if resume else "First Boon"))
    lines.append(divider)
    row("No save backup. Hold F12 to stop the runner.")
    row("A match in progress may still finish.")
    lines.append(bl + edge * (width + 4) + br)
    return "\n".join(lines)


def setup(action):
    check, resume = action == "3", action == "2"
    steps = 2 if check else 3
    title = {"1": "START A BATCH", "2": "CONTINUE FROM A WIN", "3": "CHECK THE SCREEN"}[action]
    ui.next_page()
    ui.heading(title, "Enter = default     Q = menu")
    ui.note("Steam -dev   /   Solo Custom   /   16:9 window")
    if check:
        ui.note("Leave the first Boon or a background victory screen open. No game input.")
    elif resume:
        ui.note("Leave Play Again visible. Use the same game session and medal.")
    else:
        ui.note("At the first Boon, leave Choose Later untouched and SCAR closed.")

    ui.section(f"1/{steps}   PLAY MODE")
    ui.option("1", "Background", "Watch AoE IV or switch apps.")
    ui.option("2", "Foreground", "Stay in the game. Leave the controls idle.")
    ui.option("3", "Switch away", "Return for setup and each replay.")
    mode, flags = MODES[choose(ui.prompt("Mode [1]"), MODES, "1")]

    ui.section(f"2/{steps}   MEDAL")
    ui.option("1", "Gold I")
    ui.option("2", "Bronze I")
    ui.option("3", "Diamond I", "Absurd difficulty only")
    medal = MEDALS[choose(ui.prompt("Medal [1]"), MEDALS, "1")]
    if check:
        return mode, flags, medal, None

    ui.section("3/3   WINS")
    if resume:
        ui.note("Only count new wins. Your previous victory is already recorded.")
    prompt = ui.prompt("Additional wins [1]" if resume else "Number of wins [1]")
    while True:
        try:
            runs = crucible_farm.positive_integer(ask(prompt) or "1")
            return mode, flags, medal, runs
        except argparse.ArgumentTypeError:
            ui.note("Enter a whole number of at least 1, or Q to go back.", warning=True)


def review(args, mode, medal, runs, resume):
    ui.next_page()
    check = runs is None
    ui.heading("SCREEN CHECK" if check else "REVIEW", mode + "  /  " + medal.title() + " I")
    if "--background" in args:
        ui.note("Keep AoE IV unminimized. Turn off Lock Mouse to Window.")
        if not check:
            ui.note("Play continues while you watch. Leave the game controls alone.")
    else:
        ui.note("After confirming, switch to AoE IV within 60 seconds.")
        if not check and "--wait-for-focus" in args:
            ui.note("Switch away once the clock starts. Return for each replay.")

    if not check:
        ui.section("BEFORE YOU START", warning=True)
        ui.note("Use at your own risk. Automated play changes saved progression.")
        ui.note("Steam prohibits automated rewards. Account restrictions are possible.")
        print("    https://store.steampowered.com/subscriber_agreement/#4")
        ui.note("The AoE4 EULA also covers fair play and game tampering.")
        print("    https://store.steampowered.com/eula/1466860_eula_0")

    ui.section("EQUIVALENT COMMAND")
    print("    python crucible_farm.py", *args)
    if check:
        ui.note("This check sends no game input.")
        return not ask(ui.prompt("[Enter] Check    [Q] Go back"))

    print()
    summary = batch_summary(mode, medal, runs, resume, columns=ui.width() + 1,
                            unicode_box=ui.unicode_output())
    for index, line in enumerate(summary.splitlines()):
        print(ui.MARGIN + (ui.style(line, "1;33") if index == 1 else line))
    action_key = "Continue" if resume else "Start"
    if ask(ui.prompt(f"[Enter] {action_key}    [Q] Go back")):
        ui.note("Cancelled. No game input sent.")
        return False
    return True


def run_wizard(action):
    mode, flags, medal, runs = setup(action)
    resume = action == "2"
    args = ["run", *flags, "--medal", medal]
    if runs is None:
        args.append("--check")
    else:
        args.extend(["--runs", str(runs)])
        if resume:
            args.append("--from-debrief")
    if not review(args, mode, medal, runs, resume):
        return

    ui.next_page()
    if run_game(args):
        ui.note("See Troubleshooting in README.md before trying again.", warning=True)
    elif runs is None:
        ui.note("Screen check complete. No game input was sent.")


def main():
    default_action = "1"
    while True:
        try:
            show_menu()
            prompt = ui.prompt(f"Choose an option [{default_action}]")
            action = choose(prompt, ("0", "1", "2", "3", "4", "5"), default_action)
            if action == "0":
                return 0
            if action == "4":
                ui.heading("SAVE FILES")
                ui.note("Keep the paths and account IDs below private.", warning=True)
                crucible_editor.main(["locate"])
            elif action == "5":
                ui.heading("PRACTICE RECOVERY", "Sample files only")
                verify_recovery.main([])
            else:
                run_wizard(action)
        except Back:
            ui.next_page()
            continue
        except (KeyboardInterrupt, EOFError):
            print("\nClosing the menu.")
            return 0


if __name__ == "__main__":
    sys.exit(main())
