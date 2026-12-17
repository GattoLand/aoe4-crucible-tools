"""Command-line tools for investigating and recovering Crucible local saves."""

import argparse
from collections import Counter, defaultdict
from hashlib import sha1
from pathlib import Path, PurePosixPath
import sys

from src.analysis import (
    MAX_VALUE,
    amount_candidates,
    blocks,
    checksum_candidates,
    compare_bytes,
    decompressed_streams,
    entropy,
    protobuf_probe,
    signatures,
    text_format,
)
from src.capture import (
    capture_path,
    create_capture,
    digest,
    metadata,
    read_capture,
    read_stable,
    record_history,
    utc_now,
    write_copy,
)
from src.discovery import SAVE_NAMES, documents_roots, profile_files, profiles, select_profile


PROJECT = Path(__file__).resolve().parent


def point_value(value):
    try:
        number = int(value)
    except ValueError as error:
        raise argparse.ArgumentTypeError("Enter an integer point balance.") from error
    if not 0 <= number <= MAX_VALUE:
        raise argparse.ArgumentTypeError("Enter a balance between 0 and 2^64 - 1.")
    return number


def files_for(args, *, context=False):
    if args.file is not None:
        return {"manual/save": args.file.resolve()}
    return profile_files(select_profile(args.profile), args.steam_root, context=context)


def locate(args):
    print("Documents candidates")
    for root in documents_roots():
        print(f"  {root}")
    found = profiles()
    if not found:
        print("No Age of Empires IV profiles found.")
    for profile in found:
        print(f"Profile  {profile}")
        files = profile_files(profile, args.steam_root)
        if not files:
            print("  No Crucible file found.")
        for key, path in files.items():
            print(f"  {path.stat().st_size:>8,} bytes  {key}  {path}")


def inspect(args):
    files = files_for(args)
    if not files:
        raise ValueError("No Crucible file found. Use locate or supply --file PATH.")
    groups = defaultdict(list)
    for key, path in files.items():
        data, info = read_stable(path)
        entry = metadata(key, path, data, info)
        groups[data].append(entry)

    for data, entries in groups.items():
        for entry in entries:
            print(f"{entry['key']}  {entry['source']}")
            print(f"  {entry['size']:,} bytes  modified {entry['mtime_utc']}")
        print(f"  SHA-256       {entries[0]['sha256']}")
        print(f"  SHA-1         {sha1(data).hexdigest()}")
        print(f"  First bytes   {entries[0]['signature_hex']}")
        print(f"  Entropy       {entropy(data):.5f} bits/byte")
        units = Counter(blocks(data))
        print(f"  16-byte blocks  {sum(units.values())} total, {len(units)} distinct")
        print(f"  Text          {text_format(data) or 'no recognized UTF-8 text'}")
        markers = [f"{name} at {offset:#x}" for name, offset in signatures(data)]
        print(f"  Signatures    {', '.join(markers) or 'no match'}")
        fields, offset, error = protobuf_probe(data)
        if error:
            print(f"  Protobuf      wire scan stopped after {fields} fields at {offset:#x} ({error})")
        else:
            print(f"  Protobuf      wire scan consumed {fields} fields, schema unverified")
        checksums = checksum_candidates(data)
        print(f"  CRC32/Adler-32 at file edges  {', '.join(checksums) or 'no match'}")
        streams = decompressed_streams(data)
        if not streams:
            print("  Compression   no complete stream found by the supported probes")
        for stream in streams:
            print(
                f"  Compression   {stream.codec} at {stream.offset:#x}, "
                f"{len(stream.data):,} decoded bytes, {stream.trailing:,} trailing bytes"
            )
    print("Perk Point balance and progression fields are unverified.")


def capture(args):
    kind = args.command
    label = args.label or utc_now().strftime("backup-%Y%m%dT%H%M%S%fZ")
    parent = args.store / ("snapshots" if kind == "snapshot" else "backups")
    files = files_for(args, context=kind == "snapshot")
    output = create_capture(
        parent, label, kind, files, balance=getattr(args, "balance", None), note=args.note
    )
    record_history(args.store, kind, label=label, files=len(files))
    print(f"Verified {kind} of {len(files)} files at {output}")


def verify(args):
    kind, parent = ("backup", "backups") if args.backup else ("snapshot", "snapshots")
    path = capture_path(args.store / parent, args.label)
    _, entries = read_capture(path, kind)
    print(f"Verified {len(entries)} file hashes in {path}")


def log_history(args):
    path = args.store / "reports" / "history.jsonl"
    if path.is_file():
        print(path.read_text(encoding="utf-8"), end="")
    else:
        print("No recorded operations.")


def restore(args):
    path = capture_path(args.store / "backups", args.label)
    _, entries = read_capture(path, "backup")
    key = args.entry
    if key is None and len(entries) == 1:
        key = next(iter(entries))
    if key not in entries:
        raise ValueError("Select a backup entry with --entry. Available: " + ", ".join(entries))
    entry, data = entries[key]
    target = args.to.resolve()
    working = (args.store / "reports" / "work").resolve()
    if target == working or not target.is_relative_to(working) or not working.is_relative_to(args.store):
        raise ValueError(f"Restore targets are working copies in {working}.")
    if target.exists() and not target.is_file():
        raise ValueError(f"Restore target is not a regular file: {target}")
    current = read_stable(target)[0] if target.exists() else None
    current_digest = digest(current) if current is not None else "(file does not exist)"
    print(f"Working copy  {target}")
    print(f"Current       {current_digest}")
    print(f"Restored      {entry['sha256']}  ({len(data):,} bytes)")
    if current == data:
        print("Working copy already matches the backup.")
        return
    if not args.apply:
        print("Preview. Use --apply to restore the working copy.")
        return

    label = None
    if current is not None:
        label = utc_now().strftime("pre-restore-%Y%m%dT%H%M%S%fZ")
        create_capture(args.store / "backups", label, "backup", {key: target})
        record_history(args.store, "backup", label=label, files=1)
        print(f"Verified pre-restore backup  {label}")
    target.parent.mkdir(parents=True, exist_ok=True)
    write_copy(target, data, expected=current)
    record_history(
        args.store, "restore", backup=args.label, key=key, target=str(target),
        previous_backup=label, sha256=entry["sha256"],
    )
    print("Restored and verified the working copy.")


def display_diff(old, new, indent):
    stats = compare_bytes(old, new)
    print(
        f"{indent}{len(old):,} -> {len(new):,} bytes, "
        f"{stats['same_bytes']:,}/{stats['overlap']:,} same at matching offsets, "
        f"{stats['same_blocks']:,}/{stats['block_overlap']:,} aligned 16-byte blocks match"
    )
    ranges = stats["ranges"]
    if ranges:
        shown = ", ".join(
            f"{start:#x}..{end - 1:#x}" for start, end in ranges[:8]
        )
        extra = f" and {len(ranges) - 8} more" if len(ranges) > 8 else ""
        print(f"{indent}Changed ranges  {shown}{extra}")


def show_offsets(offsets):
    if not offsets:
        return "no matches"
    ordered = sorted(offsets, key=lambda item: (item[1], item[0]))
    shown = ", ".join(f"{encoding}@{offset:#x}" for encoding, offset in ordered[:16])
    more = f" and {len(ordered) - 16} more" if len(ordered) > 16 else ""
    return shown + more


def compare_pair(old, new, old_value, new_value):
    observed_change = old_value is not None and new_value is not None and old_value != new_value
    matches_by_file = {}
    identical = 0
    for key in sorted(old.keys() | new.keys()):
        if key not in old or key not in new:
            print(f"  {'Added' if key in new else 'Removed'}  {key}")
            continue
        old_entry, before = old[key]
        new_entry, after = new[key]
        if before == after:
            identical += 1
            if old_entry["mtime_ns"] != new_entry["mtime_ns"]:
                print(f"  Timestamp only  {key}  {old_entry['mtime_utc']} -> {new_entry['mtime_utc']}")
            continue

        print(f"  {key}  {old_entry['mtime_utc']} -> {new_entry['mtime_utc']}")
        display_diff(before, after, "    ")
        if not (key.startswith("manual/") or PurePosixPath(key).name.casefold() in SAVE_NAMES):
            continue
        if observed_change:
            candidates = amount_candidates(before, after, old_value, new_value)
            matches_by_file[key] = candidates
            print(f"    Stored point encodings  {show_offsets(candidates)}")
        old_streams = {(s.codec, s.offset): s.data for s in decompressed_streams(before)}
        new_streams = {(s.codec, s.offset): s.data for s in decompressed_streams(after)}
        for codec, offset in sorted(old_streams.keys() & new_streams.keys()):
            print(f"    Candidate decoded stream  {codec} at {offset:#x}")
            a, b = old_streams[(codec, offset)], new_streams[(codec, offset)]
            display_diff(a, b, "      ")
            if observed_change:
                print(f"      Decoded point encodings  {show_offsets(amount_candidates(a, b, old_value, new_value))}")
    print(f"  {identical} byte-identical files")
    return matches_by_file


def compare(args):
    if len(args.labels) < 2:
        raise ValueError("Supply at least two snapshot labels in chronological order.")
    series = [
        read_capture(capture_path(args.store / "snapshots", label), "snapshot")
        for label in args.labels
    ]
    balances = args.values
    if balances is None:
        balances = [manifest.get("observed_balance") for manifest, _ in series]
    if len(balances) != len(series):
        raise ValueError("Supply one --values balance per snapshot label.")

    candidates = []
    for index in range(1, len(series)):
        a, b = balances[index - 1:index + 1]
        print(f"{args.labels[index - 1]} -> {args.labels[index]}")
        if a is not None and b is not None:
            print(f"  Observed/input balance  {a:,} -> {b:,}")
        pair = compare_pair(series[index - 1][1], series[index][1], a, b)
        if a is not None and b is not None and a != b:
            candidates.append(pair)
    if len(candidates) > 1:
        print("Point encodings shared across all supplied balance changes")
        for key in sorted(set().union(*candidates)):
            common = set.intersection(*(pair.get(key, set()) for pair in candidates))
            print(f"  {key}  {show_offsets(common)}")


def add_selection(parser):
    sources = parser.add_mutually_exclusive_group()
    sources.add_argument("--file", type=Path, help="read a specific file")
    sources.add_argument("--profile", help="select the profile ID or directory")
    parser.add_argument("--steam-root", type=Path, help="select a custom Steam installation")


def arguments(argv):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--store", type=Path, default=PROJECT, help="capture and report directory")
    commands = parser.add_subparsers(dest="command", required=True)
    listing = commands.add_parser("locate", help="find local Crucible profiles and Steam copies")
    listing.add_argument("--steam-root", type=Path)
    listing.set_defaults(action=locate)
    inspection = commands.add_parser("inspect", help="fingerprint the save and probe its format")
    add_selection(inspection)
    inspection.set_defaults(action=inspect)

    for kind, purpose in (
        ("snapshot", "capture save, cache metadata, and neighboring files"),
        ("backup", "create verified copies of the Crucible save files"),
    ):
        command = commands.add_parser(kind, help=purpose)
        add_selection(command)
        command.add_argument("--label", required=kind == "snapshot")
        command.add_argument("--note")
        if kind == "snapshot":
            command.add_argument("--balance", type=point_value, help="balance observed in-game")
        command.set_defaults(action=capture)

    comparison = commands.add_parser("compare", help="compare two or more snapshots")
    comparison.add_argument("labels", nargs="+")
    comparison.add_argument("--values", type=point_value, nargs="+", help="one balance per label")
    comparison.set_defaults(action=compare)

    verification = commands.add_parser("verify", help="verify a capture against its manifest")
    verification.add_argument("label")
    verification.add_argument("--backup", action="store_true")
    verification.set_defaults(action=verify)

    recovery = commands.add_parser("restore", help="preview or restore a working copy from backup")
    recovery.add_argument("label")
    recovery.add_argument("--entry", help="manifest key of the backup file to restore")
    recovery.add_argument("--to", type=Path, required=True)
    recovery.add_argument("--apply", action="store_true")
    recovery.set_defaults(action=restore)
    commands.add_parser("history", help="display recorded capture and restoration operations").set_defaults(
        action=log_history
    )
    return parser.parse_args(argv)


def main(argv=None):
    args = arguments(argv)
    args.store = args.store.resolve()
    try:
        args.action(args)
    except (KeyError, OSError, ValueError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
