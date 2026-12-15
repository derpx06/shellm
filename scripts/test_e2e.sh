#!/bin/bash
# The real thing, in throwaway containers: the site's one-line installer (tag archive from GitHub, model from Hugging Face), a few requests, uninstall.
# Python is NOT preinstalled: the installer has to add it. Needs network.   bash scripts/test_e2e.sh [debian ubuntu fedora alma arch alpine suse]
set -u
R="$(cd "$(dirname "$0")/.." && pwd)"; rc=0
declare -A IMG=([debian]=debian:stable-slim [fedora]=fedora:latest [ubuntu]=ubuntu:24.04 [alma]=almalinux:9 [arch]=archlinux:base [alpine]=alpine:3.22 [suse]=opensuse/tumbleweed)
declare -A PREP=([debian]="apt-get update -qq && apt-get install -qq -y curl ca-certificates >/dev/null" [ubuntu]="apt-get update -qq && apt-get install -qq -y curl ca-certificates >/dev/null"
  [fedora]="dnf install -q -y curl >/dev/null" [alma]="dnf install -q -y --allowerasing curl >/dev/null" [arch]="pacman -Syu -q --noconfirm curl >/dev/null" [alpine]="apk add -q curl" [suse]="zypper -n -q install curl >/dev/null")
declare -A PM=([debian]=apt [ubuntu]=apt [fedora]=dnf [alma]=dnf [arch]=pacman [alpine]=apk [suse]=zypper)
for d in "${@:-debian ubuntu fedora alma arch alpine suse}"; do for d in $d; do
  echo "================ $d"
  timeout ${TIMEOUT:-1500} docker run --rm --memory 3g --cpus 4 -v "$R/site/public:/site:ro" "${IMG[$d]}" sh -c "
    set -e
    ${PREP[$d]}
    export HOME=/root SHELL=/bin/bash
    sh /site/install.sh --yes
    export PATH=\$HOME/.local/bin:\$PATH
    shellm --doctor && echo doctor: ok
    got=\$(shellm install htop </dev/null 2>/dev/null); echo \"install htop -> \$got\"; case \"\$got\" in ${PM[$d]}*) echo label: ok;; *) echo label: FAIL;; esac
    echo \"show hidden files -> \$(shellm show hidden files </dev/null 2>/dev/null)\"
    echo \"where am i -> \$(shellm where am i </dev/null 2>/dev/null)\"
    shellm --uninstall >/dev/null
    [ ! -e \$HOME/.local/share/shellm ] && [ ! -e \$HOME/.local/bin/shellm ] && echo uninstall: clean
  " 2>&1 | tail -${TAIL:-14}
  [ "${PIPESTATUS[0]}" = 0 ] || { echo "$d FAILED"; rc=1; }
done; done; exit $rc
