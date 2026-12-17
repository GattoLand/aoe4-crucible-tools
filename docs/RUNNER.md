# Runner commands

[Start Here](../README.md) · [Troubleshooting](../README.md#troubleshooting) · [Test results](TESTING.md)

Run one command at a time in PowerShell in the extracted project folder. The menu asks for confirmation. A command with `--runs` starts play after validation.

> **Use at your own risk.** [Steam prohibits automated progression](https://store.steampowered.com/subscriber_agreement/#4). Only use the runner if you accept the risk of an account ban. [AoE IV EULA](https://store.steampowered.com/eula/1466860_eula_0)

## Custom match settings

In The Crucible, choose **Custom** and play solo. Pick your civilisation, map and difficulty. The [first match guide](../README.md#first-match) uses Gold I. To match the benchmark settings, choose **Absurd** and open **Mutators → Customize** before pressing **Play**.

1. Click **Select All** to include all 22 mutators that add to your medal score.
2. Optionally untick **Anarchy**, **Desolation** and **Looks Like Rain**. They add no score on the tested build. You can also leave all 25 selected.
3. Click **Close** to save. The runner uses your lobby settings for each replay. To change them, return to the lobby and set up a new match.

| English | Traditional Chinese | Simplified Chinese |
|---|---|---|
| Mutators → Customize | 突變因子 → 自訂 | 异变因子 → 自定义 |
| Select All → Close | 全部選擇 → 關閉 | 选择全部 → 关闭 |
| Absurd | 荒謬 | 炼狱 |
| Daimyo Dynamics | 大名變革 | 大名风云 |
| Anarchy | 失序 | 秩序失衡 |
| Desolation | 荒蕪 | 穷山恶水 |
| Looks Like Rain | 快下雨了 | 天降甘霖 |

If Gold I takes too long on a lower difficulty, try Bronze I first. The runner stops the match rule after 20 minutes on the game clock if the medal has not been reached. [Scoring details](TESTING.md#mutator-scoring)

## Check first

Use a solo Custom match in a 16:9 window with `-dev`. Leave the first Boon visible, SCAR closed and the game unminimized. This checks the window and log without sending input.

```powershell
python crucible_farm.py run --background --medal gold --check
```

The background check reports **97 samples** and whether **Choose Later** is centered or beside **Reroll**. The chest normally animates while the match is paused. Before each SCAR setup, the runner checks for a changing image and a stable button layout. If the image stays identical across four reads, the runner stops before the shortcut. This check cannot rule out a later graphics failure.

After installing this update, close any old menu with **0** and reopen **Start Here.cmd** once. The new menu launches a fresh runner for every game action, so a later update to the detector takes effect on the next check or batch.

For a console test, the next command opens SCAR, sends diagnostic commands, checks the replies and closes it. The first Boon should remain paused.

```powershell
python crucible_farm.py run --background --medal gold --probe-scar
```

## Start a batch

This requests one Gold I win. The runner checks the game process, match type, map and Boon. The last match ends at the results screen. The same matches can earn Perk Points, advance the civilisation’s Talent Track and [level up your profile through account XP](TESTING.md#account-xp-verification).

```powershell
python crucible_farm.py run --background --medal gold --runs 1
```

| Choice | Effect |
|---|---|
| `--background` | Sends messages only to AoE IV. You can leave it in front or work in another app. |
| `--background --pause-when-viewing` | Restores the previous behavior. Input waits for another app to be in front. |
| `--wait-for-focus` | Keep AoE IV in front for setup and replay. You may switch away while the clock is running. |
| Neither switch | Uses foreground desktop input throughout. Return to the game within 60 seconds. |
| `--medal bronze`, `gold` or `diamond` | The menu defaults to Gold. The command line defaults to Diamond, which needs Absurd difficulty. |
| `--runs N` | Requests a positive number of wins. The default is 1. |
| `--rate 64`, `128` or `256` | Requests 8×, 16× or 32× game speed. The default is 256 (32×). Actual speed depends on the map and your PC. [Measured times](TESTING.md#game-clock-vs-real-time) |
| `--log PATH` | Select the current game's SCAR log if automatic detection fails. |
| `--backup` | Make one verified save backup before starting the batch. Off by default. |
| `--backup-dir PATH` | Enable the backup and choose its parent directory. |
| `--profile ID_OR_PATH` | Choose a profile for an optional backup. |

Choose either `--background` or `--wait-for-focus`, or omit both for foreground control. Use `python crucible_farm.py run --help` for all options. Keep the desktop awake and unlocked, the game unminimized and its panels unchanged.

In Background mode, switching between AoE IV and another app triggers a brief check. After about 0.4 seconds of stable focus the runner rechecks the game log and the next input target. It can continue if Windows reports no active window. You can leave the game in front through SCAR setup and replay. Leave the game controls alone while watching. The runner uses the same game window throughout and never switches to system keyboard or mouse input.

## What changes in the match

The runner verifies the solo Custom match and medal threshold through SCAR. It temporarily protects the Wonder, speeds up the simulation and attempts eligible side objectives. Diamond can increase the score rate after Gold. The runner waits for both the finish record and victory, then checks the results panel before replaying. The game calculates the payout. The runner cannot read or set the Perk Point balance.

Each batch writes a text log under `logs`. With an optional backup, look for `farm.log` in the backup folder. The log records the initial game window size. The map appears in each run heading. The time beside **WON** covers setup through the result. For a comparison that includes replay and loading, measure from the start of one run to the start of the next.

When **Play Again** leaves the same result visible in background mode, the runner waits 30 active seconds before one possible retry. Focus pauses do not count toward that wait. It checks for both **Play Again** and **Exit** on successive frames and rechecks the original win in the game log before pressing. A load event cancels the retry. The separate **Play** button is only eligible after a load starts. If replay stops, check the remaining count and use menu **2** only if the last victory is still open.

## Stop a match rule

1. Hold **F12** to stop the desktop runner. Read the last message in the terminal or log. A match already underway can still finish.
2. If the runner warns that its rule may still be active and the same match is running, open SCAR with Alt + Shift + the grave key left of 1 on a US keyboard.
3. Enter `CrucibleFarm_Stop()` once and press Enter. Close the console with the same shortcut. This removes the active rule and restores the saved simulation settings. Completed rewards and objectives remain.

If the runner stopped at the **first Boon** and the clock never started, close SCAR if open. Leave **Choose Later** and **Reroll** untouched. After updating the files, exit the old launcher with **0** and reopen **Start Here**. Use **1** to restart from the frozen panel. The runner checks for an unfinished rule from that match and confirms it stopped before setting up the next attempt. Use one runner at a time.

The runner looks for a centered **Choose Later** or the left button when **Reroll** is available. It checks the layout again before pressing. If the layout changes, it stops without pressing a different button.

After SCAR closes, the runner waits up to 15 seconds for **Choose Later** on the same match. It reports a delay after five seconds. During this wait it reads the screen and log without repeating the shortcut or clicking. Hold **F12** to stop.

An exited command is finished. Count the confirmed wins in its log and start a new command for the remainder. For example, if six of thirteen wins finished before the next Boon stalled, use **1** with seven wins from that frozen Boon. If you finish one more match separately and are looking at its victory screen, use **2** with six additional wins.

## Continue from a victory

Leave **Play Again** visible in the same session. Select the same medal. The previous win is excluded. This example asks for one more.

```powershell
python crucible_farm.py run --background --medal gold --from-debrief --runs 1
```

If a replay is waiting at **Play**, check the terminal first. The runner can try a stable button up to three times. After it stops, you can press Play manually and start at the next Boon with the remaining count.

## Save a reward receipt

Leave the results screen open until the numbers settle. With a matching medal, this checks the last win and saves the reward table from the game window to `reports`. It sends no game input and preserves existing receipts.

```powershell
python crucible_farm.py run --background --medal gold --receipt
```
