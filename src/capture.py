"""Create stable, verified copies and recover them by manifest key."""

from datetime import datetime, timezone
from hashlib import sha256
import json
from os import fsync, replace
from pathlib import Path, PurePosixPath, PureWindowsPath
import re
from shutil import rmtree
from tempfile import NamedTemporaryFile
from uuid import uuid4


def utc_now():
    return datetime.now(timezone.utc)


def digest(data):
    return sha256(data).hexdigest()


def identity(info):
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns


def read_stable(path):
    before = path.stat()
    data = path.read_bytes()
    if len(data) != before.st_size or identity(before) != identity(path.stat()):
        raise ValueError(f"File changed while reading it. Wait for the save to settle: {path}")
    return data, before


def metadata(key, path, data, info):
    return {
        "key": key,
        "source": str(path.resolve()),
        "size": len(data),
        "mtime_ns": info.st_mtime_ns,
        "mtime_utc": datetime.fromtimestamp(info.st_mtime, timezone.utc).isoformat(),
        "sha256": digest(data),
        "signature_hex": data[:24].hex(" "),
    }


def capture_path(parent, label):
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,79}", label):
        raise ValueError("Use a label of up to 80 letters, digits, underscores, or hyphens.")
    if PureWindowsPath(label).is_reserved():
        raise ValueError(f"Reserved Windows label: {label}")
    return parent / label


def payload_path(capture, key):
    parts = PurePosixPath(key).parts
    if not parts or "/".join(parts) != key:
        raise ValueError(f"Invalid file key: {key}")
    if any(part in {".", "..", "/"} or "\\" in part or ":" in part for part in parts):
        raise ValueError(f"Invalid file key: {key}")
    root = (capture / "files").resolve()
    path = root.joinpath(*parts).resolve()
    if not root.is_relative_to(capture.resolve()) or not path.is_relative_to(root):
        raise ValueError(f"File key leaves its capture: {key}")
    return path


def create_capture(parent, label, kind, files, *, balance=None, note=None):
    if not files:
        raise ValueError("No files to capture. Use locate or supply --file PATH.")
    output = capture_path(parent, label)
    if output.exists():
        raise FileExistsError(f"Capture already exists: {output}")
    parent.mkdir(parents=True, exist_ok=True)
    manifest = {"format_version": 1, "kind": kind, "captured_utc": utc_now().isoformat()}
    if balance is not None:
        manifest["observed_balance"] = balance
    if note:
        manifest["note"] = note
    manifest["files"] = []

    # On Windows tempfile.mkdtemp may retry PermissionError billions of times
    # when os.access says the parent is writable. Try one unique sibling instead.
    stage = parent.resolve() / (".capture-" + uuid4().hex)
    stage.mkdir(mode=0o700)
    try:
        stamps = {}
        for key, source in files.items():
            data, info = read_stable(source)
            stamps[key] = identity(info)
            entry = metadata(key, source, data, info)
            manifest["files"].append(entry)
            destination = payload_path(stage, key)
            destination.parent.mkdir(parents=True, exist_ok=True)
            with destination.open("xb") as stream:
                stream.write(data)
                stream.flush()
                fsync(stream.fileno())
        for entry in manifest["files"]:
            key = entry["key"]
            source_data, info = read_stable(files[key])
            copy_data = payload_path(stage, key).read_bytes()
            if stamps[key] != identity(info) or digest(source_data) != entry["sha256"]:
                raise ValueError(f"Source changed during capture. Wait and retry: {files[key]}")
            if copy_data != source_data:
                raise ValueError(f"Capture verification failed for {key}")
        (stage / "manifest.json").write_text(
            json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
        )
        stage.rename(output)
    except BaseException:
        if stage.resolve() == stage and stage.parent == parent.resolve():
            rmtree(stage, ignore_errors=True)
        raise
    return output


def read_capture(path, kind):
    manifest = json.loads((path / "manifest.json").read_text(encoding="utf-8"))
    if manifest.get("format_version") != 1 or manifest.get("kind") != kind:
        raise ValueError(f"Unsupported or unexpected manifest: {path}")
    entries = {}
    for entry in manifest["files"]:
        key = entry["key"]
        if key in entries:
            raise ValueError(f"Duplicate file key: {key}")
        data = payload_path(path, key).read_bytes()
        if len(data) != entry["size"] or digest(data) != entry["sha256"]:
            raise ValueError(f"Capture integrity check failed: {path / 'files' / key}")
        entries[key] = (entry, data)
    if not entries:
        raise ValueError(f"Capture has no files: {path}")
    return manifest, entries


def record_history(store, action, **details):
    history = store / "reports" / "history.jsonl"
    history.parent.mkdir(parents=True, exist_ok=True)
    entry = {"time_utc": utc_now().isoformat(), "action": action, **details}
    with history.open("a", encoding="utf-8") as stream:
        stream.write(json.dumps(entry) + "\n")


def write_copy(target, data, expected):
    """Atomically replace a working copy after checking its preview still matches."""
    with NamedTemporaryFile(prefix=".restore-", dir=target.parent, delete=False) as stream:
        staged = Path(stream.name)
        try:
            stream.write(data)
            stream.flush()
            fsync(stream.fileno())
        except OSError:
            stream.close()
            staged.unlink(missing_ok=True)
            raise
    try:
        if staged.read_bytes() != data:
            raise ValueError("Staged restoration failed verification.")
        current = read_stable(target)[0] if target.exists() else None
        if current != expected:
            raise ValueError(f"Working copy changed since preview: {target}")
        replace(staged, target)
        if read_stable(target)[0] != data:
            raise ValueError(f"Restored copy failed verification: {target}")
    finally:
        staged.unlink(missing_ok=True)
