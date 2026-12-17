"""Foreground-only input and passive session checks for the Windows Crucible tool."""

import ctypes as ct
from ctypes import wintypes as w
from pathlib import PureWindowsPath
import time

from src.farm import FarmError


REFERENCE = (3072, 1728)
GAME_TITLE = "Age of Empires IV -dev"
REPLAY_CENTER = (390, 1575)
REPLAY_SAMPLE = ((236, 1553), (546, 1553), (237, 1593), (545, 1593))
# With a reroll available the two buttons are separated by a 28 px gap.
# Sample both fills, the gap and the outside margins on the 3072x1728 grid.
BOON_CENTER = (1536, 1340)
BOON_LEFT = (1428, 1340)
BOON_ROWS = (1306, 1318, 1326, 1358, 1368, 1376, 1384)
BOON_OFFSETS = (-240, -166, -76, -6, 0, 6, 76, 166, 240)
BOON_SAMPLE = tuple((BOON_CENTER[0] + dx, y) for y in BOON_ROWS for dx in BOON_OFFSETS)
# The left-aligned Play button sits below auto-sized text and
# the record panel. Sample its margins, away from the localized caption.
PLAY_ROWS = range(774, 1479, 16)
PLAY_SAMPLES = tuple((x, y) for y in PLAY_ROWS for x in (222, 505))
RESULT_EXIT_PIXELS = ((1080, 1553), (1372, 1553), (1080, 1594), (1372, 1594))
# The terrain behind Pick A Boon can be nearly black. The chest and the
# gold progress dots below it also change when the console toggles.
TERRAIN_SAMPLE = tuple((x, y) for y in (275, 520, 735) for x in (430, 980, 2110, 2690))
CHEST_SAMPLE = tuple((x, y) for y in (247, 281, 313) for x in (1480, 1510, 1562, 1592))
DOT_SAMPLE = tuple((x, 391) for x in (1383, 1444, 1505, 1567, 1628, 1690))
CONSOLE_SAMPLE = TERRAIN_SAMPLE + CHEST_SAMPLE + DOT_SAMPLE
STABLE_SAMPLE = ((680, 1060), (2020, 1060), (1060, 1510), (2160, 1510))


class MouseInput(ct.Structure):
    _fields_ = [("dx", w.LONG), ("dy", w.LONG), ("data", w.DWORD),
                ("flags", w.DWORD), ("time", w.DWORD), ("extra", ct.c_size_t)]


class KeyInput(ct.Structure):
    _fields_ = [("key", w.WORD), ("scan", w.WORD), ("flags", w.DWORD),
                ("time", w.DWORD), ("extra", ct.c_size_t)]


class InputData(ct.Union):
    _fields_ = [("mouse", MouseInput), ("key", KeyInput)]


class Input(ct.Structure):
    _fields_ = [("kind", w.DWORD), ("data", InputData)]


def bind(dll, name, output, *arguments):
    function = getattr(dll, name)
    function.restype = output
    function.argtypes = arguments
    return function


def rgb(pixel):
    return pixel & 255, (pixel >> 8) & 255, (pixel >> 16) & 255


def blue(pixel):
    red, green, value = rgb(pixel)
    return value >= 52 and green >= red + 12 and value >= green + 5


def gold(pixel):
    red, green, value = rgb(pixel)
    return red >= 135 and green >= 85 and red >= green + 12 and green >= value + 24


def looks_like_button(pixels, *, warm=False):
    color = gold if warm else blue
    return sum(color(pixel) for pixel in pixels) >= 3


def find_button(sample, button):
    """Return a verified reference point or None. Never target the reroll."""
    if button == "replay":
        pixels = sample(REPLAY_SAMPLE + RESULT_EXIT_PIXELS)
        if looks_like_button(pixels[:4]) and looks_like_button(pixels[4:]):
            return REPLAY_CENTER
        return None
    if button != "boon":
        raise ValueError(f"Unknown button {button!r}.")
    return boon_target(sample(BOON_SAMPLE))


def same_fill(a, b):
    """Compare pixels along one horizontal line of a button's vertical gradient."""
    return all(abs(c - d) <= 10 for c, d in zip(rgb(a), rgb(b)))


def boon_target(pixels):
    """Require the same layout above and below the localized text."""
    if len(pixels) != len(BOON_SAMPLE):
        return None
    width = len(BOON_OFFSETS)
    above, below = set(), set()
    for i, y in enumerate(BOON_ROWS):
        row = pixels[i * width:(i + 1) * width]
        outside_l, outer_l, left, *middle, right, outer_r, outside_r = row
        if not (blue(left) and blue(right)):
            continue
        if same_fill(outside_l, left) or same_fill(outside_r, right):
            continue
        # Blue map scenery can show through the gap. A single button has
        # continuous fill. A pair has two separate, possibly hovered fills.
        extends_left = same_fill(outer_l, left)
        extends_right = same_fill(outer_r, right)
        if extends_left != extends_right:
            continue
        targets = above if y < BOON_CENTER[1] else below
        if same_fill(left, right) and all(same_fill(p, left) and same_fill(p, right) for p in middle):
            targets.add(BOON_CENTER)
        elif extends_left and all(not same_fill(p, left) and not same_fill(p, right) for p in middle):
            targets.add(BOON_LEFT)
    if above == below and len(above) == 1:
        return next(iter(above))
    return None


def find_play_button(sample):
    """Find a single button-sized gold band on the loading page, in reference pixels."""
    pixels = sample(PLAY_SAMPLES)
    bands = []
    start = None
    for i in range(len(PLAY_ROWS)):
        both_gold = gold(pixels[2 * i]) and gold(pixels[2 * i + 1])
        if both_gold and start is None:
            start = i
        elif not both_gold and start is not None:
            # At 3072x1728 Play is about 90 px high. The loading bar is only 8 px.
            if start > 0 and 4 <= i - start <= 7:
                bands.append((PLAY_ROWS[start] + PLAY_ROWS[i - 1]) // 2)
            start = None
    if len(bands) != 1:
        return None
    y = bands[0]
    # Confirm the fill between the margins and rule out a wide gold background.
    inside = sample(tuple((x, y + dy) for dy in (-20, 20) for x in (260, 480)))
    outside = sample(((142, y), (620, y)))
    if not looks_like_button(inside, warm=True) or any(map(gold, outside)):
        return None
    return 374, y


def overlay_change(before, after):
    def average(pixel):
        return sum(rgb(pixel)) / 3

    if len(before) != len(CONSOLE_SAMPLE) + len(STABLE_SAMPLE) or len(after) != len(before):
        return 0
    differences = [average(b) - average(a) for a, b in zip(before, after)]
    top = differences[:len(CONSOLE_SAMPLE)]
    bottom = differences[len(CONSOLE_SAMPLE):]
    if sum(abs(delta) for delta in bottom) > 70:
        return 0
    # Chest highlights can animate even when the clock is frozen. Require
    # agreement from an independent part of the screen in every case.
    terrain_direction = 0
    for direction in (1, -1):
        changes = [-direction * diff for diff in top]
        terrain = changes[:len(TERRAIN_SAMPLE)]
        # Console text can invert individual samples on the left. Require
        # agreement in the right half as well, away from the log text.
        right = [v for v, (x, _) in zip(terrain, TERRAIN_SAMPLE) if x > REFERENCE[0] // 2]
        right_count = sum(v > 2 for v in right)
        count = sum(v > 2 for v in terrain)
        # On very dark maps the console brightens the terrain while dimming
        # the chest and progress dots. Check those markers in both directions
        # before falling back to terrain and animated highlights.
        if right_count >= 3 and count >= 6 and sum(v > 6 for v in changes) >= 5:
            terrain_direction = direction
        chest = changes[len(TERRAIN_SAMPLE):-len(DOT_SAMPLE)]
        dots = changes[-len(DOT_SAMPLE):]
        if not all(25 <= chest[i] <= 65 for i in (1, 2, 5, 6)):
            continue
        if right_count >= 3 and count >= 4:
            return direction
        if sum(20 <= v <= 65 for v in dots) >= 4 and not any(v < -6 for v in right):
            return direction
    return terrain_direction


class WindowsGame:
    def __init__(self):
        user = ct.WinDLL("user32", use_last_error=True)
        kernel = ct.WinDLL("kernel32", use_last_error=True)
        gdi = ct.WinDLL("gdi32", use_last_error=True)
        bind(user, "SetProcessDpiAwarenessContext", w.BOOL, ct.c_void_p)(ct.c_void_p(-4))
        self.foreground = bind(user, "GetForegroundWindow", w.HWND)
        self.minimized = bind(user, "IsIconic", w.BOOL, w.HWND)
        self.window_title = bind(user, "GetWindowTextW", ct.c_int, w.HWND, w.LPWSTR, ct.c_int)
        self.window_pid = bind(user, "GetWindowThreadProcessId", w.DWORD, w.HWND, ct.POINTER(w.DWORD))
        self.client = bind(user, "GetClientRect", w.BOOL, w.HWND, ct.POINTER(w.RECT))
        self.to_screen = bind(user, "ClientToScreen", w.BOOL, w.HWND, ct.POINTER(w.POINT))
        self.key_state = bind(user, "GetAsyncKeyState", ct.c_short, ct.c_int)
        self.send_input = bind(user, "SendInput", w.UINT, w.UINT, ct.POINTER(Input), ct.c_int)
        self.move_cursor = bind(user, "SetCursorPos", w.BOOL, ct.c_int, ct.c_int)
        self.get_dc = bind(user, "GetDC", w.HDC, w.HWND)
        self.release_dc = bind(user, "ReleaseDC", ct.c_int, w.HWND, w.HDC)
        self.pixel = bind(gdi, "GetPixel", w.DWORD, w.HDC, ct.c_int, ct.c_int)
        self.window_at = bind(user, "WindowFromPoint", w.HWND, w.POINT)
        self.root_window = bind(user, "GetAncestor", w.HWND, w.HWND, w.UINT)
        self.open_process = bind(kernel, "OpenProcess", w.HANDLE, w.DWORD, w.BOOL, w.DWORD)
        self.process_times = bind(kernel, "GetProcessTimes", w.BOOL, w.HANDLE,
                                  *([ct.POINTER(w.FILETIME)] * 4))
        self.close_handle = bind(kernel, "CloseHandle", w.BOOL, w.HANDLE)
        self.create_mutex = bind(kernel, "CreateMutexW", w.HANDLE, ct.c_void_p, w.BOOL, w.LPCWSTR)
        self.image_name = bind(kernel, "QueryFullProcessImageNameW", w.BOOL,
                               w.HANDLE, w.DWORD, w.LPWSTR, ct.POINTER(w.DWORD))
        self.window = None
        self.pid = None
        self.session_start_ns = None

    def __enter__(self):
        self.mutex = self.create_mutex(None, False, r"Local\AOE4CrucibleFarm")
        if not self.mutex:
            raise FarmError("Could not start the desktop controller.")
        if ct.get_last_error() == 183:
            self.close_handle(self.mutex)
            raise FarmError("Another Crucible farming tool is already running.")
        return self

    def __exit__(self, *_):
        self.close_handle(self.mutex)

    def game_process(self, hwnd):
        title = ct.create_unicode_buffer(256)
        self.window_title(hwnd, title, len(title))
        if title.value != GAME_TITLE:
            return None
        pid = w.DWORD()
        self.window_pid(hwnd, ct.byref(pid))
        handle = self.open_process(0x1000, False, pid.value)
        if not handle:
            return None
        try:
            name = ct.create_unicode_buffer(32768)
            size = w.DWORD(len(name))
            if self.image_name(handle, 0, name, ct.byref(size)):
                if PureWindowsPath(name.value).name.lower() == "reliccardinal.exe":
                    times = [w.FILETIME() for _ in range(4)]
                    if not self.process_times(handle, *(ct.byref(t) for t in times)):
                        raise FarmError("Could not verify the game's launch time.")
                    # Windows FILETIME measures 100 ns intervals since 1601.
                    ticks = (times[0].dwHighDateTime << 32) | times[0].dwLowDateTime
                    self.session_start_ns = (ticks - 116444736000000000) * 100
                    return pid.value
        finally:
            self.close_handle(handle)
        return None

    def attach(self):
        end = time.monotonic() + 60
        while time.monotonic() < end:
            self.check_stop()
            window = self.foreground()
            if window and (pid := self.game_process(window)):
                self.window, self.pid = window, pid
                self.bounds()
                return
            time.sleep(0.15)
        raise FarmError("Bring Age of Empires IV -dev to the foreground within 60 seconds.")

    def check_stop(self):
        if self.key_state(0x7B) & 0x8001:
            raise FarmError("Stopped with F12.")

    def is_foreground(self):
        return (self.window is not None and self.foreground() == self.window
                and not self.minimized(self.window))

    def check_session(self):
        """For log polling only. This never authorizes input or screen reads."""
        self.check_stop()
        self.verify_window()

    def verify_window(self):
        pid = w.DWORD()
        if not self.window or not self.window_pid(self.window, ct.byref(pid)) or pid.value != self.pid:
            raise FarmError("The game process changed. Farming stopped.")

    def check(self):
        if not self.is_foreground():
            raise FarmError("The game lost focus. Farming stopped.")
        self.check_session()

    def bounds(self):
        self.check()
        rect, origin = w.RECT(), w.POINT(0, 0)
        if not self.client(self.window, ct.byref(rect)) or not self.to_screen(self.window, ct.byref(origin)):
            raise FarmError("Could not read the game's window bounds.")
        width, height = rect.right, rect.bottom
        if height < 720 or abs(width / height - 16 / 9) > 0.02:
            raise FarmError("The automatic buttons use a 16:9 game window of at least 1280×720.")
        return origin.x, origin.y, width, height

    @staticmethod
    def position(point, bounds):
        x, y, width, height = bounds
        return x + round(point[0] * width / REFERENCE[0]), y + round(point[1] * height / REFERENCE[1])

    def sample(self, points):
        bounds = self.bounds()
        dc = self.get_dc(None)
        if not dc:
            raise FarmError("Could not sample the visible game window.")
        try:
            pixels = [self.pixel(dc, *self.position(point, bounds)) for point in points]
        finally:
            self.release_dc(None, dc)
        if 0xFFFFFFFF in pixels:
            raise FarmError("Windows could not read the game display.")
        return pixels

    def visible(self, button):
        return find_button(self.sample, button) is not None

    def debrief_uncovered(self):
        """Foreground ownership alone cannot rule out a window over the buttons."""
        bounds = self.bounds()
        for point in (REPLAY_CENTER, *REPLAY_SAMPLE, *RESULT_EXIT_PIXELS):
            x, y = self.position(point, bounds)
            if self.root_window(self.window_at(w.POINT(x, y)), 2) != self.window:
                return False
        return True

    def inject(self, *events):
        self.check()
        if not self.send_events(events):
            raise FarmError("Windows did not deliver all game inputs.")

    def send_events(self, events):
        entries = (Input * len(events))(*events)
        return self.send_input(len(entries), entries, ct.sizeof(Input)) == len(entries)

    def click(self, button):
        center = find_button(self.sample, button)
        if center is None:
            raise FarmError(f"The {button} button changed before the click.")
        time.sleep(0.25)
        if find_button(self.sample, button) != center:
            raise FarmError(f"The {button} button was not stable.")
        self.move_to_button(center)
        if button == "boon":
            time.sleep(0.10)
            if find_button(self.sample, button) != center:
                raise FarmError("The Choose Later layout changed. No click sent.")
        self.click_mouse()

    def try_play(self):
        """Return the clicked position or None while the loading screen changes."""
        center = find_play_button(self.sample)
        if center is None:
            return None
        time.sleep(0.45)
        current = find_play_button(self.sample)
        if current is None or abs(current[1] - center[1]) > 8 or self.visible("replay"):
            return None
        x, y = self.move_to_button(current)
        # Let the game process the hover before sending mouse-down.
        time.sleep(0.10)
        points = tuple((px, current[1] + dy) for dy in (-18, 18) for px in (222, 505))
        if not looks_like_button(self.sample(points), warm=True):
            return None
        if self.root_window(self.window_at(w.POINT(x, y)), 2) != self.window:
            raise FarmError("Another window covers Play.")
        self.click_mouse()
        return current

    def move_to_button(self, center):
        x, y = self.position(center, self.bounds())
        if self.root_window(self.window_at(w.POINT(x, y)), 2) != self.window:
            raise FarmError("Another window covers the game button.")
        if not self.move_cursor(x, y):
            raise FarmError("Windows could not position the mouse on the game button.")
        return x, y

    def click_mouse(self):
        self.inject(Input(0, InputData(mouse=MouseInput(flags=0x0002))),
                    Input(0, InputData(mouse=MouseInput(flags=0x0004))))

    @staticmethod
    def key(scan, flags):
        return Input(1, InputData(key=KeyInput(scan=scan, flags=flags)))

    def command(self, text):
        # Let the game drain its input queue, checking focus and F12 between chunks.
        for offset in range(0, len(text), 48):
            self.inject(*(self.key(ord(c), flags) for c in text[offset:offset + 48] for flags in (4, 6)))
            time.sleep(0.035)
        time.sleep(0.06)
        self.inject(self.key(0x1C, 8), self.key(0x1C, 10))
        time.sleep(0.10)

    def toggle_console(self):
        points = CONSOLE_SAMPLE + STABLE_SAMPLE
        before = self.sample(points)
        try:
            self.inject(self.key(0x38, 8), self.key(0x2A, 8))
            time.sleep(0.08)
            self.inject(self.key(0x29, 8))
            time.sleep(0.07)
        finally:
            # Release our keys even if the user stops the runner during the shortcut.
            self.send_events((self.key(0x29, 10), self.key(0x2A, 10), self.key(0x38, 10)))
        time.sleep(0.50)
        after = self.sample(points)
        change = overlay_change(before, after)
        if change == 0:
            deltas = [round((sum(rgb(b)) - sum(rgb(a))) / 3) for a, b in zip(before, after)]
            print("Console brightness changes (upper, lower)", deltas[:len(CONSOLE_SAMPLE)],
                  deltas[len(CONSOLE_SAMPLE):], flush=True)
        return change

    def open_console(self):
        change = self.toggle_console()
        if change == -1:
            # A previous failed probe may have left the console open.
            change = self.toggle_console()
        if change != 1:
            raise FarmError("Could not confirm SCAR opened. No text sent. Start with the console closed.")

    def close_console(self):
        if self.toggle_console() != -1:
            raise FarmError("Could not confirm SCAR closed. Check the first Boon before continuing.")
