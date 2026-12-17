"""Run bounded solo Crucible sessions using confirmed SCAR log events."""

from dataclasses import dataclass, replace
import os
from pathlib import Path
import re
import time
from uuid import uuid4

from src.discovery import documents_roots


MEDALS = {"bronze": 2400, "gold": 6800, "diamond": 19200}
MISSIONS = (
    "Lost Desert", "Thunder & Trumpets", "Contested Coastline", "Forest Lords",
    "Daimyo Dynamics", "Watch Your Steppe", "Scottish Isthmus", "Sea Raiders",
)
MISSION_START = re.compile(r"-+ (.+?) starting with .+ difficulty(?: \(\d+\))? -+")
PLAY_ATTEMPTS = 3
PLAY_RETRY_SECONDS = 2.5
# Play Again normally removes the result screen well before Rogue loads.
# Allow a slow transition and never repeat a click on a loading screen.
REPLAY_RETRY_SECONDS = 30
SCRIPT = Path(__file__).with_name("crucible_farm.scar")
LOG_PREFIX = re.compile(rb"^\d\d:\d\d:\d\d\.\d+\s+(.+)$")
DIFFICULTY = re.compile(r"Difficulty - .+ \((\d+)\)")
RECEIPT = re.compile(r"CF_(PING|PROBE|DEF|ARM|REJECT|BOOST|FINISH|STOP) ([a-f0-9]+)(?: (.+))?")


class FarmError(RuntimeError):
    pass


def mission_label(mission):
    """Use the English lobby name for display only. SCAR checks its own identifier."""
    return "Invasion on the Isthmus" if mission == "Scottish Isthmus" else mission


def scar_commands(medal, token, rate=256, *, confirm=False):
    if medal not in MEDALS or rate not in (64, 128, 256) or not re.fullmatch("[a-f0-9]+", token):
        raise ValueError("Invalid medal, simulation rate or run ID.")
    blocks = []
    for block in SCRIPT.read_text(encoding="utf-8").split("\n\n"):
        lines = [line.strip() for line in block.splitlines() if not line.lstrip().startswith("--")]
        if any(lines):
            command = " ".join(lines)
            if confirm:
                command += f'; print("CF_DEF {token} {len(blocks) + 1}")'
            blocks.append(command)
    blocks.append(f'CrucibleFarm_Start("{medal}","{token}",{rate})')
    if any(len(command) > 475 for command in blocks):
        raise FarmError("A SCAR command exceeds the tested console input size.")
    return blocks


def probe_command(medal, token, tick, mission="Lost Desert"):
    """Check the match and input path without installing a rule or changing state."""
    if mission not in MISSIONS:
        raise ValueError("Unsupported Crucible mission.")
    if (medal not in MEDALS or not re.fullmatch("[a-f0-9]{12}", token)
            or type(tick) is not int or not 0 <= tick <= 0xFFFFFFFF):
        raise ValueError("Invalid probe medal, run ID or game tick.")
    target = f"SOBJ_{medal.upper()}_I"
    return (
        f'print("CF_PROBE {token} "..tostring(Misc_IsDevMode() and is_rogue_unpaused '
        'and Game_HasMatchTypeFlag(MTF_ROGUE_CUSTOM) and not IS_MPMATCH and not IS_COOP '
        'and #(ROGUE_HUMAN_PLAYERS or {})==1 and not CrucibleFarmRun '
        f'and mission_name=="{mission}" '
        f'and states.game.second==0 and World_GetGameTicks()=={tick} and Rogue_Conq_Score==0 '
        'and eg_player_wonder and EGroup_CountSpawned(eg_player_wonder)==1 '
        f'and {target} and {target}.KPI=={MEDALS[medal]}))'
    )


def find_scar_log():
    logs = [
        log
        for root in documents_roots()
        for log in (root / "My Games" / "Age of Empires IV" / "LogFiles").glob("AoE4_*/scarlog*.txt")
        if log.is_file()
    ]
    if not logs:
        raise FarmError("Could not find an AoE IV SCAR log. Start a match or pass --log PATH.")
    return max(logs, key=lambda log: log.stat().st_mtime_ns)


@dataclass
class Match:
    number: int = 0
    difficulty: int = -1
    custom: bool = False
    solo: bool = False
    conqueror_disabled: bool = False
    mission: str | None = None
    boon_event: bool = False
    started: bool = False
    won: bool | None = None

    @property
    def supported(self):
        return self.custom and self.solo and self.conqueror_disabled and self.mission in MISSIONS


class ScarLog:
    def __init__(self, path, *, session_start_ns=0):
        self.path = path
        self.session_start_ns = session_start_ns
        self.file_id = None
        self.loading = False
        self.position = 0
        self.partial_line = b""
        self.match = Match()
        self.receipts = {}
        self.failed = False

    def update(self):
        with self.path.open("rb") as stream:
            info = os.fstat(stream.fileno())
            if info.st_mtime_ns < self.session_start_ns:
                raise FarmError("The SCAR log predates this game launch. Check -dev and the current session.")
            identity = info.st_dev, info.st_ino
            if self.file_id not in (None, identity) or info.st_size < self.position:
                raise FarmError("The SCAR log was replaced. Start the tool again for the current game.")
            self.file_id = identity
            stream.seek(self.position)
            data = self.partial_line + stream.read()
            self.position = stream.tell()
        lines = data.split(b"\n")
        self.partial_line = lines.pop()
        for line in lines:
            prefix = LOG_PREFIX.match(line.rstrip(b"\r"))
            if prefix:
                self.consume(prefix[1].decode("utf-8", errors="replace"))

    def consume(self, message):
        if message == "Registering module Rogue":
            self.loading = True
        elif difficulty := DIFFICULTY.fullmatch(message):
            self.loading = False
            self.match = Match(self.match.number + 1, int(difficulty[1]))
            self.receipts.clear()
            self.failed = False
        elif message in ("Custom - Enabled", "Custom - Disabled"):
            self.match.custom = message.endswith("Enabled")
        elif message in ("Coop - Disabled", "Coop - Enabled"):
            self.match.solo = message.endswith("Disabled")
        elif message in ("Conqueror - Disabled", "Conqueror - Enabled"):
            self.match.conqueror_disabled = message.endswith("Disabled")
        elif mission := MISSION_START.fullmatch(message):
            self.match.mission = mission[1]
        elif message.startswith("Rogue unpaused at "):
            self.match.boon_event = True
        elif message == "Main Objective Started":
            self.match.started = True
        elif message.startswith("Game_EndSP. Win: "):
            self.match.won = message.endswith("true")
        elif receipt := RECEIPT.fullmatch(message):
            kind, token, detail = receipt.groups()
            self.receipts[token, kind] = detail or "ok"
        elif "fatal scar" in message.lower() or "scar fatal" in message.lower():
            self.failed = True


class Farm:
    def __init__(self, desktop, log, medal, rate, report=print, *, wait_for_focus=False):
        self.desktop = desktop
        self.log = log
        self.medal = medal
        self.rate = rate
        self.report = report
        self.possibly_armed = False
        self.wait_for_focus = wait_for_focus
        self.away = False
        self.background_only = getattr(desktop, "background_only", False) is True
        self.blocked = None
        self.waited_for_input = False
        self.paused_seconds = 0.0
        self.awaiting_load = False
        if self.background_only and wait_for_focus:
            raise FarmError("Use just one input mode.")
        if self.background_only:
            desktop.on_resume = self.resume_background

    @property
    def monitor_only(self):
        return self.wait_for_focus or self.background_only

    def active_time(self):
        """Deadlines for input exclude time spent inspecting the game."""
        return time.monotonic() - self.paused_seconds

    def update_log(self):
        self.log.update()
        if self.log.failed:
            raise FarmError("The game reported a SCAR error. Check the console before continuing.")

    def resume_background(self, elapsed):
        self.waited_for_input = True
        self.paused_seconds += elapsed
        previous = replace(self.log.match)
        frozen = previous.boon_event and not previous.started and not self.log.loading
        debrief = previous.won is not None and not self.awaiting_load
        self.update_log()
        # Accept delayed replies and normal loads after Play Again. Reject
        # stale input at the first Boon or a different victory screen.
        if (frozen or debrief) and (self.log.loading or previous != self.log.match):
            raise FarmError("The match changed while input was paused. Check the game.")

    def poll(self, *, passive=False):
        if passive and self.background_only:
            self.desktop.check_session()
            reason = self.desktop.blocked_reason()
            if reason != self.blocked:
                self.blocked = reason
                self.report(f"{reason} Watching the game log only." if reason
                            else "Game window available again.")
        elif passive:
            self.desktop.check_session()
            away = not self.desktop.is_foreground()
            if away != self.away:
                self.away = away
                self.report("AoE IV is in the background. Watching the log only." if away
                            else "AoE IV is back in the foreground.")
        else:
            self.desktop.check()
        self.update_log()

    def wait_for(self, condition, seconds, failure, *, passive=False):
        deadline = self.active_time() + seconds
        while self.active_time() < deadline:
            self.poll(passive=passive)
            result = condition()
            if result:
                return result
            time.sleep(0.15)
        raise FarmError(failure() if callable(failure) else failure)

    def ready(self, previous_match):
        match = self.log.match
        if self.log.loading or match.number <= previous_match or not match.mission:
            return False
        if match.mission not in MISSIONS:
            supported = ", ".join(map(mission_label, MISSIONS))
            raise FarmError(f"Unsupported map {match.mission}. Choose one of {supported}.")
        if match.boon_event and self.desktop.visible("boon"):
            if not match.supported or match.won is not None or match.started:
                raise FarmError("Start at the first Boon in a solo Custom match.")
            if self.medal == "diamond" and match.difficulty != 7:
                raise FarmError("Diamond uses Absurd difficulty. Choose Absurd or select Gold or Bronze.")
            return match.number
        return False

    def replay(self, previous_match, token):
        self.desktop.click("replay")
        self.report("Clicked Play Again. Waiting for a new Crucible load.")
        return self.next_match(previous_match, replay_token=token)

    def next_match(self, previous_match, *, replay_token=None):
        loading_seen = False
        attempts = 0
        next_try = 0.0
        retry_at = None
        if self.background_only and replay_token is not None:
            retry_at = self.active_time() + REPLAY_RETRY_SECONDS
        victory = replace(self.log.match)

        def same_victory():
            # Called again at mouse-down. A delayed load can start while the
            # button is being sampled or while the user inspects the game.
            self.update_log()
            if self.log.loading or self.log.match.number != previous_match:
                return False
            if self.log.match != victory or self.finished_run() != replay_token:
                raise FarmError("The previous win changed. Stopping before retrying Play Again.")
            return True

        def loading():
            nonlocal loading_seen, attempts, next_try, retry_at
            if match_number := self.ready(previous_match):
                self.report(f"First Boon confirmed for the next run. Play attempts = {attempts}.")
                return match_number
            if self.log.match.number != previous_match:
                return False
            if not self.log.loading:
                if retry_at is not None and self.active_time() >= retry_at:
                    retry_at = None
                    if self.desktop.retry_replay(same_victory):
                        self.report("The same victory was still open. Retried Play Again once.")
                return False
            # Registering module Rogue starts a load. Difficulty starts a new
            # match and permanently closes this transition's click window.
            if not loading_seen:
                retry_at = None
                self.report("New Crucible load confirmed. Waiting for Play or the first Boon.")
                loading_seen = True
            if (attempts >= PLAY_ATTEMPTS or self.active_time() < next_try
                    or self.desktop.visible("replay")):
                return False
            if clicked := self.desktop.try_play():
                attempts += 1
                next_try = self.active_time() + PLAY_RETRY_SECONDS
                self.report(f"Clicked Play at {clicked} on the 3072x1728 grid, attempt {attempts}/{PLAY_ATTEMPTS}.")
            return False

        def timeout():
            if self.log.match.number > previous_match:
                reason = "The next match initialized but its first Boon was not confirmed."
            elif not loading_seen:
                reason = ("No new Crucible load was logged after Play Again. "
                          "If the victory is still visible, use menu 2 for the remaining wins.")
            elif not attempts:
                reason = "Loading began but no stable Play button was detected."
            else:
                reason = f"Play received {attempts} click attempts without a new match."
            return f"The next run did not reach the first Boon. {reason}"

        self.awaiting_load = True
        try:
            return self.wait_for(loading, 120, timeout)
        finally:
            self.awaiting_load = False

    def open_verified_console(self, token, *, recover=False):
        self.desktop.open_console()
        self.desktop.command(f'print("CF_PING {token} "..World_GetGameTicks())')
        tick = self.wait_for(
            lambda: self.log.receipts.get((token, "PING")), 5,
            "The game did not acknowledge the SCAR console input.",
        )
        # The initial Boon freezes ticks even when Game_IsPaused() is false.
        if not re.fullmatch(r"[0-9]{1,10}", tick):
            raise FarmError("SCAR did not report a valid game tick. No run was armed.")
        if recover:
            self.cancel_interrupted_setup(int(tick))
        probe = probe_command(self.medal, token, int(tick), self.log.match.mission)
        if len(probe) > 475:
            raise FarmError("The probe exceeds the console input size.")
        self.desktop.command(probe)
        result = self.wait_for(
            lambda: self.log.receipts.get((token, "PROBE")), 5,
            "SCAR did not confirm the longer test command. No run was armed.",
        )
        if result != "true":
            self.desktop.close_console()
            raise FarmError("SCAR could not verify the frozen first Boon, solo match, Wonder or medal. No run was armed.")

    def cancel_interrupted_setup(self, tick):
        # A failed close check can leave our rule installed at the frozen Boon.
        # Only clean up a matching, unfinished token from this match's receipts.
        pending = [key for key, event in self.log.receipts if event == "ARM"
                   and (key, "STOP") not in self.log.receipts and (key, "FINISH") not in self.log.receipts]
        if not pending:
            return
        match = self.log.match
        if (len(pending) != 1 or not re.fullmatch("[a-f0-9]{12}", pending[0])
                or not match.supported or match.started or self.log.loading):
            raise FarmError("Cannot verify the interrupted SCAR setup.")
        old = pending[0]
        self.desktop.command(
            f'if CrucibleFarmRun and CrucibleFarmRun.token=="{old}" and not IS_MPMATCH and not IS_COOP '
            f'and Game_HasMatchTypeFlag(MTF_ROGUE_CUSTOM) and mission_name=="{match.mission}" '
            f'and states.game.second==0 and World_GetGameTicks()=={tick} and Rogue_Conq_Score==0 '
            'then CrucibleFarm_Stop() end'
        )
        self.wait_for(lambda: (old, "STOP") in self.log.receipts, 5, "Interrupted SCAR setup did not stop.")
        self.report("Cleared the interrupted setup at the frozen first Boon.")

    def probe(self):
        match_number = self.ready(0)
        if not match_number:
            raise FarmError("The first Boon must be visible before testing SCAR.")
        self.open_verified_console(uuid4().hex[:12])
        self.desktop.close_console()
        self.wait_for(lambda: self.ready(0) == match_number, 5,
                      "The first Boon did not return after closing SCAR.")

    def wait_for_armed_boon(self, token, match_number):
        """Wait for a delayed redraw without sending another shortcut or click."""
        start = next_read = self.active_time()
        reported = False

        def returned():
            nonlocal next_read, reported
            match = self.log.match
            if self.log.loading or match.number != match_number or not match.supported:
                raise FarmError("The match changed after SCAR closed. No Choose Later click sent.")
            if (token, "STOP") in self.log.receipts or (token, "FINISH") in self.log.receipts:
                self.possibly_armed = False
                raise FarmError("The rule ended before the Boon check. No Choose Later click sent.")
            if (match.started or match.won is not None or not match.boon_event
                    or self.log.receipts.get((token, "ARM")) != str(MEDALS[self.medal])):
                raise FarmError("The frozen Boon or its active rule changed. No Choose Later click sent.")
            now = self.active_time()
            if now < next_read:
                return False
            if self.ready(0) == match_number:
                if reported:
                    self.report("Choose Later is visible again on the same match.")
                return True
            if not reported and now - start >= 5:
                self.report("SCAR closed. Waiting for Choose Later to reappear. No input sent while waiting.")
                reported = True
            # Keep F12 and the log responsive while limiting full-window captures.
            next_read = now + 0.45
            return False

        self.wait_for(returned, 15, "Choose Later was not recognized within 15 seconds of closing SCAR. "
                      "No click sent. If the first Boon is still paused, leave it open and use option 3.")

    def arm(self, token):
        match_number = self.log.match.number
        commands = scar_commands(self.medal, token, self.rate, confirm=True)
        self.open_verified_console(token, recover=True)
        for index, command in enumerate(commands[:-1], 1):
            self.desktop.command(command)
            self.wait_for(
                lambda: self.log.receipts.get((token, "DEF")) == str(index), 5,
                f"SCAR did not confirm setup command {index}. No run was armed.",
            )
        if self.log.loading or self.log.match.number != match_number or self.log.match.started:
            raise FarmError("The match changed during SCAR setup. No run was armed.")
        self.possibly_armed = True
        self.desktop.command(commands[-1])

        def armed():
            if reason := self.log.receipts.get((token, "REJECT")):
                self.possibly_armed = False
                raise FarmError(f"SCAR rejected this run ({reason}).")
            return self.log.receipts.get((token, "ARM"))

        target = self.wait_for(armed, 5, "SCAR did not arm the run.")
        if target != str(MEDALS[self.medal]):
            raise FarmError("SCAR reported an unexpected medal target.")
        self.desktop.close_console()
        self.wait_for_armed_boon(token, match_number)
        self.desktop.click("boon")
        self.wait_for(lambda: self.log.match.started, 15, "Choose Later did not start the match.",
                      passive=self.monitor_only)
        if self.wait_for_focus and not self.away:
            self.report("Match started. You can switch away now. Return to AoE IV for the next replay.")
        else:
            self.report("Match started. Waiting for the result.")

    def result(self, token, match_number):
        match = self.log.match
        if self.log.loading or match.number != match_number:
            raise FarmError("The active match changed during a run.")
        if (token, "STOP") in self.log.receipts:
            self.possibly_armed = False
            raise FarmError("SCAR stopped the run and restored the simulation settings.")
        finish = self.log.receipts.get((token, "FINISH"))
        if finish:
            # The SCAR rule removes itself before printing CF_FINISH. The
            # separate win event can arrive many seconds later.
            self.possibly_armed = False
        if match.won is None:
            return False
        self.possibly_armed = False
        if not match.won or not finish:
            raise FarmError("The match ended before a confirmed farming finish.")
        if not re.fullmatch(r"\d+ \d+", finish):
            raise FarmError("SCAR reported an invalid finish record.")
        score, sides = map(int, finish.split())
        if not MEDALS[self.medal] <= score < 19500 or not 0 <= sides <= 2:
            raise FarmError("SCAR reported an unexpected finish score or side objective count.")
        return score, sides

    def wait_debrief(self, token, match_number, mission, *, last):
        """A final logged win needs no further input if the user is elsewhere."""
        deadline = self.active_time() + 20
        resume_at = None
        while True:
            self.poll(passive=self.monitor_only)
            match = self.log.match
            if (not self.result(token, match_number) or not match.supported or match.mission != mission
                    or self.log.receipts.get((token, "ARM")) != str(MEDALS[self.medal])):
                raise FarmError("The completed run changed before the debrief. Stopping before replay.")
            now = self.active_time()
            if self.blocked or (self.wait_for_focus and (self.away or not self.desktop.debrief_uncovered())):
                self.waited_for_input = True
                if last:
                    return False
                if resume_at is None:
                    if self.background_only:
                        self.report("Win logged. Waiting for the game window and a free cursor. Hold F12 to stop.")
                    else:
                        self.report("Win logged. Waiting for AoE IV. Uncover the debrief to resume, or hold F12 to stop.")
                # Allow time for Alt+Tab to finish before sampling buttons again.
                resume_at = now + 1.5
                deadline = resume_at + 20
            elif resume_at is None or now >= resume_at:
                if now >= deadline:
                    raise FarmError("The victory debrief was not detected.")
                if self.desktop.visible("replay"):
                    return True
            time.sleep(0.15)

    def finished_run(self):
        """Identify one completed run in the attached session before a recovery replay."""
        match = self.log.match
        tokens = [token for token, kind in self.log.receipts if kind == "FINISH"]
        if (not match.supported or not match.started or not match.won or len(tokens) != 1
                or not re.fullmatch("[a-f0-9]{12}", tokens[0])):
            raise FarmError("Resume requires a completed solo Custom farming run.")
        token = tokens[0]
        if (self.log.receipts.get((token, "ARM")) != str(MEDALS[self.medal])
                or self.log.receipts.get((token, "PROBE")) != "true"
                or not self.result(token, match.number)):
            raise FarmError("No confirmed win for the selected medal. Check --medal.")
        return token

    def run(self, runs, *, from_debrief=False):
        """Return total seconds spent in matches and in replay transitions."""
        if from_debrief:
            self.poll()
            previous = self.log.match
            token = self.finished_run()
            self.wait_debrief(token, previous.number, previous.mission, last=False)
            self.report(f"Resuming at the {mission_label(previous.mission)} debrief. The previous win is excluded.")
            resumed = time.monotonic()
            self.replay(previous.number, token)
            if self.log.match.mission != previous.mission:
                raise FarmError("The map changed during replay. Stopping before opening SCAR.")
            self.report(f"Recovery replay took {time.monotonic() - resumed:.1f}s before the new batch.")
        match_number = self.wait_for(
            lambda: self.ready(0), 20, "The first Boon was not detected in a supported solo Custom match.",
        )
        mission = self.log.match.mission
        self.report(f"Solo Custom on {mission_label(mission)}, simulation rate {self.rate}.")
        game_seconds = replay_seconds = 0.0
        for number in range(1, runs + 1):
            if self.log.match.mission != mission:
                raise FarmError("The map changed during replay. Stopping before opening SCAR.")
            started = time.monotonic()
            token = uuid4().hex[:12]
            self.report(f"Run {number}/{runs} aiming for {self.medal.title()} I on {mission_label(mission)}.")
            self.arm(token)
            score, sides = self.wait_for(
                lambda: self.result(token, match_number), 240,
                "The match did not produce a confirmed result. Check the game screen.",
                passive=self.monitor_only,
            )
            visible = self.wait_debrief(token, match_number, mission, last=number == runs)
            finished = time.monotonic()
            elapsed = finished - started
            game_seconds += elapsed
            endpoint = "the debrief" if visible else "the logged win (debrief not checked)"
            self.report(f"Run {number}/{runs} won at {score:,} trigger score with {sides} side objectives "
                        f"in {elapsed:.1f}s from the Boon to {endpoint}.")
            if number < runs:
                try:
                    match_number = self.replay(match_number, token)
                except (FarmError, OSError, ValueError, KeyboardInterrupt):
                    self.report(f"Replay stopped after {number} of {runs} wins. "
                                f"You still need {runs - number} more.")
                    raise
                replay_seconds += time.monotonic() - finished
        return game_seconds, replay_seconds
