#!/bin/sh
# Install or update Hamstercule, and put `ham` on your PATH.
#
#   curl -fsSL https://raw.githubusercontent.com/justanotherinternetguy/hamstercule/main/install.sh | sh
#   sh install.sh            # from a clone you already have: that clone is the one linked
#   sh install.sh --quiet    # only the install itself (what a run's join.sh does before `ham join`)
#
# Hamstercule is plain Python (standard library only), so installing it is a clone and a link: the clone in
# $HAM_HOME (default ~/hamstercule), `ham` linked into $HAM_BIN_DIR (default ~/.local/bin). Running it again updates
# the clone. It installs no system packages and edits no shell files; it says what is missing and how to add it.
set -eu

REPO=${HAM_REPO:-https://github.com/justanotherinternetguy/hamstercule}
HOME_DIR=${HAM_HOME:-$HOME/hamstercule}
BIN_DIR=${HAM_BIN_DIR:-$HOME/.local/bin}
QUIET=""
for arg in "$@"; do
  case "$arg" in
    --quiet) QUIET=1 ;;
    *) printf 'install.sh: unknown option %s (it takes only --quiet)\n' "$arg" >&2; exit 2 ;;
  esac
done

say() { printf '%s\n' "$*"; }
fail() { printf 'install.sh: %s\n' "$*" >&2; exit 1; }

command -v git >/dev/null 2>&1 || fail "Hamstercule needs git: install it, then run this again"
command -v python3 >/dev/null 2>&1 || fail "Hamstercule needs Python 3.11 or newer (python3): install it, then run this again"
python3 -c 'import sys; sys.exit(sys.version_info < (3, 11))' 2>/dev/null ||
  fail "Hamstercule needs Python 3.11 or newer; python3 here is $(python3 -c 'import platform; print(platform.python_version())' 2>/dev/null || echo 'one that does not run')"

# Run as a file from inside a clone: link that clone, and leave updating it to its owner.
here=""
case "$0" in
  */install.sh|install.sh) here=$(cd "$(dirname "$0")" && pwd -P) ;;
esac
if [ -n "$here" ] && [ -f "$here/bin/ham" ] && [ -d "$here/hamstercule" ]; then
  HOME_DIR=$here
  say "using the clone this script is in: $HOME_DIR"
elif [ -d "$HOME_DIR/.git" ]; then
  say "updating $HOME_DIR"
  git -C "$HOME_DIR" pull -q --ff-only ||
    say "note: could not update $HOME_DIR (local changes, or another branch); using it as it is"
elif [ -e "$HOME_DIR" ]; then
  fail "$HOME_DIR exists and is not a clone of Hamstercule: move it, or set HAM_HOME to another folder"
else
  say "installing into $HOME_DIR"
  git clone -q "$REPO" "$HOME_DIR"
fi

mkdir -p "$BIN_DIR"
ln -sf "$HOME_DIR/bin/ham" "$BIN_DIR/ham"
"$BIN_DIR/ham" --help >/dev/null 2>&1 || fail "$BIN_DIR/ham does not run; try: $HOME_DIR/bin/ham --help"
say "ham: $BIN_DIR/ham -> $HOME_DIR/bin/ham ($(git -C "$HOME_DIR" log --oneline -1 2>/dev/null || echo 'unknown version'))"

case ":$PATH:" in
  *":$BIN_DIR:"*) ;;
  *)
    case "${SHELL:-}" in
      */zsh) rc="$HOME/.zshrc" ;;
      */fish) rc="" ;;
      *) rc="$HOME/.bashrc" ;;
    esac
    if [ -n "$rc" ]; then
      say "note: $BIN_DIR is not on your PATH. Add it, then open a new shell:"
      say "  echo 'export PATH=\"$BIN_DIR:\$PATH\"' >> $rc"
    else
      say "note: $BIN_DIR is not on your PATH. Add it: fish_add_path $BIN_DIR"
    fi
    ;;
esac

[ -z "$QUIET" ] || exit 0

# What else this machine has, for each way of taking part. Nothing here is required to install.
have() { command -v "$1" >/dev/null 2>&1; }
agents=""
for p in claude codex agy gemini opencode cursor-agent copilot pi omp hermes qwen droid kimi goose amp crush; do
  have "$p" && agents="$agents $p"
done
say ""
if [ -n "$agents" ]; then
  say "agent programs here:$agents"
else
  say "no agent program here (Claude Code, Codex, ...): enough for a hub, which runs no model; a member needs one"
fi
missing=""
for t in bwrap gh tailscale; do
  have "$t" || missing="$missing $t"
done
[ -z "$missing" ] || say "not installed:$missing  (a hub uses bwrap to sandbox checks, gh for GitHub, tailscale to be reached;
  members use bwrap for \`ham agent --sandbox\`)"

say ""
say "next:"
say "  join a run:     ham join <hub address> --password <password>   (or the curl line the run's owner sent you)"
say "  host runs:      ham hub new <owner/repo>                     (this machine becomes their hub)"
say "  one machine:    cd <project> && ham adopt"
case "$agents" in
  *claude*) say "  Claude Code:    claude plugin marketplace add justanotherinternetguy/hamstercule && claude plugin install hamstercule@hamstercule" ;;
esac
[ -z "$agents" ] || say "  other programs: ham skills install && ham hooks install"
