#!/bin/bash
# Fresh-machine test in throwaway containers: install, self-check, real shells in a pseudo-terminal, uninstall.
#   bash scripts/test_install.sh [debian ubuntu fedora alma arch alpine suse]      (needs outputs/gguf and network for packages)
#   PLATFORM=linux/arm64 bash scripts/test_install.sh ...   the same on ARM through qemu emulation (slow; Arch has no ARM image)
set -u
R="$(cd "$(dirname "$0")/.." && pwd)"; rc=0
declare -A IMG=([debian]=debian:stable-slim [fedora]=fedora:latest [ubuntu]=ubuntu:24.04 [alma]=almalinux:9 [arch]=archlinux:base [alpine]=alpine:3.22 [suse]=opensuse/tumbleweed)
declare -A PREP=(
  [debian]="apt-get update -qq && apt-get install -qq -y python3 python3-venv zsh fish man-db >/dev/null"
  [ubuntu]="apt-get update -qq && DEBIAN_FRONTEND=noninteractive apt-get install -qq -y python3 python3-venv zsh fish man-db >/dev/null"
  [alma]="dnf install -q -y python3.11 zsh man-db util-linux >/dev/null"
  [fedora]="dnf install -q -y python3 zsh fish man-db util-linux >/dev/null"
  [arch]="pacman -Syu -q --noconfirm python zsh fish man-db >/dev/null"
  [alpine]="apk add -q python3 bash zsh fish mandoc"
  [suse]="zypper -n -q install python3 zsh fish man >/dev/null")
declare -A PM=([debian]=apt [ubuntu]=apt [fedora]=dnf [alma]=dnf [arch]=pacman [alpine]=apk [suse]=zypper)
for d in "${@:-debian ubuntu fedora alma arch alpine suse}"; do for d in $d; do
  echo "================ $d (${IMG[$d]})"
  [ -n "${PLATFORM:-}" ] && [ "$d" = arch ] && { echo "arch: no official ARM image, skipped"; continue; }
  timeout ${TIMEOUT:-1200} docker run --rm ${PLATFORM:+--platform $PLATFORM} --memory 3g --cpus 4 -v "$R:/repo:ro" "${IMG[$d]}" sh -c "
    set -e
    ${PREP[$d]}
    mkdir /tmp/src && cd /repo && cp -r install.sh pyproject.toml NOTICE shellm /tmp/src/ && cd /tmp
    export SHELL=/bin/bash HOME=/root
    (cd /repo/outputs/gguf && python3 -m http.server 8765 --bind 127.0.0.1 >/dev/null 2>&1 &) ; sleep 2
    sh /tmp/src/install.sh --model-url http://127.0.0.1:8765
    python3 /tmp/src/shellm/test_download.py
    export PATH=\$HOME/.local/bin:\$PATH
    \$HOME/.local/share/shellm/venv/bin/python -m shellm.selfcheck
    cd /tmp/src && SHELLM_TEST_SLOW=${SLOW:-1} \$HOME/.local/share/shellm/venv/bin/python shellm/test_daemon.py && cd /tmp
    SHELLM_TEST_SLOW=${SLOW:-1} SHELLM_INSTALLED=1 python3 /tmp/src/shellm/test_shells.py
    for how in \"bash -ic\" \"bash -lic\" \"zsh -ic\" \"fish -ic\"; do command -v \${how%% *} >/dev/null || continue; [ \${how%% *} = zsh ] && SHELL=/bin/zsh shellm --install-shell zsh >/dev/null; [ \${how%% *} = fish ] && shellm --install-shell fish >/dev/null; if \$how 'type shellm' 2>/dev/null | grep -qi function; then echo \"new \$how: autofill loaded\"; elif [ \${how%% *} = zsh ] && \$how 'type shellm' 2>/dev/null | grep -q alias; then echo \"new \$how: autofill loaded\"; else echo \"new \$how: NOT LOADED\"; fi; done
    got=\$(shellm install htop </dev/null 2>/dev/null); echo \"label: install htop -> \$got\"; case \"\$got\" in ${PM[$d]}*) echo label: ok;; *) echo label: FAIL;; esac
    shellm show the files </dev/null 2>/dev/null
    shellm --status
    shellm --uninstall
    [ ! -e \$HOME/.local/share/shellm ] && [ ! -e \$HOME/.local/bin/shellm ] && ! grep -qs shellm \$HOME/.bashrc \$HOME/.profile \$HOME/.bash_profile \$HOME/.zshrc && echo uninstall: clean
  " 2>&1 | tail -34 || true
  [ "${PIPESTATUS[0]}" = 0 ] || { echo "$d FAILED"; rc=1; }
done; done
exit $rc
