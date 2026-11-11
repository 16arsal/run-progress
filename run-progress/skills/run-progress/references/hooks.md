# Keep Run Progress on for a chat

Run Progress uses local lifecycle hooks to remember the chat. It needs macOS, Python 3, and the Apple Swift compiler.

Installed as the Claude Code plugin (`run-progress@16arsal`)? The hooks come with the plugin: skip the commands below for Claude Code. Otherwise, install them once after installing or upgrading the skill.

```sh
# Replace <skill-folder> with the installed run-progress directory.
python3 "<skill-folder>/scripts/progress.py" install-hooks codex
python3 "<skill-folder>/scripts/progress.py" install-hooks claude
```

The installer builds the window and adds or replaces its own entries while preserving other hooks. In Codex desktop, open **Settings > Hooks** and review and trust the new entries. In the Codex CLI, use `/hooks` to review them. Start a fresh local chat after setup.

- **On:** Send `$run-progress` in Codex or `/run-progress` in Claude Code once, with or without a task. If the skill starts manually inside a Codex chat with a chat ID, that also enables tracking. Every later prompt in the same chat starts automatically, closes the previous popup, and opens a fresh run with a plan and estimates for the new request. Other chats stay off until you enable them.
- **Off:** Send `$run-progress off` or `/run-progress off` by itself. Closing the window dismisses it until the next prompt.
- **Remove the hooks:** Rerun the installation command for your agent with `--remove` appended. You can still use the skill for one prompt at a time.

The display follows the active sector. Click a sector to inspect its estimate and elapsed time, then use **Go Live** to return to the active sector. Labels beginning with **X** mark extra work. Purple goes to the completed sector that beat its estimate by the largest proportion. Green means on time or on pace, yellow means over estimate, and gray marks sectors without a comparison. The time marked with **+** in the header is total overtime across sectors.

The sector timer pauses during hook-reported approvals. Claude Code can omit its completion hook on a manual interrupt, in which case the next prompt or session end clears that run.

The rotating radio clips are sourced from Formula 1’s [memorable team radio messages](https://www.formula1.com/en/latest/article/sweary-outbursts-emotional-celebrations-and-cheeky-jokes-12-of-the-most.1dNv0yv1Dx6C1jX3gYPjCS), [Kimi Räikkönen radio collection](https://www.formula1.com/en/latest/article/watch-just-leave-me-alone-the-ultimate-kimi-raikkonen-team-radio-collection.xWAYjOM6avYZuELwCOS4m), and [2025 alternative awards](https://www.formula1.com/en/latest/article/funniest-moment-best-radio-message-and-much-more-f1s-2025-alternative-awards.1IRqxCvFzhvzMJQmMdQwpp).
