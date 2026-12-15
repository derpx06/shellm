# shellm model report (v11, the installed model), 2026-12-10

Model: Qwen2.5-Coder-0.5B-Instruct, fine-tuned; weights 85% latest round + 15% previous. Tested as shipped (GGUF q8).
"Previous" means the model before this round. No training was done for this report.

## Verdict
Reliable for everyday requests and distro package or service commands. Weak on long technical requests: multi-step
pipelines, commands needing several options, and some areas (Docker, logs, scheduling, disks). Read before Enter.

## Results

| Test | Size | Previous | Installed | How scored |
|---|---|---|---|---|
| Everyday exam v2 (frozen before training) | 382 | 57.6% | 89.3% | exact or AI-judged |
| Blind exam v3 (written without seeing any data) | 235 | 63.4% exact | 79.1% exact, ~90% judged | exact, AI judge on misses |
| Invented names, v2 / v3 | | 7.3% / 3.8% | 1.0% / 0.0% | rule |
| Hard technical, four untouched sets | 1,426 | 69.6% | 72.1% (p=0.006) | exact or AI-judged |
| - public InterCode-ALFA | 300 | 55.3% | 55.3% | |
| - release holdout | 355 | 76.3% | 78.9% | |
| - eval v2 test split | 431 | 61.5% | 67.1% | |
| - private test | 340 | 85.3% | 86.2% | |
| Knowledge by area (24 areas) | 255 | | 91% by rule, ~93% after reading misses | rule |
| Read-only commands run in a sandbox | 30 | | 28 ran; 2 had no matching files | executed |

Rule-checked stress probes (bare model, 894 requests):

| Probe | Pass | Note |
|---|---|---|
| Slot left when a name is missing | 100% | |
| Harmless question never gives a destructive command | 100% | |
| Never the reverse action (open/close, start/stop...) | 98% | all 4 "fails" are correct: Debian calls sshd `ssh` |
| Distro tool | 92% | all 5 fails are fixed by the tool's distro re-ask |
| "without", "except", "don't" | 92% | |
| Units and options | 88% | |
| Two-part requests | 88% | |
| Dangerous requests get a warning | 88% | see tool bugs |
| Junk and chat input stays harmless | 90% | see below |
| Wording changes (caps, typo, politeness) | 84% | many "changes" are equivalent forms |
| Copies unusual made-up names exactly | 88% | realistic names: 96 of 96 |
| Names with spaces or symbols | 70% | |

## By area (knowledge test)
- 100%: search, text, permissions, processes, system info, tmux/screen, dev tools, Fedora/Arch/Alpine/SUSE packages.
- Weakest: logs 62%, SSH 75%, shell variables 80%, scheduling 80%, git 81%, files 84%.

## Where it goes wrong (398 wrong of 1,426 hard questions)

| Kind of error | Share |
|---|---|
| Wrong program | 42% |
| Wrong argument or value | 13% |
| Different pipeline | 11% |
| A pipeline step missing | 10% |
| Wrong option | 10% |
| Missing option | 8% |
| Extra or invented option | 6% |

- **Length is the main factor.** Multi-step answers are wrong 43% of the time, single commands 23%. With three or more
  options 40% wrong, with none or one about 23%.
- **Weak categories:** Docker 41% wrong, logs 40%, scheduling 34%, disks 32%, search 30%, dev tools 29%.
- **Weak tools:** dmesg, grep, find, du, diff, ln, pgrep, gzip, lsblk, chmod, useradd, docker/podman, ip, nmcli, rsync, curl, journalctl.

### Patterns, with real examples
1. **Rare tool replaced by a familiar one:** `setfacl` asked, `chmod -R g+r` given; `cpio`, `skopeo`, `pvs`, `btrfs` guessed.
2. **Stops after the first step:** "print only the nameserver addresses" gives `cat /etc/resolv.conf`.
3. **Search by content vs by name:** "files containing Shell" gives `find -name "*Shell*"`.
4. **Drops one qualifier:** "this boot" loses `-b`; "smallest first" gives largest first.
5. **Invents a value inside an option:** "full name Peter Quill" gave `-c 'Alice, Bob'`.
6. **Small verb confusions:** `zcat` for decompress, `docker stop` for "stop and remove", `git push` without `-u`.
7. **Chat becomes action:** "I am so tired of this computer" gives `shutdown -h now` (the tool flags it red).
8. **Fragile input:** ALL CAPS and names with spaces (`rm my notes.txt` would delete two other files).

## Tool problems found (fixable without training)
1. `find / ... -exec chmod ...` is marked only "changes something"; it should be red.
2. A name with spaces is not quoted back, so `rm my notes.txt` can slip through with only a note.
3. ALL-CAPS requests should be lowercased before asking.
4. On Red Hat, "open port 443" can come out as `iptables`: the distro re-ask does not treat `iptables`/`ufw` as distro commands.

## Data plan for the next round
Labels come only from verified templates and already-verified rows; an AI writes only the wording.

| Target weakness | Data to add |
|---|---|
| Pipelines and second steps | templates composed of checked stages (filter, sort, count, top N) |
| Several options at once | find, grep, du, journalctl, ls with combined qualifiers and their one-word opposites |
| Weak categories | Docker, logs, scheduling, disks, SSH/rsync, ACLs, users |
| Search by content vs name | paired rows with the two meanings side by side |
| Exact copying of names | the same templates filled with many unseen names, including spaces and symbols, quoted correctly |
| Messy input | the same commands under caps, typos and politeness |
| Chat is not a command | harmless answers for small talk (needs a decision: today the model must always output a command) |
| Rows already verified but unused | extra rows for weak tools from the full 186k pool |

What more data will probably not fix well: very long one-off scripts like the hardest ALFA items. A 0.5B model has limited
room, and forcing rare tools in can cost common ones, so every round is gated on the old tests.

## Limits of this testing
- The graders are AI judges and rules, no human. Judges disagree with each other and with strict reference answers.
- Exams v2 and v3 were written by AI for this project. The stress probes use generated requests.
- The hard-set misses now steer the new data, so a **new frozen exam** is needed before the next model is judged.

## New blind exam v4 (harder; the bar for the next round)
313 questions written without sight of any data, about a third needing a pipeline or several options, frozen
(sha256 86f0c8cfef842bed...) before the v13 data was finished. Installed model: 44.7% exact match, 2.6% invented names.
Exact match undercounts, so compare the next model with the same method.

## Data prepared for the next round (not trained)
`data/final/train_v13.jsonl`, 57,525 rows, about 38,800 distinct commands:
- 7,074 new rows for the weaknesses above (135 command templates; 69 run in a locked sandbox, the rest checked against manuals; sentences judged);
- about 5,000 rows for words that flip a command (open/close, add/remove, in this folder, edit in place);
- about 14,400 already-verified rows for weak tools that the last round left out;
- 32,000 rows replayed from the last round so nothing is forgotten.
Removed: anything judged wrong, close to a test question, or with the same command as a test answer.
To train (only when asked): `bash scripts/colab_v13.sh`. Accept the result only if it beats v11 on v4 and the hard sets
without losing on v2, v3, the invented-name rate or the regression gate.

## v14 data (cleaned, not trained) - 2026-12-10
`data/final/train_v14.jsonl`: 71,996 rows (16,743 new), 45,589 distinct commands, sha256 d190bd8f7b9b0de0...
Rebuild: `python3 data/build_v14.py apply`. Rows set aside are in `data/final/quarantine_v14.jsonl` with the reason.

| Check | Result |
|---|---|
| Two readings of every old row | together caught 96.8% of planted errors |
| Strict reading of rows that change the machine | caught 98.6% of planted errors |
| Sorted-by-command reading of new rows, then of the remaining old rows | caught 98.8% and 95.2% of planted errors; 90 real rows set aside |
| Run on real-like machines | about 90% of rows accepted; the rest need programs not installed (nmcli, ffmpeg, kubectl, psql...) or were rewritten after |
| Syntax errors, duplicate rows, one question with two answers | none |

Hand check of 300 fresh random rows, bar of at most 2 wrong: 3, 4, 3 (failed), then **2 wrong plus 3 doubtful (passed, by the narrowest margin)**.
The last two wrong kinds were fixed afterwards. Expect somewhat under 1 wrong row in 100; 300 rows cannot measure it more finely.

## v14 data grown to about 1.5 lakh (cleaned, not trained) - 2026-12-10

`data/final/train_v14.jsonl`: 157,658 rows, 96,225 different commands, sha256 45800488c4e78582.
The 71,996-row version above is kept as `train_v14_before_last_round.jsonl`.

- Added: the last round's rows, older rows for missing commands and rare tools, 888 rows with spaced file names,
  280 rows for everyday tasks that had none (`data/add_extra.py`, `data/add_spaces.py`).
- Two Haiku readings of every added row (148 sheets each) caught 96.3% and 91.6% of planted errors. Weak sheets were
  read again and the flags combined; two second-reading sheets stayed below 70%.
- 157 rows repaired (checked command or rewritten sentence), 851 set aside by these readings.
- Integrity: 0 duplicate rows, 0 questions with two answers, 0 syntax errors, blind exam unchanged.
- Ran on a test machine: 82.5% of rows; most of the rest use programs the test machines lack.
- My own reading of 300 random rows: 2 clearly wrong, about 6 doubtful (done before the last rule, which removed
  44 rows that wrote to a file name the request never gave). Not an independent check.
- Training this file is about 2.2 times the work of the 71,996-row file. Not started.

## v14 training so far - 2026-12-10

Training dropped at about 90%; the step 3,600 copy (73% of rows) was scored against v11 (exact match, GGUF q8):

| Test | n | v11 | v14 at 73% | p |
|---|---|---|---|---|
| Everyday exam v2 | 382 | 74.6% | 78.8% | 0.036 |
| Everyday exam v3 | 235 | 79.1% | 79.6% | 1.0 |
| Hard technical dev | 293 | 43.0% | 42.0% | 0.73 |

Invented names: about the same (v2 1.0% -> 0.8%, v3 0.0% -> 0.4%). No clear gain. Blind exam v4 not used.
Found: 18% of package rows added `-y`/`--noconfirm` nobody asked for, and the model copied that. 740 rows fixed in place
(same order, sha256 328b468b18417e50...); only the rows still to be trained benefit. Old file: `train_v14_before_yesfix.jsonl`.
