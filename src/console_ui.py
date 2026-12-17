"""Small, dependency-free terminal layout shared by the menu and runner."""

import atexit
import os
import shutil
import sys
import textwrap


def _enable_vt():
    if not sys.stdout.isatty() or os.environ.get("TERM") == "dumb":
        return False
    if os.name != "nt":
        return True
    # Some Windows consoles start with ANSI processing disabled. Restore
    # their original output mode when this process exits.
    import ctypes
    import msvcrt
    kernel = ctypes.windll.kernel32
    handle = ctypes.c_void_p(msvcrt.get_osfhandle(sys.stdout.fileno()))
    mode = ctypes.c_ulong()
    if not kernel.GetConsoleMode(handle, ctypes.byref(mode)):
        return False
    if not mode.value & 4:
        if not kernel.SetConsoleMode(handle, mode.value | 4):
            return False
        atexit.register(kernel.SetConsoleMode, handle, mode.value)
    return True


VT = _enable_vt()
MARGIN = "  "


def width():
    return max(24, min(72, shutil.get_terminal_size().columns - len(MARGIN) - 1))


def unicode_output():
    return (sys.stdout.encoding or "").lower() in ("utf8", "utf-8")


def style(text, color="1;36"):
    if VT and sys.stdout.isatty() and "NO_COLOR" not in os.environ:
        return f"\033[{color}m{text}\033[0m"
    return text


def next_page():
    # Move between wizard pages only. Keep results and errors above the menu.
    if VT and sys.stdout.isatty() and sys.stdin.isatty():
        print("\033[2J\033[H", end="")


def heading(title, right=""):
    size = width()
    print()
    if right and len(title) + len(right) + 3 <= size:
        print(MARGIN + style(title) + right.rjust(size - len(title)))
    else:
        print(MARGIN + style(title))
        if right:
            print(MARGIN + right)
    print(MARGIN + style(("═" if unicode_output() else "=") * size))


def section(title, *, warning=False):
    line = "─" if unicode_output() else "-"
    rule = line * max(0, width() - len(title) - 2)
    print()
    print(MARGIN + style(title + "  " + rule, "1;33" if warning else "1;36"))


def note(text, *, warning=False):
    for line in textwrap.wrap(text, width() - 2):
        print("    " + (style(line, "1;33") if warning else line), flush=True)


def field(label, value):
    if len(str(value)) + 25 <= width():
        print(f"    {label:<23}{value}", flush=True)
    else:
        note(label)
        print(f"      {value}", flush=True)


def option(key, label, detail=""):
    prefix = f"    {style(key, '1;33')}   "
    if detail and width() >= 58:
        lines = textwrap.wrap(detail, width() - 21)
        print(prefix + f"{label:<15}" + lines[0])
        for line in lines[1:]:
            print(" " * 23 + line)
    else:
        print(prefix + textwrap.fill(label, width() - 6).replace("\n", "\n        "))
        if detail:
            for line in textwrap.wrap(detail, width() - 6):
                print("        " + line)


def prompt(text):
    return "\n" + MARGIN + style(text + " >", "1;33") + " "
