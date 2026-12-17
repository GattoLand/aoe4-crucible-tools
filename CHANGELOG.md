# Changelog

## 0.1.0-beta.1

First Windows beta for the Steam edition of Age of Empires IV.

> [!WARNING]
> **Use at your own risk.** The runner changes saved progression and can put your Steam account at risk. Review [Steam’s automation rules](https://store.steampowered.com/subscriber_agreement/#4) and the [AoE4 EULA](https://store.steampowered.com/eula/1466860_eula_0). You can use the screen check and save tools independently.

- Open **Start Here.cmd** to check the game screen, choose a solo Custom batch or continue from a confirmed victory.
- Review the boxed settings and win count before starting or continuing. Press **Enter** to proceed or **Q** to go back.
- Find separate **Play** and **Tools** sections, numbered setup steps and a progress section for each match. Find detailed diagnostics in the session log.
- See the map in every run heading, the initial client size in the log and the number of wins left if a replay stops.
- Retry a missed **Play Again** once in background mode after checking the original win and result buttons. See the 1080p comparison in the test results.
- Choose Bronze I, Gold I or Diamond I on eight maps. Diamond I requires Absurd difficulty.
- Watch the game or use another app in Background mode. The runner rechecks the game after a focus change and continues in either window state. Use `--background --pause-when-viewing` to keep the earlier pause behavior.
- Detect **Choose Later** beside **Reroll** as well as in the center. Check that the button stays in place before pressing it.
- Distinguish blue scenery in the gap between buttons. Report the detected position and stop before the SCAR shortcut if the Boon image stays unchanged.
- Load the current runner from disk for each menu action. Close and reopen any older launcher after installing this update.
- Show the menu revision. After SCAR closes, allow up to 15 seconds for the same Boon to return and stop if the match or rule changes.
- Find save files, compare snapshots, verify backups and restore working copies. Try the recovery demo without a game profile.
- See [test results and limits](docs/TESTING.md) for the live and simulated checks.
