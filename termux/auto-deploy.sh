#!/data/data/com.termux/files/usr/bin/bash
set -eu
export GIT_TERMINAL_PROMPT=0
APP_DIR="${NOTES_APP_DIR:-$HOME/Notes}"
BRANCH="${NOTES_BRANCH:-main}"
INTERVAL="${NOTES_DEPLOY_INTERVAL:-60}"
STATE="${NOTES_STATE_DIR:-$HOME/.local/state/notes}"
mkdir -p "$STATE"
cd "$APP_DIR"

deploy_once() (
  flock -w 15 8 || return 1
  [ -z "$(git -c core.fileMode=false status --porcelain --untracked-files=no)" ] || { echo "Local edits prevent the Notes update." >&2; return 1; }
  [ "$(git branch --show-current)" = "$BRANCH" ] || { echo "Notes is on a different branch." >&2; return 1; }
  git fetch --quiet origin "$BRANCH" || return 1
  target="$(git rev-parse FETCH_HEAD)" || return 1
  if [ "$(git rev-parse HEAD)" = "$target" ] && [ "$(cat "$STATE/installed-sha" 2>/dev/null)" = "$target" ]; then
    return 0
  fi
  git -c core.fileMode=false merge --quiet --ff-only "$target" || return 1
  bash termux/install-service.sh || return 1
  printf '%s\n' "$target" > "$STATE/installed-sha"
) 8>"$STATE/deploy.lock"

# Serialise changes with Admin Hub and the other Termux app updaters.
# Only a one-shot command from the Hub runs under its parent's lock.
coordinated_deploy() {
  if [ "${1:-}" = "--once" ] && [ "${AYCF_HUB_UPDATE_TARGET:-}" = "notes" ]; then
    deploy_once
    return $?
  fi
  local gate="$HOME/.local/state/termux-apps"
  mkdir -p "$gate" || return 1
  {
    flock -n 7 || { echo "Another app is changing. Update deferred." >&2; return 75; }
    # Keep the gate in this shell, never in an installed service or idle sleep.
    deploy_once 7>&-
  } 7>>"$gate/change.lock"
}

if [ "${1:-}" = "--once" ]; then
  coordinated_deploy --once
  exit $?
fi

coordinated_deploy || true
sleep "$INTERVAL"
exec bash "$APP_DIR/termux/auto-deploy.sh"
