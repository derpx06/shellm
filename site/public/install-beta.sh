#!/bin/sh
# Kept for old links:  install-beta.sh installs the same release as install.sh
# Downloads one tagged shellm release and runs its install.sh (which adds Python if needed). Options are passed on: --yes
set -eu
main() {  # wrapped so a cut download runs nothing
  VERSION=v0.6.0
  ARCHIVE="${SHELLM_ARCHIVE_URL:-https://github.com/derpx06/shellm/archive/refs/tags/$VERSION.tar.gz}"
  MODEL="${SHELLM_MODEL_URL:-https://huggingface.co/Manas200/nl2sh-shellm-small/resolve/v0.6.0}"
  tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
  if [ -t 1 ] && [ -z "${NO_COLOR:-}" ] && [ "${TERM:-dumb}" != dumb ]; then  # a turning ring while the download runs
    case "${LC_ALL:-${LC_CTYPE:-${LANG:-}}}" in C|POSIX|*[Aa][Ss][Cc][Ii][Ii]*|*8859*) FR="| / - \\";; *) FR="◜ ◠ ◝ ◞ ◡ ◟";; esac
    curl -fsSL "$ARCHIVE" -o "$tmp/shellm.tar.gz" & pid=$!; k=0
    printf '\033[?25l'; while kill -0 "$pid" 2>/dev/null; do
      for f in $FR; do c=$(echo 63 69 105 141 177 213 | cut -d" " -f$((k % 6 + 1))); k=$((k + 1)); printf '\r  \033[1;38;5;%sm%s\033[0m Getting shellm %s ' "$c" "$f" "$VERSION"; sleep 0.08 2>/dev/null || sleep 1; kill -0 "$pid" 2>/dev/null || break; done
    done
    if wait "$pid"; then printf '\r\033[K  \033[1;32m✓\033[0m Got shellm %s\n\033[?25h' "$VERSION"
    else printf '\r\033[K\033[?25h' >&2; echo "shellm: could not download $ARCHIVE" >&2; exit 1; fi
  else
    echo "shellm: getting $VERSION"
    curl -fsSL "$ARCHIVE" -o "$tmp/shellm.tar.gz" || { echo "shellm: could not download $ARCHIVE" >&2; exit 1; }
  fi
  mkdir "$tmp/src" && tar -xzf "$tmp/shellm.tar.gz" -C "$tmp/src" --strip-components=1
  sh "$tmp/src/install.sh" --model-url "$MODEL" "$@"
}
main "$@"
