#!/usr/bin/env bash
set -euo pipefail
SRC="$(cd "$(dirname "$0")" && pwd)"
DEST="$HOME/.claude/skills/quant-desk"

echo "Installing quant-desk skill -> $DEST"
mkdir -p "$DEST" "$HOME/.claude/agents"

# Skill manifest + the orchestrator
cp -R "$SRC/skill/." "$DEST/"
# Subagents go where Claude Code discovers them
cp "$SRC/skill/agents/"*.md "$HOME/.claude/agents/"
# The Python engine
cp -R "$SRC/quant_desk" "$DEST/quant_desk"
cp "$SRC/pyproject.toml" "$DEST/pyproject.toml"

echo "Bootstrapping Python env (yfinance + pandas)..."
( cd "$DEST"
  uv venv --python 3.12 .venv
  # uv puts the venv interpreter in .venv/Scripts on Windows (Git Bash), .venv/bin elsewhere.
  # Install with --python rather than activating: one command, correct on both.
  if [ -x "$DEST/.venv/Scripts/python.exe" ]; then
    VENV_PY="$DEST/.venv/Scripts/python.exe"
  else
    VENV_PY="$DEST/.venv/bin/python"
  fi
  uv pip install -e . --python "$VENV_PY" )

echo ""
echo "Done. In Claude Code, type:  /quant-desk run AAPL"
echo "(To place paper trades, see the README for free Alpaca paper keys — optional.)"
