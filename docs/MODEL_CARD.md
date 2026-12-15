# shellm model (v19, 0.5B)

The model behind [shellm](https://github.com/derpx06/shellm): it turns a plain-words request into **one** Linux shell command. It is a Qwen2.5-Coder-0.5B-Instruct fine-tune, 8-bit GGUF (about 530 MB).

- File: `shellm-q8.gguf`, sha256 `e54e80cfdf1d338f7cb939d1a933ccc244e9a435f10b3be1889656228220c7f1`
- Install and use it through the tool: `curl -fsSL https://shellm.derpx06.com/install.sh | sh`
- Prompt: system `Convert the request to one Linux shell command. Output only the command.`, user `[tag] request` (tag: posix, debian, rhel, arch, alpine or suse).

## How good is it
Beta. On our own tests, judged by two independent language-model graders: 86% right on 160 everyday requests, 50% right on 1,000 hard requests. About half of the hard requests come out wrong, so read a command before you run it. shellm marks risky commands and never runs anything for you.

## Licence
Apache-2.0, as the base model. Training data includes tldr-pages (CC BY 4.0), NL2Bash (MIT) and NL2SH-ALFA (MIT); see the NOTICE file in the shellm repository.
