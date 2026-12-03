# Run Progress

Follow a Claude Code or Codex run on a small macOS timing board. Each step has an estimate, a running clock and a finish time. When the agent adds work, a new sector appears on the board.

[Try the demo](#try-the-demo) · [Install the skill](#install) · [Read the timing board](#reading-the-window)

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

### Claude Code (plugin, recommended)

In Claude Code, run:

```text
/plugin marketplace add 16arsal/run-progress
/plugin install run-progress@16arsal
```

Or from your terminal:

```sh
claude plugin marketplace add 16arsal/run-progress
claude plugin install run-progress@16arsal
```

The plugin includes the skill and its hooks, so there is nothing else to set up. Start a fresh chat afterwards.

To update later, run `claude plugin update run-progress@16arsal`.

> **Installed it by hand before?** Remove the old copy so it doesn't run twice: run `python3 ~/.claude/skills/run-progress/scripts/progress.py install-hooks claude --remove`, then delete `~/.claude/skills/run-progress`.

### Codex (manual)

From a clone of this repo, copy the skill folder and install its hooks:

```sh
mkdir -p ~/.agents/skills
cp -R run-progress/skills/run-progress ~/.agents/skills/
python3 ~/.agents/skills/run-progress/scripts/progress.py install-hooks codex
```

In Codex desktop, review and trust the new entries in **Settings > Hooks**; in the Codex CLI, use `/hooks`. The installer keeps any other hooks you already have.

### Claude Code (manual, without the plugin system)

```sh
mkdir -p ~/.claude/skills
cp -R run-progress/skills/run-progress ~/.claude/skills/
python3 ~/.claude/skills/run-progress/scripts/progress.py install-hooks claude
```

## Use it

Send `/run-progress` in Claude Code or `$run-progress` in Codex, followed by your task:

```text
Build a small Pomodoro timer page and check the buttons work. /run-progress
```

The agent plans its sectors, opens the window and advances it as it works. From then on, every prompt in that chat gets its own fresh lap automatically. Other chats stay off until you use the command there.

- **Turn it off for a chat:** send `/run-progress off` (or `$run-progress off`) on its own.
- **Close the window:** use its red button; it comes back with the next prompt.

More detail is in [hooks.md](run-progress/skills/run-progress/references/hooks.md).

### Show a GitHub pull request in the window

With GitHub CLI (`gh`) installed and signed in, use the ID printed by `progress.py start` to show a pull request in an active run. From the repository checkout, run:

```sh
python3 run-progress/skills/run-progress/scripts/progress.py github-pr "$RUN_ID" 16arsal/run-progress 3
```

Set `RUN_ID` to your run ID first. The command reads the pull request once from GitHub.com and displays its number, state (draft, open, closed, or merged), and title. Run it again to refresh.

### Remove manually installed hooks

Run the command for your agent before removing the copied skill folder.

```sh
# Codex
python3 ~/.agents/skills/run-progress/scripts/progress.py install-hooks codex --remove

# Claude Code
python3 ~/.claude/skills/run-progress/scripts/progress.py install-hooks claude --remove
```

These commands remove the manually installed Run Progress hooks and keep your other hooks. For the Claude Code plugin, use `claude plugin uninstall run-progress@16arsal`.

## How it works

```text
.claude-plugin/marketplace.json      this repo as a Claude Code plugin marketplace
run-progress/                        the plugin
├── .claude-plugin/plugin.json       name, version, author
├── hooks/hooks.json                 keeps the window in step with the chat
└── skills/run-progress/             the skill itself (what Codex users copy)
    ├── SKILL.md                     tells the agent how to plan sectors and report progress
    ├── references/hooks.md
    └── scripts/
        ├── progress.py              the helper the agent calls: start, plan, advance, extend, begin, status, finish
        └── ProgressWindow.swift     the window, compiled with swiftc on first use
```

Hooks only act in chats where you've turned Run Progress on. Run state stays on your machine. It lives in `~/Library/Application Support/Run Progress` (set `RUN_PROGRESS_DIR` to move it). Only the optional `github-pr` command contacts GitHub, using the supplied repository and pull request number.

## Uninstall

- **Plugin:** `claude plugin uninstall run-progress@16arsal`
- **Manual install:** rerun the `install-hooks` command with `--remove`, then delete the skill folder (`~/.claude/skills/run-progress` or `~/.agents/skills/run-progress`).
- Optionally delete `~/Library/Application Support/Run Progress`.

## Contributing

Run the state and hook tests from the repository root:

```sh
python3 -m unittest discover -s tests -v
```

The tests use temporary sessions and a stand-in for the window. They cover overlapping writes, interrupted saves, approval timing and upgrades from older sessions.

Issues and pull requests are welcome. Run `./demo.sh` to see the window without an agent, and `claude plugin validate ./run-progress` to check the plugin before opening a pull request.

## Credits

The radio lines come from Formula 1's own articles on [memorable team radio](https://www.formula1.com/en/latest/article/sweary-outbursts-emotional-celebrations-and-cheeky-jokes-12-of-the-most.1dNv0yv1Dx6C1jX3gYPjCS), [Kimi Räikkönen's radio](https://www.formula1.com/en/latest/article/watch-just-leave-me-alone-the-ultimate-kimi-raikkonen-team-radio-collection.xWAYjOM6avYZuELwCOS4m) and the [2025 alternative awards](https://www.formula1.com/en/latest/article/funniest-moment-best-radio-message-and-much-more-f1s-2025-alternative-awards.1IRqxCvFzhvzMJQmMdQwpp). This project is not affiliated with Formula 1, Anthropic or OpenAI.

## License

[MIT](LICENSE)
