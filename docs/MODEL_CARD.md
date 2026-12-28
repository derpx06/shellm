# shellm-small: plain English in, one Linux command out

**A 531 MB model that beats Llama 3.1 8B, sixteen times its size, on a public shell test and on our own.** It runs on your own laptop CPU: no GPU, no cloud, no API key, and your words never leave your machine.

*Version 0.6* · **For now for Linux only.** Windows and macOS versions are coming soon.

## Usage
```sh
curl -fsSL https://shellm.derpx06.com/install.sh | sh
shellm show the biggest folders here
```

From your own code: the prompt must be exactly this format, or the answers get worse.

```python
# pip install llama-cpp-python huggingface_hub
from huggingface_hub import hf_hub_download
from llama_cpp import Llama

path = hf_hub_download("Manas200/nl2sh-shellm-small", "shellm-q8.gguf")
llm = Llama(model_path=path, n_ctx=1536, verbose=False)

def command(request, tag="posix"):   # tag: posix, debian, rhel, arch, alpine or suse
    prompt = ("<|im_start|>system\nConvert the request to one Linux shell command. Output only the command.<|im_end|>\n"
              f"<|im_start|>user\n[{tag}] {request}<|im_end|>\n<|im_start|>assistant\n")
    return llm.create_completion(prompt, max_tokens=128, temperature=0.0, stop=["<|im_end|>"])["choices"][0]["text"].strip()

print(command("show disk usage of each folder here, biggest first"))
```

The tool adds the checks that make it safer to use (known program, real flags, risk marks, nothing ever run): https://github.com/derpx06/shellm

## Why you will like it
- **Beats Llama 3.1 8B**, 16 times its size, on a public shell test and on our own, and draws level with a 7B
- **94% of simple requests right** and **83% of everyday requests right** on our tests
- **Answers in about a second** once loaded
- **Just the command**, no chat and no explanation to copy around
- **Knows your Linux**: apt, dnf, pacman, apk and zypper
- **Safe by design** in the [shellm tool](https://github.com/derpx06/shellm): it never runs anything, and it marks risky commands before you press Enter
- **Fully open**: the model, the code and [the 265,724-row dataset](https://huggingface.co/datasets/Manas200/nl2sh-shellm-small-data)

## Next to general-purpose models
| Requests passed | **shellm-small** 0.5B | Qwen Coder 7B | Qwen Coder 3B | Llama 3.1 8B | Qwen Coder 1.5B | Llama 3.2 3B | Qwen Coder 0.5B | Llama 3.2 1B |
|---|---|---|---|---|---|---|---|---|
| Public test, InterCode-ALFA (300) | **62%** | 62% | 58% | 56% | 50% | 49% | 36% | 34% |
| Our everyday test (676) | **84%** | 81% | 69% | 70% | 58% | 49% | 37% | 28% |

## Better than our last release on every test
On our own tests, judged by language models with planted wrong answers to check the judges:

| Test | Version 0.5.5 (older model) | Version 0.6 (this model) |
|---|---|---|
| Natural everyday requests (676) | 64.2% | 82.8% |
| Older everyday set (394) | 72.6% | 86.3% |
| Simple commands (777, automatic check) | 85.3% | 94.3% |
| Hard practice set (1,000) | 49.9% | 55.6% |
| Locked final exam (1,910 hard) | 54.8% | 59.5% |

The 676 and 394 sets are run through the shellm tool, the other three with the model alone. The 676-request set also helped choose the model; the final exam did not. **It can still be wrong, so read a command before you run it.** Typos, two jobs in one sentence and long multi-step requests are the weak spots. The model usually writes package commands without `sudo`; the shellm tool adds it.

## How it was trained
Three full fine-tunes of the public Qwen weights, on growing versions of the training data (244,497, 253,140 and 265,724 rows), with their weights averaged into one model. One pass each, learning rate 2e-5 with a cosine schedule, loss on the command only. It was **not** trained with DPO or a teacher model. The full story, including what failed, is on [How it was built](https://shellm.derpx06.com/how-it-was-built/).

## Files and format
- Code and issues: https://github.com/derpx06/shellm · How it was built: https://shellm.derpx06.com/how-it-was-built/
- File: `shellm-q8.gguf`, sha256 `f02b335333b0b5a5c31139af1c862095f31af002f525fd36b7c8d72e5cb7d127`
- Prompt: system `Convert the request to one Linux shell command. Output only the command.`, user `[tag] request` (tag: posix, debian, rhel, arch, alpine or suse).

## Older versions
The 0.5.5 model is kept under the tag [`v0.5.5`](https://huggingface.co/Manas200/nl2sh-shellm-small/tree/v0.5.5).

## Licence
Apache-2.0, as the base model. Training data includes tldr-pages (CC BY 4.0), NL2Bash (MIT) and NL2SH-ALFA (MIT); see the NOTICE file in the shellm repository.
