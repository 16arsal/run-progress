#!/bin/sh
set -eu

folder=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
helper="$folder/run-progress/skills/run-progress/scripts/progress.py"
run=$(env -u CODEX_THREAD_ID -u CODEX_SESSION_ID python3 "$helper" start --agent codex)
trap 'python3 "$helper" finish "$run" --stopped' EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

python3 "$helper" plan "$run" 'Read the brief' 'Map the current flow' 'Build the first pass' 'Wire up the timers' 'Check the layout' 'Test a follow-up prompt' 'Package the update' --seconds 4 10 1 6 4 5 3
sleep 2
python3 "$helper" advance "$run" 'Read the brief'
sleep 1
python3 "$helper" advance "$run" 'Map the current flow'
sleep 3
python3 "$helper" advance "$run" 'Build the first pass' 
for step in 'Wire up the timers' 'Check the layout' 'Test a follow-up prompt' 'Package the update'; do
    sleep 1
    python3 "$helper" advance "$run" "$step"
done
python3 "$helper" extend "$run" 'Fix a surprise dependency' 'Rerun the checks' --seconds 4 4
sleep 2
python3 "$helper" advance "$run" 'Fix a surprise dependency'
sleep 2
python3 "$helper" advance "$run" 'Rerun the checks'
python3 "$helper" finish "$run"
trap - EXIT
