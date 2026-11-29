#!/bin/bash
# Runs one Antigravity (agy) turn on the Weeks wheel and shows its progress readably.
# Usage: run-agy.sh <prompt-file> [conversation-id]
set -u
cd "$HOME/Developer/lectionary-web-weeks" || exit 1
PROMPT_FILE="$1"; CONV="${2:-}"
LOG="docs/weeks-wheel/logs/agy-$(date +%Y%m%d-%H%M%S).jsonl"
ARGS=(-p "$(cat "$PROMPT_FILE")" --output-format stream-json)
[ -n "$CONV" ] && ARGS+=(--conversation "$CONV")
echo "== Antigravity: $(basename "$PROMPT_FILE")  log: $LOG"
"$HOME/.local/bin/agy" "${ARGS[@]}" 2>&1 | tee "$LOG" | python3 -u "$HOME/Developer/lectionary-tv/docs/tv/show-stream.py"
echo "== agy finished (exit ${PIPESTATUS[0]}) at $(date '+%H:%M:%S')"
