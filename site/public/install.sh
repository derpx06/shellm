#!/bin/sh
# One-line installer:  curl -fsSL https://shellm.derpx06.com/install.sh | sh
# Downloads one tagged shellm release and runs its install.sh (which adds Python if needed). Options are passed on: --yes
set -eu
main() {  # wrapped so a cut download runs nothing
  VERSION=v0.5.1
  ARCHIVE="${SHELLM_ARCHIVE_URL:-https://github.com/derpx06/shellm/archive/refs/tags/$VERSION.tar.gz}"
  MODEL="${SHELLM_MODEL_URL:-https://huggingface.co/Manas200/shellm/resolve/main}"
  tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
  echo "shellm: getting $VERSION"
  curl -fsSL "$ARCHIVE" -o "$tmp/shellm.tar.gz" || { echo "shellm: could not download $ARCHIVE" >&2; exit 1; }
  mkdir "$tmp/src" && tar -xzf "$tmp/shellm.tar.gz" -C "$tmp/src" --strip-components=1
  sh "$tmp/src/install.sh" --model-url "$MODEL" "$@"
}
main "$@"
