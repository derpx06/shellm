"""Shell hooks. `shellm <words>` leaves the command on the next prompt; Alt-E turns the typed words into a command,
and Alt-E again on that command shows other answers. Key: set SHELLM_KEY (readline form, default \\ee) before the hook."""
import os, shutil

BASH = r'''__shellm_put() {  # $1 may hold a gap marker: put the cursor there
  local head=${1%%$'\x1f'*}
  READLINE_LINE=${1//$'\x1f'/}; READLINE_POINT=${#head}
  __shellm_last=$READLINE_LINE
}
__shellm_fill() { __shellm_put "$__shellm_raw"; bind -r '\e[0n'; }
unalias shellm 2>/dev/null
shellm() {
  case ${1-} in -h|--?*) command shellm "$@"; return;; esac
  local c; c=$(SHELLM_HOOK=1 command shellm "$@") || return
  [ -n "$c" ] || return 0
  __shellm_words=${*#-- }; __shellm_raw=$c; __shellm_last=${c//$'\x1f'/}
  if [ -t 0 ] && [ "${TERM-dumb}" != dumb ] && (( BASH_VERSINFO[0]*100 + BASH_VERSINFO[1] >= 403 )); then
    bind -x '"\e[0n": __shellm_fill'; printf '\e[5n' >/dev/tty   # the terminal answers \e[0n, which types the command into the prompt
  else printf '%s\n' "${c//$'\x1f'/}"; fi
}
__shellm_key() {
  local c
  [ -n "$READLINE_LINE" ] || return 0
  if [ "$READLINE_LINE" = "${__shellm_last-}" ]; then
    c=$(SHELLM_HOOK=1 command shellm --pick "$__shellm_words" "$READLINE_LINE") || return 0
  else
    c=$(SHELLM_HOOK=1 command shellm --widget bash -- "$READLINE_LINE") || return 0
    __shellm_words=$READLINE_LINE
  fi
  __shellm_put "$c"
  [ "$c" != "$__shellm_words" ] || __shellm_last=
}
if [[ $- == *i* ]]; then bind -x "\"${SHELLM_KEY:-\\ee}\": __shellm_key"; fi
'''

ZSH = r'''__shellm() {
  case ${1-} in -h|--?*) command shellm "$@"; return;; esac
  local c; c=$(SHELLM_HOOK=1 command shellm "$@") || return
  [[ -n $c ]] || return 0
  c=${c//$'\x1f'/}  # a command typed for the next prompt starts with the cursor at its end
  typeset -g __shellm_words="${*#-- }" __shellm_last=$c
  if [[ -o zle ]]; then print -rz -- "$c"; else print -r -- "$c"; fi
}
__shellm_put() {  # $1 may hold a gap marker: put the cursor there
  local head=${1%%$'\x1f'*}
  BUFFER=${1//$'\x1f'/}; CURSOR=${#head}; typeset -g __shellm_last=$BUFFER
}
__shellm_key() {
  local c
  [[ -n $BUFFER ]] || return 0
  if [[ $BUFFER == "${__shellm_last-}" ]]; then
    c=$(SHELLM_HOOK=1 command shellm --pick "$__shellm_words" "$BUFFER" </dev/tty) && __shellm_put "$c"
  else
    c=$(SHELLM_HOOK=1 command shellm --widget zsh -- "$BUFFER" </dev/tty) && { typeset -g __shellm_words=$BUFFER; __shellm_put "$c"; }
  fi
  [[ ${__shellm_last-} != "${__shellm_words-}" ]] || typeset -g __shellm_last=
  zle reset-prompt
}
alias shellm='noglob __shellm'
if [[ -o zle ]]; then zle -N __shellm_key; bindkey "${SHELLM_KEY:-\ee}" __shellm_key; fi
'''

FISH = r'''function shellm
    switch "$argv[1]"
        case -h '--*'
            command shellm $argv
            return
    end
    set -l c (env SHELLM_HOOK=1 shellm $argv | string collect)
    test -n "$c"; or return 1
    set -g __shellm_words "$argv"
    __shellm_put $c
end
function __shellm_put
    set -l parts (string split -- \x1f $argv[1])
    set -g __shellm_last (string join -- '' $parts)
    commandline -r -- $__shellm_last
    commandline -C (string length -- $parts[1])
end
function __shellm_key
    set -l line (commandline | string collect)
    test -n "$line"; or return
    set -l c
    if test "$line" = "$__shellm_last"
        set c (env SHELLM_HOOK=1 shellm --pick "$__shellm_words" "$line" </dev/tty | string collect)
    else
        set c (env SHELLM_HOOK=1 shellm --widget fish -- "$line" </dev/tty | string collect)
        test -n "$c"; and set -g __shellm_words $line
    end
    if test -n "$c"
        __shellm_put $c
        test "$c" != "$__shellm_words"; or set -g __shellm_last
    end
    commandline -f repaint
end
if status is-interactive
    set -q SHELLM_KEY; or set -l SHELLM_KEY \ee
    bind $SHELLM_KEY __shellm_key
    bind -M insert $SHELLM_KEY __shellm_key 2>/dev/null
end
'''

INIT = {"bash": BASH, "zsh": ZSH, "fish": FISH}
BEGIN, END = "# >>> shellm >>>", "# <<< shellm <<<"


def rc_file(shell):
    if shell == "fish": return os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"), "fish", "conf.d", "shellm.fish")
    if shell == "zsh": return os.path.join(os.environ.get("ZDOTDIR") or os.path.expanduser("~"), ".zshrc")
    return os.path.expanduser("~/.bashrc")


def my_shells():
    """The login shell, plus every shell that already has a startup file."""
    login = os.path.basename(os.environ.get("SHELL", ""))
    found = [s for s in INIT if s == login or (s != "fish" and os.path.exists(rc_file(s))) or (s == "fish" and os.path.isdir(os.path.dirname(os.path.dirname(rc_file(s)))))]
    return found or ["bash"]


def without_block(text):
    out, skip = [], False
    for line in text.splitlines(True):
        if line.startswith(BEGIN): skip = True
        if not skip: out.append(line)
        if line.startswith(END): skip = False
    return "".join(out).rstrip("\n") + "\n" if "".join(out).strip() else ""


def broken(text): return text.count(BEGIN) != text.count(END)


def write(path, text):
    """All or nothing (a full disk must not leave an empty .bashrc), keeping the file mode and any symlink."""
    real = os.path.realpath(path); tmp = real + ".shellm.tmp"
    with open(tmp, "w", errors="surrogateescape") as f: f.write(text)
    if os.path.exists(real): shutil.copymode(real, tmp)
    os.replace(tmp, real)


def block(shell, program):
    """The lines added to the startup file (also shown by setup before it asks)."""
    q = "'" + program.replace("'", "'\\''") + "'"
    bin_dir = "'" + os.path.dirname(program).replace("'", "'\\''") + "'"
    if shell == "fish": return f"contains -- {bin_dir} $PATH; or set -gx PATH {bin_dir} $PATH\ntest -x {q}; and {q} --init fish 2>/dev/null | source"
    return f'case ":$PATH:" in *:{bin_dir}:*) ;; *) PATH={bin_dir}:$PATH;; esac\n[ -x {q} ] && eval "$({q} --init {shell} 2>/dev/null)"'


def install_rc(shell, program):
    """Add (or refresh) one marked block; the first change keeps a backup. Symlinked dotfiles are written through."""
    if shell not in INIT: raise ValueError(f"unknown shell {shell}")
    path = rc_file(shell); os.makedirs(os.path.dirname(path), exist_ok=True)
    if shell == "bash": hook_login_shell()
    cur = open(path, errors="surrogateescape").read() if os.path.exists(path) else ""
    if broken(cur): return f"left unchanged: a '{BEGIN}' or '{END}' line is missing; delete the old shellm lines and run again"
    new = without_block(cur) + f"{BEGIN}\n{block(shell, program)}\n{END}\n"
    if new == cur: return "already set up"
    if cur and not os.path.exists(path + ".shellm.bak"): shutil.copy(path, path + ".shellm.bak")
    write(path, new)
    return "added"


def uninstall_rc(shell):
    path = rc_file(shell)
    if shell == "bash": unhook_login_shell()
    if not os.path.exists(path): return False
    cur = open(path, errors="surrogateescape").read()
    if BEGIN not in cur or broken(cur): return False
    new = without_block(cur)
    if shell == "fish" and not new.strip(): os.remove(path)
    else: write(path, new)
    return True


LOGIN_FILES = (".bash_profile", ".bash_login", ".profile")


def hook_login_shell():
    """bash login shells (SSH, consoles) read only the first of these, not .bashrc: make that one load it, or autofill is missing there."""
    paths = [os.path.expanduser("~/" + f) for f in LOGIN_FILES]
    path = next((p for p in paths if os.path.exists(p)), paths[-1])
    cur = open(path, errors="surrogateescape").read() if os.path.exists(path) else ""
    if "bashrc" in cur or broken(cur): return
    if cur and not os.path.exists(path + ".shellm.bak"): shutil.copy(path, path + ".shellm.bak")
    write(path, without_block(cur) + f'{BEGIN}\nif [ -n "${{BASH_VERSION-}}" ] && [ -f ~/.bashrc ]; then . ~/.bashrc; fi\n{END}\n')


def unhook_login_shell():
    for f in LOGIN_FILES:
        path = os.path.expanduser("~/" + f)
        if not os.path.exists(path): continue
        cur = open(path, errors="surrogateescape").read()
        if BEGIN not in cur or broken(cur): continue
        new = without_block(cur)
        if new.strip(): write(path, new)
        else: os.remove(path)
