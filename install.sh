#!/bin/sh
# shellm installer (any Linux with Python 3.10+). Everything goes under your home folder; re-run to upgrade.
#   sh install.sh [--model-dir DIR] [--model-url URL] [--yes]     DIR holds shellm-q8.gguf; --yes: no questions
#   The model step and the shell step are done by  shellm --setup  (same screens when you re-run it later).
#   Undo: shellm --uninstall
set -eu
SRC="$(cd "$(dirname "$0")" && pwd)"; APP="${XDG_DATA_HOME:-$HOME/.local/share}/shellm"; BIN="$HOME/.local/bin"
WHEELS="https://abetlen.github.io/llama-cpp-python/whl/cpu"
MDIR=""; MURL=""; YES=""
die() { [ -z "${LIVE:-}" ] || printf '\r\033[K' >&2; echo "shellm: $*" >&2; exit 1; }
# colour and the animated block only in a real terminal; piped, logged or NO_COLOR runs stay plain text
if [ -t 1 ] && [ -z "${NO_COLOR:-}" ] && [ "${TERM:-dumb}" != dumb ]; then
  G=$(printf '\033[38;5;114m'); D=$(printf '\033[2m'); O=$(printf '\033[0m'); LIVE=1
else G=""; D=""; O=""; LIVE=""; fi
STEPS="Finding a cozy spot for shellm|Warming up the workshop|Waking up the little brain|Teaching your terminal to listen"
STEP=0
# spin "what is happening" command args...   one step of the install; in a terminal it is drawn by shellm/installui.py
spin() {
  msg=$1; shift; STEP=$((STEP + 1))
  if [ -z "$LIVE" ] || [ ! -f "$SRC/shellm/installui.py" ]; then echo "shellm: $msg"; "$@"; return; fi
  SHELLM_STEPS="$STEPS" "$PY" "$SRC/shellm/installui.py" $((STEP - 1)) -- "$@"
}
while [ $# -gt 0 ]; do case "$1" in
  --model-dir|--model-url) [ $# -ge 2 ] || die "$1 needs a value"; if [ "$1" = --model-dir ]; then MDIR="$2"; else MURL="$2"; fi; shift 2;;
  --yes|-y) YES=1; shift;; *) echo "unknown option: $1" >&2; exit 2;; esac; done

# 1. checks, before anything is written
[ "$(uname -s)" = Linux ] || die "shellm runs on Linux (including Windows WSL). macOS, BSD and native Windows are not supported."
case "$(uname -m)" in
  x86_64) grep -qw avx2 /proc/cpuinfo || die "this CPU has no AVX2 (roughly: older than 2013); the prebuilt model runtime would crash on it.";;
  aarch64|arm64) ;;
  *) die "unsupported processor: $(uname -m) (x86_64 and aarch64 only)";;
esac
[ -r /etc/os-release ] && . /etc/os-release
case " ${ID:-} ${ID_LIKE:-} " in
  *" debian "*|*" ubuntu "*) ADD="apt-get update && apt-get install -y python3 python3-venv";;
  *" fedora "*) if [ "${ID:-}" = fedora ]; then ADD="dnf install -y python3"; else ADD="dnf install -y python3.11"; fi;;
  *" rhel "*|*" centos "*) ADD="dnf install -y python3.11";;
  *" arch "*) ADD="pacman -S --needed --noconfirm python";;
  *" alpine "*) ADD="apk add python3 bash";;
  *" suse "*|*" opensuse "*) ADD="zypper --non-interactive install python311";;
  *) ADD="";;
esac
[ -z "$LIVE" ] || printf '  %s✓%s your computer looks great %s(%s, %s)%s\n' "$G" "$O" "$D" "${PRETTY_NAME:-Linux}" "$(uname -m)" "$O"
find_python() {
  PY=""
  for p in python3 python3.14 python3.13 python3.12 python3.11 python3.10; do
    "$p" -c 'import sys, venv, ensurepip; sys.exit(sys.version_info < (3, 10))' 2>/dev/null && { PY="$p"; return 0; }
  done
  return 1
}
if ! find_python; then
  [ -n "$ADD" ] || die "Python 3.10 or newer (with venv) is needed. Install it, then run this again."
  SUDO=""
  if [ "$(id -u)" != 0 ]; then
    command -v sudo >/dev/null 2>&1 || die "Python is missing and sudo is not here. As root, run:  $ADD   then run this again."
    SUDO="sudo "
  fi
  echo "shellm: Python is not installed. To add it:  ${SUDO}sh -c '$ADD'"
  if [ -z "$YES" ]; then
    (: </dev/tty) 2>/dev/null || die "run the command above, then run this again."
    printf 'shellm: run it now? [Y/n] '; read -r reply </dev/tty
    case "$reply" in n*|N*) die "nothing was changed.";; esac
  fi
  ${SUDO}sh -c "$ADD" </dev/null || die "could not install Python. Run the command above yourself, then run this again."
  find_python || die "Python 3.10 or newer is still not available after that. Install it, then run this again."
fi
if [ -z "$MDIR$MURL" ]; then  # a release folder or a source checkout carries the model next to this script
  for d in "$SRC/model" "$SRC/outputs/gguf"; do [ -f "$d/shellm-q8.gguf" ] && { MDIR="$d"; break; }; done
fi
mkdir -p "$APP" "$BIN"
FREE_MB=$(df -Pk "$APP" | { read -r _; read -r _ _ _ free _; echo $((free / 1024)); })  # no awk: bare openSUSE has none
[ -f "$APP/model/shellm-q8.gguf" ] || [ "$FREE_MB" -ge 900 ] || die "need about 900 MB free in $APP (program and model), only $FREE_MB MB"

# 2. program (prebuilt runtime only: nothing is compiled)
[ -z "$LIVE" ] && echo "shellm: setting up in $APP" || printf '  %ssettling in at %s%s\n' "$D" "$APP" "$O"
[ -x "$APP/venv/bin/shellm" ] && "$APP/venv/bin/shellm" --stop >/dev/null 2>&1 || true
# the program that works now is set aside, and put back if this upgrade fails (no network, say)
rm -rf "$APP/venv.old"; [ ! -d "$APP/venv" ] || mv "$APP/venv" "$APP/venv.old"
undo() { rm -rf "$APP/venv"; [ ! -d "$APP/venv.old" ] || mv "$APP/venv.old" "$APP/venv"; die "$1"; }
spin "Finding a cozy spot for shellm" "$PY" -m venv "$APP/venv" || undo "could not create a Python environment"   # fresh each time, so a system Python upgrade is repaired by re-running
PIP="$APP/venv/bin/pip"; spin "Warming up the workshop" "$PIP" install -q --disable-pip-version-check --upgrade pip || undo "could not download from the package index"
spin "Waking up the little brain" "$PIP" install -q --only-binary=:all: --extra-index-url "$WHEELS" llama-cpp-python || undo "could not download the model runtime"
spin "Teaching your terminal to listen" "$PIP" install -q --no-deps --force-reinstall "$SRC" || undo "could not install shellm"
rm -rf "$APP/venv.old"

cp "$SRC/NOTICE" "$APP/NOTICE"
ln -sf "$APP/venv/bin/shellm" "$BIN/shellm"

# 3. model, shell hook, first try: the setup screens (plain lines when nobody is watching; also works with  curl ... | sh)
run_setup() {
  set -- --setup
  [ -z "$MDIR" ] || set -- "$@" --model-dir "$MDIR"
  [ -z "$MURL" ] || set -- "$@" --model-url "$MURL"
  [ -z "$YES" ] || set -- "$@" --yes
  PATH="$BIN:$PATH" "$BIN/shellm" "$@"
}
if [ -t 1 ] && (: </dev/tty) 2>/dev/null; then run_setup </dev/tty
else YES=1; run_setup; fi
PATH="$BIN:$PATH" "$BIN/shellm" --doctor >/dev/null || { PATH="$BIN:$PATH" "$BIN/shellm" --doctor; die "something is missing (see above)"; }
