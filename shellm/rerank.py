"""Option cues: request phrases ("recursive", "human readable", ...) -> flags the command should contain.
Measured on the private test (n=340, 8 candidates): re-ranking candidates by these cues changed nothing (132 vs 132 correct), so it is
used only to warn: when a cue is missed the greedy answer was wrong 5 of 7 times."""
import re

CUES = [  # (request regex, command regex that satisfies it)
    (r"\brecursive(ly)?\b|\bsub-?director|\bincluding (all )?(sub|nested)", r"(?<!\w)-\w*[rRa]\w*\b|--recursive|\bfind\b|\bgrep\b.*-\w*r"),
    (r"\bhuman[- ]readable\b|\bhuman friendly\b|\bin (kb|mb|gb)\b|\bGB\b", r"(?<!\w)-\w*h\w*\b|--human-readable|\bnumfmt\b|-[hH]\b"),
    (r"\bhidden\b|\bdot ?files\b", r"(?<!\w)-\w*[aA]\w*\b|--all|--almost-all|\.\*|'\.[^']*'|\\\."),
    (r"\bcase[- ]insensitive(ly)?\b|\bignore (the )?case\b|\bregardless of case\b", r"(?<!\w)-\w*i\w*\b|--ignore-case|-iname|-ipath|-iregex|-I\b"),
    (r"\bline numbers?\b|\bnumbered lines\b|\bnumber the lines\b", r"(?<!\w)-\w*n\w*\b|--line-number|\bnl\b|\bcat -n\b|\bawk\b.*NR"),
    (r"\bverbose(ly)?\b|\bshow (me )?what (it|is) (is )?doing\b", r"(?<!\w)-\w*v\w*\b|--verbose"),
    (r"\bforce(d)?\b|\bwithout (asking|prompting)(?! for confirm)\b", r"(?<!\w)-\w*f\w*\b|--force"),
    (r"\bwithout (asking )?(for )?(any )?(confirmation|prompt)s?\b|\bno (confirmation|prompt)\b|\bnon-?interactive(ly)?\b|\bassume yes\b|\bauto(matically)? confirm", r"(?<!\w)-\w*[yn]\w*\b|--noconfirm|--assume-yes|--non-interactive|--no-confirm|-qq|DEBIAN_FRONTEND"),
    (r"\bdry[- ]run\b|\bsimulate\b|\bwithout (actually )?(installing|changing|deleting|removing|doing)\b|\bpreview\b", r"--dry-run|--simulate|--assume-no|(?<!\w)-\w*[ns]\w*\b|--print|--check|-p\b"),
    (r"\bno cache\b|\bwithout (the )?cache\b|\bdon'?t (keep|leave) (the )?cache\b|\bcache behind\b", r"--no-cache|--no-cache-dir|clean|-c\b"),
    (r"\bquiet(ly)?\b|\bsilent(ly)?\b|\bno output\b|\bsuppress", r"(?<!\w)-\w*[qs]\w*\b|--quiet|--silent|>\s*/dev/null|-qq"),
    (r"\bpreserv(e|ing)\b|\bkeep (the )?(permissions|timestamps|ownership|attributes)\b", r"(?<!\w)-\w*[pa]\w*\b|--preserve|--archive"),
    (r"\b(with|by) (a |the |that )?labels?\b|\blabell?ed\b", r"label"),
    (r"\bfollow(ing)?\b.*\b(log|file|output)\b|\bkeep (watching|reading)\b|\blive\b", r"(?<!\w)-\w*[fF]\w*\b|--follow|\bwatch\b|\bjournalctl\b.*-f"),
]


def missed(request, cmd):
    """Phrases in the request whose usual flag is absent from the command (a hint to double-check, not proof of an error)."""
    return [m.group(0) for rq, cm in CUES if (m := re.search(rq, request, re.I)) and not re.search(cm, cmd)]


# (your words say, your words do NOT also say, the command does, what to tell the user)
OPPOSITES = [
    (r"\b(close|block|deny|disallow|shut)\b", r"\b(open|allow|unblock)\b", r"\bufw\s+allow\b|--add-(port|service)\b|-j\s+ACCEPT\b", "close, but this command opens"),
    (r"\b(open|allow|unblock)\b", r"\b(close|block|deny|shut)\b", r"\bufw\s+(deny|reject|delete)\b|--remove-(port|service)\b|-j\s+(DROP|REJECT)\b", "open, but this command closes"),
    (r"\b(remove|uninstall|purge|get rid of)\b", r"\b(install|add|reinstall|replace)\b", r"\b(apt|apt-get|dnf|yum|zypper|brew|pip|npm)\s+(\S+\s+)*?install\b|\bpacman\s+-S\w*\s+(?!-)|\bapk\s+add\b|\b(useradd|groupadd)\b", "remove, but this command adds"),
    (r"\b(install|add)\b", r"\b(remove|delete|uninstall|replace)\b", r"\b(apt|apt-get|dnf|yum|zypper)\s+(\S+\s+)*?(remove|purge)\b|\bpacman\s+-R|\bapk\s+del\b|\b(userdel|groupdel)\b", "add, but this command removes"),
    (r"\bdisabl\w*|\bturn(ed)? off\b|\bdon'?t start\b", r"\benabl\w*", r"\b(systemctl|ufw|rc-update)\b[^|;&]*\b(enable|add)\b", "disable, but this command enables"),
    (r"\benabl\w*", r"\bdisabl\w*|\boff\b", r"\b(systemctl|ufw)\b[^|;&]*\b(disable|mask)\b|\brc-update\s+del\b", "enable, but this command disables"),
    (r"\bstop\b", r"\b(start|restart|reload)\b", r"\b(systemctl|rc-service|service|docker|podman|compose)\b[^|;&]*\b(start|restart|up)\b", "stop, but this command starts"),
    (r"\b(re)?start\b", r"\bstop\b", r"\b(systemctl|rc-service|service|docker|podman|compose)\b[^|;&]*\b(stop|kill|down)\b", "start, but this command stops"),
    (r"\b(make|create|new|start|branch off|check ?out)\b.*\bbranch\b|\bbranch off\b|\bnew branch\b", r"\b(delete|remove|drop|get rid of|clean)\b", r"\bgit\s+branch\s+(-\w*[dD]\b|--delete\b)", "make a branch, but this command deletes one"),
    (r"\b(shut ?down|power ?off|turn (it |the \w+ )?off|switch off)\b", r"\b(restart|reboot|cancel)\b", r"\breboot\b|\bshutdown\s+(\S+\s+)*?-r\b|systemctl\s+reboot", "turn off, but this command restarts"),
    (r"\b(restart|reboot)\b", r"\b(shut ?down|power ?off|turn off|halt)\b", r"\b(poweroff|halt)\b|\bshutdown\s+(?!(\S+\s+)*?-r\b)|--halt\b", "restart, but this command turns the machine off"),
    (r"\b(extract|unpack|unzip|untar|decompress|uncompress|open up)\b", r"\b(create|make|compress|pack|archive|zip up|back ?up)\b", r"\btar\s+-?\w*c\w*\b|(?<![\w./-])zip\s+|\b7z\s+a\b", "extract, but this command creates an archive"),
    (r"\b(compress|archive|pack|zip up|make an? (archive|tarball|zip)|back ?up)\b", r"\b(extract|unpack|unzip|untar|decompress|restore)\b", r"\btar\s+-?\w*x\w*\b|\bunzip\b|\b7z\s+x\b|\bgunzip\b", "compress, but this command extracts"),
    (r"\bunmount\b|\beject\b", r"\bremount\b", r"(?<![\w-])mount\s+/", "unmount, but this command mounts"),
    (r"\b(untagged|dangling|no tags?|without (a )?tags?)\b", r"\ball\b", r"\bimage\s+prune\b[^|;&]*\s(-\w*a\w*|--all)\b", "only untagged images, but this command removes every unused image"),
    (r"\bcommit\b", r"\b(amend|fix|add to|last|previous|again|change|edit|reword)\b", r"\bgit\s+commit\b[^|;&]*--amend\b", "commit, but this command rewrites your last commit"),
]


def opposite(request, cmd):
    """The command does the reverse of what the words ask (seen in testing: "close port 3306" -> "ufw allow 3306")."""
    return [why for yes, no, does, why in OPPOSITES if re.search(yes, request, re.I) and not re.search(no, request, re.I) and re.search(does, cmd)]
