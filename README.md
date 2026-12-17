# AoE IV Crucible Tools

**Windows · Steam · Python 3.10+ · v0.1.0-beta.1 · [MIT License](LICENSE)**

Check your setup, back up local saves or run **solo Custom** matches in The Crucible. Choose a medal and a win count. The optional runner uses the SCAR console to [speed up matches and protect the Wonder](docs/RUNNER.md#what-changes-in-the-match), then replays the same map while you use other apps.

[Get started](#get-started) · [First match](#first-match) · [All 8 maps](#gold-i-benchmarks) · [Stop or continue](#stop-or-continue) · [Troubleshooting](#troubleshooting) · [Save tools](docs/SAVE_TOOLS.md)

> [!WARNING]
> **Use at your own risk.** The runner changes saved progression. [Steam’s automation rules (§4C–D)](https://store.steampowered.com/subscriber_agreement/#4) prohibit earning rewards or progress without genuine player input. Account restrictions are possible.
>
> The [AoE4 EULA](https://store.steampowered.com/eula/1466860_eula_0) also covers fair play and game tampering. Playing solo does not exempt you from Steam’s automation rules.

You can use the screen check and save tools independently. The runner does not make a backup by default or edit your Perk Point balance directly.

## Gold I benchmarks

**Daimyo Dynamics was fastest on the test PC.** It took 96.14 seconds per full cycle, 6.71 seconds less than Forest Lords. Sea Raiders had the quickest replay, but its matches took longer.

On 16 December 2026, the runner completed four consecutive wins on each of eight maps in Background mode. The game log confirmed **32 wins**. All **24 replays** worked on the first attempt.

| Map | Match | Replay | Full cycle | Est. wins/h | Est. Perk Points/h |
|---|---:|---:|---:|---:|---:|
| **Daimyo Dynamics** | 70.74 s | 25.40 s | **96.14 s** | 37.45 | 10,634 |
| Forest Lords | 76.29 s | 26.56 s | **102.85 s** | 35.00 | 9,940 |
| Contested Coastline | 80.87 s | 27.49 s | **108.35 s** | 33.22 | 9,436 |
| Thunder & Trumpets | 81.09 s | 27.59 s | **108.68 s** | 33.12 | 9,407 |
| Sea Raiders | 86.95 s | 24.87 s | **111.83 s** | 32.19 | 9,143 |
| Watch Your Steppe | 86.51 s | 27.96 s | **114.47 s** | 31.45 | 8,931 |
| Lost Desert | 90.29 s | 26.78 s | **117.07 s** | 30.75 | 8,733 |
| Invasion on the Isthmus | 96.27 s | 48.25 s | **144.52 s** | 24.91 | 7,074 |

**How to read the table.** A cycle starts at the first Boon and ends at the next match’s first Boon. Each row averages three complete cycles, including SCAR setup, the debrief and loading. The fourth win has no replay. The initial lobby load is excluded.

**Test setup.** Solo Custom, Absurd difficulty, Jeanne d’Arc, 22 scoring mutators, rate 256 and a 1920 × 1080 game window. Hourly estimates assume uninterrupted play and **284 Perk Points per win**, the payout shown on each map’s final debrief with no daily bonus.

**Longer sessions.** Four later Daimyo batches with different civilisations averaged **102.82 seconds per cycle** across 135 wins and 131 replays. That works out to about **35 wins per hour**. Hardware, graphics settings and other apps can affect your results. [Test details and earlier comparisons](docs/TESTING.md#gold-i-on-eight-maps)

## Get started

1. Extract the entire ZIP to a folder you can write to. Keep the files and subfolders together.
2. Install [Python for Windows](https://www.python.org/downloads/windows/) if needed. The tools use the Python standard library. No extra packages are required.
3. Double-click **Start Here.cmd**. If Windows hides file extensions, look for **Start Here** with the type **Windows Command Script**.
4. To try the tools with the game closed, choose **5**. It creates two sample files, verifies their backups, restores them and removes the temporary files. Look for **Working-copy recovery passed**.

If you prefer PowerShell, open it in the extracted folder and run `python start_here.py`.

| Menu | What it does |
|---|---|
| **1** | Start at the first Boon. Review your settings before you play. |
| **2** | Continue from a win the runner recorded in this game session. |
| **3** | Check the game window and match log without sending game input. |
| **4** | Find local Crucible saves. Keep the displayed paths private. |
| **5** | Try backup and restore with sample data. |
| **0** | Exit. |

At the main menu, press **Enter** for **1 · Start at the first Boon**, or type **0** and press **Enter** to exit. Under **Play**, choose the mode, medal and win count. Check the settings in the **Review** box, then press **Enter** to start or **Q** to go back. **Live progress** groups updates by match. The **Session log** includes the button positions.

## First match

You need the game and access to The Crucible. The runner supports **solo Custom** only. Set up the first match yourself.

1. Close the game. In Steam, right-click **Age of Empires IV → Properties → General**. Add `-dev` to **Launch Options** and launch the game from Steam. [About the developer console](https://support.ageofempires.com/hc/en-us/articles/4467678364052-Script-Debugging)
2. Use a 16:9 window of at least 1280 × 720. For background mode, turn off **Lock Mouse to Window** and keep the game unminimized.
3. Open **The Crucible → Custom → Choose Your Battle**. Choose a civilisation and map. **Daimyo Dynamics** is a good starting point. Gold works on lower difficulties. Diamond requires Absurd.
4. Start the match. **Stop at the first Boon panel.** Leave **Choose Later** (稍後選擇) untouched and the SCAR console closed.
5. Alt+Tab to **Start Here**. For an optional screen check, choose **3**, accept **Background** and **Gold**, then press Enter to check. Look for **97 samples**, the position of **Choose Later**, and confirmation of your map and the first Boon.
6. To play, choose **1**. The menu defaults to **Background**, **Gold I** and **one win**. Check the preview, then press **Enter** to start. Leave the Boon and console controls to the runner.

Check your Perk Points on the results screen. The trigger score in the session log measures match progress. The game calculates the payout and saves it.

## Which mode should I use?

| Mode | What to do |
|---|---|
| **1 · Background** | Watch AoE IV or work in another app. Setup and replay continue either way. |
| **2 · Foreground** | Bring the game forward within 60 seconds. Keep it visible and leave the mouse and keyboard idle. |
| **3 · Switch away** | Keep the game in front during setup and each replay. Switch away once the match clock starts. |

In **Background**, the runner sends input directly to the game window. You can leave AoE IV in front. The runner briefly rechecks the game after Alt+Tab. Leave the game controls alone and keep the desktop awake and unlocked. To pause automated input while watching, add `--pause-when-viewing` to a `--background` command.

Each run heading shows your map. If **Play Again** leaves the same victory screen open, the runner can retry once after 30 seconds of active waiting. It checks the win and both result buttons again before clicking. A new load cancels the retry.

## Stop or continue

- **Hold F12** to stop the desktop runner. A match already under way may still finish. See [stopping an active SCAR rule](docs/RUNNER.md#stop-a-match-rule).
- **Still on a victory screen?** Leave **Play Again** visible. Choose **2** in the main menu, use the same medal and enter only the wins left. For example, if 2 out of 5 finished, request 3 more.
- **Already left the victory screen?** Start a new solo Custom match. Choose **1** at its first Boon.
- Before returning to normal multiplayer, remove only `-dev` from your launch options and restart the game.

## Troubleshooting

| Symptom | Next step |
|---|---|
| Start Here cannot find Python | Install a current Python 3 release, then reopen the launcher. Check `python --version` or `py -3 --version` in a new terminal. |
| Game window missing | Check `-dev`, restart from Steam and close any other copy of the runner. |
| First Boon missing | Check solo Custom, window size and **Choose Later**. If the clock has started, use a fresh match. |
| Stuck at Choose Later | If **Reroll** is beside **Choose Later**, leave both buttons alone. Once the runner stops, close SCAR if open. Reopen **Start Here** after updating, then use **1** while the first Boon is still paused. [Recovery steps](docs/RUNNER.md#stop-a-match-rule) |
| Older menu or runner | Once the batch stops, exit older menus with **0**. Open **Start Here.cmd** from the updated folder. Check for **Menu 2026-12-17.1** and use **3** to confirm the current screen. The runner version appears in the session log. |
| A batch stopped partway through | Start a new command for the wins still needed. Use **1** at a frozen first Boon or **2** at a confirmed victory with **Play Again** visible. |
| Boon image is not updating | Leave the runner stopped. Check whether the game responds and the chest animates. Keep the game window open and unminimized and check again with **3**. |
| Game exited | A new game process starts a new session. Leave any previous session's SCAR rule alone. Start a fresh solo Custom match and check the first Boon with **3** before using **1**. |
| Input paused | Restore the game if minimized. If you chose `--pause-when-viewing`, switch to another app. |
| Pointer confined | Check **Lock Mouse to Window**. If it is off, check for overlays or another app restricting the pointer. |
| Stopped with the console open | Read the last log message and check for an active rule before retrying. [Recovery steps](docs/RUNNER.md#stop-a-match-rule) |
| Stopped at Play | After the runner has stopped, click **Play** once. Choose **1** at the first Boon for the remaining wins. |

## More information

- [Command reference and recovery](docs/RUNNER.md)
- [Save inspection, backup and comparison](docs/SAVE_TOOLS.md)
- [Test results and compatibility](docs/TESTING.md) · [Changelog](CHANGELOG.md)

**Privacy.** Logs, backups, snapshots and receipts stay on your PC. Keep saves, full paths, Steam IDs, screenshots and raw logs out of public bug reports. Include your game build, mode, map, window size, Python version and the relevant error with personal details removed.

**License.** The original project code and documentation use the [MIT License](LICENSE). This is an independent project. The game, its assets and trademarks belong to their respective owners.
