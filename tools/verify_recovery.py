"""Exercise backup, preview, replacement, and byte-for-byte rollback on copies."""

import argparse
import json
from pathlib import Path
from subprocess import CalledProcessError, DEVNULL, run
import sys
from tempfile import TemporaryDirectory


PROJECT = Path(__file__).resolve().parents[1]
ENTRY = Path("files", "datastore", "rogue_mode.rlc")


def cli(*args, quiet=False):
    run([sys.executable, "-E", "-S", "-B", str(PROJECT / "crucible_editor.py"), *map(str, args)],
        check=True, stdout=DEVNULL if quiet else None)


def verify(path, expected):
    actual = path.read_bytes()
    if actual != expected:
        raise ValueError(f"Unexpected bytes in {path}")


def exercise(store, before, after, *, practice):
    def command(*args):
        cli("--store", store, *args, quiet=practice)

    before_data = before.read_bytes()
    after_data = after.read_bytes()
    if before_data == after_data:
        raise ValueError("Choose snapshots with different Crucible bytes.")

    target = store / "reports" / "work" / "rogue_mode.rlc"
    command("backup", "--file", before, "--label", "before")
    command("backup", "--file", after, "--label", "after")
    print("1/4  Backed up and verified both versions.", flush=True)
    command("restore", "after", "--to", target, "--apply")
    verify(target, after_data)
    command("restore", "before", "--to", target)
    verify(target, after_data)
    print("2/4  Previewed the restore. The working copy stayed unchanged.", flush=True)
    command("restore", "before", "--to", target, "--apply")
    verify(target, before_data)
    print("3/4  Restored the earlier version to the working copy.", flush=True)
    history = store / "reports" / "history.jsonl"
    event = json.loads(history.read_text(encoding="utf-8").splitlines()[-1])
    previous = event["previous_backup"]
    command("verify", previous, "--backup")
    verify(store / "backups" / previous / "files" / "manual" / "save", after_data)
    verify(before, before_data)
    verify(after, after_data)
    print("4/4  Verified the rollback copy and both original files.", flush=True)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__ + " Uses temporary samples by default.")
    parser.add_argument("--before", help="Earlier snapshot label, used with --after")
    parser.add_argument("--after", help="Later snapshot label, used with --before")
    args = parser.parse_args(argv)
    try:
        with TemporaryDirectory(prefix="crucible-practice-") as temporary:
            store = Path(temporary)
            practice = args.before is None and args.after is None
            if practice:
                print("Practice uses two temporary sample files. Your game saves stay untouched.", flush=True)
                before, after = store / "before.bin", store / "after.bin"
                before.write_bytes(b"Crucible practice file A")
                after.write_bytes(b"Crucible practice file B")
            else:
                labels = (args.before or "before-spend", args.after or "after-spend")
                for label in labels:
                    cli("verify", label)
                before, after = (PROJECT / "snapshots" / label / ENTRY for label in labels)
            exercise(store, before, after, practice=practice)
    except (CalledProcessError, OSError, ValueError) as error:
        print(f"Recovery test stopped. {error}", file=sys.stderr)
        return 1
    print("Working-copy recovery passed. The temporary files were removed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
