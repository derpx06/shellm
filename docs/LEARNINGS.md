# Learnings: natural language → one shell command (<1B model)

Written 2026-12-09 from the project's own files (memory notes, plan file, READMEs, reports, run logs, git log, session transcript, and a re-print of the saved eval tables). **(unverified)** marks anything not confirmed from a file. Numbers are not rounded up.

## 0. If you read only this

1. The shipped model is `final_p1_blend_50`: a 50/50 weight mix of the last round's part 1 and v5 step 2400 (Qwen2.5-Coder-0.5B). It is about 2–3 points better than v5.
2. Accuracy jumped when **new distinct commands and contrast data** arrived, then stopped. More rows, more steps, more phrasings, averaging, voting and reranking mostly gave ties.
3. **Loss is not accuracy.** Dev loss misled in both directions. Select by answers on a frozen set.
4. **Small eval sets create fake wins.** A checkpoint-averaging "gain" (p = 0.001 on the old sets) vanished on a cleaner set.
5. Silent bugs were the expensive ones (a teacher loss with no gradient; a distro tag that broke everyday answers in the product).
6. Free GPUs were the main bottleneck all along.

## 1. Goal and rules

- A model under 1B parameters; input `[tag] request`, output exactly one command line. Tags: posix, debian, rhel, arch, alpine, suse. System prompt: `Convert the request to one Linux shell command. Output only the command.`
- Freeze eval sets before touching training data; never train on a test split.
- LLMs write phrasing and judgments only; commands come from real sources or verified templates. Rules and sandbox beat model opinions.
- No human annotators. Delete only clearly useless rows; tag uncertain ones; quarantine, never silently drop.
- Generated commands run only in the per-distro sandbox (no network, read-only root, dropped capabilities, limits).
- Caps: LLM data work < $200; GCP credits about $300. Renting a GPU needs explicit approval.
- Shell accuracy must not regress between stages; at n ≈ 300, differences under 5 points are noise.

How the data rules came about: an over-strict syntax rule once silently dropped 16,209 good curated rows; sources named by research were once left out and reported as complete; datasets were once downloaded before a quality check.

## 2. History before this restart

Earlier corpus and pipeline were archived on 2026-11-24 (git history: dataset batch cleaning from June, cleanup in September). The research audit of that corpus found 45.7% "frankenstein" rows and 99.56% split leakage (`docs/research/00-summary.md`, `01-dataset-audit.md`). It was discarded. `docs/research/` claims are leads, not facts: e.g. it advised skipping DPO and using Vertex; later decisions differ.

## 3. Evaluation sets and what each can tell you

| Set | Size | Role | Caveats |
|---|---|---|---|
| `private_test` | 340 | v1–v5 selection | used to pick checkpoints, so not clean; ~14% of golds also in train |
| `everyday_test` | 484 | v4/v5 selection | same problem |
| ALFA test (public) | 300 | outside yardstick | fake `/testbed` paths, 109 start with `find`; published scores use an equivalence judge, ours exact |
| `r26_dev` | 45 | held-out families | tiny |
| `release_holdout` | 355 | one-time check | writers and reviewers same model family; golds never sandbox-run |
| `evalv2_dev` | 293 | the only selection set from 2026-12-02 | Alpine over-weighted; about 9% pedantic golds |
| `evalv2_test` | 431 | once per final candidate | **already used** (v7 blend, then final mix); any later result is a second look |

Eval v2: 12 writers → 1,440 items → filtering → 724, frozen with `evalv2.sha256`. Highest prompt similarity to any training prompt (~774k prompts) was 0.749.

**Metrics**
- *Exact* = matches gold or a listed alternative. A lower bound.
- *Judged* = exact or Gemini says "equivalent". An upper bound: for v5 on dev, Gemini 66.2%, but an independent Haiku cross-check says about 60–61% (Gemini accepted ~16 of 76 wrong answers). Quote **~61%** for v5.
- Judge validation on mutated answers (0% false accepts on wrong, 5% on near-misses) looked far better than its behaviour on real model mistakes. Validate judges on real errors.
- Judge verdicts are not perfectly stable run to run; cache them (`outputs/judge/evalv2_cache.json`) and give identical (item, answer) pairs one verdict.
- Gate: `scripts/regression_gate.py` (strong-set loss ≤ 3%, no core slice worse by ≥3 questions and ≥10 points, net ≥ −2).
- Power: 431 questions detect only gains of about 4+ points.

## 4. Data rounds

| When | Rounds / file | Content | Size | Measured quality |
|---|---|---|---|---|
| 11-24/25 | v1 (`train_lean`) | synthetic (12 prompt styles) + slot swaps + ALFA/NL2Bash | 165,500 ex.; lean 104,090; 9,285 commands | audit 4.2% problems (synthetic 1.0, swapped 3.8, real 10.0) |
| 11-25 | r6, r7+ (v2, v3) | contrast groups, gap tools | v2 184,761 ex., 9,976 commands | — |
| 11-26/28 | r11–r19 + messy registers → v4 | long tail, depth passes | lean 581,973; 28,898 commands; 269 judge batches | 3,513 r19 quarantines never repaired; embedding/ALFA leak checks not done |
| 11-28/29 | `train_v5_lean`, r20–r23 | rebalance (≤4 phrasings), contrast, exact values, pipelines, distro forms | ~122.5k rows, 48.4k commands | 360-row audit 5.0% any-problem (CI 3.2–7.8), wrong command 2.8% |
| 11-29/30 | tldr, r24, r25, r26 | real tldr templates, depth, weak areas | 129,113 → 130,968 rows | late judge pass: tldr 6.9% wrong units, r24 1.6%, r25 1.0%; 522 rows quarantined |
| 12-01 | v6 file | new rows with more phrasings + replay | 20,324 rows | **never trained** (no GPU) |
| 12-02/03 | r27 → `train_v7_mix` | value copying, qualifiers, plain lookups, Alpine; 23% self-replay | 8,926 rows, 4,080 commands | two blind audits 3.3% and 5.5%; planted-bad catch 93% |
| 12-07 | r28 → `train_v8_mix` | code fills values into templates | 19,150 rows | 2 of 300 flagged; 15/15 planted caught (planted errors were obvious) |
| 12-08 | `train_v9_mix` | +302 patterns (git, containers, network, users, disks…) | 26,953 rows | older rows re-checked, flagged ones quarantined |
| 12-08 | r29 + all old → `train_final` | weak areas (224 patterns), all data kept | 164,861 rows; 146,827 distinct; 68,342 commands; 4,027 quarantined; 12,277 duplicates | r29 audit caught 35/36 planted |

### Data lessons
- Repaired rows must **replace** originals or the duplicate gate drops them.
- Slot swaps must reject variants that change a program name or leave the old value behind.
- Tag `posix` only for a real posix command or all-distro agreement. The tldr round tagged systemd-only and BusyBox-absent tools as posix.
- Judges skim large batches; keep ~45 rows and tell them to read every prompt. Plant known-bad rows to measure recall.
- Judges miss subtle errors (`du | sort | head -n N` counts the directory's own total line). A second opinion caught it.
- Raw ALFA data is about half junk; only ~4k rows survived.
- Many near-copy phrasings teach memorisation. v4 had ~20 per command; v5 capped at 4.
- Writer artefacts: a literal "rushed" label glued onto prompts (1,487 fixed); invented `deploy@` logins in scp/ssh commands, which the model then copied; `ack`/`ag`/`yay`/`paru` taught though not installed; request text echoing command text (`cat fruits.txt`).
- Label skew: of 286 `id` rows only 45 were plain `id <user>`, and the model never answered plain `id`.
- Alpine was 5.6% of training but 25% of dev, and 27% of its rows used `apk`, pulling Alpine answers toward `apk`.
- Training phrasing ("i want", "i need") did not match eval phrasing (questions, terse imperatives).
- "Unjudged to save time" was a mistake that had to be disclosed and fixed afterwards.
- A text-based duplicate check blocks new phrasings of existing commands, which was exactly what was needed for plain lookups.

## 5. Training runs

| Date | Run | Start | Data / settings | Result | Verdict |
|---|---|---|---|---|---|
| 11-25 | untuned base | — | — | private 2.4% | mostly prose, a format failure |
| 11-25 | pilot | Coder-0.5B | 10k, Colab T4 | private 35.6% (~47% judged) | — |
| 11-25 | v1 full | Coder-0.5B | lean 104k, 2 ep | private 38.5% (~56%); ALFA 21.3% | best then |
| 11-26 | v3 | — | stopped ~2400/4824 on purpose | private 47.4% (161/340) | new data helped |
| 11-28 | v4 | v3 s2400 | 582k, lr 5e-6; stopped 6800/9094 | private 177 (s1500) → 171, 166, 165, 164; everyday 231 → 246 | only pipelines clearly better (6 → 18/19 of 62, p≈0.01); flat after ~1500 steps |
| 11-30/12-01 | v5 | v4 s1500 | 129k; stopped 3678/4036 | private 183 / 182 / 178 at 1200 / 2400 / 3600; everyday 245 / 248 / 248; ALFA 75 at 2400 | s2400 became official; vs v4 net +22 of 824 (p = 0.135) |
| 12-02 | Qwen3-0.6B | its own base | 132k, 2 ep planned, stopped ~1500/4140 | private 143 / 153 / 177 at 600 / 1200 / 1500; dev judged 54.6% vs v5 66.2% | worse as trained; **not** a fair verdict on the base |
| 12-03 | v7 | v5 s2400 | 8,926 rows, 279 steps on laptop CPU, 2 h 13 min | dev judged 65.5 / 66.9 / 65.9% | no gain; 50/50 blend 69.3% dev but tie on test (63.6 vs 62.9) |
| 12-07/08 | v8 | v5 s2400 | 19,150 rows, lr 1e-5, batch 1×32, 599 steps, 4.5 h CPU | dev exact 42.3, judged 66.9; forgot 7% | alone fails gate; blends tie |
| 12-08 | v9 / v9b | v5 s2400 | 26,953 rows, free T4 | v9 alone 67.6% but forgot 7%; 50/50 +4 questions | tie |
| 12-08 | self-improvement loop (mine mistakes → DPO) | v9b blend | — | stopped in round 2; no DPO model has a recorded score | untested |
| 12-08 | v10 | — | script stopped during upload | — | replaced by the final round |
| 12-08/09 | final, 4 parts | v5 s2400 + teacher loss | 164,861 rows, T4; lr 1e-5/8e-6/6e-6/4e-6 | part1 198 (forgot 3.6%), part2 187 (9.4%); GPU reclaimed during part 3 | parts 3–4 never finished |

## 6. Final results (eval v2)

| Model | Dev exact / judged (293) | Test exact / judged (431) |
|---|---|---|
| **final_p1_blend_50 (official)** | 112 / 203 | 187 / 272 |
| v5 step 2400 (backup) | 118 / 194 | 171 / 271 |
| v7 blend 186 | 122 / 203 | 184 / 274 |
| Qwen2.5-Coder-1.5B untuned | 52 / 82* | 75 / 166 |
| Qwen2.5-0.5B-Instruct untuned | 14 / 38 | 10 / 33 |
| SmolLM2-360M untuned | 1 / 3 | 0 / 3 |
| Coder-0.5B untuned | 0 / 1 | 0 / 2 |

\* dev judging of untuned models was incomplete when first reported; treat dev as a lower bound. Untuned models got no examples, so this partly measures format-following.

Blind head-to-head, v5 vs mix, 1,086 questions (337 differing answers, two judges, 60 planted errors): agreed wins **v5 21 : mix 43** (p = 0.008); exact 418 (38.5%) vs 451 (41.5%). Without the already-seen test set: 12 : 22, which could be chance. The mix is weaker than v5 on test packages (20 vs 24) and disks (12 vs 16). The official mix was not one of the candidates fixed in advance in `PASS_MARK.md`.

**Allowed claims:** a fine-tuned 0.5B that beats untuned small models, including a 1.5B, by a wide margin on this task; roughly 1 in 3 answers wrong even by the lenient judge. **Not allowed:** "best 0.5B", or any comparison with other CLI tools (never measured).

## 7. What worked

- Full fine-tune with completion-only loss: turned prose into clean commands (v5 dev: 0 multi-line, 0 prose, 0 markdown, 0 empty).
- New distinct commands and contrast groups (v3 43.7% → v5 66.2% judged on eval v2).
- Targeted rebalance: Alpine 60.4% → 67.3% on dev+test (p = 0.027), the one clear targeted gain.
- 50/50 weight blend with the previous best: repeatedly the cheapest way to keep gains and remove forgetting.
- Candidate agreement as a confidence signal: right ~84% when agreement ≥0.7; when 5 checkpoints disagree, right ~31–35%.
- Pre-registered gates, frozen sets, planted canaries, paired tests.
- Deterministic value filling in templates (code writes the command; the LLM writes phrasing).

## 8. What failed, and why

| Tried | Outcome | Why (measured or *inferred*) |
|---|---|---|
| More rows / more epochs of the same kind | flat | train loss falls, dev loss rises; *memorisation/overconfidence*; verbatim copying was only 3–7% |
| Checkpoint averaging (a dozen+ weightings) | looked like +36/824 (p = 0.001); on eval v2 all ties or worse on test | picked among many variants on a reused set |
| Answer voting | +0 to +2 dev; a diverse pool gave 70.7 vs 66.2, unconfirmed, chosen among 6 recipes | |
| Cue-based reranking | 132 vs 132 | kept only as a warning |
| Help text in the prompt, untrained model | private 182 → 61 (fixed 11, broke 132) | model never saw a Docs section; copied from excerpts |
| Word-match tool lookup | right tool 25.5% (gate 85%) | draft-first 88.1%; flag presence 70.3% (gate 90%) |
| Value-copy rows (r27) | did not transfer | *3–5 value sets per skeleton: memorising pairs was cheaper than learning to copy* |
| Teacher-free continuation (v8/v9/final part 2) | forgot 7–9% | new data pulled weights away |
| First teacher loss | silently did nothing | no gradient (bug below) |
| Bigger base (Qwen3) | worse at the step reached | run unfinished, unmatched recipe |

Where errors actually come from: not coverage. Rank correlation between training commands per tool and accuracy was −0.11; only 14 of 293 dev golds used a flag unseen for that tool; invented flags were rare (3 of 312). Errors are **choices**: wrong program, wrong option meaning, dropped qualifier (`setfacl -R`, `chown -R`, tar exclude), wrong copied or converted values ("45 minutes" → `30m`, "03:15" → `3 0`).

## 9. Bugs found

**Training code**
- TRL 1.18.2: `compute_loss(..., return_outputs=True)` returns logits computed under no_grad, so the distillation term had zero gradient. Fixed with own forwards in `kd_loss`; `train/test_kd.py` proves gradients change. *Test that a new loss term moves gradients.*
- The custom path was not covered by the Trainer's autocast → OOM on the T4 twice. Fixed: explicit fp16 autocast (13.2 GB) plus gradient checkpointing (11.2 GB). Loss scaling for gradient accumulation also fixed. A tiny-model rehearsal cannot reveal memory problems.
- A T4 reports capabilities that suggest bf16; use compute capability ≥ 8 for bf16, else fp16. Keep fp32 master weights.
- Dev-loss checkpoint selection chose a mid-schedule model scoring 27.1% (vs 35–38%). Default is now the last checkpoint.
- A relaunch once silently started from step 0. Always check the log says "RESUMING" or intends a fresh start.
- Qwen3 emits an empty `<think>` block; strip it before scoring or serving.

**Data and eval**
- Over-strict filters dropping good rows; repaired rows dropped as duplicates; leaked prompts found in train (removed); judge/writer artefacts (section 4).
- Embedding-similarity leak checks were repeatedly "not done" (a TF-IDF check replaced it from v5). Still no neural-embedding check recorded.
- A live dashboard kept showing a dead run as running because it read the last pushed data.

**Product (`shellm`)**
- Still defaulted to an old November model after newer ones existed. Fixed (`outputs/models/official`).
- Always sending the distro tag: on Arch, "show the files" → `pacman -Ql` (posix: `ls`). Yet "install htop" needs the tag (posix: `cargo install htop`). Fix: tag only distro-dependent requests.
- `help_text` **executed** `<program> --help` on the host for program names the model produced. Replaced by man pages only.
- Server socket fell back to `/tmp/shellm.sock`, which another local user could pre-create.
- Ctrl-G was bound although it means cancel in bash, zsh and fish.

## 10. Operations

**Free GPU (Colab T4, driven by the `colab` CLI)**
- Sessions are reclaimed without warning (15 min to ~4 h seen); after ~3 h of use a new grant can be refused for hours. One v3-era run was lost at ~88% because nothing had been copied off.
- Save and download often; split long runs into parts with checksums and resume-from-last-part.
- `colab exec` sometimes hangs (retry); upload files then exec; downloads can stop partway; `download` takes single files (tar first).
- A GPU can be assigned yet invisible to scripts if a local session record is wiped.
- Kaggle offline jobs can sit queued for hours and show nothing until they end.
- GCP: free-trial accounts cannot use GPUs; the planned VM route did not become the training route (billing/verification blocks, per the plan addendum).

**Laptop (i5-13500H, 15 GB RAM, no GPU)**
- CPU training works but is slow: ~28 s per 32-example step.
- Swap is usually full and the memory killer stops jobs; do not run two model loads at once. Coordinate with other sessions on the machine; run heavy work at low priority.
- Disk runs out (down to 4.3 GB once); optimizer checkpoints and downloaded baselines are the big items. `/tmp` is RAM-backed.
- `pkill -f` patterns can kill your own shell; kill by PID or process group.
- Gemini API calls hit 429 rate limits; one baseline run hung for hours on models answering 404.
- A token once appeared in tool output: never print or reuse credentials. Kaggle datasets and tokens still need cleanup/revoking **(unverified whether done)**.

## 11. Cost

- Compute was almost entirely free Colab and the laptop. No rented GPU run is recorded.
- A GCP budget alert (INR 10,000) was created and a spot VM create command was issued (`gcp/ledger.log`); actual GCP spend **(unverified)**.
- LLM work: Haiku/Sonnet subagents and a Gemini API judge. **No spend ledger exists**, so the total against the $200 cap is **(unverified)**.

## 12. shellm findings so far (2026-12-09, work in progress)

Research (three reports in the session): the common good pattern is "command lands on the prompt, you press Enter"; users stop over latency, key conflicts, history problems; model log-probabilities are a poor "unsure" signal; bash can prefill the real prompt with the terminal status-report trick (TIOCSTI is blocked); prebuilt llama-cpp-python CPU wheels cover glibc and musl on x86_64/aarch64 **(not yet tested here)**.

Before the rewrite: ~8 s per answer, PyTorch + transformers (1.3 GB environment).

Measured GGUF builds on eval v2 dev (greedy; one run, laptop):

| File | Size | Exact | Judged | Answers differing from PyTorch | Load | Per answer | RSS (anonymous) |
|---|---|---|---|---|---|---|---|
| F16 | 994 MB | 119 | 203 | 35 | 0.8 s | 0.57 s | 1194 MB (227) |
| Q8_0 | 531 MB | 116 | 198 | 52 | 0.9 s | 0.46 s | 753 MB (227) |
| Q4_K_M | 398 MB | 115 | 200 | 99 | 0.7 s | 0.42 s | 656 MB (257) |
| Q8_0 + distro tag only when relevant | 531 MB | 121 | 203 | 122 | — | — | — |

All are within noise of the PyTorch model (203) on judged. The tag rule dropped the tag on 226 of 293 questions: Q8 judged 198 → 203, exact 116 → 121.

Conversion gotcha: the Qwen2 converter imports `sentencepiece` before noticing there is no `tokenizer.model`; `scripts/build_gguf.sh` supplies a stub.

Design decisions taken with the user: `shellm <words>` and Alt-E; output only the command; Alt-E again for a small inline picker; destructive commands placed with a red warning; model stays loaded 10 minutes, unloads sooner on low RAM; full-screen UI and wizard removed; model downloaded at install.

## 13. Do this differently next time

1. Build the clean eval **first** and large (≥ 1,000, with accepted alternatives); never select on the set you report.
2. Validate the judge on real model errors, not synthetic mutants; keep exact match beside it.
3. Write distinct, contrastive, balanced data; cap phrasings from the start; match real user phrasing and distro mix.
4. Judge every row before it enters a training file; keep a spend ledger.
5. Run a matched base-model A/B on day one, not mid-project.
6. Budget a paid GPU for decisive experiments; free GPUs cost days. DPO with an anchor and a strong-lr joint pass remain untested ideas.
7. Prove every new loss or pipeline step does what it claims before a long run.
8. Fix metric, candidates and pass mark before training, and stick to them.
9. Test the product with everyday one-liners early: the tag bug was invisible in every benchmark.
10. Commit as you go: much of the later work is still uncommitted.

## 14. Where things are

- Model: `outputs/models/official` (notes: `outputs/models/OFFICIAL.md`); backup `v5_backup/export_2400`.
- Data: `data/final/` (README there), eval: `data/eval/`.
- Reports: `outputs/reports/` (`final_findings_2026-12-04.md`, `model_report_v5.md`, `finetune_plan_v8.md`), research notes `outputs/research/`.
- Plan and history: the project plan file under `~/.claude/plans/`; `data/synth/PIPELINE_STATE.md` is frozen at 2026-11-28.
