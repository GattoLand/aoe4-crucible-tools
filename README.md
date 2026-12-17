# AoE IV Crucible Tools

Farm **account XP** to level up your Age of Empires IV profile while earning **Perk Points** and advancing your civilisation’s **Talent Track**. The tool uses the game’s [dev mode](docs/RUNNER.md#what-changes-in-the-match) to run solo Custom matches in The Crucible and replay your chosen map.

**[Download the Windows beta](https://github.com/GattoLand/aoe4-crucible-tools/releases/download/v0.1.0-beta.1/aoe4-crucible-tools-v0.1.0-beta.1-windows.zip)** · [Release notes](https://github.com/GattoLand/aoe4-crucible-tools/releases/tag/v0.1.0-beta.1) · Steam · Python 3.10+ · [MIT License](LICENSE)

> [!WARNING]
> **Use at your own risk.** [Steam prohibits automated progression](https://store.steampowered.com/subscriber_agreement/#4). Only use the runner if you accept the risk of an account ban. [AoE IV EULA](https://store.steampowered.com/eula/1466860_eula_0)

[Get started](#get-started) · [First match](#first-match) · [Mutators](#mutators-and-perk-points) · [Stop or continue](#stop-or-continue) · [Troubleshooting](#troubleshooting) · [Game speed](#game-speed) · [All 8 maps](#gold-i-benchmarks)

## Get started

1. Extract the **entire ZIP** to a folder you can write to. Keep the files and subfolders together.
2. Install [Python 3.10 or newer for Windows](https://www.python.org/downloads/windows/) if needed. No extra packages or separate Lua installation are required.
3. Double-click **Start Here.cmd**. If Windows hides file extensions, look for **Start Here** with the type **Windows Command Script**. You can also run `python start_here.py` in PowerShell from the extracted folder.

To try the tools with the game closed, choose **5**. It backs up and restores temporary sample files. You can also use the [save tools](docs/SAVE_TOOLS.md) independently. The runner changes saved progression. [Automatic backups](docs/RUNNER.md#start-a-batch) are off by default.

## First match

You’ll need access to The Crucible. Set up the first **solo Custom** match yourself. The runner handles replays.

1. **Enable the console.** Close the game. In Steam, open **Age of Empires IV → Properties → General**. Add `-dev` to **Launch Options**, then launch the game. [Developer console guide](https://support.ageofempires.com/hc/en-us/articles/4467678364052-Script-Debugging)
2. **Set up the window.** Use a 16:9 window of at least 1280 × 720. For Background mode, turn off **Lock Mouse to Window** and keep the game unminimized.
3. **Choose solo Custom.** Open **The Crucible → Custom → Choose Your Battle**. Pick the civilisation you want to level up. All eight maps work. Try **Daimyo Dynamics** first.
4. **Set the difficulty.** Choose **Absurd** if you’ve unlocked it. Otherwise, start with the highest difficulty available to you. Diamond I requires Absurd.
5. **Turn on mutators.** Under **Mutators**, choose **Customize → Select All → Close**. Close saves the selection. For the same score with fewer restrictions, see [which three to skip](#mutators-and-perk-points).
6. **Press Play and stop at the first Boon.** Leave **Choose Later** (稍後選擇) untouched and the SCAR console closed. The runner opens the console for you.
7. **Alt+Tab to Start Here.** Press **Enter** for option **1**. Choose **Background**, **Gold I** and **one win** for your first test. Review the settings, then press **Enter** to start or **Q** to go back. Leave the game controls alone until the results screen appears.

Check Perk Points on the results screen and [account XP](#account-xp) on your player profile. You earn both from the same match. There’s no separate XP switch.

## Mutators and Perk Points

**Mutators help you reach Gold sooner.** On the version we tested, 22 of the 25 mutators each added 5% of the base medal score. With all 22, you earn medal score **2.1× as fast** at the same difficulty. **Anarchy**, **Desolation** and **Looks Like Rain** still change the match, but add no medal score. You can untick them after **Select All**, then click **Close**.

**Difficulty affects how many Perk Points you earn.** On Absurd, our Gold I results showed **284 Perk Points** with no daily bonus. We got 59 for survival, 80 for Gold I, 20 for two side objectives and 125 for difficulty. [Settings and menu labels](docs/RUNNER.md#custom-match-settings) · [How scoring works](docs/TESTING.md#mutator-scoring)

> I maxed out my remaining perks within two days, before I’d even finished testing the tool. I was using my existing profile. Your starting perks and play time will affect how long it takes.

## Stop or continue

- **Hold F12** to stop the desktop runner. A match already under way may still finish. See [stopping an active SCAR rule](docs/RUNNER.md#stop-a-match-rule).
- **Still on a victory screen?** Leave **Play Again** visible. Choose **2** in the main menu, use the same medal and enter only the wins left. For example, if 2 out of 5 finished, request 3 more.
- **Already left the victory screen?** Start a new solo Custom match. Choose **1** at its first Boon.
- Before returning to normal multiplayer, remove only `-dev` from your launch options and restart the game.

## Play modes

| Mode | What to do |
|---|---|
| **1 · Background** | Watch AoE IV or work in another app. Setup and replay continue either way. |
| **2 · Foreground** | Bring the game forward within 60 seconds. Keep it visible and leave the mouse and keyboard idle. |
| **3 · Switch away** | Keep the game in front during setup and each replay. Switch away once the match clock starts. |

Keep the desktop awake and unlocked. Background mode briefly rechecks the game after Alt+Tab. To pause automated input while watching, use `--background --pause-when-viewing`. See the [command reference](docs/RUNNER.md) for replay checks, backup options and console recovery.

## Menu reference

| Key | Action |
|---|---|
| **1** or **Enter** | Set up a batch at the first Boon. You can review it before starting. |
| **2** | Continue from a recorded victory in the same game session. |
| **3** | Check the game screen without sending input. |
| **4** | Find local Crucible saves. Keep the displayed paths private. |
| **5** | Try backup and restore with sample files. |
| **0** | Exit. |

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

## Account XP

Each of the **1,033 Gold I wins** we verified against profile updates earned **225 account XP**. In one 200-win batch on Daimyo Dynamics, the profile gained **45,000 XP** in about 5 hours 40 minutes, or **7,936 XP per hour**.

Account XP raises your AoE IV profile level. Perk Points pay for Crucible upgrades and contribute to your current civilisation’s Talent Track. The trigger score in the runner log measures progress toward a medal. The game calculates the rewards. [How we verified XP](docs/TESTING.md#account-xp-verification)

## Game speed

The runner asks the game to run at **32×** normal speed. On our PC, **420 seconds in the game took 37 to 60 seconds in real life**. We timed the same seven minutes on each map. Your PC, graphics settings and other apps can affect the result.

| Map | Time on the game clock | Real time on our PC | Measured speed |
|---|---:|---:|---:|
| Daimyo Dynamics | 420 s | **37 s** | 11.4× |
| Forest Lords | 420 s | **42 s** | 9.9× |
| Invasion on the Isthmus | 420 s | **60 s** | 7.0× |

These times cover the battle only. For a better idea of how long a batch takes, use the **Full cycle** column below. On Daimyo Dynamics, setup, the battle, results and loading the next match took about **96 seconds** in total. [Game speed on all eight maps](docs/TESTING.md#game-clock-vs-real-time)

## Gold I benchmarks

**Daimyo Dynamics was fastest on the test PC** at 96.14 seconds per full cycle. Forest Lords followed at 102.85 seconds. Sea Raiders had the shortest replay time, but its matches took longer.

On 16 December 2026, we recorded four consecutive wins on each map in Background mode. All **32 wins** awarded 225 account XP each. The last results screen on every map showed **284 Perk Points** with no daily bonus. All **24 replays** worked on the first attempt.

| Map | Match | Replay | Full cycle | Wins/h | Perk Points/h | Account XP/h |
|---|---:|---:|---:|---:|---:|---:|
| **Daimyo Dynamics** | 70.74 s | 25.40 s | **96.14 s** | 37.45 | 10,634 | 8,425 |
| Forest Lords | 76.29 s | 26.56 s | **102.85 s** | 35.00 | 9,940 | 7,875 |
| Contested Coastline | 80.87 s | 27.49 s | **108.35 s** | 33.22 | 9,436 | 7,476 |
| Thunder & Trumpets | 81.09 s | 27.59 s | **108.68 s** | 33.12 | 9,407 | 7,453 |
| Sea Raiders | 86.95 s | 24.87 s | **111.83 s** | 32.19 | 9,143 | 7,243 |
| Watch Your Steppe | 86.51 s | 27.96 s | **114.47 s** | 31.45 | 8,931 | 7,076 |
| Lost Desert | 90.29 s | 26.78 s | **117.07 s** | 30.75 | 8,733 | 6,919 |
| Invasion on the Isthmus | 96.27 s | 48.25 s | **144.52 s** | 24.91 | 7,074 | 5,605 |

**Reading the table.** Hourly figures are estimates for uninterrupted play. Each row averages three complete cycles from one first Boon to the next, including SCAR setup, the results screen and loading. The fourth win has no replay. The initial lobby load is excluded.

**Test setup.** Solo Custom, Absurd difficulty, Jeanne d’Arc, 22 scoring mutators, the default speed setting and a 1920 × 1080 game window. Hardware, graphics settings and other apps affect your times.

**Longer sessions.** Four later Daimyo batches with different civilisations averaged **102.82 seconds per cycle** across 135 wins and 131 replays, about **35 wins per hour**. [Test details and earlier comparisons](docs/TESTING.md#gold-i-on-eight-maps)

## More information

- [Command reference and recovery](docs/RUNNER.md)
- [Save inspection, backup and comparison](docs/SAVE_TOOLS.md)
- [Test results and compatibility](docs/TESTING.md) · [Changelog](CHANGELOG.md)

**Privacy.** Logs, backups, snapshots and receipts stay on your PC. Keep saves, full paths, Steam IDs, screenshots and raw logs out of public bug reports. Include your game build, mode, map, window size, Python version and the relevant error with personal details removed.

**License.** The original project code and documentation use the [MIT License](LICENSE). This is an independent project. The game, its assets and trademarks belong to their respective owners.
