# shellm
<img width="960" height="540" alt="shellm-demo" src="https://github.com/user-attachments/assets/d757ee66-9ac5-476e-94e2-e79b59f109dd" />

[Website and docs](https://shellm.derpx06.com) · [How it was built](https://shellm.derpx06.com/how-it-was-built/) · [Model](https://huggingface.co/Manas200/shellm-small) · [Training data](https://huggingface.co/datasets/Manas200/shellm-data) · [Report a wrong answer](https://github.com/derpx06/shellm/issues) · [License](LICENSE)

**Talk to your terminal.** Say what you want in plain words; the command is waiting on your prompt. Press Enter to run it, or change it first.
Runs fully on your machine. Nothing is ever run for you.

**Tiny, private and surprisingly good.**

- **94% of simple requests and 83% of everyday requests right** on our tests
- **A 0.5B model, about 530 MB, on your own CPU:** no GPU, no cloud, no API key, and your words stay on your machine
- **Answers in about a second** once loaded, with the right package manager for your Linux
- **Open all the way:** the code, [the model](https://huggingface.co/Manas200/shellm-small) and [one of the largest open datasets of plain English to Linux commands](https://huggingface.co/datasets/Manas200/shellm-data) (265,724 rows)

```
$ shellm show the files
$ ls█
```

| You do | You get |
|---|---|
| `shellm <words>` | the command on your next prompt |
| `shellm` | a small panel: type the words, compare answers with what they do, pick one, or press `e` to change the words |
| type words, press **Alt-E** | the words turn into the command |
| **Alt-E** again | up to 3 answers with a short explanation (arrows, Enter; Esc leaves) |
| `shellm --explain 'COMMAND'` | what a command does and how risky it is; it is not run |
| `shellm --setup` | the setup screens again (checks, model, shell, try it) |
| when it is not sure | those choices open by themselves; Esc places nothing |

Before you press Enter it tells you what kind of command this is (it reads the text; it never runs it):

| Mark | Meaning |
|---|---|
| `!!` red | can destroy data or take the machine down |
| `!` yellow | know first: services, network, admin rights, overwriting, code it cannot check |
| `~` grey | changes something |
| nothing | every part is a known read-only command |

A program shellm does not know is always marked. The marks are a safety net, not a proof: still read before Enter.
If the command does the reverse of your words (you said close, it opens), it says so in red.
It is a beta and it can be wrong: read every command before you run it.

Each request stands alone: no history is kept and nothing is written to disk.

Words containing `' & | >` need quotes (`shellm "what's using port 80"`), or run bare `shellm` and type them there.
In bash and fish also quote `*`.

### Next to bigger models

| Requests passed | **shellm-small** 0.5B | Qwen Coder 7B | Qwen Coder 3B | Llama 3.1 8B | Qwen Coder 1.5B | Llama 3.2 3B | Qwen Coder 0.5B (our base) | Llama 3.2 1B |
|---|---|---|---|---|---|---|---|---|
| Public test, InterCode-ALFA (300) | **62%** | 62% | 58% | 56% | 50% | 49% | 36% | 34% |
| Our everyday test (676) | **84%** | – | – | – | – | – | 37% | – |

The other models are general ones, not trained for shell, each at its best setting. Their public-test scores are from [the test's authors](https://arxiv.org/html/2502.06858v1); ours was scored with the same method, not side by side, so a gap of a few points on 300 tasks is noise. Both rows are the model on its own. Our everyday test is judged by language models and also helped choose this model. A dash means not run. Big cloud models do better: GPT-4o passes 74% of the public test.

## Install

```
curl -fsSL https://shellm.derpx06.com/install.sh | sh
```
It adds Python if it is missing (after asking), downloads the model and sets up your shell. From a checkout:
`sh install.sh` (it finds `outputs/gguf/shellm-q8.gguf`), or `--model-dir DIR`, or `--model-url URL`. Add `--yes` to
answer every question with the default.

`shellm --setup` shows the setup screens again and repairs whatever is missing. Everything goes into your home folder;
`shellm --uninstall` removes it.

## Supported systems

| Family | Includes | Package commands |
|---|---|---|
| Debian | Ubuntu, Mint, Pop!_OS, Kali, Raspberry Pi OS, elementary, Zorin | apt |
| Red Hat | Fedora, RHEL, CentOS Stream, AlmaLinux, Rocky, Oracle, Amazon Linux | dnf |
| Arch | Manjaro, EndeavourOS, Garuda, CachyOS | pacman |
| Alpine | | apk |
| SUSE | openSUSE Leap and Tumbleweed, SLES | zypper |

Other Linux (Void, Gentoo, NixOS...) works with generic commands and warns on package commands.
Needs Linux (WSL counts), Python 3.10+, x86_64 with AVX2 or aarch64, and bash, zsh or fish to type onto the prompt.
macOS, BSD and native Windows are not supported.

## The model in memory

It loads on your first question and adapts to the RAM that is free at that moment:

| Free RAM | Mode | What happens |
|---|---|---|
| 1.5 GB or more | full | full model, kept ready for 10 minutes after the last question |
| 0.6 to 1.5 GB | lean | smaller copy of the model (made once on this machine, about 400 MB), kept 2 minutes |
| 0.35 to 0.6 GB | tiny | loaded for each question and gone after it; one answer, no second opinion |
| less | | a clear message; nothing is loaded |

It also unloads early when the system is waiting for memory (Linux memory pressure). On our tests the smaller copy scored
within noise of the full model. Its memory use is about 120-220 MB of RAM plus the model file, which Linux can drop and
read again when it needs the room. `shellm --status`, `shellm --stop`, `shellm --doctor`, `shellm --make-small`.

**Updates:** after you use shellm, it asks `shellm.derpx06.com/latest.json` at most once a day whether a newer version exists (no words and no ID are sent; it is counted once, as a scrambled form of your network address, to know how many people use shellm) and prints one line if so. `shellm --update` installs it; `shellm --update-check off` (or `SHELLM_NO_UPDATE_CHECK=1`) stops the check. Nothing updates by itself.

Settings (environment): `SHELLM_KEY` (readline key, set before the hook), `SHELLM_THREADS`, `SHELLM_IDLE` (seconds),
`SHELLM_FULL_MB`, `SHELLM_LEAN_MB`, `SHELLM_TINY_MB`, `SHELLM_MODEL_DIR`, `SHELLM_NO_SERVER=1`.

## Development

`bin/shellm` runs this checkout. `python -m shellm.selfcheck` (no model), `python shellm/test_download.py` (downloader
against a misbehaving local server), `python shellm/test_daemon.py` (breaks the background model on purpose);
`bash scripts/test_install.sh` installs into fresh Debian, Ubuntu, Fedora, AlmaLinux, Arch, Alpine and openSUSE containers
(`PLATFORM=linux/arm64` for ARM) and drives real bash, zsh and fish and the setup screens. `bash scripts/build_gguf.sh` rebuilds the model files, `sh scripts/make_release.sh` builds the release file.

## For developers
- **Use the model in your own code**: see the short Python example on the [model page](https://huggingface.co/Manas200/shellm-small).
- **Use the data**: `load_dataset("Manas200/shellm-data", split="train")`, described on the [dataset page](https://huggingface.co/datasets/Manas200/shellm-data).
- **Train your own**: `python train/train.py --model Qwen/Qwen2.5-Coder-0.5B-Instruct --data train.jsonl --out my-run` (instructions at the top of `train/train.py`).

## Where everything is
- **The program** (this repository): https://github.com/derpx06/shellm. Read the code, report a wrong answer, or send a fix.
- **The model**: https://huggingface.co/Manas200/shellm-small. One 530 MB file; the installer downloads it for you.
- **The training data**: https://huggingface.co/datasets/Manas200/shellm-data. 265,724 request and command rows, free to use and to build on, with a plain-language description of where every row came from.
- **How it was made, including what went wrong**: https://shellm.derpx06.com/how-it-was-built/
- **Website, install and docs**: https://shellm.derpx06.com
