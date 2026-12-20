---
license: apache-2.0
base_model: Qwen/Qwen2.5-Coder-0.5B-Instruct
tags: [shell, linux, command-line, gguf]
---

# shellm model (v19, 0.5B)

The model behind [shellm](https://github.com/derpx06/shellm): it turns a plain-words request into **one** Linux shell command. It is a Qwen2.5-Coder-0.5B-Instruct fine-tune, 8-bit GGUF (about 530 MB).

- Code and issues: https://github.com/derpx06/shellm · Training data: https://huggingface.co/datasets/Manas200/shellm-data · How it was built: https://shellm.derpx06.com/how-it-was-built/
- File: `shellm-q8.gguf`, sha256 `e54e80cfdf1d338f7cb939d1a933ccc244e9a435f10b3be1889656228220c7f1`
- Install and use it through the tool: `curl -fsSL https://shellm.derpx06.com/install.sh | sh`
- Prompt: system `Convert the request to one Linux shell command. Output only the command.`, user `[tag] request` (tag: posix, debian, rhel, arch, alpine or suse).

## Use it from your own code
The prompt must be exactly this format, or the answers get worse.

```python
# pip install llama-cpp-python huggingface_hub
from huggingface_hub import hf_hub_download
from llama_cpp import Llama

path = hf_hub_download("Manas200/shellm", "shellm-q8.gguf")
llm = Llama(model_path=path, n_ctx=1536, verbose=False)

def command(request, tag="posix"):   # tag: posix, debian, rhel, arch, alpine or suse
    prompt = ("<|im_start|>system\nConvert the request to one Linux shell command. Output only the command.<|im_end|>\n"
              f"<|im_start|>user\n[{tag}] {request}<|im_end|>\n<|im_start|>assistant\n")
    return llm.create_completion(prompt, max_tokens=128, temperature=0.0, stop=["<|im_end|>"])["choices"][0]["text"].strip()

print(command("show disk usage of each folder here, biggest first"))
```

Need the checks that make it safe to use (known program, real flags, risk marks, nothing ever run)? Use the tool instead: https://github.com/derpx06/shellm. Train or study the data: https://huggingface.co/datasets/Manas200/shellm-data

## How good is it
Beta. On our own tests, judged by two independent language-model graders: 86% right on 160 everyday requests, 50% right on 1,000 hard requests. About half of the hard requests come out wrong, so read a command before you run it. shellm marks risky commands and never runs anything for you.

## Licence
Apache-2.0, as the base model. Training data includes tldr-pages (CC BY 4.0), NL2Bash (MIT) and NL2SH-ALFA (MIT); see the NOTICE file in the shellm repository.
