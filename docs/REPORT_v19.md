# Model comparison, 15 December 2026

Every 0.5B model and the Qwen3.5-0.8B are scored below.

## Bottom line
- **V19 is the best all-round 0.5B model**: best on basic requests (86.2%), no worse than the others on hard ones (49.9%).
- **V18 with retrieval is best on hard requests** (51.8%), but gains nothing on basic ones and the tool does not use retrieval yet.
- **No model is 5 points above V16 on the hard test**, which was your bar for installing. 70-80% was not reached.

## Scores (%, higher is better)
| Model | What changed | Hard test (1000) | Basic test (160) |
|---|---|---|---|
| V14 | older data, many short requests | 35.3 | 85.0 |
| V16 (installed) | verified commands, longer requests | 47.8 | 80.0 |
| V18 | cleaner and larger data | 49.7 | 84.4 |
| V18 retrieval | V18 plus 3 similar verified commands in the prompt | 51.8 | 80.6 |
| V19 | V18 plus 26,737 short requests restored | 49.9 | 86.2 |
| Qwen3.5-0.8B | V19 data, one pass, bigger model | 43.8 | 79.4 |

Hard scores carry about +-3 points and basic scores about +-6.

## Is each difference real? (against V16, same questions)
"Won" = this model right and V16 wrong. p below 0.05 means unlikely to be chance.

| Model | Hard: change | won / lost | p | Basic: change | won / lost | p |
|---|---|---|---|---|---|---|
| V14 | -12.5 | 81 / 206 | <0.001 | +5.0 | 19 / 11 | 0.20 |
| V18 | +1.9 | 111 / 92 | 0.21 | +4.4 | 12 / 5 | 0.14 |
| V18 retrieval | +4.0 | 134 / 94 | 0.010 | +0.6 | 13 / 12 | 1.00 |
| V19 | +2.1 | 114 / 93 | 0.16 | +6.2 | 13 / 3 | 0.021 |
| 0.8B | -4.0 | 96 / 136 | 0.010 | -0.6 | 12 / 13 | 1.00 |

V19 against V18: +0.2 hard (93 / 91) and +1.9 basic (10 / 7), both ties.
V19 against V18 retrieval: -1.9 hard (p=0.21) and +5.6 basic (p=0.09).
V19 against V14: +14.6 hard and +1.2 basic.
V19 against the 0.8B: +6.1 hard (won 135, lost 74) and +6.8 basic.

## Why V14 wins basic requests but loses hard ones
| | V14 | V16 | V18 | V19 |
|---|---|---|---|---|
| Training requests of 6 words or fewer | 56.0% | 19.5% | 16.7% | 29.0% |

V14 practised short requests far more, on much less verified commands. V19 puts part of the short ones back.

## Hard test by request length
| Words | n | V14 | V16 | V18 | V18 retrieval | V19 | 0.8B |
|---|---|---|---|---|---|---|---|
| 1-6 | 247 | 47.4 | 56.3 | 61.1 | 57.9 | 59.5 | 56.3 |
| 7-12 | 323 | 46.4 | 57.6 | 57.9 | 60.1 | 58.8 | 51.4 |
| 13+ | 430 | 20.0 | 35.6 | 37.0 | 42.1 | 37.7 | 30.9 |

Long, detailed requests are where every model is weakest.

## Hard test by user type
| User type | n | V14 | V16 | V18 | V18 retrieval | V19 | 0.8B |
|---|---|---|---|---|---|---|---|
| admin | 287 | 37.6 | 49.1 | 49.5 | 54.0 | 51.2 | 42.5 |
| dev | 244 | 28.3 | 41.0 | 42.2 | 45.1 | 43.9 | 40.2 |
| everyday | 469 | 37.5 | 50.5 | 53.7 | 53.9 | 52.2 | 46.5 |

## Hard test by Linux type
| Linux type | n | V14 | V16 | V18 | V18 retrieval | V19 | 0.8B |
|---|---|---|---|---|---|---|---|
| alpine | 159 | 34.6 | 44.0 | 44.7 | 48.4 | 45.3 | 37.7 |
| arch | 124 | 34.7 | 46.8 | 50.0 | 50.0 | 49.2 | 43.5 |
| debian | 129 | 40.3 | 50.4 | 49.6 | 55.8 | 51.9 | 43.4 |
| posix | 343 | 35.0 | 50.7 | 52.8 | 51.6 | 50.4 | 44.9 |
| rhel | 117 | 35.0 | 47.9 | 47.0 | 55.6 | 50.4 | 48.7 |
| suse | 128 | 32.8 | 43.0 | 50.0 | 50.8 | 52.3 | 44.5 |

## Hard test by command shape
| Command shape | n | V14 | V16 | V18 | V18 retrieval | V19 | 0.8B |
|---|---|---|---|---|---|---|---|
| command not in training | 834 | 32.3 | 43.9 | 45.2 | 47.2 | 46.2 | 40.3 |
| chain | 77 | 20.8 | 32.5 | 33.8 | 32.5 | 31.2 | 28.6 |
| pipe | 135 | 34.8 | 49.6 | 53.3 | 53.3 | 51.9 | 45.2 |
| single | 788 | 36.8 | 49.0 | 50.6 | 53.4 | 51.4 | 45.1 |

## V19 against V16: examples
Fixed by V19:

| Request | V16 | V19 |
|---|---|---|
| temporarily disable samba user dana | `usermod -s /usr/sbin/nologin dana` | `smbpasswd -d dana` |
| change the time zone to Berlin | `timedatectl set-timezone Berlin` | `timedatectl set-timezone Europe/Berlin` |
| what ports are open | `ufw status` | `ss -tulpn` |
| size of each folder here | `du -sh ./dist ./build` | `du -sh ./*` |
| total ram installed | `pacman -Q \| awk ...` | `free -h \| awk ...` |

Broken by V19:

| Request | V16 | V19 |
|---|---|---|
| lint deploy.sh for plain sh | `shellcheck -s sh deploy.sh` | `shellcheck deploy.sh` |
| give dana write access | `setfacl -m u:dana:rw <f>` | `adduser dana` |
| delete all log files under var in parallel | `find var ... \| xargs -0 -P 0 rm` | `find var -name '*.log' -delete 2>/dev/null &` |
| run once on friday at 6pm | `systemd-run --on-calendar='Fri 18:00' <cmd>` | `echo '<cmd>' \| at 18:00` |

The usual mistake, in every model, is one wrong detail: a missing option or the wrong flag.

## Speed and memory (this laptop, CPU, 30 requests)
| Model | Median answer | Peak memory |
|---|---|---|
| V14, V16, V18, V19 | 0.26-0.29 s | about 700 MB |
| V18 retrieval | 0.45 s | 921 MB |
| Qwen3.5-0.8B | 0.65 s | 1,075 MB |

## How it was checked
- Two blind Haiku judges, a third only on disagreements. Deliberately wrong answers were mixed in; the judges caught 97-100%.
- The basic test showed that V16 was weak on short requests, and V19's data change came from that. Its test questions were kept out of training, but the basic score is still a somewhat friendly measure for V19. The hard test was not used for that decision.
- The final set (1,910 questions) was not touched: no model cleared the bar that would justify using it.

## What I recommend
1. By your rule (more than 5 points over V16), **install nothing yet**.
2. If you want a better daily model now, **V19 is the one**: clearly better on basic requests, same speed and size. Its hard-test gain may be chance. It is your call.
3. Next training, after the Kaggle hours refill on 19 December: V19 data with retrieval. It joins the two things that each helped. No promised number.

## Basic test by task (only 5-8 questions each, so read these loosely)
| Basic task | n | V14 | V16 | V18 | V18 retrieval | V19 | 0.8B |
|---|---|---|---|---|---|---|---|
| archives | 7 | 85.7 | 71.4 | 85.7 | 57.1 | 57.1 | 71.4 |
| biggest_files | 7 | 57.1 | 57.1 | 71.4 | 57.1 | 71.4 | 14.3 |
| copy_move_rename | 7 | 100.0 | 71.4 | 71.4 | 85.7 | 85.7 | 100.0 |
| count_lines | 7 | 57.1 | 71.4 | 71.4 | 71.4 | 85.7 | 71.4 |
| date_time | 7 | 100.0 | 100.0 | 100.0 | 100.0 | 100.0 | 100.0 |
| disk_space | 7 | 85.7 | 71.4 | 57.1 | 71.4 | 71.4 | 71.4 |
| folders_delete | 7 | 57.1 | 100.0 | 100.0 | 100.0 | 100.0 | 71.4 |
| git | 7 | 71.4 | 71.4 | 85.7 | 85.7 | 85.7 | 85.7 |
| hidden_files | 6 | 50.0 | 66.7 | 50.0 | 50.0 | 50.0 | 50.0 |
| history | 5 | 60.0 | 60.0 | 80.0 | 80.0 | 60.0 | 60.0 |
| listing | 8 | 100.0 | 100.0 | 100.0 | 87.5 | 100.0 | 87.5 |
| location | 7 | 85.7 | 71.4 | 85.7 | 85.7 | 85.7 | 85.7 |
| memory | 7 | 100.0 | 85.7 | 100.0 | 100.0 | 100.0 | 85.7 |
| network | 8 | 100.0 | 87.5 | 87.5 | 62.5 | 100.0 | 100.0 |
| packages | 7 | 100.0 | 100.0 | 100.0 | 100.0 | 100.0 | 100.0 |
| permissions | 6 | 83.3 | 83.3 | 83.3 | 83.3 | 83.3 | 83.3 |
| processes | 7 | 100.0 | 85.7 | 100.0 | 85.7 | 85.7 | 100.0 |
| read_files | 7 | 85.7 | 85.7 | 85.7 | 85.7 | 100.0 | 85.7 |
| search_text | 8 | 62.5 | 75.0 | 75.0 | 87.5 | 100.0 | 75.0 |
| services | 7 | 100.0 | 85.7 | 85.7 | 57.1 | 85.7 | 71.4 |
| sizes | 7 | 100.0 | 85.7 | 85.7 | 71.4 | 85.7 | 71.4 |
| system_info | 7 | 100.0 | 57.1 | 85.7 | 85.7 | 85.7 | 85.7 |
| users | 7 | 100.0 | 85.7 | 85.7 | 100.0 | 85.7 | 85.7 |

## Qwen3.5-0.8B: worse than V16
- Trained on Kaggle (finished 15:57): the V19 data, one pass, same settings as the 0.5B except one pass instead of two.
- Hard test 43.8%, basic test 79.4%: below V16 on hard (-4.0, unlikely to be chance) and level on basic.
- It is weakest on long requests (30.9% on 13+ words) and on alpine (37.7%).
- Slower (0.65 s) and larger (1,075 MB, 812 MB file) for no gain.
- I can't say why for certain. One pass of training instead of two is the likeliest reason, and this model type is newer, so a better setup may exist. A second run would use about 7 more GPU hours, so it waits for the Kaggle quota to refill on 19 December. I make no promise it would catch up.
- Not recommended. It does not clear any bar.

## Colab problems (for the record)
- Colab dropped the 0.8B run three times because my script went quiet for 15 minutes during checkpoint copies; the run moved to Kaggle. The script is fixed but not tried on a live Colab GPU.
