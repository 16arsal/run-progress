"""Regression tests for Run Progress's local state and agent hooks."""

from concurrent.futures import ThreadPoolExecutor
import fcntl
import json
import multiprocessing
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch


SCRIPTS = (Path(__file__).resolve().parents[1] / "run-progress" / "skills" /
           "run-progress" / "scripts")
sys.path.insert(0, str(SCRIPTS))
import progress


def exit_before_commit(root, run_id):
    progress.ROOT = Path(root)
    # Simulate losing the writer after the temp file was flushed, before rename.
    with patch.object(progress.os, "replace", side_effect=lambda *_: os._exit(42)):
        progress.update_run(run_id, "status", "Interrupted write")


class RunProgressTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        root_patch = patch.object(progress, "ROOT", self.root)
        root_patch.start()
        self.addCleanup(root_patch.stop)
        # Exercise the real hook entry point. Only the macOS viewer is a stand-in.
        (self.root / "ProgressWindow").symlink_to("/usr/bin/true")

    def cli(self, *args, input_text=None, check=True):
        return subprocess.run(
            [sys.executable, str(progress.SCRIPT), *args],
            env={**os.environ, "RUN_PROGRESS_DIR": str(self.root)},
            input=input_text, capture_output=True, text=True, check=check, timeout=15,
        )

    def hook(self, event, *, agent="codex", session="chat", turn="one", **fields):
        payload = dict(hook_event_name=event, session_id=session, turn_id=turn, **fields)
        return self.cli("hook", agent, input_text=json.dumps(payload)).stdout

    def chat(self, agent="codex", session="chat"):
        pointer, _ = progress.chat_paths(agent, session)
        return json.loads(pointer.read_text())

    def start(self, agent="codex", session="chat", turn="one"):
        self.hook("UserPromptSubmit", agent=agent, session=session, turn=turn,
                  prompt="/run-progress check the build")
        return self.chat(agent, session)["id"]

    def state(self, run_id):
        return json.loads((self.root / (run_id + ".json")).read_text())

    def test_github_pr_status_uses_requested_repository_and_handles_errors(self):
        run_id = self.start()
        gh = self.root / "gh"
        gh.write_text("""#!/bin/sh
[ "$*" = "api --hostname github.com repos/example/project/pulls/12" ] || exit 2
if [ "$GH_STUB_RESPONSE" = error ]; then
    echo "Pull request unavailable" >&2
    exit 1
fi
echo "$GH_STUB_RESPONSE"
""")
        gh.chmod(0o755)
        with patch.dict(os.environ, PATH=str(self.root) + os.pathsep + os.environ["PATH"]):
            for state, merged, draft, expected in (
                ("open", False, False, "open"),
                ("closed", False, False, "closed"),
                ("closed", True, False, "merged"),
                ("open", False, True, "draft"),
            ):
                response = json.dumps(
                    dict(title="Fix timer", state=state, merged=merged, draft=draft)
                )
                with patch.dict(os.environ, GH_STUB_RESPONSE=response):
                    self.cli("github-pr", run_id, "example/project", "12")
                self.assertEqual(self.state(run_id)["note"], f"PR #12 ({expected}): Fix timer")
            before = self.state(run_id)
            with patch.dict(os.environ, GH_STUB_RESPONSE="error"):
                result = self.cli("github-pr", run_id, "example/project", "12", check=False)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("Pull request unavailable", result.stderr)
            self.assertEqual(self.state(run_id), before)

    def test_duplicate_prompt_and_late_stop_do_not_replace_the_current_run(self):
        first = self.start()
        self.cli("plan", first, "Build")
        self.assertEqual(self.start(), first)
        self.assertEqual(self.state(first)["steps"], ["Build"])

        self.hook("UserPromptSubmit", turn="two", prompt="Now check the result")
        second = self.chat()["id"]
        self.assertNotEqual(second, first)
        self.assertEqual(self.state(first)["state"], "stopped")
        self.assertEqual(json.loads(self.hook("Stop", turn="one")), {})
        self.assertEqual(self.state(second)["state"], "working")
        self.hook("Stop", turn="two")
        self.assertEqual(self.state(second)["state"], "finished")

    def test_turning_off_one_chat_leaves_other_chats_and_agents_alone(self):
        first = self.start()
        other_chat = self.start(session="another")
        other_agent = self.start(agent="claude")
        self.assertEqual(len({first, other_chat, other_agent}), 3)

        self.hook("UserPromptSubmit", turn="two", prompt="/run-progress off")
        self.hook("UserPromptSubmit", turn="three", prompt="Continue")
        self.assertFalse(self.chat()["enabled"])
        self.assertEqual(self.state(first)["state"], "stopped")
        for run_id in (other_chat, other_agent):
            self.assertEqual(self.state(run_id)["state"], "working")

    def test_enabled_legacy_chat_rolls_over_once(self):
        old = progress.create_run("codex")
        _, legacy = progress.chat_paths("codex", "chat")
        legacy.write_text(json.dumps({"enabled": True, "id": old}))
        self.hook("UserPromptSubmit", prompt="Continue")
        new = self.chat()["id"]
        self.assertNotEqual(old, new)
        self.assertEqual(self.state(old)["state"], "stopped")
        self.assertEqual(json.loads(legacy.read_text()), {"enabled": False})
        self.hook("UserPromptSubmit", prompt="Continue")
        self.assertEqual(self.chat()["id"], new)
        self.assertEqual(self.state(new)["state"], "working")

    def test_parallel_extensions_keep_every_checkpoint_and_estimate(self):
        run_id = self.start()
        self.cli("plan", run_id, "Build")
        names = ["Follow-up " + str(n) for n in range(8)]

        def extend(item):
            index, name = item
            self.cli("extend", run_id, name, "--seconds", str(index + 1))

        with ThreadPoolExecutor(max_workers=len(names)) as pool:
            list(pool.map(extend, enumerate(names)))
        state = self.state(run_id)
        self.assertCountEqual(state["extra_steps"], names)
        self.assertEqual(state["extra_seconds"], dict(zip(names, range(1, 9))))
        self.assertEqual(state["steps"], ["Build"])

    def test_retrying_a_plan_or_completion_does_not_advance_twice(self):
        run_id = self.start()
        self.cli("plan", run_id, "Build", "Review", "--seconds", "5", "10")
        planned = self.state(run_id)
        self.cli("plan", run_id, "Build", "Review", "--seconds", "5", "10")
        self.assertNotEqual(self.cli("advance", run_id, "Review", check=False).returncode, 0)
        self.assertEqual(self.state(run_id), planned)
        self.cli("advance", run_id, "Build")
        advanced = self.state(run_id)
        self.cli("advance", run_id, "Build")
        self.assertEqual(self.state(run_id), advanced)
        self.assertEqual(advanced["completed"], ["Build"])
        self.assertEqual(advanced["activity"], "Review")

    def test_repeated_permission_requests_exclude_the_full_wait_from_step_time(self):
        run_id = self.start()
        self.cli("plan", run_id, "Review")
        start = self.state(run_id)["checkpoint_since"]
        for offset, event in ((3, "PermissionRequest"), (7, "PermissionRequest"),
                              (13, "PostToolUse")):
            with patch.object(progress.time, "time", return_value=start + offset):
                progress.handle_hook("codex", {"hook_event_name": event,
                                               "session_id": "chat", "turn_id": "one"}, False)
        with patch.object(progress.time, "time", return_value=start + 15):
            progress.update_run(run_id, "advance", SimpleNamespace(step="Review"))
        self.assertAlmostEqual(self.state(run_id)["checkpoint_durations"]["Review"], 5)

    def test_manual_show_locks_the_viewer_build(self):
        run_id = self.start()

        def check_build_lock():
            with (self.root / "state.lock").open("a") as lock_file:
                with self.assertRaises(BlockingIOError):
                    fcntl.flock(lock_file, fcntl.LOCK_EX | fcntl.LOCK_NB)

        with (patch.object(sys, "argv", ["progress.py", "show", run_id]),
              patch.object(progress, "build_viewer", side_effect=check_build_lock) as build,
              patch.object(progress, "show") as show):
            progress.main()

        build.assert_called_once_with()
        show.assert_called_once_with(progress.run_path(run_id))

    def test_uninstall_without_hooks_leaves_agent_configuration_alone(self):
        for agent, variable, filename in (("codex", "CODEX_HOME", "hooks.json"),
                                          ("claude", "CLAUDE_CONFIG_DIR", "settings.json")):
            with self.subTest(agent=agent):
                config_dir = self.root / agent
                config = config_dir / filename
                with patch.dict(os.environ, {variable: str(config_dir)}):
                    self.cli("install-hooks", agent, "--remove")
                    self.assertFalse(config_dir.exists())

                    config_dir.mkdir()
                    original = b'{ "unrelated_setting": true }\n'
                    config.write_bytes(original)
                    self.cli("install-hooks", agent, "--remove")
                    self.assertEqual(config.read_bytes(), original)

    def test_failed_atomic_replacement_preserves_the_previous_state(self):
        run_id = self.start()
        path = self.root / (run_id + ".json")
        before = path.read_bytes()
        files = set(self.root.iterdir())
        with patch.object(progress.os, "replace", side_effect=OSError("injected write failure")):
            with self.assertRaises(OSError):
                progress.update_run(run_id, "status", "Writing changes")
        self.assertEqual(path.read_bytes(), before)
        self.assertEqual(set(self.root.iterdir()), files)
        self.cli("status", run_id, "Retried")
        self.assertEqual(self.state(run_id)["activity"], "Retried")

    def test_a_crashed_writer_leaves_readable_state_and_releases_its_lock(self):
        run_id = self.start()
        before = self.state(run_id)
        worker = multiprocessing.get_context("spawn").Process(
            target=exit_before_commit, args=(self.root, run_id),
        )
        worker.start()
        try:
            worker.join(timeout=10)
            self.assertEqual(worker.exitcode, 42)
        finally:
            if worker.is_alive():
                worker.kill()
                worker.join()
            worker.close()
        self.assertEqual(self.state(run_id), before)
        self.cli("status", run_id, "Recovered")
        self.assertEqual(self.state(run_id)["activity"], "Recovered")
