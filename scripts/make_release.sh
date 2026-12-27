#!/bin/sh
# One self-contained file to hand to someone: dist/shellm-VERSION-linux.tar (program + model + installer) and its checksum.
#   sh scripts/make_release.sh          then, on any Linux:  tar -xf shellm-*.tar && sh shellm-*/install.sh
set -eu
R="$(cd "$(dirname "$0")/.." && pwd)"; cd "$R"
V=$(sed -n 's/^__version__ = "\(.*\)"/\1/p' shellm/__init__.py); N="shellm-$V"
# every place that names the version must agree, or the site would point at a tag that is not there
case "$V" in *b*) INST=site/public/install-beta.sh; LATEST=ok;; *) INST=site/public/install.sh; LATEST=;; esac  # a beta has its own installer and is never "latest"
G="${GGUF_DIR:-outputs/gguf}"  # folder holding shellm-q8.gguf
[ "$(sed -n 's/^version = "\(.*\)"/\1/p' pyproject.toml)" = "$V" ] && grep -q "VERSION=v$V\$" "$INST" && { [ -n "$LATEST" ] || grep -q "\"version\":\"$V\"" site/public/latest.json; } || { echo "version mismatch: shellm/__init__.py, pyproject.toml, $INST, site/public/latest.json" >&2; exit 1; }
(cd "$G" && awk '{print $1"  "$2}' "$R/shellm/model.sha256" | sha256sum -c --quiet) || { echo "model files do not match shellm/model.sha256" >&2; exit 1; }
tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
mkdir -p "$tmp/$N/model" "$tmp/$N/shellm" dist
cp install.sh pyproject.toml NOTICE LICENSE "$tmp/$N/"; cp shellm/README.md "$tmp/$N/README.md"; cp shellm/README.md "$tmp/$N/shellm/"
cp shellm/*.py shellm/flagcards.json shellm/model.sha256 "$tmp/$N/shellm/"
cp "$G/shellm-q8.gguf" "$tmp/$N/model/"  # the smaller copy is made on the machine that needs it
tar -C "$tmp" -cf "dist/$N-linux.tar" "$N"
(cd dist && sha256sum "$N-linux.tar" > "$N-linux.tar.sha256"); ls -lh dist
