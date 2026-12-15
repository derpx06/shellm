# Training runs (v18 onward)

All times IST. Update this file whenever a run starts, moves, finishes or is scored.

| Run | Model | Data | Where | Watcher / log | State |
|---|---|---|---|---|---|
| v18 plain | 0.5B | train_v18 | Kaggle | done | scored: practice 49.7% vs v16 47.8% (tie); basics 84/160 |
| v18 retrieval | 0.5B | train_v18_rag | Kaggle | done 05:13, `outputs/gguf_v18r/` | scored 05:26: practice 51.8% vs v16 47.8% (+4.0, won 134 lost 94, p=0.0096; under the 5-point install bar); basics 80.6% vs v16 80.0% |
| v19 0.5B | 0.5B | train_v19 | Kaggle | done 08:58, `outputs/gguf_v19/` | scored 09:20: practice 49.9% (+2.1 vs v16, p=0.16); basics 86.2% (+6.2, p=0.02). See docs/REPORT_v19.md |
| q35 | Qwen3.5-0.8B | train_v19, one pass | Kaggle | `outputs/gguf_q35/`, `outputs/models/q35_kaggle` | done 15:57, scored 16:50: practice 43.8% (-4.0 vs v16, p=0.01), basics 79.4% (-0.6). Worse than V16; not recommended |

q35 pre-checks done on the laptop: loads as Qwen3_5ForCausalLM with no missing weights, converts to q8 (812 MB), runs in llama-cpp-python 0.3.38 (~1 s/answer).

160 basic requests (tag arch), properly judged 15 Dec 04:34: v14 85.0%, v18 plain 84.4%, v16 80.0% (gaps within chance, p=0.14-0.20). This replaces the exact-match figures (97/82/84 of 160), which overstated v16's weakness. Data: outputs/eval/basic/.
Note: outputs/gguf/shellm-q8.gguf now holds v16 (changed 15 Dec 04:07, v14 moved to outputs/gguf/old_v14; not by these runs). The real v14 copy: ~/.local/share/shellm/model_backup_v14/.

Rules: keep resubmitting until each run completes; one copy of a run per free GPU; no install without the user's OK; Haiku agents: no fixed limit (user, 2026-12-15), quality first; still reuse outputs/eval/grades.json. Grade as before: two judges, third only on ties (user: no extra third agent).

## To score a finished run
1. q8 GGUF into `outputs/gguf_<run>/`.
2. `scripts/score_v5.py run raw outputs/<run>/exam/out.json <gguf>` (retrieval model: `BANK=data/final/train_v18.jsonl`).
3. `scripts/grade.py pool/ties/report`, first named model = v16 (`outputs/v16/v16d_practice.json`).
4. The 160 everyday requests, same comparison.


## 2026-12-16 release prep
V19 chosen as the final 0.5B model and installed locally as shellm 0.5.0 (V16 backup at ~/.local/share/shellm/model_backup_v16/). Six read-only audits ran; fixed: version strings, quote escaping of real file names in ground.py, installer option handling, os-release read, model kept during a failed upgrade, .bashrc encoding, red mark for chmod/chown -R on /, one-screen animated setup, animated thinking. Install test in containers (debian ubuntu fedora alma arch alpine suse) passes except where noted in the session. Old models deleted at the user's request (39 GB).
