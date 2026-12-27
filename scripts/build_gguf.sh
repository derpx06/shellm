#!/bin/bash
# Official model -> outputs/gguf/shellm-{f16,q8,q4}.gguf (what shellm runs).  bash scripts/build_gguf.sh [MODEL_DIR]
set -euo pipefail
R="$(cd "$(dirname "$0")/.." && pwd)"; L="${LLAMA_CPP:-$HOME/.unsloth/llama.cpp}"; M="${1:-$R/outputs/models/official}"; O="${OUT:-$R/outputs/gguf}"
stub="$(mktemp -d)"; trap 'rm -rf "$stub"' EXIT
# the Qwen2 converter imports sentencepiece before noticing there is no tokenizer.model; an empty stand-in is enough
printf 'class SentencePieceProcessor: pass\n' > "$stub/sentencepiece.py"
mkdir -p "$O"
PYTHONPATH="$stub:$L/gguf-py" nice -n 19 "$R/.venv-train/bin/python" "$L/convert_hf_to_gguf.py" "$M" --outtype f16 --outfile "$O/shellm-f16.gguf"
LD_LIBRARY_PATH="$L/build/bin" nice -n 19 "$L/build/bin/llama-quantize" "$O/shellm-f16.gguf" "$O/shellm-q8.gguf" Q8_0 4
LD_LIBRARY_PATH="$L/build/bin" nice -n 19 "$L/build/bin/llama-quantize" "$O/shellm-f16.gguf" "$O/shellm-q4.gguf" Q4_K_M 4
(cd "$O" && sha256sum shellm-q8.gguf shellm-q4.gguf shellm-f16.gguf > SHA256SUMS && ls -l)
