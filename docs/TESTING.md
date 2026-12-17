# Compatibility and test results

[Start Here](../README.md) · [Runner commands](RUNNER.md)

## Account XP verification

On 14–17 December 2026, we compared solo Custom wins with the XP reported by the game and the subsequent account profile updates. The profile level rose as account XP accumulated. Perk Points and civilisation Talent progress appear separately in The Crucible.

| Medal | Wins with matching profile updates | Account XP per win |
|---|---:|---:|
| Gold I | 1,033 | 225 |
| Bronze I | 2 | 215 |

We counted each run once, even when the live and archived logs contained the same session. We matched the runner’s finish marker and the game’s win event to the match result and the change in the profile’s XP total. We excluded one additional Gold I win because its profile update was missing. Two Bronze wins are too few to predict a typical payout.

The Gold I sample includes all 32 wins in the eight-map comparison and a later 200-win batch on Daimyo Dynamics. That batch earned **45,000 account XP** in 20,412.8 seconds, including 199 replays. Its measured rate was **7,936 XP per hour**. The [benchmark table](../README.md#gold-i-benchmarks) estimates hourly rates using shorter samples. Rewards and timings may vary by game version and settings.

## Mutator scoring

Age of Empires IV **17.1.12465.0** listed 25 mutators in the Custom menu. We checked the list in `tuning_presentation.xml` against the game’s counting rules in `rogue_mutators.scar` and the score calculation in `rogue_conqueror.scar`. All 32 benchmark matches logged **22** mutators toward scoring.

Each counted mutator adds 5% of the base medal score at a given game time and difficulty. The bonuses add together. With all 22, the multiplier is `1 + 22 × 0.05 = 2.10`. Anarchy and Desolation apply their effects without increasing the count. Looks Like Rain also has no scoring increment. See the [official Custom mode overview](https://www.ageofempires.com/news/the-crucible-reforged-in-aoe-iv/) and an [independent player test](https://forums.ageofempires.com/t/i-tested-all-25-crucible-custom-mode-mutators-individually-and-stacked-here-are-the-exact-score-multipliers-3-mutators-give-0/291649). Future updates could change which mutators count.

Gold I requires 6,800 medal score. The game calculates Perk Points separately. The reward table in `default_reward.xml` gives Absurd a 1.79× difficulty multiplier. The [Gold I results](#gold-i-on-eight-maps) show how the game awarded 284 Perk Points with two side objectives and no daily bonus.

## Game clock vs real time

In solo Custom the game reported a normal simulation rate of 8. The runner requests 256 by default, or 32 times that rate. We measured the time between the **00:10** and **07:10** game-clock entries in the logs. This gives 420 seconds of gameplay per match, excluding the console, results screen and replays.

| Map | Game time | Mean real time | Measured speed |
|---|---:|---:|---:|
| Daimyo Dynamics | 420 s | 36.90 s | 11.38× |
| Forest Lords | 420 s | 42.31 s | 9.93× |
| Contested Coastline | 420 s | 46.65 s | 9.00× |
| Thunder & Trumpets | 420 s | 46.12 s | 9.11× |
| Sea Raiders | 420 s | 52.08 s | 8.06× |
| Watch Your Steppe | 420 s | 51.52 s | 8.15× |
| Lost Desert | 420 s | 54.95 s | 7.64× |
| Invasion on the Isthmus | 420 s | 60.42 s | 6.95× |

For each map, we divided 420 seconds by the unrounded mean real time across four matches. Over all 32 matches the same interval averaged 48.87 seconds, or 8.59× normal speed. The [full cycle timings](../README.md#gold-i-benchmarks) include the time outside the battle.

## Gold I on eight maps

The [latest comparison](../README.md#gold-i-benchmarks) ran on 16 December 2026 with runner 2026-12-16.2, Age of Empires IV 17.1.12465.0, a Ryzen 7 9800X3D and a GeForce RTX 5070 Ti. The monitor was 3840 × 2160. The **game window was 1920 × 1080**. All batches used solo Custom, Absurd, Jeanne d’Arc, 22 scoring mutators, the same active mutators and rate 256.

The runner handled four consecutive matches per map in Background mode. Map selection happened in the foreground between batches. All 32 wins matched separate single-player victories in the game log. Each recorded a Gold I trigger score of 6,809 and two side objectives. All 24 same-map replays needed one click each on **Play Again** and **Play**. A separate recovery from an earlier result took 26.2 seconds and is excluded from the timings.

| Map | Mean match | Cycle range | Median cycle | Mean win to win | Four wins |
|---|---:|---:|---:|---:|---:|
| Daimyo Dynamics | 71.07 s | 94.88–97.36 s | 96.18 s | 97.15 s | 360.48 s |
| Forest Lords | 76.33 s | 102.06–103.26 s | 103.24 s | 102.93 s | 385.01 s |
| Contested Coastline | 80.99 s | 107.04–110.51 s | 107.51 s | 108.27 s | 406.43 s |
| Thunder & Trumpets | 80.72 s | 106.47–113.08 s | 106.49 s | 107.68 s | 405.66 s |
| Sea Raiders | 87.31 s | 109.07–115.36 s | 111.05 s | 111.84 s | 423.86 s |
| Watch Your Steppe | 86.49 s | 112.13–117.98 s | 113.30 s | 113.77 s | 429.85 s |
| Lost Desert | 90.48 s | 114.26–120.83 s | 116.12 s | 117.33 s | 442.27 s |
| Invasion on the Isthmus | 96.09 s | 143.75–145.88 s | 143.94 s | 144.14 s | 529.12 s |

The mean match time here includes all four wins. The README pairs each of the first three matches with its replay, so its match average can differ slightly. The cycle range and median cover those three intervals. The win-to-win measurement uses consecutive results screens, which includes the final match and excludes the first. The four-win total includes all three replays.

Daimyo led under both timing methods. Contested Coastline and Thunder & Trumpets traded places when measured between results screens. Their difference of 0.33 seconds per cycle is too small to draw a firm conclusion from three cycles. Each map ran in one batch, so changes in background workload could affect the order.

The last debrief on every map showed **284 Perk Points**. Survival awarded 59, the medal 80, side objectives 20 and difficulty 125. The daily bonus was zero. We checked Perk Points on each map’s final debrief and verified account XP on every win. To estimate hourly rates, we divided 3,600 by the unrounded mean cycle time in seconds, then multiplied by 284 for Perk Points or 225 for account XP.

### Longer Daimyo sessions

On 16–17 December, four additional batches completed 135 wins on Daimyo Dynamics with the same window size, difficulty, active mutators and runner version. These batches used different civilisations from the eight-map comparison. They are separate from the ranking.

| Batch | Wins | Full cycles | Mean cycle |
|---|---:|---:|---:|
| 1 | 30 | 29 | 99.49 s |
| 2 | 35 | 34 | 106.05 s |
| 3 | 35 | 34 | 100.43 s |
| 4 | 35 | 34 | 104.83 s |
| **Combined** | **135** | **131** | **102.82 s** |

Across the 131 completed cycles, the median was 100.70 s. One loading screen required a second **Play** click. No **Play Again** retry was needed. The combined mean weights every completed cycle equally.

## Earlier 1440p comparison

The live results below came from one Windows PC running the Steam edition. The original eight-map comparison used Age of Empires IV 17.1.12465.0, Steam build 27160563, a 2560 × 1440 window and solo Custom on Absurd. Only Lost Desert also had a documented 3840 × 2160 pair. Other builds, interface languages, window layouts and PC loads may produce different behavior.

**Earlier background mode.** A command-line batch on Daimyo Dynamics finished 20 Gold I wins in 33 minutes 51 seconds. All 19 replays needed one Play click. The game log showed 20 separate victories. Bringing the game forward during SCAR setup paused input for about four seconds. After switching away, setup resumed. This behavior remains available with `--background --pause-when-viewing`.

**Maps.** Every map below completed two Gold I wins. The times include setup, both matches, the first replay and both results screens. They exclude the initial load from the lobby. The first six rows are uninterrupted pairs. Each map was tested separately. One replay per pair is too small a sample to rank performance on other systems.

| Map | Two wins | Observation |
|---|---:|---|
| Daimyo Dynamics | 170.1 s | Foreground |
| Thunder & Trumpets | 182.3 s | Foreground |
| Watch Your Steppe | 184.3 s | Foreground |
| Contested Coastline | 185.8 s | Foreground |
| Lost Desert | 189.0 s | Foreground |
| Forest Lords | 190.6 s | No wait with the focus option enabled |
| Invasion on the Isthmus | 229.8 s | Includes a focus wait |
| Sea Raiders | Interrupted | Resumed from the first win after a debrief timeout |

The comparison used 22 scoring mutators. Each pair earned 568 Perk Points in that setup. Check the results screen for your payout. The separate 20-win background test verified wins and elapsed time only.

## Earlier background timing at 1920 × 1080

Three Gold I sessions used solo Custom on Absurd, rate 256 and the same runner revision. The game log confirmed 194 distinct wins. A match starts at the first Boon and ends at the debrief. A cycle runs from the start of one match to the start of the next, including replay. Only completed cycles enter the cycle average.

| Map | Wins | Mean match | Completed cycles | Mean cycle |
|---|---:|---:|---:|---:|
| Daimyo Dynamics | 30 | 75.06 s | 29 | 98.53 s |
| Forest Lords | 111 | 76.35 s | 110 | 101.85 s |
| Contested Coastline | 53 | 81.08 s | 52 | 105.82 s |

The first 30 wins on Daimyo took 48 min 51 s. The first 30 on Forest Lords took 49 min 50 s. The sessions differed in tech trees and time of day. The other five maps lack comparable long 1080p sessions. Timing depends on the game setup and PC workload.

The Forest Lords session stopped after a focus switch just after Play Again. The previous result was still visible and the game logged no new load. Coastline stopped after a new match initialized without a confirmed first Boon. These failed transitions are outside the cycle averages.

## Background mode and replay recovery

In version 2026-12-16.2, a simulated 20-win batch continued sending messages to the same game window during foreground visits at SCAR setup, Choose Later, Play Again and Play. The earlier pause behavior passed the same simulation separately. Tests also covered an inactive desktop with no foreground window, restoring a minimized game, pointer confinement, rechecking buttons and a changed game process.

The updated runner completed a simulated 150-win batch with the initial replay ignored after win 111. Separate offline checks covered a focus change after mouse-up, a delayed load, another victory in the log, missing buttons and a permanent failure. The **Play Again** retry has yet to be confirmed during a live interruption.

## First Boon with two buttons

On 15 December 2026, a background test on Daimyo Dynamics used a 2560 × 1440 window with the Traditional Chinese interface. The original click landed in the gap between **Choose Later** and **Reroll**. The updated runner cleared the interrupted setup and clicked the left button. One Gold I win took 66.2 seconds from setup to the results screen and earned 284 points, including two side objectives and no daily bonus. The screen check confirmed that the batch could continue from this win.

An earlier attempt stopped while checking whether SCAR had closed. The console detection change for dark terrain was tested offline using measurements from the successful run and simulated changes to the chest glow. The simulated 20-win test alternates between centered and paired buttons.

In a later match, blue terrain was visible between the buttons. A read-only screen check initially rejected the layout. After switching to a color comparison across the button fill and gap, the check identified **Choose Later** on the left and confirmed an updating image. This latest check sent no game input. Automated tests cover the blue gap, static images, slow updates and refreshing the runner while the menu stays open.

## Recovery after SCAR closes

An older launcher stopped after six wins when the next Boon was missing for five seconds. The paused panel was visible again by the time it was inspected. The updated runner cleared the interrupted setup and completed the seventh win in 70.3 seconds. The victory check confirmed that a new batch could start from this screen. The original five-second disappearance was not reproduced live.

The simulated 13-win test hides the seventh Boon for seven seconds after SCAR closes. It verifies one shortcut cycle and one Choose Later click per win. Separate tests check a longer timeout, a changed match and a stopped rule.

## Offline checks

Open PowerShell in the project directory. These checks use simulated game controls and temporary files. No live match or game input is needed.

```powershell
python -B -m unittest discover -s tests
python tools/verify_recovery.py
```

The Windows suite includes launcher choices, Enter to start, Q to return, a simulated 20-win session, replay checks, cursor safety, log parsing, backup integrity and recovery. The Windows launcher test skips on other operating systems.

If a Lua interpreter is already available, the optional script exercises the SCAR logic with 24 simulated map and medal combinations.

```powershell
lua tests/test_farm_scar.lua
```

## Known limits

- Automated play is restricted to solo Custom. The game must already be open at the first Boon or a confirmed previous victory.
- All eight maps have live background results at 1080p. Only Daimyo Dynamics, Forest Lords and Contested Coastline have longer background sessions. The 4K results cover Lost Desert only.
- Game updates can change the log format, SCAR functions, buttons and scores. Use the screen check before starting a batch.
- The launcher needs an awake, unlocked desktop. Minimized windows can block capture or pause input.
- Save recovery targets a working copy. Live profile replacement, cloud synchronization conflicts and direct point editing are outside this tool's support.
