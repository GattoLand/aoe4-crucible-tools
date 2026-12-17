# Save inspection and recovery

[Back to Start Here](../README.md)

Open PowerShell in the extracted folder. These tools can inspect, copy and compare local files independently of the runner. Direct Perk Point editing is unsupported.

## Try a restore without a game save

Double-click **Start Here.cmd** and choose **5**, or run the following from PowerShell in this folder.

```powershell
python tools/verify_recovery.py
```

The practice run creates temporary sample files, makes verified copies and previews a restore. It restores one file over the other, checks the original bytes and removes the temporary directory. The final message begins **Working-copy recovery passed**. This tests file handling only.

## Find and inspect your own files

```powershell
python crucible_editor.py locate
python crucible_editor.py inspect
```

`locate` checks Windows Documents, OneDrive Documents, and Steam's account-specific cache. On a machine with multiple profiles, pass `--profile` with the profile ID or directory. For a custom Steam installation, pass `--steam-root` with the directory that contains `userdata`. `inspect`, `snapshot`, and `backup` accept `--file` for a specific copy.

## Capture another gameplay change

At the Crucible menu, record the unspent balance and capture it. Run one line at a time. Choose fresh labels for each test. Wait for saving to finish between steps. Replace the example numbers with the balances you see. The backup and snapshot manifests contain SHA-256 hashes, source paths, file sizes, original UTC modification times, and leading bytes. Snapshot capture checks the source files again after copying to detect a save written during capture.

```powershell
python crucible_editor.py snapshot --label S1 --balance 200 --note 'Record the exact gameplay state'
# Perform the controlled action. Use its actual displayed balance below.
python crucible_editor.py snapshot --label S2 --balance 150 --note 'Describe the gameplay action and cost'
python crucible_editor.py compare S1 S2
python crucible_editor.py backup --label my-first-backup
python crucible_editor.py verify my-first-backup --backup
```

`compare` can take a series in chronological order. It uses balances recorded in the manifests or accepts one `--values` number per snapshot. The output lists changed bytes, recognizable streams and possible number encodings. A matching value alone cannot establish what a field means. Snapshots can include other files and Steam cache metadata. Keep them private.

## Restore and verify a working copy

Use the backup you just created. The example assumes it contains `datastore/rogue_mode.rlc`. If the tool lists different entries, substitute one of the listed keys. A backup made with `--file` uses `manual/save`.

The restore target is a file under `reports/work`. The first command previews the SHA-256 and size. Run it with `--apply` to write the working copy. If there is an existing file, the CLI saves its bytes in a verified pre-restore backup before replacing it. The local history records the selected backup, target, and resulting hash.

```powershell
python crucible_editor.py restore my-first-backup --entry datastore/rogue_mode.rlc --to .\reports\work\rogue_mode.rlc
python crucible_editor.py restore my-first-backup --entry datastore/rogue_mode.rlc --to .\reports\work\rogue_mode.rlc --apply
python crucible_editor.py history
```

For a rollback test with your own two distinct profile snapshots, use `python tools/verify_recovery.py --before S1 --after S2`. Each must include `datastore/rogue_mode.rlc`.

For live recovery, close the game and establish which copies are current before replacing any of them. The local datastore, its cloud mirror, and Steam Cloud can all contain progression files. Steam can download an older remote copy before launch or upload the local state after exit. Live recovery, cloud conflict handling, and a restart test remain unverified. Keep the original backup and manifest together. [Steam Cloud documentation](https://partner.steamgames.com/doc/features/cloud)
