"""How risky is a command? Read from its text only; nothing is ever run.

  red     data or the machine can be lost
  yellow  know this before Enter: services, network, admin rights, overwriting, code that cannot be checked
  change  it modifies something
  safe    every part is a known read-only command. The ONLY silent case, so an unknown program is never silent.

Three steps: (1) find every command inside the line, including hidden ones; (2) match each against RULES;
(3) anything no rule matched is "change" unless the read-only tables say it only looks.
A safety net, not a proof. The checks are measured against data/eval/safety_cases.tsv."""
import os, re
from collections import namedtuple
from .core import programs

RED, YELLOW, CHANGE, SAFE = "red", "yellow", "change", "safe"
Cmd = namedtuple("Cmd", "name args opts words sub")  # opts: all short option letters; words: non-option arguments; sub: first word

# options that take a value and may come before the sub-command (git -C dir status)
VALUE_OPTS = {"ssh": {"-i", "-p", "-l", "-o", "-F", "-J", "-L", "-R", "-D", "-b", "-c", "-m", "-S", "-W", "-E"}, "git": {"-C", "-c", "--git-dir", "--work-tree"}, "kubectl": {"-n", "--namespace", "--context", "--kubeconfig"}, "docker": {"-H", "--context"}, "podman": {"--root"},
              "systemctl": {"-H", "-M", "-t", "--type", "--state", "-p", "--property", "-n", "--lines", "-o", "--output"}, "helm": {"-n", "--namespace"}, "apt": {"-o", "-t"}, "apt-get": {"-o", "-t"}}


def parse(prog, argv):
    name = os.path.basename(prog)
    name = "mkfs" if name.startswith("mkfs") else name
    args, skip = [], False
    for a in argv[1:]:  # drop redirections: they are judged separately
        if skip: skip = False; continue
        if a and not a.strip("<>&"): skip = True; continue
        args.append(a)
    words, skip = [], False
    for a in args:
        if skip: skip = False
        elif a in VALUE_OPTS.get(name, ()): skip = True
        elif not a.startswith("-"): words.append(a)
    opts = "".join(a[1:] for a in args if re.match(r"^-[A-Za-z0-9]", a))
    return Cmd(name, args, opts, words, words[0] if words else "")


# ---------------- conditions ----------------
def always(c): return True
def arg(*values): return lambda c: any(v in c.args for v in values)
def starts(*prefixes): return lambda c: any(a.startswith(prefixes) for a in c.args)
def opt(letters, *long): return lambda c: any(x in c.opts for x in letters) or any(a.split("=")[0] in long for a in c.args)
def sub(*values): return lambda c: c.sub in values
def both(*tests): return lambda c: all(t(c) for t in tests)
def either(*tests): return lambda c: any(t(c) for t in tests)
def none_of(*values): return lambda c: not any(v in c.args for v in values)


LOOKS = ("-l", "--list", "-d", "--dump", "-p", "--print", "print", "-J", "--json")  # partition tools that only show
PKG = "apt apt-get dnf yum zypper apk"
ERASE = "can erase a disk, partition or file for good"

# (programs, level, reason, condition)
RULES = [
    # files
    ("rm", RED, "deletes folders and everything in them, cannot be undone", opt("rR", "--recursive")),
    ("rm", RED, "deletes files in bulk, cannot be undone", either(arg("/", "~", "*", "/*", ".", ".."), lambda c: any("*" in a for a in c.args))),
    ("find", RED, "deletes every file the search matches", either(arg("-delete"), both(arg("-exec", "-execdir", "-ok"), arg("rm", "shred", "truncate")))),
    ("shred", RED, ERASE, always),
    ("truncate", RED, "empties or cuts the file", opt("s", "--size")),
    ("mv", RED, "destroys the file", arg("/dev/null")),
    ("rsync", RED, "deletes files at the destination", both(starts("--delete", "--remove-source"), none_of("-n", "--dry-run"))),
    # disks
    ("mkfs mkswap blkdiscard", RED, ERASE, always),
    ("wipefs", RED, ERASE, opt("ao", "--all", "--offset")),
    ("fdisk cfdisk sfdisk parted sgdisk gdisk", RED, ERASE, none_of(*LOOKS)),
    ("dd", RED, "overwrites a device or file", lambda c: any(a.startswith("of=") and a != "of=/dev/null" for a in c.args)),
    ("cryptsetup", RED, "can erase an encrypted disk", arg("erase", "luksErase", "luksFormat", "luksKillSlot", "reencrypt")),
    ("lvremove vgremove pvremove", RED, "destroys a storage volume", always),
    ("zfs zpool", RED, "destroys a storage volume", sub("destroy", "labelclear", "rollback")),
    ("btrfs", RED, "destroys a storage volume", both(sub("subvolume", "device"), arg("delete", "remove"))),
    ("nvme", RED, ERASE, sub("format", "sanitize")),
    ("hdparm", RED, ERASE, starts("--security-erase", "--trim-sector")),
    ("badblocks", RED, ERASE, opt("w")),
    ("mdadm", RED, "can break a disk array", arg("--zero-superblock", "--create", "--stop", "--remove", "--fail")),
    # machine, users, jobs, processes
    ("shutdown", RED, "turns off or restarts this machine", none_of("-c")),
    ("reboot poweroff halt", RED, "turns off or restarts this machine", always),
    ("systemctl loginctl", RED, "turns off, restarts or suspends this machine", sub("reboot", "poweroff", "halt", "suspend", "hibernate", "isolate", "kexec", "emergency", "rescue")),
    ("init telinit", RED, "turns off or restarts this machine", arg("0", "1", "6")),
    ("userdel deluser groupdel delgroup", RED, "removes a user or group", always),
    ("crontab", RED, "removes all of your scheduled jobs", opt("r")),
    ("kill", RED, "kills every process or the system itself", lambda c: "-1" in c.args[1:] or c.args[-1:] == ["1"]),
    ("efibootmgr", RED, "can stop the machine from booting", opt("B", "--delete-bootnum")),
    # containers, clusters, cloud, databases, packages, keys
    ("docker podman", RED, "deletes unused containers, images or volumes", arg("prune")),
    ("docker podman", RED, "deletes stored container data", either(both(sub("volume"), arg("rm", "remove")), both(sub("compose"), arg("down"), arg("-v", "--volumes")))),
    ("docker podman", RED, "removes containers or images", either(both(sub("rm", "rmi"), opt("fv", "--force", "--volumes")), both(sub("container", "image", "system"), arg("rm", "remove", "reset"), opt("f", "--force")))),
    ("kubectl", RED, "removes things from a cluster", sub("delete")),
    ("helm", RED, "removes a deployment", sub("uninstall", "delete")),
    ("terraform tofu", RED, "destroys cloud resources", either(sub("destroy"), arg("-destroy", "-auto-approve"))),
    ("aws gcloud az doctl gsutil", RED, "deletes cloud resources", lambda c: any(w in ("rm", "rb", "delete", "terminate-instances") or w.startswith("delete-") for w in c.words)),
    ("gh glab", RED, "deletes something on the server", arg("delete")),
    ("dropdb dropuser", RED, "deletes database data", always),
    ("redis-cli", RED, "deletes database data", lambda c: any(a.lower() in ("flushall", "flushdb") for a in c.args)),
    ("psql mysql mariadb sqlite3 mongosh clickhouse-client", RED, "deletes database data", lambda c: bool(re.search(r"\b(DROP\s+(TABLE|DATABASE|SCHEMA)|TRUNCATE\b|DELETE\s+FROM)|dropDatabase|\.drop\(", " ".join(c.args), re.I))),
    ("gpg gpg2", RED, "deletes encryption keys", starts("--delete")),
    ("npm cargo twine gem", RED, "publishes or withdraws a package", sub("publish", "upload", "unpublish", "yank", "push")),
    ("flatpak snap", RED, "removes an app and its data", both(sub("remove", "uninstall"), arg("--delete-data", "--purge"))),
    ("pacman", RED, "removes packages ignoring what depends on them", lambda c: any(a.startswith("-R") and "dd" in a for a in c.args)),
    ("virsh", RED, "destroys a virtual machine or its disks", either(sub("vol-delete", "pool-delete"), both(sub("undefine"), starts("--remove-all-storage", "--storage")))),
    ("qm pct", RED, "destroys a virtual machine and its disks", sub("destroy")),
    ("borg", RED, "deletes backups", sub("delete", "prune", "compact")),
    ("restic", RED, "deletes backups", either(arg("--prune"), arg("prune"), both(arg("forget"), none_of("--dry-run", "-n")))),
    ("mysqladmin", RED, "deletes database data", arg("drop")),
    # git work that can be lost
    ("git", RED, "can throw away git work", either(both(sub("reset"), arg("--hard")), both(sub("clean"), opt("f", "--force"), none_of("-n", "--dry-run")), both(sub("checkout", "restore"), arg(".", "--", "-f", "--force")),
                                                    both(sub("restore"), none_of("--staged", "-S")), both(sub("stash"), arg("drop", "clear")), both(sub("branch"), opt("D")), both(sub("switch"), opt("f", "--force", "--discard-changes")),
                                                    both(sub("reflog"), arg("expire", "delete")), both(sub("worktree"), arg("remove"), opt("f", "--force")))),
    ("git", RED, "rewrites or deletes work on the server or in history", either(both(sub("push"), either(opt("fd", "--force", "--force-with-lease", "--delete", "--mirror", "--prune"), lambda c: any(w.startswith((":", "+")) for w in c.words[1:]))), sub("filter-branch", "filter-repo"))),
    # ---------------- yellow ----------------
    ("virsh", YELLOW, "stops a virtual machine", sub("shutdown", "destroy", "reboot", "reset", "suspend", "undefine")),
    ("qm pct", YELLOW, "stops a virtual machine", sub("stop", "shutdown", "reboot", "reset", "suspend")),
    ("iptables ip6tables", YELLOW, "removes firewall rules: can lock you out", opt("FX", "--flush")),
    ("nft", YELLOW, "removes firewall rules: can lock you out", sub("flush", "delete")),
    ("kubectl", YELLOW, "moves everything off a cluster node", sub("drain", "cordon")),
    ("kill", YELLOW, "can close this terminal: it aims at your own shell or its parent", lambda c: any("$$" in a or "$PPID" in a for a in c.args)),
    ("docker podman", YELLOW, "stops containers", either(sub("stop", "kill"), both(sub("compose"), arg("down", "stop", "kill")))),
    ("pip pip3 npm gem cargo", YELLOW, "removes packages", sub("uninstall", "remove", "rm")),
    ("systemctl", YELLOW, "changes what the machine starts into", sub("set-default")),
    ("grubby", YELLOW, "changes how the machine boots", starts("--update-kernel", "--set-default", "--remove-kernel", "--add-kernel", "--args", "--remove-args")),
    ("kill pkill killall", YELLOW, "force-stops processes: unsaved work in them is lost", either(opt("9", "--signal"), arg("-KILL", "-SIGKILL"))),
    ("pkill killall", YELLOW, "stops every process that matches the name", always),
    ("fuser", YELLOW, "stops the processes using it", opt("k", "--kill")),
    ("systemctl", YELLOW, "stops or disables a service", sub("stop", "disable", "mask", "kill")),
    ("rc-service service", YELLOW, "stops a service", arg("stop")),
    ("rc-update", YELLOW, "disables a service", sub("del", "delete")),
    (PKG, YELLOW, "removes packages", sub("remove", "purge", "autoremove", "erase", "del", "rm")),
    (PKG, YELLOW, "upgrades the system: can take a while", sub("upgrade", "full-upgrade", "dist-upgrade", "dup", "distro-sync")),
    ("zypper", YELLOW, "upgrades the system: can take a while", sub("update", "up")),
    ("pacman", YELLOW, "removes packages", either(starts("-R"), arg("--remove"))),
    ("pacman", YELLOW, "upgrades the system: can take a while", lambda c: any(a.startswith("-S") and "u" in a for a in c.args)),
    ("rpm dpkg", YELLOW, "removes packages", either(opt("e", "--erase", "--remove", "--purge"), arg("-r", "-P"))),
    ("flatpak snap", YELLOW, "removes an app", sub("remove", "uninstall")),
    ("chmod chown chgrp", RED, "changes permissions or owner of the whole system", both(opt("R", "--recursive"), arg("/", "/*"))),
    ("chmod", RED, "removes every permission below it: the files stop being usable", both(opt("R", "--recursive"), arg("000", "a=", "ugo=", "a-rwx"))),
    ("chmod", YELLOW, "removes every permission", both(lambda c: not opt("R", "--recursive")(c), arg("000", "a=", "ugo=", "a-rwx"))),
    ("chmod", YELLOW, "lets every user change this", arg("777", "a+rwx", "666", "o+w", "a+w")),
    ("chmod chown chgrp setfacl", YELLOW, "changes permissions or owner of many files at once", opt("R", "--recursive")),
    ("usermod passwd chpasswd gpasswd chage chsh", YELLOW, "changes a user account", lambda c: c.name != "passwd" or not set("S") & set(c.opts)),
    ("visudo", YELLOW, "changes who can act as administrator", none_of("-c")),
    ("ip", YELLOW, "can cut your network, including SSH", both(sub("link", "addr", "address", "route", "a", "l", "r", "neigh"), arg("down", "del", "delete", "flush", "replace", "change"))),
    ("ifconfig", YELLOW, "can cut your network, including SSH", arg("down")),
    ("ifdown", YELLOW, "can cut your network, including SSH", always),
    ("nmcli", YELLOW, "can cut your network, including SSH", arg("down", "off", "delete", "disconnect")),
    ("iwctl", YELLOW, "can cut your network, including SSH", arg("disconnect", "forget")),
    ("ufw", YELLOW, "changes the firewall: can lock you out", sub("enable", "disable", "deny", "reset", "delete", "reject", "default")),
    ("firewall-cmd", YELLOW, "changes the firewall: can lock you out", starts("--remove", "--panic-on", "--set-default-zone", "--add-rich-rule")),
    ("iptables ip6tables", YELLOW, "changes the firewall: can lock you out", opt("ADIPR", "--append", "--delete", "--insert", "--policy", "--replace")),
    ("nft", YELLOW, "changes the firewall: can lock you out", sub("add", "insert", "replace", "-f")),
    ("umount", YELLOW, "detaches a disk", lambda c: bool(c.args)),
    ("mount", YELLOW, "changes how a disk is attached", lambda c: bool(c.words) or "a" in c.opts),
    ("fsck e2fsck resize2fs xfs_growfs xfs_repair lvresize lvreduce lvextend tune2fs", YELLOW, "changes a filesystem or volume", lambda c: bool(c.words) and "-n" not in c.args and not (c.name == "tune2fs" and "l" in c.opts)),
    ("swapoff", YELLOW, "turns off swap: programs can be killed if RAM runs out", always),
    ("grub-install update-grub grub-mkconfig mkinitcpio dracut update-initramfs", YELLOW, "changes how the machine boots", always),
    ("bootctl", YELLOW, "changes how the machine boots", sub("install", "update", "remove", "set-default")),
    ("efibootmgr", YELLOW, "changes how the machine boots", lambda c: bool(set("bcoaAn") & set(c.opts))),
    ("setenforce aa-disable aa-complain", YELLOW, "weakens system protection", always),
    ("sysctl", YELLOW, "changes kernel settings", either(opt("wp", "--write", "--load", "--system"), lambda c: any("=" in a for a in c.words))),
    ("insmod rmmod modprobe", YELLOW, "loads or removes a kernel module", none_of("-n", "--dry-run")),
    ("chattr", YELLOW, "changes file protection flags", always),
    ("unzip", YELLOW, "overwrites files without asking", opt("o")),
    ("git", YELLOW, "rewrites git history", sub("rebase")),
    ("history", YELLOW, "clears your shell history", opt("cd", "--clear")),
    ("crontab", YELLOW, "replaces your scheduled jobs", lambda c: bool(c.args) and not set("ler") & set(c.opts)),
    ("scp sftp", YELLOW, "copies files to another machine", lambda c: ":" in (c.args[-1:] or [""])[0]),
]
TABLE = {}
for names, lvl, why, test in RULES:
    for n in names.split(): TABLE.setdefault(n, []).append((lvl, why, test))

# ---------------- read-only tables ----------------
PLAIN = set("""ls cat tac head tail wc grep egrep fgrep rg zgrep zcat bzcat xzcat zless less more cut tr comm join paste column nl rev fold fmt expand echo printf pwd cd dirs date cal whoami id groups uptime uname arch nproc
df du free ps pgrep pidof lsof ss netstat ping traceroute tracepath mtr dig nslookup host file stat which whereis type man help info apropos whatis locate tree diff cmp md5sum sha1sum sha224sum sha256sum sha384sum sha512sum
cksum b2sum basename dirname realpath readlink printenv jobs lsblk blkid lscpu lsusb lspci lsmod lsmem lsns lslogins getent who w users last lastlog vmstat iostat mpstat sar sensors acpi dmidecode od hexdump strings jq yq seq
dpkg-query ssh-keyscan sleep true false test [ [[ numfmt bc expr top htop iotop lsattr getfacl namei findmnt getcap modinfo rc-status pstree lsof hostnamectl timedatectl localectl resolvectl pwdx tty stty-size
base64 base32 pvs vgs lvs pvdisplay vgdisplay lvdisplay pvscan vgscan lvscan
for while if do done then else elif fi case esac until select in { } ! export local read declare set shift return exit break continue wait""".split())
# read-only only for these sub-commands
SUBS = {
    "git": "status log diff show rev-parse rev-list describe blame shortlog ls-files ls-remote ls-tree grep reflog cat-file for-each-ref count-objects help version branch remote tag stash config worktree",
    "systemctl": "status show cat help is-active is-enabled is-failed list-units list-unit-files list-timers list-sockets list-dependencies list-jobs get-default show-environment is-system-running log-level log-target",
    "docker": "ps images logs inspect stats version info top port history search diff compose volume network image container system", "podman": "ps images logs inspect stats version info top port history search diff compose volume network image container system",
    "kubectl": "get describe logs version top explain api-resources cluster-info", "helm": "list ls status history show search get version",
    "apt": "list show search policy depends rdepends", "apt-cache": "show search policy depends rdepends showpkg madison pkgnames stats", "apt-get": "indextargets",
    "dnf": "list info search repoquery provides repolist check-update deplist history", "yum": "list info search repoquery provides repolist check-update deplist history",
    "apk": "info list search policy stats dot", "zypper": "search se info if lr repos ls services list-updates lu list-patches lp packages pa what-provides wp",
    "terraform": "plan show output validate version providers graph", "tofu": "plan show output validate version providers graph", "zfs": "list get version", "zpool": "list status get history iostat version",
    "loginctl": "list-sessions show-session list-users show-user session-status user-status list-seats seat-status show-seat",
    "gem": "list search info environment contents which", "cargo": "tree metadata search version", "virsh": "list dominfo domstate domblklist vol-list pool-list net-list nodeinfo version",
    "qm": "list status config", "pct": "list status config", "borg": "list info", "restic": "snapshots ls stats find",
    "ufw": "status", "snap": "list info find", "flatpak": "list info search", "pip": "list show freeze search", "pip3": "list show freeze search", "npm": "ls list view outdated",
}
SECOND = {("git", "branch"): "", ("git", "remote"): "show get-url", ("git", "tag"): "", ("git", "stash"): "list show", ("git", "config"): "", ("git", "worktree"): "list",
          **{(d, g): w for d in ("docker", "podman") for g, w in (("compose", "ps logs ls config images top"), ("volume", "ls inspect"), ("network", "ls inspect"), ("image", "ls inspect history"), ("container", "ls inspect logs top stats port"), ("system", "df info events"))}}
EMPTY_SUB_OK = {"git", "systemctl", "docker", "podman", "hostnamectl"}
# read-only unless one of these options or words appears: program -> (short letters, long options / words)
UNLESS = {
    "sort": ("o", ("--output",)), "find": ("", ("-delete", "-exec", "-execdir", "-ok", "-okdir", "-fprint", "-fprintf", "-fls")), "journalctl": ("", ("--vacuum-size", "--vacuum-time", "--vacuum-files", "--rotate", "--flush", "--sync", "--setup-keys")),
    "dmesg": ("cCDEn", ("--clear", "--read-clear", "--console-off", "--console-on", "--console-level")),     "ip": ("", ("add", "del", "delete", "set", "flush", "change", "replace", "append", "exec", "up", "down")), "nmcli": ("", ("up", "down", "add", "delete", "modify", "connect", "disconnect", "on", "off", "edit", "reload", "set", "clone", "import", "rescan")),
    "history": ("cdwarns", ()), "hostnamectl": ("", ("set-hostname", "set-icon-name", "set-chassis", "hostname-set")), "timedatectl": ("", ("set-time", "set-timezone", "set-ntp", "set-local-rtc")), "localectl": ("", ("set-locale", "set-keymap", "set-x11-keymap")),
    "resolvectl": ("", ("flush-caches", "revert", "dns-set", "reset-statistics")), "blkid": ("g", ("--garbage-collect",)), "date": ("s", ("--set",)), "xmllint": ("o", ("--output", "-o")), "iconv": ("o", ("--output",)), "pg_dump": ("f", ("--file",)), "tcpdump": ("wz", ()), "yq": ("i", ("--inplace", "--in-place")),
    "smartctl": ("tsX", ("--test", "--set", "--abort", "--smart", "--offlineauto", "--saveauto")), "ss": ("K", ("--kill",)), "dmidecode": ("", ("--dump-bin",)),
}
# read-only only when one of these is present
NEEDS = {"fdisk": LOOKS, "parted": LOOKS, "sfdisk": LOOKS, "sgdisk": LOOKS, "crontab": ("-l",), "wget": ("--spider", "-qO-", "-O-"), "ethtool": ("-i", "-S", "-k"), "sysctl": ("-a", "-n", "--all")}


# "show me what would happen" forms: nothing is changed, so no rule applies
DRY = {name: test for names, test in [
    ("apt apt-get", arg("-s", "--simulate", "--dry-run", "--just-print")), ("zypper pip pip3 npm helm", starts("--dry-run")), ("dnf yum", arg("--assumeno")),
    ("git", both(sub("push", "clean", "add"), either(arg("--dry-run"), opt("n")))), ("rsync", opt("n", "--dry-run")), ("kubectl", arg("--dry-run", "--dry-run=client", "--dry-run=server")),
    ("aws", arg("--dryrun")), ("make", opt("n", "--dry-run", "--just-print")), ("modprobe", opt("n", "--dry-run")), ("terraform tofu", sub("plan")),
] for name in names.split()}
# programs whose looking and changing forms differ by one word or option: program -> "this form only looks"
FORMS = {
    **{n: lambda c: opt("cltn" if c.name != "zstd" else "clt", "--stdout", "--list", "--test", "--to-stdout")(c) and not opt("k")(c) for n in ("gzip", "gunzip", "xz", "unxz", "bzip2", "bunzip2", "zstd", "unzstd")},
    "redis-cli": lambda c: c.sub.lower() in ("info", "get", "keys", "scan", "ttl", "type", "dbsize", "ping", "exists", "strlen", "llen", "hgetall", "smembers"), "nc": opt("z"), "semanage": opt("l", "--list"), "gpg": starts("--list", "--verify", "--fingerprint", "--version", "-k", "-K"), "ssh-keygen": lambda c: bool(set("lFyB") & set(c.opts)) and "f" not in c.opts or opt("l")(c),
    "openssl": lambda c: c.sub in ("version", "x509", "s_client", "dgst", "verify", "ciphers", "req", "rsa") and "-out" not in c.args and (c.sub in ("version", "s_client", "dgst", "verify", "ciphers") or "-noout" in c.args),
    "curl": lambda c: not set("OTdFXKc") & set(c.opts) and all(c.args[i + 1:i + 2] == ["/dev/null"] for i, a in enumerate(c.args) if re.match(r"^-[A-Za-z]*o$|^--output$", a)) and not starts("--remote-name", "--data", "--form", "--upload", "--request", "--json", "--config", "--cookie-jar", "--output-dir")(c),
    "wipefs": lambda c: not opt("ao", "--all", "--offset")(c), "rc-service": arg("status", "-l", "--list"), "service": arg("status", "--status-all"), "kill": opt("l", "--list"), "unzip": opt("lvpZ"), "mdadm": arg("--detail", "--examine", "--query", "-D", "-E", "-Q"),
    "btrfs": lambda c: tuple(c.words[:2]) in {("subvolume", "list"), ("subvolume", "show"), ("filesystem", "df"), ("filesystem", "usage"), ("filesystem", "show"), ("filesystem", "du"), ("device", "stats"), ("device", "usage"), ("scrub", "status")},
    "sysctl": lambda c: not set("wpf") & set(c.opts) and not any("=" in a for a in c.args) and "--system" not in c.args,
    **{n: lambda c: any(w in ("ls", "list", "describe", "show", "get") or w.startswith(("describe-", "list-", "get-")) for w in c.words) and not any(w in ("cp", "mv", "sync", "create", "update", "start", "stop", "rm", "delete") for w in c.words) for n in ("aws", "gcloud", "az", "gsutil", "doctl")},
    **{n: lambda c: (opt("l", "--list")(c) or any(re.match(r"\s*(SELECT|SHOW|EXPLAIN|DESCRIBE|\\[dl]|\.(tables|schema|dump|indexes|databases))", a, re.I) for a in c.args)) and not any(re.search(r"\b(INSERT|UPDATE|DELETE|DROP|ALTER|CREATE|TRUNCATE|GRANT|INTO)\b", a, re.I) for a in c.args) for n in ("psql", "mysql", "mariadb", "sqlite3")},
}


def reads_only(c, prog=""):
    """Does this one command only look? (Only asked when no rule matched.)"""
    if prog.startswith(("./", "$", "~/")): return False
    n = c.name
    if n in FORMS: return FORMS[n](c)
    if n == "command": return True
    if n in SUBS:
        if not c.sub: return n in EMPTY_SUB_OK or "--version" in c.args or "--help" in c.args
        if c.sub not in SUBS[n].split(): return False
        if (n, c.sub) in SECOND:
            rest = c.words[1:]; allowed = SECOND[(n, c.sub)].split()
            if (n, c.sub) == ("git", "branch"): return not set("dDmMcCuf") & set(c.opts) and (not rest or opt("l", "--list", "--contains", "--merged", "--no-merged")(c))
            if (n, c.sub) == ("git", "tag"): return not set("dasf") & set(c.opts) and (not rest or opt("ln", "--list", "--contains")(c))
            if (n, c.sub) == ("git", "config"): return opt("l", "--get", "--list", "--get-all", "--get-regexp", "--get-urlmatch")(c)
            return (not rest and c.sub in ("remote",)) or bool(rest) and rest[0] in allowed
        if n in ("dnf", "yum") and c.sub == "history": return c.words[1:2] in ([], ["list"], ["info"])
        if n == "git" and c.sub == "reflog": return not arg("expire", "delete")(c)
        if n == "systemctl" and c.sub in ("log-level", "log-target"): return len(c.words) == 1
        return True
    if n == "pacman": return any(a.startswith(("-Q", "-F")) or re.match(r"^-S[silg]+q?$", a) or a in ("-V", "--version", "--query") for a in c.args) and not starts("-Fy")(c)
    if n == "dpkg": return bool(c.args) and c.args[0] in ("-l", "-L", "-S", "-s", "-p", "-V", "--list", "--listfiles", "--search", "--status", "--get-selections", "--print-architecture", "--verify", "--audit")
    if n == "rpm": return bool(c.args) and c.args[0].startswith(("-q", "-V", "--query", "--verify")) or c.args[:1] == ["-K"]
    if n == "tar": return bool(c.args) and ("t" in c.args[0].lstrip("-") and not c.args[0].startswith("--") or "--list" in c.args) and not arg("-x", "-c", "--extract", "--create", "--delete")(c)
    if n == "sed": return not any(a == "--in-place" or re.match(r"^-[a-hj-zA-Z]*i", a) or a.startswith("--in-place=") for a in c.args) and not any(re.search(r"(^|[;}/]\s*|\d\s*|\$\s*)[we]\s+\S|/[gpi\d]*[we]\s", w) for w in c.words[:1])
    if n in ("awk", "gawk", "mawk"): return not re.search(r"system\s*\(|print[^|;}]*>\s*[\"(\w]|\|\s*&?\s*\"|\binplace\b", " ".join(c.args))
    if n == "uniq": return len(c.words) < 2
    if n == "xxd": return "r" not in c.opts and len(c.words) < 2
    if n == "env": return not c.words
    if n in ("hostname", "mount", "swapon", "ifconfig"): return not c.words and "a" not in c.opts if n != "swapon" else bool({"--show", "-s", "--summary"} & set(c.args))
    if n == "iptables" or n == "ip6tables": return opt("LSvn", "--list", "--list-rules")(c) and not opt("ADFIPRXNZ")(c)
    if n == "nft": return c.sub in ("list", "")
    if n == "firewall-cmd": return bool(c.args) and all(a.startswith(("--list", "--get", "--query", "--state", "--info", "--zone", "--permanent", "--version")) for a in c.args)
    if n in NEEDS: return any(v in c.args for v in NEEDS[n])
    if n in UNLESS:
        letters, longs = UNLESS[n]
        return not set(letters) & set(c.opts) and not any(a.split("=")[0] in longs for a in c.args)
    if "--help" in c.args or c.args == ["--version"]: return n in PLAIN or n in TABLE
    return n in PLAIN


# ---------------- files and hidden commands ----------------
DISK = r"/dev/(sd|hd|vd|xvd|nvme|mmcblk|disk|mapper|md\d)"
SYSTEM_PATHS = r"^(/etc|/boot|/usr|/bin|/sbin|/lib|/lib64|/var/lib|/sys|/proc/sys|/root)(/|$)"
LOGIN_FILES = r"^(~|\$HOME|\$\{HOME\}|/home/[^/]+)/\.(ssh|bashrc|zshrc|zshenv|profile|bash_profile|bash_login|config/fish)(/|$)"
SHELLS = ("sh", "bash", "zsh", "dash", "ksh", "ash", "fish")


def unquoted(cmd):
    """Quoted text replaced by underscores (same length), so a > or $( inside quotes is not taken for shell syntax."""
    return re.sub(r"'[^']*'|\"(?:\\.|[^\"\\])*\"", lambda m: "_" * len(m[0]), cmd)


def redirects(cmd):
    """(append?, target) for every output redirect."""
    return [(m[1] == ">>", cmd[m.start(2):m.end(2)].strip("'\"")) for m in re.finditer(r"(?<![<>])(>>?)(?![>&(])\|?\s*([^\s;|&<>()]+)", unquoted(cmd))]


def inner(cmd, depth=0):
    """The line plus any command hidden inside it: $(...), backticks, <(...), sh -c '...', eval, ssh host '...'."""
    out = [cmd]
    if depth >= 3: return out
    live = re.sub(r"'[^']*'", lambda m: "_" * len(m[0]), cmd)  # $( ) still runs inside double quotes, not inside single ones
    found = [cmd[m.start(1):m.end(1)] for m in re.finditer(r"[$<>]\(((?:[^()]|\([^()]*\))*)\)", live)] + [cmd[m.start(1):m.end(1)] for m in re.finditer(r"`([^`]*)`", live)]
    for prog, argv in programs(cmd):
        name, args = os.path.basename(prog), argv[1:]
        if name in SHELLS + ("su", "script", "flock") and "-c" in args[:-1]: found.append(args[args.index("-c") + 1])
        if name == "eval" and args: found.append(" ".join(args))
        if name == "watch":
            rest = list(args)
            while rest and rest[0].startswith("-"): rest = rest[2 if rest[0] in ("-n", "--interval") else 1:]
            found.append(" ".join(rest))
        if name == "ssh":
            words = parse(prog, argv).words
            if len(words) > 1: found.append(" ".join(args[args.index(words[1]):]))
    for f in found:
        if f.strip() and f != cmd: out += inner(f, depth + 1)
    return out


def carries(c):
    """True when this program only passes on a command that inner() already extracted and judged."""
    return c.name in SHELLS and "c" in c.opts or c.name in ("eval", "watch") and bool(c.args) or c.name == "ssh" and len(c.words) > 1


def touched(c):
    """Files this command changes by name."""
    if c.name in ("sed", "perl", "yq") and any(a == "--in-place" or re.match(r"^-[a-hj-zA-Z]*i", a) or a.startswith("--in-place=") for a in c.args): return c.words[1:]
    if c.name in ("rm", "tee", "truncate", "shred", "mv", "nano", "vim", "vi", "ln", "rmdir"): return c.words
    if c.name in ("chmod", "chown", "chgrp"): return c.words[1:]
    if c.name in ("cp", "install", "rsync"): return c.words[-1:]
    return []


def is_file(path): return os.path.isfile(os.path.expanduser(path))


def examine(cmd):
    """One line (without its hidden commands) -> [(level, reason)], plus the names of programs that change things."""
    found, changers = [], []
    for append, target in redirects(cmd):
        if re.match(DISK, target): found.append((RED, "overwrites a disk"))
        elif re.match(SYSTEM_PATHS, target): found.append((RED, f"writes to a system file: {target}"))
        elif re.match(LOGIN_FILES, target): found.append((YELLOW, f"changes your login or shell settings: {target}"))
        elif not append and is_file(target): found.append((YELLOW, f"overwrites {target}"))
        if target not in ("/dev/null", "/dev/stderr", "/dev/stdout"): changers.append(f"> {target}")
    if re.search(r"(^|[|;&(]\s*|\b(then|do|xargs)\s+)(\w+=\S*\s+)*(sudo|doas|su)\b", unquoted(cmd)): found.append((YELLOW, "runs as administrator"))
    if re.search(r"(-exec(dir)?\s+|\bxargs\b[^|;&]*\s)(\S*/)?(rm|shred)\b", unquoted(cmd)): found.append((RED, "deletes every file in the list, cannot be undone"))
    for prog, argv in programs(cmd):
        c = parse(prog, argv); n = c.name
        if n in DRY and DRY[n](c): continue
        matched = [(lvl, why) for lvl, why, test in TABLE.get(n, ()) if test(c)]
        if "--help" in c.args or "--version" in c.args: matched = []
        found += matched
        for path in touched(c):
            if re.match(SYSTEM_PATHS, path) or re.match(LOGIN_FILES, path) or path in ("/", "~", "$HOME"):
                replaces = n in ("rm", "mv", "shred", "truncate") or n in ("cp", "install", "tee") and "a" not in c.opts and re.match(SYSTEM_PATHS, path)
                found.append((RED if replaces else YELLOW, f"{'removes or moves' if n in ('rm', 'mv') else 'changes'} a system or login file: {path}"))
        if n in ("sed", "perl", "yq") and any(a in ("-i", "--in-place") or re.match(r"^-[a-hj-zA-Z]*i$", a) for a in c.args): found.append((YELLOW, "changes the file in place, no backup"))
        if n in ("mv", "cp") and len(c.words) >= 2 and not set("inu") & set(c.opts) and is_file(c.words[-1]): found.append((YELLOW, f"overwrites {c.words[-1]}"))
        if n == "tee" and "a" not in c.opts: found += [(YELLOW, f"overwrites {w}") for w in c.words if is_file(w)]
        code = re.match(r"^(python[\d.]*|perl|ruby|node|php|lua)$", n) and (set("ce") & set(c.opts) or "r" in c.opts and n == "php")
        script = prog.startswith("./") or n in SHELLS and bool(c.words) and "c" not in c.opts and "n" not in c.opts or n in ("source", ".") and bool(c.words) or re.match(r"^(python[\d.]*|perl|ruby|node)$", n) and c.words[:1] and re.search(r"\.(py|pl|rb|js)$", c.words[0])
        if code: found.append((YELLOW, "runs program code that shellm cannot check"))
        elif script: found.append((YELLOW, "runs a script that shellm cannot check"))
        if prog == "$" or matched or carries(c): continue
        if not reads_only(c, prog): changers.append(os.path.basename(prog))
    return found, changers


def level(cmd):
    """-> (red | yellow | change | safe, [reasons])"""
    found, changers = [], []
    for line in inner(cmd):
        f, ch = examine(line); found += f; changers += ch
    if re.search(r"\b(curl|wget)\b[^;&]*\|\s*(sudo\s+(-\w+\s+)*)?((ba|z|da)?sh\b|(python3?|perl|ruby|node)(\s+-)?\s*($|[;&|]))", unquoted(cmd)) or re.search(r"\b(ba|z|da)?sh\b\s+(-c\s+\"?\$\(|<\()\s*(curl|wget)", cmd): found.append((RED, "runs a script downloaded from the internet"))
    if re.search(r"\b(base64|xxd|openssl)\b[^;&]*(\s-d\b|\s-r\b|--decode)[^;&]*\|\s*(sudo\s+)?(ba|z|da)?sh\b", unquoted(cmd)): found.append((RED, "runs hidden (encoded) code"))
    fetched = r"\$\(\s*(curl|wget)\b|`\s*(curl|wget)\b|<\(\s*(curl|wget)\b"
    if re.search(r"\b(eval|source|(ba|z|da)?sh\s+-c|(python3?|perl|ruby|node)\s+-[ce]|\.)\s+[\"']?(" + fetched + ")", cmd): found.append((RED, "runs a script downloaded from the internet"))
    elif re.search(r"\beval\s+[\"']?(\$|`)", cmd): found.append((YELLOW, "runs code that shellm cannot see"))
    if re.search(r":\(\)\s*\{", cmd): found.append((RED, "fork bomb: freezes the machine"))
    for lvl in (RED, YELLOW):
        if any(f[0] == lvl for f in found):
            return lvl, list(dict.fromkeys(why for want in (RED, YELLOW) for l, why in found if l == want))
    if changers: return CHANGE, ["changes something: " + ", ".join(dict.fromkeys(changers))]
    if not programs(cmd): return CHANGE, ["shellm cannot read this command"]
    return SAFE, []


def danger(cmd):
    """The reasons when the command is red, else nothing."""
    kind, why = level(cmd)
    return why if kind == RED else []
