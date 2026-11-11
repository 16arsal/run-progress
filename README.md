# Run Progress

**A qualifying lap for every agent run.** Run Progress is a skill for [Claude Code](https://claude.com/claude-code) and [Codex](https://openai.com/codex) that opens a small Formula 1-style timing window on your Mac while the agent works. The agent splits its task into sectors with time estimates. The window then shows which sector it is on, how long it has taken, and whether it is ahead of or behind the estimate.

![Run Progress window running a lap](docs/lap.gif)

## Why

A long agent run is a black box: a spinner and a scrolling log. Run Progress turns the agent's plan into something you can read at a glance from across the room, without opening the chat.

## Reading the window

| What you see | Meaning |
| --- | --- |
| **S1, S2, S3…** | The sectors (checkpoints) the agent planned before starting |
| **X1, X2…** | Extra sectors the agent added mid-run when it found new work |
| 🟪 **Purple** | The finished sector that beat its estimate by the widest margin, the fastest of the lap |
| 🟩 **Green** | On time (finished) or on pace (still running) |
| 🟨 **Yellow** | Over its estimate |
| ⬜ **Gray** | No estimate to compare against |
| **+0:11** in the header | Total time over estimate, across all sectors |
| The car | Progress through the lap; it reaches the chequered flag when the run finishes |

Click any sector to read its estimate and elapsed time. **GO LIVE** jumps back to the sector being worked on. The timer pauses while the agent waits for your approval.

The bottom line plays real F1 team radio, rotating every few seconds.

## Requirements

- macOS
- Python 3.8 or newer
- The Apple Swift compiler, from Xcode or its Command Line Tools (`xcode-select --install`)

## Try the demo

No agent account needed. From this folder:

```sh
./demo.sh
```

A run plays out with sectors coming in purple, green and yellow, two extra sectors, and the flag at the end. Close the window with its red button.

## Install

Copy the `run-progress` folder into your agent's skills folder. If a `run-progress` skill already exists there, move it aside first.

**Claude Code**

```sh
mkdir -p ~/.claude/skills
cp -R run-progress ~/.claude/skills/
```

**Codex**

```sh
mkdir -p ~/.agents/skills
cp -R run-progress ~/.agents/skills/
```

## Use it

Send `/run-progress` in Claude Code or `$run-progress` in Codex, followed by your task:

```text
Build a small Pomodoro timer page and check the buttons work. /run-progress
```

The agent plans its sectors, opens the window and advances it as it works.

### Keep it on for a whole chat (optional)

Install the hooks once, and every later prompt in a chat where you've used the skill gets its own fresh lap automatically:

```sh
python3 ~/.claude/skills/run-progress/scripts/progress.py install-hooks claude
python3 ~/.agents/skills/run-progress/scripts/progress.py install-hooks codex
```

The installer keeps any other hooks you already have. In Codex desktop, review and trust the new entries in **Settings > Hooks**; in the Codex CLI, use `/hooks`. Then start a fresh chat.

- **Turn it off for a chat:** send `/run-progress off` (or `$run-progress off`) on its own.
- **Remove the hooks:** rerun the install command with `--remove` at the end.

More detail is in [run-progress/references/hooks.md](run-progress/references/hooks.md).

## How it works

- `run-progress/SKILL.md` tells the agent how to plan sectors, give estimates and report progress.
- `run-progress/scripts/progress.py` is the helper the agent calls (`start`, `plan`, `advance`, `extend`, `begin`, `status`, `finish`). It writes each run's state as JSON.
- `run-progress/scripts/ProgressWindow.swift` is the window. It is compiled with `swiftc` the first time it is needed and rebuilt only when the source changes.

Everything stays on your machine. State lives in `~/Library/Application Support/Run Progress` (set `RUN_PROGRESS_DIR` to move it). Nothing is sent anywhere.

## Uninstall

1. If you installed hooks, rerun the install command with `--remove`.
2. Delete the skill folder (`~/.claude/skills/run-progress` or `~/.agents/skills/run-progress`).
3. Optionally delete `~/Library/Application Support/Run Progress`.

## Credits

The radio lines come from Formula 1's own articles on [memorable team radio](https://www.formula1.com/en/latest/article/sweary-outbursts-emotional-celebrations-and-cheeky-jokes-12-of-the-most.1dNv0yv1Dx6C1jX3gYPjCS), [Kimi Räikkönen's radio](https://www.formula1.com/en/latest/article/watch-just-leave-me-alone-the-ultimate-kimi-raikkonen-team-radio-collection.xWAYjOM6avYZuELwCOS4m) and the [2025 alternative awards](https://www.formula1.com/en/latest/article/funniest-moment-best-radio-message-and-much-more-f1s-2025-alternative-awards.1IRqxCvFzhvzMJQmMdQwpp). This project is not affiliated with Formula 1, Anthropic or OpenAI.

## License

[MIT](LICENSE)
