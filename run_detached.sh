#!/bin/bash
# Starts ./reproduce.sh so it keeps running after you close the terminal or the app that
# launched it. Uses a detached tmux session when tmux is installed, otherwise nohup, and wraps
# the run in caffeinate so the Mac doesn't go to sleep while it lasts.
#
#   ./run_detached.sh            full run into results/runs/<timestamp>/
#   ./run_detached.sh <stage>    one stage against the latest run
#
# RUN, DATASET, CYCLES, FORCE_INDEX, KEEP_TRACES, MATRIX_VARIANTS, SCALING_VARIANTS, MATRIX_ROUNDS,
# and MATRIX_WARMUP pass through to reproduce.sh.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

if pgrep -f "reproduce.sh" > /dev/null 2>&1; then
    echo "Another reproduce.sh run is in progress. Two runs at once would distort the timings." >&2
    exit 1
fi

if [ -z "${RUN:-}" ]; then
    if [ "${1:-all}" = all ]; then
        RUN="$(date +%Y%m%d-%H%M%S)"
    else
        RUN="$(/bin/ls -1 "$ROOT/results/runs" 2>/dev/null | sort | tail -1)"
    fi
fi
OUT="$ROOT/results/runs/$RUN"
LOG="$OUT/run.log"
SESSION="bench-$RUN"
mkdir -p "$OUT"

ARGS=""
if [ $# -gt 0 ]; then
    ARGS="$(printf '%q ' "$@")"
fi
SETTINGS="RUN=$(printf '%q' "$RUN")"
for name in DATASET CYCLES FORCE_INDEX KEEP_TRACES MATRIX_VARIANTS SCALING_VARIANTS MATRIX_ROUNDS \
            MATRIX_WARMUP; do
    if [ -n "${!name:-}" ]; then
        SETTINGS="$SETTINGS $name=$(printf '%q' "${!name}")"
    fi
done
printf -v COMMAND 'cd %q && %s caffeinate -is ./reproduce.sh %s2>&1 | tee -a %q' \
    "$ROOT" "$SETTINGS" "$ARGS" "$LOG"

if command -v tmux > /dev/null 2>&1; then
    tmux new-session -d -s "$SESSION" "$COMMAND"
    echo "Started in tmux session $SESSION."
    echo "Watch it with:   tmux attach -t $SESSION    (Ctrl-b then d detaches again)"
else
    nohup bash -c "$COMMAND" > /dev/null 2>&1 &
    echo "Started in the background with nohup, PID $!."
fi
echo "Log: $LOG"
