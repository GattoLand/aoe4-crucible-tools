"""Window-only controls for a verified AoE IV dev client, focused or covered.

The adapter deliberately does not inherit the foreground input implementation.
It does not activate windows, synthesize system input or read the desktop.
"""

import ctypes as ct
from ctypes import wintypes as w
from contextlib import contextmanager
import re
import struct
import time
import zlib

from src import console_ui as ui
from src.discovery import documents_roots
from src.farm import FarmError
from src.farm_windows import (
    BOON_LEFT, BOON_SAMPLE, CONSOLE_SAMPLE, GAME_TITLE, REPLAY_SAMPLE, RESULT_EXIT_PIXELS, STABLE_SAMPLE,
    WindowsGame, bind, boon_target, find_button, find_play_button, looks_like_button, overlay_change, rgb,
)

WM_KEYDOWN, WM_KEYUP, WM_CHAR = 0x100, 0x101, 0x102
WM_SYSKEYDOWN, WM_SYSKEYUP = 0x104, 0x105
WM_MOUSEMOVE, WM_LBUTTONDOWN, WM_LBUTTONUP = 0x200, 0x201, 0x202


def mouse_lock_setting(roots=None):
    """Read only the saved mouseclamp preference. Never load or evaluate Lua."""
    config = [root / "My Games" / "Age of Empires IV" / "configuration_system.lua"
              for root in (documents_roots() if roots is None else roots)]
    try:
        current = max((p for p in config if p.is_file()), key=lambda p: p.stat().st_mtime_ns,
                      default=None)
        if current:
            match = re.search(r'setting\s*=\s*"mouseclamp"\s*,\s*variantBool\s*=\s*(true|false)\b',
                              current.read_text(encoding="utf-8", errors="replace"))
            if match:
                return match[1] == "true"
    except OSError:
        pass
    return None


def game_confinement(clip, desktop, client):
    """An ordinary full desktop clip is never evidence of a game lock."""
    if clip == desktop:
        return False
    x, y, right, bottom = client
    return (clip[0] >= x - 2 and clip[1] >= y - 2
            and clip[2] <= right + 2 and clip[3] <= bottom + 2)


def png_chunk(kind, data):
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))


def shortcut_events():
    """Hold Shift across the whole shortcut. Bare Alt can grab the pointer."""
    keys = [(0x10, 0x2A), (0x12, 0x38), (0xC0, 0x29)]
    for up, sequence in ((False, keys), (True, reversed(keys))):
        for vk, scan in sequence:
            alt = vk != 0x10 and not (up and vk == 0x12)
            if vk == 0x10:
                code = WM_KEYUP if up else WM_KEYDOWN
            else:
                code = WM_SYSKEYUP if up else WM_SYSKEYDOWN
            bits = 1 | (scan << 16) | (int(alt) << 29) | (int(up) * 0xC0000000)
            yield code, vk, bits


class BackgroundGame:
    background_only = True
    pause_when_viewing = False
    last_view = None
    lock_saved = None
    clip_size = None
    on_resume = None
    pause_count = 0
    console_checked = 0
    closed_sample = None

    def __init__(self):
        self.session = WindowsGame()
        user = ct.WinDLL("user32", use_last_error=True)
        gdi = ct.WinDLL("gdi32", use_last_error=True)
        self.find_window = bind(user, "FindWindowW", w.HWND, w.LPCWSTR, w.LPCWSTR)
        self.clip = bind(user, "GetClipCursor", w.BOOL, ct.POINTER(w.RECT))
        self.metric = bind(user, "GetSystemMetrics", ct.c_int, ct.c_int)
        self.print_window = bind(user, "PrintWindow", w.BOOL, w.HWND, w.HDC, w.UINT)
        self.post = bind(user, "PostMessageW", w.BOOL, w.HWND, w.UINT, w.WPARAM, w.LPARAM)
        self.console_confirmed = False
        self.report = ui.note
        self.memory_dc = bind(gdi, "CreateCompatibleDC", w.HDC, w.HDC)
        self.bitmap = bind(gdi, "CreateCompatibleBitmap", w.HBITMAP, w.HDC, ct.c_int, ct.c_int)
        self.select = bind(gdi, "SelectObject", w.HGDIOBJ, w.HDC, w.HGDIOBJ)
        self.free_object = bind(gdi, "DeleteObject", w.BOOL, w.HGDIOBJ)
        self.free_dc = bind(gdi, "DeleteDC", w.BOOL, w.HDC)

    def __enter__(self):
        self.session.__enter__()
        return self

    def __exit__(self, *exc):
        self.session.__exit__(*exc)

    def attach(self):
        win = self.session
        handle = self.find_window(None, GAME_TITLE)
        pid = win.game_process(handle) if handle else None
        if not pid:
            raise FarmError("Could not identify the AoE IV -dev window.")
        win.window, win.pid = handle, pid
        self.session_start_ns = win.session_start_ns
        setting = self.lock_saved = mouse_lock_setting()
        ui.field("Lock Mouse to Window", {True: "On", False: "Off", None: "Unknown"}[setting])
        if setting:
            ui.note("Turn off Lock Mouse to Window in AoE IV to keep the pointer free.", warning=True)
        ui.field("Pointer", "Confined to game" if self.cursor_confined() else "Free")
        self.check()

    def cursor_confined(self):
        rect = w.RECT()
        if not self.clip(ct.byref(rect)):
            raise FarmError("Could not verify the current cursor boundary.")
        clip = rect.left, rect.top, rect.right, rect.bottom
        self.clip_size = f"{rect.right - rect.left}x{rect.bottom - rect.top}"
        x, y, width, height = (self.metric(i) for i in (76, 77, 78, 79))
        desktop = x, y, x + width, y + height
        if clip == desktop:
            return False
        origin = w.POINT()
        if (not self.session.client(self.session.window, ct.byref(rect))
                or not self.session.to_screen(self.session.window, ct.byref(origin))):
            raise FarmError("Could not verify the game boundary.")
        client = origin.x, origin.y, origin.x + rect.right, origin.y + rect.bottom
        return game_confinement(clip, desktop, client)

    def check_session(self):
        self.session.check_session()

    def view_state(self):
        """Focus changes invalidate samples, but the target is always the same HWND."""
        if self.session.minimized(self.session.window):
            return "minimized", "AoE IV is minimized. Restore the game window."
        active = self.session.foreground()
        if not active:
            return "none", ("Windows has no active window. Select another app."
                            if self.pause_when_viewing else None)
        if active == self.session.window:
            return "game", ("AoE IV is in front. Switch away to resume."
                            if self.pause_when_viewing else None)
        return "other", None

    def blocked_reason(self, *, release=False):
        _, reason = self.view_state()
        if reason:
            return reason
        if not release and self.cursor_confined():
            return self.clip_message()
        return None

    def clip_message(self):
        note = {True: "Turn off Lock Mouse to Window in AoE IV.",
                False: "Lock Mouse to Window is already OFF.",
                None: "The saved mouse lock preference is unknown."}
        return (f"Windows reports a confined pointer ({self.clip_size or 'unknown size'}) "
                f"inside the game window. {note[self.lock_saved]}")

    def check(self, *, release=False):
        if release:
            # Pair a press even on F12. Never redirect a release to another window.
            self.session.verify_window()
        else:
            self.check_session()
        view, reason = self.view_state()
        if release and not reason:
            return
        while reason or (self.last_view is not None and view != self.last_view):
            start = time.monotonic()
            announced = None
            # Give Alt+Tab time to settle. By default any stable view works,
            # including the game itself and a desktop with no active window.
            stable = 0
            while stable < 4:
                if reason:
                    if self.on_resume is None:
                        raise FarmError(reason)
                    if announced != reason:
                        self.report(f"Input paused. {reason} Hold F12 to stop.")
                        announced = reason
                time.sleep(0.1)
                self.check_session()
                previous = view
                view, reason = self.view_state()
                stable = 0 if reason else (stable + 1 if view == previous else 1)
            self.last_view = view
            self.pause_count += 1
            if self.on_resume is not None:
                self.on_resume(time.monotonic() - start)
            if announced:
                self.report("Game window available again. Resuming.")
            self.check_session()
            view, reason = self.view_state()
        self.last_view = view
        if not release and self.cursor_confined():
            raise FarmError(self.clip_message())

    def bounds(self):
        self.check()
        rect = w.RECT()
        if not self.session.client(self.session.window, ct.byref(rect)):
            raise FarmError("Could not read the background client's dimensions.")
        if rect.bottom < 720 or abs(rect.right / rect.bottom - 16/9) > 0.02:
            raise FarmError("Background detection requires a 16:9 client at least 1280x720.")
        return 0, 0, rect.right, rect.bottom

    @contextmanager
    def frame(self):
        bounds = self.bounds()
        win = self.session
        dc = win.get_dc(win.window)
        if not dc:
            raise FarmError("The game window has no device context.")
        buffer = bitmap = previous = None
        try:
            buffer = self.memory_dc(dc)
            bitmap = self.bitmap(dc, bounds[2], bounds[3])
            if not buffer or not bitmap:
                raise FarmError("Could not create a game-only capture buffer.")
            previous = self.select(buffer, bitmap)
            while True:
                count = self.pause_count
                if not previous or not self.print_window(win.window, buffer, 3):
                    raise FarmError("Windows could not render the background game client.")
                self.check()
                if count == self.pause_count:
                    break
                if self.bounds() != bounds:
                    raise FarmError("The game was resized during capture. Check the game window.")
            yield buffer, bounds
        finally:
            if previous:
                self.select(buffer, previous)
            if bitmap:
                self.free_object(bitmap)
            if buffer:
                self.free_dc(buffer)
            win.release_dc(win.window, dc)

    def sample(self, points):
        with self.frame() as (buffer, bounds):
            pixels = [self.session.pixel(buffer, *self.session.position(p, bounds)) for p in points]
        if 0xFFFFFFFF in pixels:
            raise FarmError("Invalid background client pixel.")
        return pixels

    def save_receipt(self, path):
        """Save only the game's reward table, never a desktop frame."""
        with self.frame() as (buffer, bounds):
            def pixel(x, y):
                result = self.session.pixel(buffer, x, y)
                if result == 0xFFFFFFFF:
                    raise FarmError("Could not read the reward table.")
                return result

            for points in (REPLAY_SAMPLE, RESULT_EXIT_PIXELS):
                if not looks_like_button([pixel(*self.session.position(p, bounds)) for p in points]):
                    raise FarmError("The victory screen is not visible. No receipt saved.")
            left, top = self.session.position((1070, 216), bounds)
            right, bottom = self.session.position((2040, 662), bounds)
            rows = bytearray()
            for y in range(top, bottom):
                self.check()
                rows.append(0)
                for x in range(left, right):
                    rows.extend(rgb(pixel(x, y)))
        header = struct.pack(">IIBBBBB", right - left, bottom - top, 8, 2, 0, 0, 0)
        data = (b"\x89PNG\r\n\x1a\n" + png_chunk(b"IHDR", header)
                + png_chunk(b"IDAT", zlib.compress(rows)) + png_chunk(b"IEND", b""))
        with path.open("xb") as output:
            output.write(data)

    def visible(self, button):
        return find_button(self.sample, button) is not None

    def check_capture(self, *, boon=False):
        points = CONSOLE_SAMPLE + STABLE_SAMPLE + BOON_SAMPLE
        first = self.sample(points)
        target = boon_target(first[-len(BOON_SAMPLE):]) if boon else None
        if boon and not target:
            raise FarmError("The first Boon is missing. No SCAR shortcut sent.")
        # The Boon freezes the simulation, but the chest still animates.
        # A cached image of a real button is insufficient to authorize input.
        for delay in (0.35, 0.50, 0.75):
            time.sleep(delay)
            second = self.sample(points)
            if len(set(second)) < 6:
                raise FarmError("The background game image is blank or unavailable. No input sent.")
            if boon and boon_target(second[-len(BOON_SAMPLE):]) != target:
                raise FarmError("Choose Later changed during the screen check. No SCAR shortcut sent.")
            changed = sum(a != b for a, b in zip(first, second))
            if changed or not boon:
                break
        self.report(f"Background capture: {len(set(second))} colors in {len(points)} samples, "
                    f"{changed} changed.")
        if boon:
            if not changed:
                raise FarmError("The Boon image is not updating. No SCAR shortcut sent. "
                                "Check that the game is responsive before trying again.")
            location = "on the left beside Reroll" if target == BOON_LEFT else "in the center"
            self.report(f"Choose Later detected {location}.")
        return second[:-len(BOON_SAMPLE)]

    def send(self, message, value, detail, *, verify=None):
        # If the game confines the pointer on mouse-down, still complete the
        # release to that same game window. No further presses are allowed.
        release = message in (WM_LBUTTONUP, WM_KEYUP, WM_SYSKEYUP)
        self.check(release=release)
        while message in (WM_CHAR, WM_KEYDOWN, WM_SYSKEYDOWN) and self.console_checked != self.pause_count:
            count = self.pause_count
            if self.console_confirmed:
                if self.closed_sample is None or not self.observe_overlay(self.closed_sample, 1):
                    raise FarmError("SCAR was no longer visible after the pause. No further text sent.")
            elif not self.visible("boon"):
                raise FarmError("The first Boon disappeared during the pause. Stopping the SCAR shortcut.")
            self.console_checked = count
            self.check()
        if verify:
            # A switch can also happen between sampling a button and mouse-down.
            while True:
                count = self.pause_count
                if not verify():
                    return False
                self.check()
                if count == self.pause_count:
                    break
        if not self.post(self.session.window, message, value, detail):
            raise FarmError(f"Windows declined game-window message {message:#x}.")
        return True

    def post_shortcut(self):
        events = list(shortcut_events())
        count = len(events) // 2
        pressed = []
        try:
            for event, release in zip(events[:count], reversed(events[count:])):
                self.send(*event)
                pressed.append(release)
                time.sleep(0.06)
                if self.cursor_confined():
                    key = {0x12: "Alt", 0x10: "Shift", 0xC0: "grave"}[event[1]]
                    self.report(f"During SCAR shortcut after {key}. {self.clip_message()}")
        finally:
            for release in reversed(pressed):
                self.send(*release)
                time.sleep(0.06)
            if pressed and len(pressed) < count:
                self.report(f"Released {len(pressed)} shortcut key(s). Pointer confined now: "
                            f"{self.cursor_confined()}.")

    def observe_overlay(self, before, direction):
        # The frozen Boon can still animate. Retry only the observation.
        # Require two consecutive matches without ever toggling twice.
        consecutive = 0
        for attempt in range(8):
            time.sleep(0.55 if attempt == 0 else 0.25)
            after = self.sample(CONSOLE_SAMPLE + STABLE_SAMPLE)
            change = overlay_change(before, after)
            if change and change != direction:
                raise FarmError("SCAR changed in the wrong direction. No further input sent.")
            consecutive = consecutive + 1 if change == direction else 0
            if consecutive == 2:
                return True
        return False

    def toggle(self, direction, *, before=None):
        if before is None:
            before = self.sample(CONSOLE_SAMPLE + STABLE_SAMPLE)
        self.post_shortcut()
        if not self.observe_overlay(before, direction):
            return False
        if direction > 0:
            self.closed_sample = before
            self.console_checked = self.pause_count
        self.report("Background SCAR opened." if direction > 0 else "Background SCAR closed.")
        return True

    def open_console(self):
        if self.console_confirmed:
            raise FarmError("Background SCAR requires a new first Boon with the console closed.")
        before = self.check_capture(boon=True)
        self.console_checked = self.pause_count
        if not self.toggle(1, before=before):
            raise FarmError("Could not confirm SCAR opened. No text or clicks sent. "
                            "Check the game and console before retrying.")
        self.console_confirmed = True

    def command(self, text):
        if not self.console_confirmed or not text.isascii() or not text.isprintable() or len(text) > 475:
            raise FarmError("Cannot send a command without a confirmed SCAR console and a short ASCII line.")
        for index, char in enumerate(text, 1):
            self.send(WM_CHAR, ord(char), 1)
            if index % 32 == 0:
                time.sleep(0.05)
        time.sleep(0.1)
        self.send(WM_KEYDOWN, 0x0D, 0x001C0001)
        time.sleep(0.06)
        self.send(WM_KEYUP, 0x0D, 0xC01C0001)

    def close_console(self):
        if not self.console_confirmed or not self.toggle(-1):
            raise FarmError("Background SCAR closure was not confirmed. Stopping before any clicks.")
        self.console_confirmed = False

    def post_click(self, center, verify, label):
        if self.console_confirmed:
            raise FarmError("Refusing a button click while SCAR is open.")
        bounds = self.bounds()
        x, y = self.session.position(center, bounds)
        if not (0 <= x < min(32768, bounds[2]) and 0 <= y < min(32768, bounds[3])):
            raise FarmError("Button is outside the game client.")
        point = x | (y << 16)
        self.send(WM_MOUSEMOVE, 0, point)
        time.sleep(0.18)
        if not self.send(WM_LBUTTONDOWN, 1, point, verify=lambda: verify() and self.bounds() == bounds):
            return False
        time.sleep(0.10)
        self.send(WM_LBUTTONUP, 0, point)
        self.report(f"Posted {label} to the background game at client ({x}, {y}).")
        return True

    def click(self, button):
        center = find_button(self.sample, button)
        if center is None:
            raise FarmError(f"The background {button} button disappeared.")
        time.sleep(0.25)
        label = {"boon": "Choose Later", "replay": "Play Again"}[button]
        if not self.post_click(center, lambda: find_button(self.sample, button) == center, label):
            raise FarmError(f"The background {label} button changed. No click sent.")

    def retry_replay(self, same_victory):
        """Repeat Play Again only on the original, still-visible result."""
        center = find_button(self.sample, "replay")
        if center is None:
            return False
        time.sleep(0.35)

        def stable():
            # The detector requires both Play Again and Exit. Re-read the
            # session log after the last capture, including after a focus wait.
            return find_button(self.sample, "replay") == center and same_victory()

        return stable() and self.post_click(center, stable, "Play Again")

    def try_play(self):
        center = find_play_button(self.sample)
        if center is None:
            return None
        time.sleep(0.45)

        def stable():
            current = find_play_button(self.sample)
            return current and abs(current[1] - center[1]) <= 8 and not self.visible("replay")

        return center if stable() and self.post_click(center, stable, "Play") else None
