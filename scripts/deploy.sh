#!/usr/bin/env bash
# Day 57: one-command deploy.
#
# Runs the test suite and the Day 119 lint gates, rsyncs the repo to the VPS
# (never clobbering .env), restarts the systemd service, then polls the Day
# 21 heartbeat file (last_run.txt) until it advances past its pre-deploy
# value. Fails loudly and non-zero at whichever step breaks, instead of the
# old multi-command ritual in OPS_RUNBOOK.md where a skipped step is easy to
# miss.
#
# Day 120: before Day 119 added `make lint` (pip-audit, bandit, shellcheck,
# yamllint), this script only ran the test suite -- a push that was green on
# `make test` but would have failed one of CI's other four gates could still
# reach the VPS undetected. Deploy is the one path that reaches production
# directly, so it gets the same gates CI enforces on every push to main.
#
# Day 122: this script's own venv (the deploying machine's, not the VPS's)
# needs both requirements.txt and requirements-dev.txt installed to run the
# pytest/pip-audit/bandit steps below -- the VPS itself only ever gets
# requirements.txt (see OPS_RUNBOOK.md section 4), since none of this
# script's own tooling runs there.
#
# Day 124: this script takes no arguments, but previously had no way of
# saying so -- `set -euo pipefail` only catches command failures, not bad
# invocations, so any stray argument (a typo'd flag, `--help`) was silently
# ignored and the script fell straight through to the full
# test-then-lint-then-rsync-then-restart sequence with zero feedback. Since
# this is the one script that reaches the live VPS directly, any unexpected
# argument now exits before the test suite, lint gates, or anything
# VPS-facing ever run.
#
# Day 165: the shellcheck call below now runs `venv/bin/shellcheck`, not a
# bare `shellcheck` -- Day 164 made shellcheck a pip-installed binary at
# that path (via `shellcheck-py` in requirements-dev.txt) so `make lint`
# didn't depend on `apt`'s mirror being reachable, but left this script's
# own lint-gates block on the bare system-package lookup on purpose, since
# that day's Do: line scoped the fix to the Makefile only. This is the
# deploy-adjacent follow-up Day 164's own closing note named: only the lint
# invocation changes here, nothing in the rsync/restart/heartbeat sequence
# that actually touches the VPS.
#
# Day 174: the yamllint call below now runs `venv/bin/yamllint`, not a bare
# `yamllint`. Day 166 pinned yamllint into requirements-dev.txt and moved
# the Makefile's `lint` target to the venv-local `$(VENV)/yamllint` the same
# way Day 165 had just done for shellcheck here -- but believed at the time
# that "scripts/deploy.sh ... has no yamllint call of its own to begin
# with," which was never true: this script has called a bare `yamllint` in
# its own lint-gates block since the block was first added (Day 119/120),
# unnoticed through 8 subsequent days of deploy.sh-adjacent work. On any
# machine without a system-wide yamllint -- exactly the state Day 166 set
# out to make possible, since the venv-local pip install was supposed to
# replace the system dependency, not sit alongside it -- this line failed
# with "command not found" before ever reaching rsync.
#
# Usage: ./scripts/deploy.sh

usage() {
  echo "Usage: ./scripts/deploy.sh"
  echo "Runs the test suite and lint gates, then deploys to the live VPS."
  echo "Takes no arguments."
}

if [[ $# -gt 0 ]]; then
  if [[ "$1" == "-h" || "$1" == "--help" ]]; then
    usage
    exit 0
  fi
  echo "error: unexpected argument: $1" >&2
  usage >&2
  exit 1
fi

set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
SERVER="root@204.168.204.221"
REMOTE_DIR="/root/kraken-bot"
HEARTBEAT_TIMEOUT=180   # seconds to wait for last_run.txt to advance
POLL_INTERVAL=5

cd "$ROOT"

echo "==> Running test suite..."
venv/bin/python3 -m pytest -q

echo "==> Running lint gates (pip-audit, bandit, shellcheck, yamllint)..."
venv/bin/python3 -m pip_audit -r requirements.txt -r requirements-dev.txt
venv/bin/python3 -m bandit -r . -x ./tests,./venv
venv/bin/shellcheck scripts/*.sh
venv/bin/yamllint .github/workflows/test.yml .github/dependabot.yml

echo "==> Capturing pre-deploy heartbeat..."
# shellcheck disable=SC2029 # REMOTE_DIR is this script's own constant, not
# remote/user input -- client-side expansion before the command reaches the
# remote shell is exactly what's intended here.
PRE_HEARTBEAT="$(ssh "$SERVER" "cat $REMOTE_DIR/last_run.txt 2>/dev/null || echo none")"
echo "    pre-deploy heartbeat: $PRE_HEARTBEAT"

echo "==> Syncing repo to $SERVER (excluding .env, .git, venv, __pycache__)..."
rsync -av --exclude='.env' --exclude='.git' --exclude='venv' --exclude='__pycache__' \
  ./ "$SERVER:$REMOTE_DIR/"

echo "==> Restarting kraken-bot.service..."
ssh "$SERVER" "systemctl restart kraken-bot"

echo "==> Waiting up to ${HEARTBEAT_TIMEOUT}s for the heartbeat to advance..."
elapsed=0
while (( elapsed < HEARTBEAT_TIMEOUT )); do
  sleep "$POLL_INTERVAL"
  elapsed=$((elapsed + POLL_INTERVAL))
  # shellcheck disable=SC2029 # same intentional client-side expansion as above
  current_heartbeat="$(ssh "$SERVER" "cat $REMOTE_DIR/last_run.txt 2>/dev/null || echo none")"
  if [[ "$current_heartbeat" != "$PRE_HEARTBEAT" && "$current_heartbeat" != "none" ]]; then
    echo "==> Heartbeat advanced: $PRE_HEARTBEAT -> $current_heartbeat"
    echo "==> Deploy verified healthy."
    ssh "$SERVER" "journalctl -u kraken-bot -n 20 --no-pager"
    exit 0
  fi
  echo "    still waiting (${elapsed}s elapsed)..."
done

echo "!! Heartbeat did not advance within ${HEARTBEAT_TIMEOUT}s — deploy may have broken the bot." >&2
ssh "$SERVER" "journalctl -u kraken-bot -n 40 --no-pager" >&2 || true
exit 1
