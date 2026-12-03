#!/usr/bin/env python3
"""Local progress state and lifecycle adapters for Codex and Claude Code."""

import argparse
from contextlib import contextmanager
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
import tempfile
import time
import uuid


SCRIPT = Path(__file__).resolve()
ROOT = Path(os.environ.get("RUN_PROGRESS_DIR") or
            Path.home() / "Library/Application Support/Run Progress")
RUN_ID = re.compile(r"[0-9a-f]{32}")
INVOCATION = r"(?:[\$/]run-progress|\[\$run-progress\]\([^\r\n]+?\))"
MARKER = re.compile(rf"(?:^|\s){INVOCATION}(?=\s|$)", re.IGNORECASE)
DISABLE = re.compile(rf"^\s*{INVOCATION}\s+off\s*$", re.IGNORECASE)
ACTIVE = {"working", "approval"}
AGENTS = ("codex", "claude")
TOOL_ACTIVITY = {
    "Bash": "Running a command",
    "exec_command": "Running a command",
    "Read": "Reading files",
    "Grep": "Searching files",
    "Glob": "Finding files",
    "Edit": "Editing files",
    "Write": "Writing files",
    "apply_patch": "Editing files",
    "WebSearch": "Searching the web",
    "WebFetch": "Reading a web page",
}
EVENTS = {
    "codex": ("UserPromptSubmit", "PreToolUse", "PostToolUse",
              "PermissionRequest", "Stop", "Interrupt", "SessionEnd"),
    "claude": ("UserPromptSubmit", "PreToolUse", "PostToolUse", "PostToolUseFailure",
               "PermissionRequest", "Stop", "StopFailure", "SessionEnd"),
}


def atomic_write(path, data, indent=None):
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as file:
        temp = Path(file.name)
        try:
            json.dump(data, file, ensure_ascii=False, indent=indent)
            if indent:
                file.write("\n")
            file.flush()
            os.replace(temp, path)
        finally:
            temp.unlink(missing_ok=True)


@contextmanager
def locked():
    ROOT.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (ROOT / "state.lock").open("a") as file:
        fcntl.flock(file, fcntl.LOCK_EX)
        yield


def load(path):
    try:
        return json.loads(path.read_text())
    except FileNotFoundError:
        return None


def run_path(run_id):
    if not RUN_ID.fullmatch(run_id):
        raise ValueError("Invalid progress run ID")
    return ROOT / f"{run_id}.json"


def create_run(agent):
    run_id = uuid.uuid4().hex
    now = time.time()
    atomic_write(run_path(run_id), {
        "agent": agent, "started": now, "updated": now, "state": "working",
        "activity": "Starting", "steps": [], "completed": [],
    })
    return run_id


def checkpoints(run):
    return run["steps"] + run.get("extra_steps", [])


def next_checkpoint(run):
    return next((step for step in checkpoints(run) if step not in run["completed"]), None)


def current_checkpoint(run):
    return run.get("current_step") or next_checkpoint(run)


def save_checkpoint_time(run, now):
    step = current_checkpoint(run)
    since = run.get("checkpoint_since")
    if step and since is not None:
        end = run.get("approval_since", now)
        durations = run.setdefault("checkpoint_durations", {})
        durations[step] = durations.get(step, 0) + max(0, end - since)


def step_name(value):
    return " ".join(value.split())[:90]


def set_run_state(run, state, activity, now):
    if state == "approval":
        run.setdefault("approval_since", now)
    elif state == "working":
        paused_at = run.pop("approval_since", None)
        if paused_at is not None and "checkpoint_since" in run:
            run["checkpoint_since"] += now - max(paused_at, run["checkpoint_since"])
    run.update(state=state, activity=activity, updated=now)


def build_viewer():
    if sys.platform != "darwin":
        raise ValueError("The progress window currently requires macOS")
    source = SCRIPT.with_name("ProgressWindow.swift")
    binary = ROOT / "ProgressWindow"
    stamp = ROOT / "viewer-build.json"
    version = {"source": hashlib.sha256(source.read_bytes()).hexdigest()}
    if binary.is_file() and load(stamp) == version:
        return binary
    temporary = ROOT / f"ProgressWindow-{uuid.uuid4().hex}"
    try:
        result = subprocess.run(
            ["/usr/bin/swiftc", "-O", str(source), "-o", str(temporary)],
            capture_output=True, text=True, timeout=90, check=False,
        )
        if result.returncode != 0:
            raise ValueError(result.stderr.strip() or "Swift could not build the viewer")
        temporary.replace(binary)
        atomic_write(stamp, version)
    finally:
        temporary.unlink(missing_ok=True)
    return binary


def show(source, *, chat=None, window_lock=None):
    binary = ROOT / "ProgressWindow"
    if not binary.is_file():
        raise ValueError("Prepare the window with 'prepare' before enabling hooks")
    command = [str(binary), str(source)]
    if chat is not None:
        command.extend([str(chat), str(window_lock)])
    subprocess.Popen(
        command,
        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        start_new_session=True,
    )


def github_pr_status(repository, number):
    if not re.fullmatch(r"[A-Za-z0-9-]+/[A-Za-z0-9_.-]+", repository) or repository.split("/")[1] in {".", ".."}:
        raise ValueError("Supply a GitHub repository as OWNER/REPO")
    if number < 1:
        raise ValueError("Supply a positive pull request number")
    try:
        result = subprocess.run(
            ["gh", "api", "--hostname", "github.com", f"repos/{repository}/pulls/{number}"],
            capture_output=True, text=True, timeout=20, check=True,
        )
    except FileNotFoundError:
        raise ValueError("Install GitHub CLI (gh) to use github-pr") from None
    except subprocess.CalledProcessError as error:
        raise ValueError(error.stderr.strip() or "GitHub pull request lookup failed") from None
    pull = json.loads(result.stdout)
    if (not isinstance(pull, dict) or not isinstance(pull.get("title"), str)
            or pull.get("state") not in ("open", "closed") or type(pull.get("merged")) is not bool):
        raise ValueError("Unexpected GitHub pull request response")
    state = "merged" if pull["merged"] else pull["state"]
    if state == "open" and pull.get("draft") is True:
        state = "draft"
    return f"PR #{number} ({state}): {pull['title']}"


def update_run(run_id, action, values):
    with locked():
        path = run_path(run_id)
        run = load(path)
        if run is None:
            raise ValueError("Unknown progress run")
        if run["state"] not in ACTIVE:
            return
        now = time.time()
        if action in {"plan", "extend"}:
            steps = [step_name(value) for value in values.steps]
            if any(not step for step in steps) or len(set(steps)) != len(steps):
                raise ValueError("Checkpoints must be nonempty and distinct")
            if values.seconds is not None and (len(values.seconds) != len(steps)
                                               or any(not 0 <= s <= 86400 for s in values.seconds)):
                raise ValueError("Supply one budget in seconds per checkpoint (0 for unknown)")
            if action == "plan":
                if run["steps"]:
                    if steps == run["steps"] and values.seconds in (None, run.get("seconds")):
                        return
                    raise ValueError("The original plan is already set. Use 'extend' for extra work.")
                if len(steps) > 30:
                    raise ValueError("Use at most 30 original checkpoints")
                run["steps"] = steps
                run["seconds"] = values.seconds
                run["checkpoint_since"] = now
            else:
                if not run["steps"]:
                    raise ValueError("Set the original plan before adding extra work")
                if set(steps) & set(run["steps"]):
                    raise ValueError("Give extra checkpoints names distinct from the original plan")
                extra = run.setdefault("extra_steps", [])
                new = [step for step in steps if step not in extra]
                if not new:
                    return
                if next_checkpoint(run) is None:
                    run["checkpoint_since"] = now
                extra.extend(new)
                if values.seconds is not None:
                    estimates = run.setdefault("extra_seconds", {})
                    estimates.update((step, seconds) for step, seconds in zip(steps, values.seconds)
                                     if step in new)
            run.pop("note", None)
            run["activity"] = current_checkpoint(run) or "Preparing response"
        elif action == "begin":
            step = step_name(values.step)
            if step in run["completed"] or (step != next_checkpoint(run)
                                            and step not in run.get("extra_steps", [])):
                raise ValueError("Begin the next original checkpoint or an open extra checkpoint")
            if step == current_checkpoint(run):
                return
            save_checkpoint_time(run, now)
            run.update(current_step=step, checkpoint_since=now, activity=step)
            run.pop("note", None)
        elif action == "advance":
            current = current_checkpoint(run)
            step = step_name(values.step) if values.step else current
            if step is None:
                raise ValueError("There is no open checkpoint")
            if values.step and step not in checkpoints(run):
                raise ValueError("Unknown checkpoint")
            if step in run["completed"]:
                return
            if step != current and step in run["steps"]:
                raise ValueError("Complete original checkpoints in order")
            if step == current:
                save_checkpoint_time(run, now)
                run["checkpoint_since"] = now
                run.pop("current_step", None)
            run["completed"].append(step)
            run.pop("note", None)
            run["activity"] = current_checkpoint(run) or "Preparing response"
        elif action == "status":
            run["activity"] = " ".join(values.split())[:110]
            run["note"] = run["activity"]
        elif action == "finish":
            activity = {
                "finished": "Response ready", "waiting": "Waiting for your input",
                "stopped": "Run stopped",
            }[values]
            set_run_state(run, values, activity, now)
        run["updated"] = now
        atomic_write(path, run)


def hook_config(agent, all_prompts=False):
    command = shlex.join([sys.executable, str(SCRIPT), "hook", agent])
    if all_prompts:
        command += " --all-prompts"
    return {"hooks": {
        event: [{"hooks": [{"type": "command", "command": command, "timeout": 3}]}]
        for event in EVENTS[agent]
    }}


def install_hooks(agent, remove):
    if agent == "codex":
        config = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex") / "hooks.json"
    else:
        config = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude") / "settings.json"

    def ours(handler):
        try:
            args = shlex.split(handler.get("command", ""))
        except ValueError:
            return False
        return (len(args) >= 4 and args[2:4] == ["hook", agent]
                and args[1].endswith("/run-progress/scripts/progress.py"))

    with locked():
        original = load(config)
        if remove and (not original or "hooks" not in original):
            return config
        data = original or {}
        hooks = data.setdefault("hooks", {})
        added = {} if remove else hook_config(agent)["hooks"]
        for event in EVENTS[agent]:
            groups = []
            for group in hooks.get(event, []):
                handlers = [handler for handler in group["hooks"] if not ours(handler)]
                if handlers:
                    groups.append({**group, "hooks": handlers})
            groups.extend(added.get(event, []))
            if groups:
                hooks[event] = groups
            else:
                hooks.pop(event, None)
        if not remove:
            build_viewer()
        if data != load(config):
            config.parent.mkdir(parents=True, exist_ok=True)
            atomic_write(config, data, indent=2)
    return config


def prompt_context(event, message):
    return {"hookSpecificOutput": {"hookEventName": event, "additionalContext": message}}


def chat_paths(agent, session):
    key = hashlib.sha256(f"{agent}:{session}".encode()).hexdigest()
    return ROOT / f"session-{key}.current.json", ROOT / f"session-{key}.json"


def read_chat(pointer, legacy_pointer):
    current = load(pointer)
    if current is not None:
        return current, False
    return load(legacy_pointer) or {}, True


def replace_chat_run(agent, pointer, legacy_pointer, current, migrating, *, turn=None, disable=False):
    if current.get("id"):
        old = run_path(current["id"])
        previous = load(old)
        if previous and previous["state"] in ACTIVE:
            label = "Tracking disabled" if disable else "Superseded by a new prompt"
            set_run_state(previous, "stopped", label, time.time())
            atomic_write(old, previous)
    if migrating and current.get("enabled"):
        # Let pre-upgrade viewers quit and release the same window lock.
        atomic_write(legacy_pointer, {"enabled": False})
    if disable:
        atomic_write(pointer, {"enabled": False})
        return None
    run_id = create_run(agent)
    atomic_write(pointer, {"id": run_id, "turn": turn, "enabled": True})
    show(run_path(run_id), chat=pointer, window_lock=legacy_pointer.with_suffix(".json.window"))
    return run_id


def start_manual(agent):
    session = (os.environ.get("CODEX_THREAD_ID") or os.environ.get("CODEX_SESSION_ID")) if agent == "codex" else None
    with locked():
        build_viewer()
        if session:
            pointer, legacy_pointer = chat_paths(agent, session)
            current, migrating = read_chat(pointer, legacy_pointer)
            if not migrating and current.get("id"):
                run = load(run_path(current["id"]))
                if run and run["state"] in ACTIVE:
                    return current["id"]
            return replace_chat_run(agent, pointer, legacy_pointer, current, migrating)
        run_id = create_run(agent)
        show(run_path(run_id))
        return run_id


def handle_hook(agent, payload, all_prompts):
    event = payload.get("hook_event_name")
    session = payload.get("session_id")
    turn = payload.get("turn_id")
    if event not in EVENTS[agent] or not session or payload.get("agent_id"):
        return None

    pointer, legacy_pointer = chat_paths(agent, session)
    with locked():
        current, migrating = read_chat(pointer, legacy_pointer)
        if event == "UserPromptSubmit":
            prompt = payload.get("prompt", "")
            disable = bool(DISABLE.fullmatch(prompt))
            enabled = not disable and (bool(MARKER.search(prompt)) or current.get("enabled", all_prompts))
            if not migrating and enabled and turn and current.get("turn") == turn and current.get("id"):
                run_id = current["id"]
            elif disable:
                replace_chat_run(agent, pointer, legacy_pointer, current, migrating, disable=True)
                return prompt_context(event, "Run Progress was disabled for this chat. Confirm briefly and do not start a run.")
            elif enabled and (ROOT / "ProgressWindow").is_file():
                run_id = replace_chat_run(agent, pointer, legacy_pointer, current, migrating, turn=turn)
            else:
                return None
            helper = shlex.join([sys.executable, str(SCRIPT)])
            return prompt_context(event,
                f"Run Progress is enabled for this chat. Helper: {helper}. Run ID for this turn: {run_id}. "
                f"For a task, run {helper} plan {run_id} with ordered checkpoint names before starting work. "
                "Append --seconds with one rough duration per checkpoint (0 if unknown). "
                "Use advance with the completed checkpoint name and extend for new work. "
                "For an enable-only prompt, confirm briefly without adding checkpoints. The hook ends this turn's run."
            )
        if not current.get("id") or (turn and current.get("turn") and turn != current["turn"]):
            return {} if event == "Stop" else None
        path = run_path(current["id"])
        run = load(path)
        if run is None:
            return {} if event == "Stop" else None
        if run["state"] not in ACTIVE:
            # Another Stop hook may have asked the same turn to continue.
            if run["state"] != "finished" or event != "PreToolUse":
                return {} if event == "Stop" else None
        if event in {"Stop", "StopFailure", "Interrupt", "SessionEnd"}:
            state, label = {
                "Stop": ("finished", "Response ready"),
                "StopFailure": ("stopped", "Agent reported an error"),
                "Interrupt": ("stopped", "Interrupted"),
                "SessionEnd": ("stopped", "Session ended"),
            }[event]
        elif event == "PermissionRequest":
            state, label = "approval", "Approval requested"
        else:
            state = "working"
            label = {
                "PreToolUse": TOOL_ACTIVITY.get(payload.get("tool_name"), "Running a tool"),
                "PostToolUse": "Tool returned",
                "PostToolUseFailure": "Tool reported an error",
            }[event]
        activity = label
        if state == "working":
            checkpoint = current_checkpoint(run) or ("Preparing response" if run["steps"] else label)
            activity = run.get("note") or checkpoint
        set_run_state(run, state, activity, time.time())
        atomic_write(path, run)
        return {} if event == "Stop" else None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    actions.add_parser("prepare", help="Build the macOS window without opening it")
    start = actions.add_parser("start")
    start.add_argument("--agent", choices=AGENTS, required=True)
    for name in ("advance", "begin", "plan", "extend", "status", "finish", "show"):
        action = actions.add_parser(name)
        action.add_argument("id")
        if name in ("plan", "extend"):
            action.add_argument("steps", nargs="+")
            action.add_argument("--seconds", type=int, nargs="+")
        elif name == "advance":
            action.add_argument("step", nargs="?")
        elif name == "begin":
            action.add_argument("step")
        elif name == "status":
            action.add_argument("label")
        elif name == "finish":
            outcome = action.add_mutually_exclusive_group()
            outcome.add_argument("--waiting", action="store_const", dest="state", const="waiting")
            outcome.add_argument("--stopped", action="store_const", dest="state", const="stopped")
            action.set_defaults(state="finished")
    github_pr = actions.add_parser("github-pr", help="Show a GitHub pull request in the run status")
    github_pr.add_argument("id")
    github_pr.add_argument("repository", metavar="OWNER/REPO")
    github_pr.add_argument("number", type=int)
    for name in ("hooks", "hook"):
        action = actions.add_parser(name, help="Print optional lifecycle configuration" if name == "hooks" else argparse.SUPPRESS)
        action.add_argument("agent", choices=AGENTS)
        action.add_argument("--all-prompts", action="store_true")
    install = actions.add_parser("install-hooks", help="Set up tracking across prompts in a chat")
    install.add_argument("agent", choices=AGENTS)
    install.add_argument("--remove", action="store_true")
    args = parser.parse_args()

    if args.action == "hook":
        try:
            result = handle_hook(args.agent, json.load(sys.stdin), args.all_prompts)
            if result is not None:
                print(json.dumps(result))
        except (OSError, ValueError, TypeError, KeyError):
            # Telemetry must never hold up the agent or inject an error into its turn.
            print("{}")
    elif args.action == "hooks":
        print(json.dumps(hook_config(args.agent, args.all_prompts), indent=2))
    elif args.action == "install-hooks":
        print(install_hooks(args.agent, args.remove))
    elif args.action == "prepare":
        with locked():
            print(build_viewer())
    elif args.action == "start":
        print(start_manual(args.agent))
    elif args.action == "github-pr":
        run = load(run_path(args.id))
        if run is None:
            raise ValueError("Unknown progress run")
        if run["state"] in ACTIVE:
            update_run(args.id, "status", github_pr_status(args.repository, args.number))
    elif args.action == "show":
        if not run_path(args.id).is_file():
            raise ValueError("Unknown progress run")
        with locked():
            build_viewer()
        show(run_path(args.id))
    else:
        value = {"status": "label", "finish": "state"}.get(args.action)
        update_run(args.id, args.action, getattr(args, value) if value else args)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.TimeoutExpired) as error:
        sys.exit(str(error))
