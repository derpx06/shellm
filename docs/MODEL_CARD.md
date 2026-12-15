---
license: apache-2.0
base_model: Qwen/Qwen2.5-Coder-0.5B-Instruct
language: [en]
library_name: gguf
tags: [shell, linux, command-line, gguf, llama.cpp]
---

# shellm (beta)

A small model that turns a plain-English request into one Linux shell command. It is the model behind the
[`shellm`](https://github.com/derpx06/shellm) command-line tool, which runs it on your own machine with no network.

- **File:** `shellm-q8.gguf` (531,067,680 bytes, 8-bit)
- **SHA-256:** `221f81622c98e9ea71fb95f41883781bad496f7250cbea9bd8f2f4bf33b5bb20`
- **Base model:** Qwen2.5-Coder-0.5B-Instruct (Apache-2.0), fine-tuned on shell-command data over several rounds,
  including weight averaging, then converted to GGUF and quantised.
- **Training data:** 130,216 rows. Commands come from real sources (tldr-pages, NL2Bash, NL2SH-ALFA) or from templates
  checked in per-distro sandboxes. Language models wrote phrasings and acted as judges; they did not write the commands.
  Test sets were frozen before training and never trained on.

## Use

Install the tool, which downloads and checks this file for you:

```
curl -fsSL https://shellm.derpx06.com/install.sh | sh
```

Prompt format, if you run the file yourself: system `Convert the request to one Linux shell command. Output only the command.`,
user `[<tag>] <request>` with tag one of `posix`, `debian`, `rhel`, `arch`, `alpine`, `suse`. The answer is the command only.

## Limits

- This is a beta. It can be wrong. Read every command before you run it.
- The tool adds checks (syntax, known programs, risk marks); the raw model does not.
- English only. Linux commands only (Debian, Red Hat, Arch, Alpine, SUSE families).

## Licence

Weights: Apache-2.0, as a modified version of Qwen2.5-Coder-0.5B-Instruct. See `NOTICE` in the GitHub repository for
the base model and data attributions. Code: MIT.
