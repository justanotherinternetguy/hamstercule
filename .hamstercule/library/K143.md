# T126: Loop 4 pack-select, research

## Short answer

**Do not build same-file neighbours or co-change selection into the pack.** In an offline pilot on development tasks only, none of the candidates raised hunk coverage. The pilot covered 26 selection variants plus a gold reference, on the 60 tasks landed at or before 85058f3. The literature explains why: function-level co-change needs long histories, and this repository has 221 non-merge commits.

**Build only a small, offline scoring change in `seed.py` `replay`, and score one candidate with it.**
- The scoring change is an eval slice by commit (`--after 85058f3`), paired per-task deltas, and a `--select` hook.
- The candidate is function-level task history (`simtask`): the functions changed by the most similar earlier tasks, fused by RRF after the named symbols. The decision rule below is fixed now. The expected result is null.
- If it fails, loop 5's ready candidate is T113's pack as it stands, at **4500 B**, with the honest fresh baseline below.

**The baseline in the task text is on the wrong set.** The frozen 0.097 (14/144) is the post-T089 slice, T090 to T113. Those tasks are now development data, not the evaluation set. On the evaluation set the task defines (the 11 tasks landed *after* 85058f3, by commit), today's pack covers **0.237 (47/198) at 6000 B and 0.222 (44/198) at 4500 B**, with hit@1 5/11 and hit@3 7/11. Any candidate compared against 0.097 would show a false gain of about +0.13.

Pre-edit read units cannot measure selection. On T099's 37 units, every variant answers 2/37. Even the gold reference, which packs the functions the task actually changed first, answers only 4/37.

## Prior art

**What the run already has (all checked in the files named):**
- **T099** designed the pack (named-first ladder, 4.5–6 KB) on the tasks after T072. It found no gain from callers (approach F: 0.325 vs 0.329 held-out) or outlines (G, H). Its gold-functions ladder gives 0.416 held-out at 6 KB (T099 report).
- **T113 (85058f3)** built the pack off by default, with `seed replay --pack`.
- **T117** tested it (K115). At 6000 B:
  - in-sample held-out coverage is 0.329;
  - the 7 tasks after T089 give 0.097;
  - 39% of those tasks' hunks lie in short unpacked functions of seeded files (K117, `T117/files/out/diag_hunks.json`);
  - per-KB coverage is flat from 4.5 to 6 KB;
  - T099's pre-edit read units: 2/37 answered.
- **K116:** score only on tasks after the design. **K126** (loop-3 feedback) proposes this track: same-file neighbours of the top hit, or co-change with named symbols.
- **K030:** commit-history BM25 ranks *files* (MRR 0.227 on 7 repos). `rank()` already uses the file-level version: files changed by the 5 most similar earlier tasks (weight 1; T072, T088 37ff5cd).
- **K097 (RepoNav):** "correct file, wrong function" is 44–58% of function-level misses. **K099 (Stratum):** 76.5% of co-edited file pairs share no import edge. **K064 (Rivet), K098 (ContextSniper):** the ladder and tool-time packets.
- The ledger has no entry on pack selection. Nothing in the run has tried neighbour or co-change *function* selection before this pilot.

**Outside (read as stated under Sources):**
- **ROSE (Zimmermann et al., ICSE 2004)** mines association rules between functions from CVS transactions in 8 projects (10,761 transactions).
  - Navigation from one changed entity, at fine (function) granularity: average recall 0.15, precision 0.26, and the top three suggestions hold a correct location in 64% of queries (Table 2).
  - The paper's own diagnosis is "a low coverage of the rules for a project as most functions are rarely changed". File granularity raises recall to 0.26 (Table 3).
  - Those numbers come from histories of thousands of commits.
- **RepoMem (Wang et al., arXiv 2510.01003)** adds commit-history memory (BM25 over commit messages, plus hot-file summaries) to LocAgent.
  - File-level Acc@5 on SWE-bench Verified rises from 71.6 to 76.5. The authors consider the 7,000 commits before each issue.
  - Their per-repository table says the gains go with rich history. For repositories under 10K commits ("others") performance *degrades*: "the agent's exploration of this sparse history can be more distracting than helpful."
- **RepoNav (arXiv 2609.08355)** is the source of the same-file neighbour idea.
  - Its candidates are ordered as anchors, then same-file *call-neighbourhood* symbols of the anchors, then up to 3 "glimpse" siblings.
  - It shows these as names and line spans, not bodies, as navigation cues for an agent that can still browse.
  - Leave-one-out: removing [GLIMPSE] costs 2.5 points of Function Acc@5.
  - Its residual failures are 71% "ambiguous or similar sibling functions".
- **Rivet §3.4:** the ladder orders evidence tier by tier (anchors and direct dependencies first, then usage). Its utility links (dependencies, callers, config) matter most in its ablation, but on code *generation* (DevEval). T099 measured callers here and found no gain.

## Approaches compared

**Pilot:** `files/pilot.py`, run as `files/job.sh` on pve2-cpu. The last run was job `Ja048074baebe` (88 s, exit 0). Outputs are `files/out/pilot.json`, `pilot.log` and `env.txt`.

The pilot clones a bundle of HEAD 1667ea0 and uses `hamstercule.seed` unchanged (seed.py has not changed since 85058f3). It splits the 71 landed tasks by commit: **dev** is the 60 tasks up to and including 85058f3, and **eval** is the 11 after it. On eval it computes only today's pack.

Every candidate keeps today's ladder, budget, files and named-symbol prefix, and changes only the order of the functions after the named ones. A candidate list holds defs of at most 80 lines in the seed's 5 files. It is put into the order in one of two ways:
- `after1`: up to 6 candidates go in after the first BM25 function.
- `rrf`: RRF (k = 10, w = 1) with the BM25 rest.

The baseline reproduces T117 exactly: dev all 173/985, after T072 98/399, after T089 14/144 at 6000 B, and 2/37 read units.

| Candidate (dev, 60 tasks) | 4500 B: hunks covered | 4500: tasks up/down | 4500: net without the largest gain | 6000 B: hunks covered | 6000: up/down | 6000: net without largest | read units |
|---|---|---|---|---|---|---|---|
| **today's order (BM25 after named)** | **130/985** | – | – | **173/985** | – | – | 2/37 |
| line neighbours of the top hit, after1 | 132 | +1/−0 | 0 | 162 | +2/−4 | −13 | 2/37 |
| line neighbours, rrf | 132 | +4/−3 | 0 | 174 | +9/−6 | −4 | 2/37 |
| same-file call neighbours (RepoNav), after1 | 130 | +1/−1 | −1 | 157 | +2/−8 | −17 | 2/37 |
| call neighbours, rrf | 129 | +2/−3 | −3 | 164 | +6/−8 | −11 | 2/37 |
| function co-change with the anchors (ROSE rules), after1 | 130 | +2/−2 | −1 | 160 | +1/−4 | −14 | 2/37 |
| function co-change, rrf | 127 | +2/−5 | −4 | 174 | +4/−6 | −3 | 2/37 |
| functions co-changed with the named files, rrf | 127 | +3/−5 | −4 | 173 | +4/−9 | −4 | 2/37 |
| churn, half-life 40 commits, rrf | 135 | +4/−3 | −1 | 187 | +4/−6 | −1 | 2/37 |
| churn, no decay, rrf | 127 | +2/−4 | −4 | 170 | +3/−8 | −7 | 2/37 |
| **similar earlier tasks' functions (`simtask`), rrf** | **142** | **+6/−2** | **+6** | **182** | +8/−6 | 0 | 2/37 |
| shortest matching functions first, rrf | 129 | +1/−2 | −2 | 166 | +1/−8 | −8 | 2/37 |
| one function per seeded file in turn | 131 | +4/−3 | −1 | 164 | +7/−8 | −11 | 2/37 |
| reference: the changed functions first (needs the answer) | 232 | +35/−4 | +93 | 290 | +42/−3 | +104 | 3–4/37 |

"Net without the largest gain" is the summed per-task change minus the single largest per-task gain.

**What this shows (verified from `pilot.json`; the reading is mine):**
- **Selection has a lot of headroom, but these signals do not find it.** Packing the right functions first would lift dev coverage from 0.176 to 0.294 at 6 KB. No candidate gets more than +14 hunks of that +117.
- **The one large gain is one task.** Churn's +14 at 6000 is T092 alone (+15; T092 has 54 hunks). Without it the net is −1. Its sweep is not stable either:

  | Half-life | Hunks at 6000 (run 2) |
  |---|---|
  | 20 commits | 175 |
  | 40 commits | 187 |
  | 80 commits | 177 |
  | none | 170 |

- **Same-file neighbours cannot reach most misses.** At 6000 B there are 131 distinct missed short functions in seeded files, across 35 dev tasks:
  - 86 (66%) lie in a *different* seeded file from the top-ranked function;
  - BM25 ranks 25 of them at 1–10, 43 at 11–30 and 58 at 31 or later, and 5 match no word.
- **Precision is low.** Each signal's top 6 per task reaches 11–20 of the 131 targets, against at most 360 proposals in all (60 tasks × 6): roughly 3–6%. That is no better than the BM25 order it displaces. The `after1` versions lose 13–18 hunks at 6000 because they spend bytes on these candidates.
- **The history is short.** There are 221 non-merge commits, against the thousands behind ROSE's and RepoMem's numbers. I did not count changes per function; that this sparsity is the cause is inference, in line with ROSE's "most functions are rarely changed" and RepoMem's loss on short histories.
- **The variants depend on tie order.** Two runs of the same code gave totals up to about 11 hunks apart. For example, `simtask` rrf scored 171 and 182 at 6000. The cause is unordered `set` iteration when candidate scores tie (hash randomisation). The baseline was identical across all three runs. Any build must break ties explicitly.
- **`simtask` is the only candidate not net-negative at both budgets in the final run.** It is still within that tie noise: in the second run it was 0.174 at 6000, below the baseline.

**Cost here, per approach.**
- **Neighbours** need only `ast` on texts already read: cheap. They fail as shown.
- **ROSE co-change and churn** need hunks mapped to symbols for every past commit. Offline that took 14 s for 221 commits. Live it would need a per-commit cache in `local/seed`. Both are sparse at this history length.
- **`simtask`** reuses `rank()`'s existing similar-task search. It needs each earlier landed task's changed functions, which means hunks mapped onto the symbols at its parent, cached by commit sha, as `_changed_cached` already does for paths. It is the cheapest history signal, because it needs only the task commits, not every commit.

**How each fails.**
- Neighbours anchor on the wrong file in 2 of every 3 misses.
- Co-change and churn propose many functions per task (22 and 122 on average) and push word matches down. That they favour a few hot functions is my inference; I did not tally which functions they pick.
- `simtask` repeats whatever a similar earlier task changed, even when this task touches other functions.
- All of them can take a top-3 slot from the BM25 order and lower hit@k.

## Recommendation

**Build** (offline only; `hamstercule/seed.py` and `tests/test_seed.py`; `rank()`, `choose()`, `text()` and `pack()` untouched, so flag-off and pack-on output stay byte-identical):

1. **`replay(repo, board, pack_budget, after=None, select=None)`, with CLI `--after SHA` and `--select NAME`.**
   - `after` adds a slice `"eval"`: the landed tasks whose commit comes after SHA in `landed_tasks` order. Slice by **commit position, not task number**: T093, T102, T103, T106, T107 and T108 landed after T113.
   - Without `--after` or `--select`, the JSON must equal today's output byte for byte. Add the new keys only when the flags are given.
2. **Paired output.** With `--select`, each row's `pack` carries both `base` (today's order) and `cand` (covered hunks, bytes, hit@1/3, top-3 functions). The slice summary adds:
   - tasks up and tasks down;
   - net hunks;
   - net without the largest per-task gain;
   - pooled coverage without the largest-hunk task.
3. **One candidate, `simtask`, in replay only.**
   - Recompute the 5 most similar earlier tasks exactly as `rank()` does: BM25 of title×2 plus body over earlier tasks. Do not return them from `rank()`, or `choose()`'s stored seed changes.
   - Score each function those tasks changed by the summed similarity, keeping only seeded files and defs of at most 80 lines.
   - Fuse it into `order[len(named):]` with RRF (k = `K` = 10, weight 1), keeping the `_named_first` prefix.
   - `_changed_syms(repo, parent, sha, files)` maps each `-U0` old-side hunk line to its innermost symbol at the parent; module-level lines map to `<module>`. This is `files/pilot.py` `changed_funcs`. Cache it per sha.
   - **Ties are broken by (score desc, path, line)** so that runs are deterministic.
   - `select="bm25"` must equal no select.
4. **Tests in `tests/test_seed.py`:**
   - replay without the new flags is byte-identical;
   - `--select bm25` equals no select;
   - `--after` slices by commit order, with a lower-numbered task that lands later;
   - `_changed_syms` returns the innermost def;
   - the reorder keeps the named prefix, never exceeds the budget, and gives the same result under two `PYTHONHASHSEED` values (subprocess).

**Measure.** Fix these before the candidate is run on eval; the plan should copy them as they are.
- **Eval set E:** the 11 tasks after 85058f3 through 1667ea0, in commit order: T107, T115, T110, T111, T116, T106, T102, T093, T103, T108, T119. Do not tune on them.
- **Frozen baseline** (today's pack, `files/out/pilot.json` → `baseline.*.EVAL_*`):

  | Budget | Pooled coverage | Per-task mean | hit@1 | hit@3 |
  |---|---|---|---|---|
  | 4500 B | 44/198 = 0.222 | 0.283 | 5/11 | 7/11 |
  | 6000 B | 47/198 = 0.237 | 0.300 | 5/11 | 7/11 |

  T119 alone holds 74 of the 198 hunks and has 1 covered.
- **Pass, at 4500 B:**
  - net ≥ +6 hunks (about +0.03);
  - more tasks up than down;
  - net still > 0 without the largest per-task gain;
  - the sign is unchanged without T119;
  - hit@3 ≥ 7/11;
  - max pack ≤ 4500 B.

  6000 B is reported, not judged.
- **Otherwise the result is null.** Close the track and keep T113's order. Loop 5's candidate is then today's pack at 4500 B, scored 0.222 on E. That is equal to 6000 within one task (3 hunks), and it costs 1.5 KB less.
- **Read units.** Report T099's 37 units (expected 2/37, ceiling 4/37) as a check, not a bar. If the read-census track (T125) yields fresh post-T113 read units, score both orders on those. That is the only fresh read measure there could be.
- **Confirmation.** Tasks that land after the build commit form a second slice, scored with no change at the loop-5 test stage.

**What I could not find out.**
- How the candidates score on E. I deliberately did not run them there.
- Whether a fresh read-unit set exists yet (T125 is open).
- ROSE's numbers on a history as short as this one. I found no paper that reports function-level co-change below about 1K commits.
- `ham search --arxiv` and `ham fetch arxiv:ID` both returned `HTTP 403`, so I used web search and `ham fetch` of arxiv.org/html pages.
- `rsrc` is not installed, so I read no X, Hacker News or Reddit posts.

## Sources

**Run records** (read in full unless noted):
- `.hamstercule/board/T117/report.md`, `files/out/summary.txt` and `files/verify_pack.py`.
- `.hamstercule/board/T099/report.md`: the method, approaches and recommendation sections.
- K126, K115, K116 and K117 through `ham read` and recall.
- K064, K097, K098, K099 and K030 index lines and fenced bodies, as summaries only.
- `hamstercule/seed.py` at 1667ea0 (read in full).

**Papers and pages:**
- Wang et al., *Improving Code Localization with Repository Memory* (RepoMem), https://arxiv.org/html/2510.01003v1. Read the introduction, method (§3), setup, Table 1, the per-repository Table 2 and its discussion. Not the appendix.
- Zimmermann, Weißgerber, Diehl, Zeller, *Mining Version Histories to Guide Software Changes* (ICSE 2004), https://www.st.uni-trier.de/diehl/pubs/icse04.pdf. Read the introduction and the evaluation (§6.2–6.8, Tables 2 and 3).
- Chai et al., *RepoNav*, https://arxiv.org/html/2609.08355v1. Read §1 and §3.1–3.2, the ablation summary and App. D.2. Read the App. G ordering rule in part.
- Pan et al., *Rivet*, https://arxiv.org/html/2610.34967v1. Read §3.4 (Budget Shaping) only. The rest is from K064 and T099.
- Fattha et al., *Exploration Structure in LLM Agents for Multi-File Change Localization*, https://arxiv.org/html/2606.11976v1. Read only its related-work paragraph on co-change and its gold-set note. It gives no co-change measurement.
- Luk et al., *ContextSniper*, https://arxiv.org/html/2607.01916v6. I fetched it but did not re-read it; I relied on K098.
- Search results only, not read: the TACO NeurIPS 2026 poster (https://neurips.cc/virtual/2026/poster/152178), A^2Agent (https://arxiv.org/pdf/2608.29831), and the CoRec comparison of ROSE (https://arxiv.org/pdf/2102.07877).

**Supporting files** (`.hamstercule/board/T126/files/`):
- `pilot.py` and `job.sh`.
- `out/pilot.json`: baseline, eval rows, diagnostics, and every variant with per-task rows.
- `out/pilot.log` and `out/env.txt`.
- `_in/t099_units.jsonl`: T099's 37 read units, copied from T117.
- I deleted the 3 MB `_in/repo.bundle` and the `_in/board/` copy after the jobs. To rebuild them: `git bundle create files/_in/repo.bundle HEAD` at 1667ea0, then copy `.hamstercule/board/T*.json` and `T*/report.md` into `files/_in/board/`.
