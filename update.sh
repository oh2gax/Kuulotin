#!/usr/bin/env bash
# =============================================================================
# update.sh - update Kuulotin from GitHub
#
#   bash update.sh              show what is new, ask, update
#   bash update.sh -y           the same without asking
#   bash update.sh --rollback   go back to the version that was here before the last update
#
# The file sits in the kuulotin folder (next to kuulotin.py) and can be run from
# anywhere:   bash ~/kuulotin/update.sh
#
# Kuulotin itself is neither stopped nor started. After an update, stop it with
# Ctrl+C in its terminal and start it again; until then it runs the old version.
#
# Safe by design
#   * only fast-forwards (git merge --ff-only); never resets, stashes or discards
#   * config.ini is a local file that is not in git, and the recordings and results
#     are in the data folder outside this one: neither is touched
#   * if GitHub changed a file that is also modified here, it stops and names the file
#   * new Python files, templates and shell scripts are syntax-checked BEFORE
#     anything is changed
# =============================================================================

set -uo pipefail

say()   { printf '%s\n' "$*"; }
warn()  { printf 'WARNING: %s\n' "$*" >&2; }
die()   { printf 'ERROR: %s\n' "$*" >&2; exit 1; }
short() { git rev-parse --short "$1"; }
one()   { git log -1 --date=iso --format='%h %ad  %s' "$1"; }

usage() {
  cat <<'EOF'
Usage: bash update.sh [-y|--yes] [--rollback] [-h|--help]
  (no option)   show what is new on GitHub, ask, update
  -y, --yes     do not ask for confirmation
  --rollback    return to the version that was here before the last update
  -h, --help    this text
After an update or a rollback, restart Kuulotin yourself: Ctrl+C in its terminal,
then start it again.
EOF
}

confirm() {
  [ "$ASSUME_YES" = 1 ] && return 0
  local ans
  read -r -p "$1 [y/N] " ans || { echo; return 1; }
  case "$ans" in y|Y|yes|YES|Yes) return 0 ;; *) return 1 ;; esac
}

# --- the version label of this checkout: the newest heading of doc/whats_new.md --
version_label() {
  [ -f doc/whats_new.md ] || return 0
  sed -n 's/^## *\(v\.[0-9]\{8\}\).*/\1/p' doc/whats_new.md | head -n 1
}

# --- is Kuulotin running, and is it in the middle of something? -------------------
# Asks the page's own status address. Sets RUNNING (0/1) and WORK (text, may be empty).
probe() {
  local out
  RUNNING=0
  WORK=""
  out=$("$PY" - "$APP_DIR" <<'PY' 2>/dev/null
import configparser, json, os, sys, urllib.request
c = configparser.ConfigParser()
try:
    c.read(os.path.join(sys.argv[1], "config.ini"), encoding="utf-8")
except Exception:
    pass
def g(key, default):
    try:
        return c.get("server", key).strip() or default
    except Exception:
        return default
host, port = g("host", "0.0.0.0"), g("port", "8090")
if host in ("0.0.0.0", "::", ""):
    host = "127.0.0.1"
try:
    with urllib.request.urlopen("http://%s:%s/api/status" % (host, port), timeout=8) as r:
        s = json.loads(r.read().decode("utf-8"))
except Exception:
    print(0)
    sys.exit(0)
if not isinstance(s, dict) or "busy" not in s:
    print(0)                                # something else answers on this port
    sys.exit(0)
work = []
if s.get("busy"):
    work.append("working on \"%s\"" % " ".join(str(s.get("job_title") or "a recording").split()))
if s.get("waiting"):
    work.append("%s waiting" % s["waiting"])
rec = s.get("recording")
if rec:
    work.append("recording from a sound device")
print(1)
print(", ".join(work))
PY
  ) || return 0
  { read -r RUNNING; read -r WORK; } <<< "$out"
  case "$RUNNING" in 1) ;; *) RUNNING=0 ;; esac
}

show_running_state() {
  if [ "$RUNNING" = 1 ]; then
    if [ -n "$WORK" ]; then
      say "Kuulotin: running ($WORK)"
    else
      say "Kuulotin: running, idle"
    fi
  else
    say "Kuulotin: not running"
  fi
}

say_restart() {
  if [ "$RUNNING" = 1 ]; then
    say "  Kuulotin is running and still uses the files it started with."
    say "  Stop it with Ctrl+C in its terminal and start it again:  cd $APP_DIR && $START_CMD"
    say "  Then reload the page in the browser with Ctrl+F5."
  else
    say "  Start Kuulotin:  cd $APP_DIR && $START_CMD"
  fi
}

# --- syntax-check the incoming files straight from git, before touching anything --
preflight() {
  local f out bad=0 have_jinja=1
  CHECKED=0
  "$PY" -c 'import jinja2' 2>/dev/null || have_jinja=0
  while IFS= read -r f; do
    case "$f" in
      *.py)
        CHECKED=$((CHECKED + 1))
        out=$(git show "$NEW:$f" | "$PY" -c 'import ast, sys; ast.parse(sys.stdin.buffer.read(), sys.argv[1])' "$f" 2>&1) \
          || { printf '  FAIL  %s\n        %s\n' "$f" "$(printf '%s' "$out" | tail -n 1)"; bad=1; } ;;
      templates/*.html)
        [ "$have_jinja" = 1 ] || continue
        CHECKED=$((CHECKED + 1))
        out=$(git show "$NEW:$f" | "$PY" -c 'import sys; from jinja2 import Environment; Environment().parse(sys.stdin.buffer.read().decode("utf-8"))' 2>&1) \
          || { printf '  FAIL  %s\n        %s\n' "$f" "$(printf '%s' "$out" | tail -n 1)"; bad=1; } ;;
      *.sh|tools/zh-radio)
        CHECKED=$((CHECKED + 1))
        out=$(git show "$NEW:$f" | bash -n 2>&1) \
          || { printf '  FAIL  %s\n        %s\n' "$f" "$(printf '%s' "$out" | tail -n 1)"; bad=1; } ;;
    esac
  done < <(git diff --name-only --no-renames --diff-filter=AM "$OLD" "$NEW")
  [ "$have_jinja" = 1 ] || warn "Flask is not installed for $PY - the templates were not checked, and Kuulotin will not start without it"
  return "$bad"
}

# --- files GitHub wants to change that are also modified (or untracked) here ------
find_conflicts() {
  local up loc
  up=$(printf '%s\n' "$CHANGED" | LC_ALL=C sort -u)
  loc=$(git status --porcelain | cut -c4- | LC_ALL=C sort -u)
  LC_ALL=C comm -12 <(printf '%s\n' "$up") <(printf '%s\n' "$loc")
}

explain_conflicts() {
  say
  say "Cannot update: GitHub changes file(s) that are also modified on this machine:"
  printf '%s\n' "$1" | sed 's/^/    /'
  cat <<'EOF'

Updating would overwrite your local edits, so nothing was changed. To see them:
"git diff <file>". To keep them: copy the file(s) aside, run "git checkout -- <file>"
(for a file git does not know yet: move it away), run update.sh again, then put
your edits back. Settings of this machine belong in config.ini, which git leaves alone.
EOF
}

do_rollback() {
  local prev cur
  [ -f "$PREV_FILE" ] || die "no earlier version recorded - there is nothing to roll back to"
  prev=$(cat "$PREV_FILE")
  git cat-file -e "${prev}^{commit}" 2>/dev/null || die "the recorded version ($prev) no longer exists in this checkout"
  cur=$(git rev-parse HEAD)
  if [ "$prev" = "$cur" ]; then
    say "Already on the previous version ($(short "$cur"))."
    return 0
  fi
  git merge-base --is-ancestor "$prev" "$cur" || die "$(short "$prev") is not an ancestor of the version here - refusing to roll back"
  say "Here    : $(one "$cur")"
  say "Back to : $(one "$prev")"
  probe
  show_running_state
  confirm "Roll back to $(short "$prev")?" || { say "Cancelled - nothing was changed."; return 0; }
  git reset --keep --quiet "$prev" || die "git could not roll back without touching your local changes. Nothing was changed."
  say
  say "Rolled back to $(one HEAD) - OK"
  say_restart
  say "  Run  bash update.sh  to move forward to GitHub's version again."
  return 0
}

do_update() {
  say "Checking GitHub ..."
  timeout 60 git fetch --quiet origin || die "cannot reach GitHub (git fetch failed)"

  local branch ahead behind conflicts label
  branch=$(git rev-parse --abbrev-ref HEAD)
  [ "$branch" != HEAD ] || die "this checkout is on a detached HEAD - run: git checkout main"
  UPSTREAM=$(git rev-parse --abbrev-ref --symbolic-full-name '@{u}' 2>/dev/null) || UPSTREAM="origin/$branch"
  git rev-parse --verify --quiet "$UPSTREAM^{commit}" >/dev/null || die "cannot find $UPSTREAM"

  OLD=$(git rev-parse HEAD)
  NEW=$(git rev-parse "$UPSTREAM")
  ahead=$(git rev-list --count "$UPSTREAM..HEAD")
  behind=$(git rev-list --count "HEAD..$UPSTREAM")

  label=$(version_label)
  say "Here    : $(one HEAD)${label:+  [$label]}"
  [ -f config.ini ] || say "Settings: no config.ini - the defaults of config.ini.example are in use"
  probe

  if [ "$behind" -eq 0 ]; then
    if [ "$ahead" -gt 0 ]; then
      say "GitHub  : nothing new ($ahead local commit(s) are not on GitHub)"
    else
      say "GitHub  : already up to date"
    fi
    show_running_state
    return 0
  fi
  [ "$ahead" -eq 0 ] || die "diverged: this checkout has $ahead commit(s) that are not on GitHub and GitHub has $behind new one(s). Nothing was changed. See: git log --oneline $UPSTREAM..HEAD"

  CHANGED=$(git diff --name-only --no-renames "$OLD" "$NEW")

  say "GitHub  : $behind new commit(s):"
  git log --reverse --date=iso -n 15 --format='          %h %ad  %s' "HEAD..$UPSTREAM"
  [ "$behind" -le 15 ] || say "          ... and $((behind - 15)) older commit(s) not listed"
  say "Changes :$(git diff --shortstat "$OLD" "$NEW")"
  git diff --name-status --no-renames "$OLD" "$NEW" | head -n 20 | awk -F'\t' '{printf "          %s  %s\n", $1, $2}'
  [ "$(printf '%s\n' "$CHANGED" | wc -l)" -le 20 ] || say "          ... more files not listed"

  # GitHub must not overwrite local edits
  conflicts=$(find_conflicts)
  if [ -n "$conflicts" ]; then
    explain_conflicts "$conflicts"
    return 1
  fi

  if preflight; then
    if [ "$CHECKED" -eq 0 ]; then
      say "Checks  : no Python files, templates or scripts changed"
    else
      say "Checks  : $CHECKED changed Python file(s)/template(s)/script(s) pass the syntax check"
    fi
  else
    die "the version on GitHub failed the checks above - nothing was changed"
  fi
  if printf '%s\n' "$CHANGED" | grep -qx 'requirements.txt'; then
    if [ -n "$PIP" ]; then
      say "Note    : requirements.txt changed - packages will be installed"
    else
      say "Note    : requirements.txt changed - see the README for the packages Kuulotin needs"
    fi
  fi

  show_running_state
  if [ -n "$WORK" ]; then
    say "          The update does not stop that work, but the restart that must follow does."
    say "          It is better to update when Kuulotin is idle."
  fi

  say
  confirm "Update to $(short "$NEW")?" || { say "Cancelled - nothing was changed."; return 0; }

  printf '%s\n' "$OLD" > "$PREV_FILE" || die "cannot write $PREV_FILE"

  say "Updating $(short "$OLD") -> $(short "$NEW")"
  git merge --ff-only --quiet "$UPSTREAM" || die "git could not update the files (see above)."

  if [ -n "$PIP" ] && printf '%s\n' "$CHANGED" | grep -qx 'requirements.txt'; then
    say "Installing packages ..."
    "$PIP" install -q -r requirements.txt || die "pip failed. The new files are in place. Fix the problem, or go back with: bash update.sh --rollback"
  fi

  label=$(version_label)
  say
  say "Updated to $(one HEAD)${label:+  [$label]} - OK"
  say_restart
  say "  Undo: bash update.sh --rollback"
  return 0
}

main() {
  ASSUME_YES=0
  local rollback=0
  while [ $# -gt 0 ]; do
    case "$1" in
      -y|--yes)   ASSUME_YES=1 ;;
      --rollback) rollback=1 ;;
      -h|--help)  usage; return 0 ;;
      *)          usage; return 2 ;;
    esac
    shift
  done

  local self
  self="$(readlink -f "${BASH_SOURCE[0]}")"
  APP_DIR="$(cd "$(dirname "$self")" && pwd)"
  cd "$APP_DIR" || die "cannot enter $APP_DIR"

  command -v git >/dev/null || die "git is not installed (sudo apt install git)"
  git rev-parse --is-inside-work-tree >/dev/null 2>&1 || die "$APP_DIR is not a git checkout - see 'Updating' in the README"
  [ -z "$(git rev-parse --show-prefix)" ] || die "update.sh must be in the root folder of the repository"

  # Python: a virtual environment in venv/ if there is one, else the system's
  if [ -x "$APP_DIR/venv/bin/python" ]; then
    PY="$APP_DIR/venv/bin/python"
    PIP="$APP_DIR/venv/bin/pip"
    START_CMD="venv/bin/python kuulotin.py"
  else
    PY="$(command -v python3)" || die "python3 is not installed"
    PIP=""
    START_CMD="python3 kuulotin.py"
  fi
  PREV_FILE="$(git rev-parse --absolute-git-dir)/kuulotin_previous_commit"
  RUNNING=0
  WORK=""

  if [ "$rollback" = 1 ]; then
    do_rollback
  else
    do_update
  fi
}

# One line, so bash has read the whole script before anything runs: git may
# replace this very file during the update without upsetting the running copy.
main "$@"; exit $?
