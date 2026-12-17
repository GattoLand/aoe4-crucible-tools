import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from src.capture import create_capture, read_capture, read_stable, write_copy
from src.discovery import APP_ID, STEAM_ID_BASE, profile_files


class CaptureTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.source = self.root / "rogue_mode.rlc"
        self.source.write_bytes(b"original")

    def test_capture_is_verified_and_never_overwrites_an_existing_label(self):
        files = {"datastore/rogue_mode.rlc": self.source}
        snapshot = create_capture(self.root, "S0", "snapshot", files, balance=195)
        manifest, entries = read_capture(snapshot, "snapshot")
        self.assertEqual(manifest["observed_balance"], 195)
        self.assertEqual(entries["datastore/rogue_mode.rlc"][1], self.source.read_bytes())
        with self.assertRaises(FileExistsError):
            create_capture(self.root, "S0", "snapshot", files)
        (snapshot / "files" / "datastore" / "rogue_mode.rlc").write_bytes(b"tampered")
        with self.assertRaisesRegex(ValueError, "integrity"):
            read_capture(snapshot, "snapshot")
        self.assertEqual(self.source.read_bytes(), b"original")

    def test_capture_rejects_a_source_changed_after_the_initial_read(self):
        before = read_stable(self.source)
        self.source.write_bytes(b"updated")
        after = read_stable(self.source)
        with patch("src.capture.read_stable", side_effect=[before, after]):
            with self.assertRaisesRegex(ValueError, "changed"):
                create_capture(self.root, "S0", "snapshot", {"manual/save": self.source})
        self.assertFalse((self.root / "S0").exists())
        self.assertEqual(list(self.root.glob(".capture-*")), [])

    def test_unwritable_staging_directory_fails_on_first_attempt(self):
        original = Path.mkdir
        attempts = []

        def deny_staging(path, *args, **kwargs):
            if path.name.startswith(".capture-"):
                attempts.append(path)
                raise PermissionError("Backup location denied")
            return original(path, *args, **kwargs)

        with patch.object(Path, "mkdir", deny_staging):
            with self.assertRaisesRegex(PermissionError, "denied"):
                create_capture(self.root, "S0", "backup", {"manual/save": self.source})
        self.assertEqual(len(attempts), 1)
        self.assertFalse((self.root / "S0").exists())

    def test_manifest_cannot_reach_outside_its_files_directory(self):
        capture = create_capture(self.root, "base", "backup", {"manual/save": self.source})
        path = capture / "manifest.json"
        manifest = json.loads(path.read_text(encoding="utf-8"))
        manifest["files"][0]["key"] = "../../rogue_mode.rlc"
        path.write_text(json.dumps(manifest), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Invalid file key"):
            read_capture(capture, "backup")

    def test_recovery_detects_changes_and_verifies_the_replacement(self):
        with self.assertRaisesRegex(ValueError, "changed"):
            write_copy(self.source, b"restore", b"stale")
        self.assertEqual(self.source.read_bytes(), b"original")
        write_copy(self.source, b"restore", b"original")
        self.assertEqual(self.source.read_bytes(), b"restore")

    def test_discovery_matches_only_the_profiles_steam_account(self):
        account = 321
        profile = self.root / str(STEAM_ID_BASE + account)
        (profile / "datastore" / "cloud").mkdir(parents=True)
        for name in ("rogue_mode.rlc", "cloud/rogue_mode.rlc", "campaign.rlt"):
            (profile / "datastore" / name).write_bytes(b"test")
        steam = self.root / "Steam"
        for number in (321, 322):
            app = steam / "userdata" / str(number) / APP_ID
            (app / "remote").mkdir(parents=True)
            (app / "remote" / "rogue_mode").write_bytes(str(number).encode())
            (app / "remotecache.vdf").write_bytes(b"cache")
        backups = profile_files(profile, steam)
        self.assertEqual(set(backups), {
            "datastore/rogue_mode.rlc", "datastore/cloud/rogue_mode.rlc", "steam/remote/rogue_mode",
        })
        self.assertEqual(backups["steam/remote/rogue_mode"].read_bytes(), b"321")
        context = profile_files(profile, steam, context=True)
        self.assertIn("steam/remotecache.vdf", context)
        self.assertIn("datastore/campaign.rlt", context)
