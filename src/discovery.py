"""Find Crucible files and the matching Steam account on Windows."""

import ctypes
import os
from pathlib import Path


APP_ID = "1466860"
STEAM_ID_BASE = 76561197960265728
SAVE_NAMES = {"rogue_mode", "rogue_mode.rlc"}


def registry_values(key, names):
    if os.name != "nt":
        return []
    import winreg

    values = []
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as handle:
            for name in names:
                try:
                    value, _ = winreg.QueryValueEx(handle, name)
                except FileNotFoundError:
                    continue
                values.append(os.path.expandvars(value))
    except FileNotFoundError:
        pass
    return values


def unique_paths(paths):
    return list(dict.fromkeys(path.resolve() for path in paths))


def documents_roots():
    roots = []
    if os.name == "nt":
        path = ctypes.create_unicode_buffer(32768)
        if ctypes.windll.shell32.SHGetFolderPathW(None, 5, None, 0, path) == 0:
            roots.append(Path(path.value))

    user_shell_folders = r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders"
    roots.extend(Path(path) for path in registry_values(user_shell_folders, ("Personal",)))
    roots.append(Path.home() / "Documents")
    for variable in ("OneDrive", "OneDriveConsumer", "OneDriveCommercial"):
        if value := os.environ.get(variable):
            roots.append(Path(value) / "Documents")
    # Include folder layouts such as "OneDrive - Organization".
    roots.extend(path / "Documents" for path in Path.home().glob("OneDrive*") if path.is_dir())
    return unique_paths(roots)


def steam_roots(explicit=None):
    if explicit is not None:
        return [explicit.resolve()]
    roots = [
        Path(path)
        for path in registry_values(r"Software\Valve\Steam", ("SteamPath", "InstallPath"))
    ]
    for variable in ("ProgramFiles(x86)", "ProgramFiles"):
        if value := os.environ.get(variable):
            roots.append(Path(value) / "Steam")
    return [path for path in unique_paths(roots) if (path / "userdata").is_dir()]


def profiles():
    found = []
    for root in documents_roots():
        users = root / "My Games" / "Age of Empires IV" / "Users"
        if users.is_dir():
            found.extend(path for path in users.iterdir() if path.is_dir())
    return sorted(unique_paths(found), key=str)


def select_profile(selection):
    if selection is not None and Path(selection).is_dir():
        return Path(selection).resolve()
    found = profiles()
    if selection is not None:
        found = [path for path in found if path.name == selection]
    if len(found) == 1:
        return found[0]
    if not found:
        raise ValueError("No matching profile. Use locate, --profile PATH, or --file PATH.")
    raise ValueError("Multiple profiles found. Use locate and select one with --profile PATH.")


def steam_app_dirs(profile, explicit_root=None):
    try:
        account = int(profile.name) - STEAM_ID_BASE
    except ValueError:
        return []
    if not 0 <= account < 2**32:
        return []
    paths = [root / "userdata" / str(account) / APP_ID for root in steam_roots(explicit_root)]
    return [path for path in paths if path.is_dir()]


def profile_files(profile, explicit_steam=None, *, context=False):
    """Map snapshot keys to absolute paths. Context adds nearby files for correlation."""
    result = {}
    for directory in ("datastore", "cloud"):
        folder = profile / directory
        for path in sorted(folder.rglob("*")):
            if path.is_file() and (context or path.name.casefold() in SAVE_NAMES):
                result[path.relative_to(profile).as_posix()] = path
    for index, app in enumerate(steam_app_dirs(profile, explicit_steam)):
        prefix = "steam" if index == 0 else f"steam-{index + 1}"
        for path in sorted((app / "remote").rglob("*")):
            if path.is_file() and path.name.casefold() in SAVE_NAMES:
                result[f"{prefix}/{path.relative_to(app).as_posix()}"] = path
        cache = app / "remotecache.vdf"
        if context and cache.is_file():
            result[f"{prefix}/{cache.name}"] = cache
    return result
