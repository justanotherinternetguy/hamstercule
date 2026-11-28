# What makes groups of LLM agents diverge or converge: empirical evidence to late 2026

Conventions used throughout:

- **Strength tags.** [Strong] = replicated or large-N, peer-reviewed, human-rated or objective outcome. [Moderate] = one solid study, or several preprints that agree. [Weak] = single preprint, small or old models, LLM-judged only, or the authors' own system.
- **Task tags.** (short) = short ideation or creative-writing task. (research) = research-idea generation judged on paper. (executed) = ideas were actually implemented and scored.
- **Verification.** "Full text read" means I read the paper's text. "Snippet only" means the claim comes from a search-result summary and was not checked against the paper.

## 1. Homogenisation: are LLM ideas individually good but collectively similar, and how fast does the pool saturate?

### Takeaway
Yes, and the evidence is strong: single ideas rate as good as or better than human ideas, but pools are more similar, across samples of one model and across different models. Saturation speed depends heavily on the task: a constrained research topic gave about 5% unique ideas in 4,000 samples, while open product ideation with GPT-4 stayed about 86% unique over roughly 1,000 ideas.

### Cited Findings

**Individual gain, collective loss (human + AI)**
- [Strong] (short) Doshi & Hauser, Science Advances 2024: 293 writers, 600 evaluators, 3,519 story ratings, GPT-4 supplying three-sentence story ideas. Novelty rose 5.4% with one AI idea and 8.1% with five; usefulness rose 3.7% and 9.0%. Less creative writers gained most (novelty +10.7%, usefulness +11.5% with five ideas). Stories in the AI conditions were more similar to each other: +10.7% of the similarity range with one idea, +8.9% with five (cosine similarity of OpenAI embeddings to the condition's mean embedding). Stories were also about 5% closer to the AI ideas shown, which is direct evidence of anchoring. Full text read. — [Doshi & Hauser 2024](https://pmc.ncbi.nlm.nih.gov/articles/PMC11244532)
- [Moderate] Meta-analysis, 28 studies, 8,214 participants (May 2025 preprint): GenAI vs humans on creative performance g = -0.05 (not significant); humans with GenAI vs without g = 0.27; effect of GenAI on idea diversity in human-AI collaboration g = -0.86. Snippet only (abstract). — [Holzner, Maier & Feuerriegel 2025](https://arxiv.org/abs/2505.17241v1)
- [Moderate] (short) Counter-example: Ashkinaze et al., 800+ participants in 40+ countries, Alternative Uses Task with a dynamic design where earlier participants' ideas seed later ones. High AI exposure did not change individual creativity and *increased* collective idea diversity. The authors note it is a single task. Snippet only. — [Ashkinaze et al.](https://arxiv.org/abs/2401.13481)

**LLM-only pools**
- [Strong for GPT-4-era] (short) Meincke, Mollick & Terwiesch 2024: gpt4-0314, temperature 0.7, 35 prompting strategies, 1,000 ideas per strategy (10 sessions x 100), task = products for college students under $50. Mean within-pool cosine similarity: pooled human students 0.243; GPT-4 pools 0.255 to 0.432; base prompt 0.377. Differences of about 0.01 are significant at pool size 1,000. Full text read. — [Meincke et al. 2024](https://arxiv.org/pdf/2402.01727)
- [Strong] (research) Si, Yang & Hashimoto (ICLR 2025): Claude 3.5 Sonnet (20240620) generated 4,000 seed ideas per NLP topic. Only 200 of 4,000 (5%) were non-duplicates at cosine > 0.8 on all-MiniLM-L6-v2; the share of new ideas per batch keeps falling and the cumulative unique count plateaus. The authors call this a bottleneck on inference-time scaling. Full text read. — [Si et al. 2024](https://arxiv.org/html/2409.04109v1)
- Same study, per-idea quality: 49 ideas per condition, 79 expert reviewers, 298 reviews. Novelty 5.64 (AI) vs 4.84 (human), p < 0.01; feasibility 6.34 vs 6.61, not significant. — [Si et al. 2024](https://arxiv.org/html/2409.04109v1)
- [Strong] (executed) Follow-up: 43 experts each spent 100+ hours executing a randomly assigned human or LLM idea. Scores of LLM ideas fell significantly more than human ideas after execution on novelty, excitement, effectiveness and overall (p < 0.05), erasing the ideation-stage advantage; on many metrics human ideas then ranked higher. Abstract read; exact scores not retrieved. — [Si, Hashimoto & Yang 2025](https://arxiv.org/abs/2506.20803)

**Saturation rate**
- Meincke et al.: estimated idea-space size about 3,700 for the base prompt with 13.8% of ideas repetitive; about 4,700 for chain-of-thought with 11.7% repetitive (duplicate = cosine >= 0.8, extrapolated with the Kornish & Ulrich method). The chain-of-thought advantage is largest between 100 and 500 ideas in one session and is gone by about 750 to 800. — [Meincke et al. 2024](https://arxiv.org/pdf/2402.01727)
- Si et al.: 95% duplicates within 4,000 samples on one research topic. — [Si et al. 2024](https://arxiv.org/html/2409.04109v1)

**Mode collapse within and across models**
- [Strong] "Artificial Hivemind" (NeurIPS 2025 oral, Datasets & Benchmarks): 70+ models, 26K open-ended real user queries, 50 responses per query per model on a 100-query subset. At top-p 0.9 and temperature 1.0, average pairwise similarity exceeded 0.8 in 79% of cases. With min-p sampling at temperature 2.0, 81% of pairs still exceeded 0.7 and 61.2% exceeded 0.8. Full text read (first 100K characters). — [Jiang et al. 2025](https://arxiv.org/html/2510.22954)
- Inter-model: average pairwise similarity between *different* models' responses ranged from 0.71 to 0.82 (DeepSeek-V3 vs qwen-max 0.82; DeepSeek-V3 vs gpt-4o 0.81). — [Jiang et al. 2025](https://arxiv.org/html/2510.22954)
- [Moderate] Wenger & Kenett (preprint Jan 2025; PNAS Nexus March 2026 as "Large language models are homogeneously creative"): on standard creativity tests, responses from many LLMs across developers were significantly more similar to each other than human responses were. Snippet only; numbers not retrieved. — [Wenger & Kenett](https://arxiv.org/abs/2501.19361v1)
- [Weak-Moderate] (research) Chen et al. (ACL Findings 2026), 10,000+ research proposals over 20 topics: stronger, more aligned models show compressed semantic diversity without a matching quality gain ("compute efficiency paradox"). Quality was LLM-judged. Full text read. — [Chen et al. 2026](https://arxiv.org/pdf/2604.18005)
- Proposed cause: typicality bias in preference data used for post-training. In a Tulu-70B ablation, direct-prompt diversity fell from 20.8% after SFT to 10.8% after DPO. — [Zhang et al., Verbalized Sampling](https://arxiv.org/html/2510.01171v2)

### Inferences
- Running N copies of one model on one prompt buys far fewer than N ideas. On a narrow research topic the marginal copy is mostly a duplicate after the first few dozen samples.
- Swapping in a different vendor's model is not a reliable diversity source by itself: inter-model similarity (0.71 to 0.82) is close to intra-model similarity.
- The Si and Meincke saturation numbers differ by an order of magnitude. Likely reasons are task breadth (one research topic vs an open product space) and different embeddings; a cosine threshold of 0.8 does not mean the same thing across embedding models. Treat any single "unique fraction" as task-specific.
- The executed-ideas result means paper-stage novelty ratings overstate LLM ideas. A pool's value should be judged after cheap execution, not on the pitch.

### Gaps
- Anderson, Shah & Kreminski, "Homogenization effects of LLMs on creative ideation" (2024): not retrieved in this session, so no numbers are given.
- No saturation curve was found for 2025-2026 frontier models on research topics; Si et al. used Claude 3.5 Sonnet (mid-2024).
- The Hivemind paper's quantitative effect of paraphrasing prompts was in an appendix I did not read.

## 2. Interventions: which ones measurably raise diversity or creativity, and at what quality cost?

### Takeaway
Structural changes to what each agent is asked beat changes to sampling: list-then-diversify chain-of-thought, distribution-level prompting (Verbalized Sampling), distinct cognitive lenses, and literature-driven planning show the largest measured gains. Temperature, personas and "be novel" instructions show small or null effects.

### Cited Findings

**Temperature and sampling: small effect**
- [Strong] Mode collapse persists at temperature 1.0 and at min-p with temperature 2.0 (figures in section 1). The authors do not treat temperature as a fix because high values degrade coherence. — [Jiang et al. 2025](https://arxiv.org/html/2510.22954)
- [Moderate] (executed) On MLE-bench Lite, varying temperature around 0.6 with other diversity mechanisms removed did not change medal rate; only Elo improved. — [Audran-Reiss et al. 2025](https://arxiv.org/html/2511.15593v2)
- [Weak] (research) Multi-agent proposal diversity findings were robust across temperature 0.3, 0.7, 1.0. — [Chen et al. 2026](https://arxiv.org/pdf/2604.18005)
- Temperature combines usefully with Verbalized Sampling (range 0.4 to 1.4 improved the diversity-quality frontier); no separate number reported. — [Zhang et al.](https://arxiv.org/html/2510.01171v2)

**Persona and wording prompts: small effect**
- [Strong for GPT-4-era] (short) Cosine similarity vs base 0.377: "Steve Jobs" 0.368; "creative entrepreneur" 0.348; "think bold" 0.371; tipping 0.374; threat 0.375; "say please" 0.383; HBR brainstorming article in prompt 0.387; Stanford design-thinking article 0.392; plain "entrepreneur" 0.406. So personas move similarity by about 0.01 to 0.03, and some make it worse. — [Meincke et al. 2024](https://arxiv.org/pdf/2402.01727)
- [Moderate] (short) In 71 pre-registered multi-agent conditions rated by five human judges, persona assignment gave no significant overall creativity difference and shifted output toward usefulness and away from novelty. — [arXiv 2605.17885](https://arxiv.org/html/2605.17885)
- [Weak] (research) Distinct expert personas in one model produced the *lowest* proposal diversity (Vendi 4.65 "interdisciplinary" vs 8.08 for flat junior personas); the authors call it a sycophancy trap. — [Chen et al. 2026](https://arxiv.org/pdf/2604.18005)
- [Weak] (research) Contrary result: a factorial study reports that broader persona heterogeneity, more agents and deeper dialogue each increase idea diversity, judged by a single GPT-4 judge. Snippet only. — [Ueda et al. 2025](https://arxiv.org/pdf/2507.08350)

**Chain-of-thought brainstorming (list, then diversify, then elaborate)**
- [Strong for GPT-4-era] (short) Cosine similarity 0.255 (gpt4-1106-preview) vs base 0.377 and humans 0.243, the best of 35 strategies. Estimated unique ideas rose from about 3,700 to about 4,700. About 15% of runs skipped the diversify step and were dropped. — [Meincke et al. 2024](https://arxiv.org/pdf/2402.01727)

**Verbalized Sampling and list prompting (2025)**
- [Moderate-Strong] (short) Verbalized Sampling (ICML 2026) asks for k candidates with stated probabilities. Diversity 1.6 to 2.1x over direct prompting in creative writing. Human-rated diversity on a 1-4 scale: poems 1.90 to 2.39, stories 2.74 to 3.06, jokes 1.83 to 3.01 (30 annotators). Tested on GPT-4.1, Gemini 2.5, Claude 3.7/4 Sonnet, o3, DeepSeek-R1, Llama 3.1 70B, Qwen3. Larger models gain 1.5 to 2x more. Full text read. — [Zhang et al.](https://arxiv.org/html/2510.01171v2)
- Plain list prompting ("Sequence") is less diverse than VS and lowers quality in smaller models. VS-CoT and VS-Multi improve quality on larger models. Quality degrades if k per call is too large. — [Zhang et al.](https://arxiv.org/html/2510.01171v2)
- Downstream check: synthetic math data generated with VS-Multi gave 37.5 average accuracy vs 30.6 for direct prompting and 34.3 for Sequence. — [Zhang et al.](https://arxiv.org/html/2510.01171v2)
- I found no independent replication of VS on research ideation.

**Distinct perspectives or constraints per agent**
- [Moderate] (short) Creative-MAD (2026 preprint): one persistent cognitive mode per agent (analytical, emotional, critical, analogical, practical) plus showing each agent only its 2 most semantically distant peers. Semantic diversity +26.2% and lexical +24.0% over homogeneous debate on Qwen3-8B (+23.3% / +24.0% on Gemma-3-12B), with quality within 1.2% of the best method. Each component alone helped. Small models; LLM judge with 81% human agreement. Full text read. — [arXiv 2609.00683](https://arxiv.org/html/2609.00683)
- [Moderate] (executed) Prompt-level mechanisms in AIRA agents: sibling memory (new drafts see descriptions of sibling solutions), staged complexity (minimal, moderate, advanced), and an explicit instruction to vary solution aspects. Removing the last two cut medal rate by 6.9 points (Greedy) and 8.4 points (MCTS) on 22 MLE-bench Lite tasks x 10 seeds, DeepSeek R1. — [Audran-Reiss et al. 2025](https://arxiv.org/html/2511.15593v2)

**Denial prompting / avoid-lists**
- [Moderate] (executed, code) Denial Prompting (NAACL 2025) iteratively bans a technique used in the previous solution (for example for-loops), on 199 recent Codeforces problems with 30 human solutions each. NeoGauge scores correctness plus constraint-following (convergent) and novelty vs human solutions (divergent). Abstract read; model-level numbers not retrieved. — [Lu et al.](https://arxiv.org/html/2407.09007v2)
- [Weak-Moderate] (executed) Novelty rejection sampling in ShinkaEvolve (embedding similarity, then an LLM novelty judge) outperformed threshold-only rejection, which outperformed no rejection; ablation on circle packing only. Snippet only. — [ShinkaEvolve](https://arxiv.org/pdf/2509.19349)

**Seeding with examples, literature, or prior ideas**
- [Strong for GPT-4-era] (short) Seeding with good examples *reduces* diversity: seven successful prior ideas in the prompt gave 0.428 vs 0.415 unseeded; "previous top ideas" 0.403 vs base 0.377; telling the model the pool's cosine similarity gave 0.432, the worst of 35. — [Meincke et al. 2024](https://arxiv.org/pdf/2402.01727)
- [Moderate] (research) Nova: iterative planning of literature searches across fields to enrich the current idea set. 3.4x more unique novel ideas than without planning (preprint); 2.5x more top-rated ideas on 170 seed papers in a Swiss tournament (ACL Findings 2025). Snippet only. — [Nova preprint](https://arxiv.org/abs/2410.14255v2); [ACL Findings version](https://aclanthology.org/2025.findings-acl.1099)

**Model diversity**
- [Moderate] (research) Mixed-model flat team (DeepSeek-V3 + GPT-4o + Claude Sonnet 4) reached mean Vendi 3.402 +/- 0.332 over 20 topics, significantly above every single-model configuration (deltas +0.65 to +1.74) and above GPT-5.1 alone (+0.534, p < 0.0001). Heterogeneity helped authority-weighted structures (+34%, +15%) and not flat ones (-4%; 5 topics only). Full text read. — [Chen et al. 2026](https://arxiv.org/pdf/2604.18005)
- [Moderate] On accuracy tasks, mixing models often hurts: Self-MoA (one top model sampled repeatedly) beat mixed Mixture-of-Agents by 6.6% on AlpacaEval 2.0 and 3.8% on average across MMLU, CRUX, MATH, because mixing lowers average proposer quality. Snippet only. — [Li et al., Self-MoA](https://arxiv.org/abs/2502.00674)
- [Moderate] M3MAD-Bench: heterogeneous debate teams mostly fall between the worst and best homogeneous configurations. Snippet only. — [M3MAD-Bench](https://arxiv.org/pdf/2601.02854)

**Combining pools from different prompts**
- Between-pool overlap across different prompting strategies is small (first 50 ideas of each), so running several strategies and pooling is recommended. — [Meincke et al. 2024](https://arxiv.org/pdf/2402.01727)
- But "hybrid brainstorming" (40 sessions x 30 ideas, groups of 4 select the best 10) gave 0.393, worse than the base 0.377: LLM selection of "best" re-concentrates the pool. — [Meincke et al. 2024](https://arxiv.org/pdf/2402.01727)

### Inferences
- For a system that assigns directions per agent, the assignment itself is the main diversity lever. Evidence ranks: different task framing or constraint per agent > different knowledge per agent > different model > persona label > temperature.
- Model mixing has opposite signs on the two objectives: it raises pool diversity in ideation and tends to lower mean quality on tasks with a right answer. Use it for the divergent step, not for aggregation.
- Showing an agent strong prior ideas as examples narrows its output. If prior work is shown, it should be framed as territory to avoid, not as exemplars. The evidence for avoid-lists is positive but thin.
- Asking one call for a diverse set (list-then-diversify, or VS) is cheaper than many independent calls and gives more distinct items, because the model can see and avoid its own earlier items.

### Gaps
- No controlled comparison isolates "different literature per agent" from "different prompt per agent" on research tasks.
- Analogical or cross-domain prompting and random-stimulus seeding: no 2024-2026 controlled study with effect sizes was retrieved.
- Denial Prompting numerical results were not retrieved.
- Meincke et al. used GPT-4 (2023-24). Chen et al. suggest newer models are more compressed, so persona and wording effects may be even smaller now, but this is not directly tested.

## 3. Group process: independent generation vs discussion, debate, and human brainstorming protocols

### Takeaway
On questions with right answers, debate among same-model agents adds little or nothing over majority voting of independent answers and can lower accuracy through conformity. On open-ended tasks, discussion raises the rated quality or novelty of the single final idea but lowers diversity across runs; independent "blind-writing" first (nominal group technique) and sparse or partitioned communication preserve diversity.

### Cited Findings

**Debate vs voting on accuracy tasks**
- [Moderate-Strong] "Debate or Vote" (2025): seven benchmarks, Qwen2.5-7B and Llama3.1-8B. Average accuracy for Qwen: single 0.7205, majority vote 0.7691, best debate variant 0.7377. For Llama: 0.6203, 0.7242, 0.6990. Centralised debate was worst (0.6551). On Qwen2.5-32B, voting and debate were equal (GSM8K 0.9433 vs 0.9400). Theory: debate among homogeneous agents is a martingale over beliefs, so it does not improve expected correctness; per-agent accuracy across rounds was flat. Small open models. Full text read. — [Choi, Zhu & Li 2025](https://arxiv.org/html/2508.17536v2)
- Same paper: biasing debate toward keeping majority-consistent answers gained 2 to 5 points over vanilla debate; an oracle that locks in correct answers reached 0.8236 vs 0.7332. Persona-heterogeneous debate on GSM8K ranged 0.7433 to 0.8900 vs voting 0.9367. — [Choi, Zhu & Li 2025](https://arxiv.org/html/2508.17536v2)
- [Moderate] "Talk Isn't Always Cheap": debate can end worse than a single agent and worse than voting, particularly with heterogeneous agents, as correct agents are talked into wrong answers. Snippet only. — [Wynn, Satija & Hadfield 2025](https://arxiv.org/html/2509.05396v2)
- [Weak] A 2026 preprint reports unguided debate among three open-weight models lowered accuracy below baselines while inflating team consensus to 90.1%. Snippet only. — [arXiv 2605.00914](https://arxiv.org/html/2605.00914)
- [Moderate] When debate helps: gains correlate with diversity of *initial answers*, and are larger on harder datasets. Snippet only. — [arXiv 2601.19921](https://arxiv.org/html/2601.19921v2)
- [Weak] Hegazy 2024 reports that diverse models and strategies in debate strengthen reasoning. Snippet only; older models. — [Hegazy 2024](https://arxiv.org/abs/2410.12853v1)
- Background: the original multi-agent debate paper is Du et al. 2023; not re-read here. — [Du et al. 2023](https://arxiv.org/abs/2305.14325)

**Conformity**
- [Strong] BenchForm (ICLR 2025 oral), 11 models, reasoning tasks from BIG-Bench Hard. Average conformity rate to a wrong majority: 23.5% (wrong guidance), 31.3% (after trust was built), 47.2% (after doubt was sown). GPT-4o: 24.4%, 37.9%, 26.6%. Llama3.1-8B reached 91.2% under doubt. Full text read. — [Weng, Chen & Wang 2025](https://arxiv.org/html/2501.13381v2)
- Majority size matters more than rounds: Llama3-70B doubt-conformity fell from 69.9% to 32.6% when the majority shrank from 6 to 3, but only to 62.7% when rounds fell from 5 to 1. Larger models were more independent (Qwen2 independence 19.6% at 7B, 57.6% at 72B). — [Weng, Chen & Wang 2025](https://arxiv.org/html/2501.13381v2)
- Mitigations: an "empowered" persona raised independence from 28.6% to 40.0% (Llama3-70B); a reflection/double-check step raised it to 68.5% and halved conformity, but for Qwen2-72B reflection *raised* trust-conformity from 30.5% to 45.0%. — [Weng, Chen & Wang 2025](https://arxiv.org/html/2501.13381v2)
- [Weak] Free-MAD proposes consensus-free debate with an explicit anti-conformity mechanism. Snippet only. — [Free-MAD](https://arxiv.org/html/2509.11035v1)

**Discussion on open-ended ideation**
- [Moderate] (short) Creative-MAD study, 15 runs per query on four benchmarks (LiveIdeaBench, essays, MacGyver, creative writing): all debate variants beat single agent *and* no-debate voting on judged quality, but homogeneous debate had the lowest across-run semantic diversity, below the single agent. Voting without debate kept diversity equal to direct generation, so the loss comes from interaction, not aggregation. Persona-heterogeneous debate recovered part of it. Diversity fell monotonically as each agent saw more peers; quality peaked at 2 peers. — [arXiv 2609.00683](https://arxiv.org/html/2609.00683)
- [Moderate] (short) 4,541 multi-agent ideas vs 341 ideas from 114 human teams on six problems, five blind human judges: LLM teams higher on creativity (d = 1.50), driven by novelty (d = 1.29), usefulness equal (d = 0.08). For GPT-4.1, iterative refinement raised creativity from 0.212 (no discussion) to 0.308; o3-high was largely insensitive to discussion structure. Six agents were no better than three. Structures that raised novelty tended to lower usefulness. Caveats: humans had 12 minutes; all ideas were paraphrased by GPT-4.1 before rating; Microsoft-affiliated authors. This measures per-idea creativity, not pool diversity. — [arXiv 2605.17885](https://arxiv.org/html/2605.17885)
- [Weak] (research) "Beyond Brainstorming" reports structured multi-agent discussion beats solitary ideation on novelty and specificity. Snippet only. — [arXiv 2508.04575](https://arxiv.org/pdf/2508.04575v1)
- [Weak-Moderate] (research) Chen et al., 50 sessions x 20 topics, DeepSeek-V3 with replication on GPT-5.1 and o1-mini: a designated leader collapses diversity; flat junior groups maximise it (Vendi 8.08) at a quality cost of about 0.6 on a 10-point LLM-judged scale (7.88 vs 8.50). Diversity per agent (Vendi/N) fell from 1.03 at N=3 to 0.47 at N=7. — [Chen et al. 2026](https://arxiv.org/pdf/2604.18005)

**Human brainstorming protocols adapted to LLMs**
- [Weak-Moderate] (research) Nominal Group Technique (blind independent writing before discussion) started with significantly higher semantic diversity than standard discussion. Randomised subgroups sustained the most constructive conflict late in the discussion and produced a mid-discussion diversity rebound. Topology ranking replicated on GPT-5.1. For o1-mini, enforcing subgroups reduced diversity. — [Chen et al. 2026](https://arxiv.org/pdf/2604.18005)
- [Weak] A persona-plus-devil's-advocate white paper reports higher LLM-judged diversity than a single-agent baseline (3.14 on a 1-10 scale). Snippet only. — [Doudkin 2025](https://arxiv.org/html/2510.15568v1)

**Background: human group creativity (pre-2024)**
- Mullen, Johnson & Salas 1991 meta-analysis (20 studies): nominal groups produce more ideas and more good ideas than interacting groups, effect about r = .56 to .57, widening with group size. Secondary summary; the original was not read. — [summary](https://note.com/workevidence/n/n54d3a9610f60?hl=en); [original PDF](https://dynamic.decorrespondent.nl/downloads/michiel-de-hoog/Mullen-1991-Productivity-Loss-in-Brainstorming-Groups.pdf)
- Diehl & Stroebe (1987, 1991) identified production blocking (waiting for a turn) as the main cause; simultaneous electronic brainstorming largely removes it. Secondary sources. — [Production blocking](https://en.wikipedia.org/wiki/Production_blocking)

### Inferences
- LLM analogues of the human process losses: anchoring and conformity are well evidenced and probably stronger than in humans. Production blocking has no direct analogue for parallel agents, but sequential turn-taking in a shared transcript recreates it as anchoring on the first speaker. Evaluation apprehension maps loosely onto deference to authority personas and sycophancy. Social loafing maps onto the falling per-agent contribution as N grows, though in LLMs the cause is redundancy, not reduced effort.
- The human rule transfers: generate independently, combine afterwards. Independent agents plus voting or pooling keep diversity; discussion spends diversity to buy polish.
- If agents must interact, use it late and narrowly: critique or refine one idea, show each agent few and dissimilar peers, avoid a leader role in the generation phase, and keep any majority small.
- Three agents capture most of the per-agent diversity; beyond that, returns fall unless agents differ in model or assignment.

### Gaps
- "Silent agreement" as a named phenomenon: I did not retrieve a source in this session. I recall a 2025 clinical multi-agent paper using the term with a "catfish agent" dissenter, but could not verify it.
- No controlled LLM studies were found for brainwriting, Delphi, or Six Thinking Hats with diversity outcomes.
- The direct nominal-vs-interactive comparison in arXiv 2605.17885 sits in an appendix I did not read; a search summary says nominal generation scored lower on novelty, which I could not confirm.
- Almost all debate-vs-vote evidence is from 7B to 32B open models; whether frontier models conform less in debate is only indirectly supported by BenchForm's size trend.
- No study measured discussion effects on *executed* research outcomes.

## 4. Selection after divergence: picking from a diverse pool without regressing to the conventional

### Takeaway
LLM judges are not reliable selectors of research ideas: their agreement with experts is below expert-expert agreement, they over-rate the novelty of model-generated ideas, and LLM "pick the best" steps measurably re-concentrate pools. The best-supported practice is to score novelty and feasibility separately, keep humans or cheap execution in the loop, and select for set diversity explicitly.

### Cited Findings
- [Strong] (research) Agreement with human reviewers on idea ranking: human-human 56.1%; Claude 3.5 pairwise 53.3%; GPT-4o direct 50.0%; GPT-4o pairwise 45.0%; "AI Scientist" reviewer 43.3%. The same Claude ranker reached 71.4% on predicting ICLR 2024 acceptance of full papers, so paper-level skill did not transfer to idea-level judging. — [Si et al. 2024](https://arxiv.org/html/2409.04109v1)
- Human reranking of AI ideas beat the AI ranker: overall score 5.34 (AI ideas, human rerank) vs 4.85 (AI rank) vs 4.68 (human ideas). — [Si et al. 2024](https://arxiv.org/html/2409.04109v1)
- [Moderate] (research) "Novelty mirage" (2026): LLM judges consistently rate model-generated research questions as highly novel, more so in comparative judging; domain experts prefer the author-written reference questions. LLM judges miss that generated questions are narrow or source-bound unless tested for it. Abstract read; no numbers retrieved. — [Sinhahajari, Majumder & Poria 2026](https://arxiv.org/abs/2606.12071)
- [Weak] A 2026 preprint titled "Old Ideas, Novel Problems: The Instability of LLM-Based Novelty Evaluation" uses order-swapped pairwise judging with three calls per order. Snippet only. — [arXiv 2610.02022](https://arxiv.org/pdf/2610.02022)
- [Strong] LM judges and reward models are less calibrated to human ratings on responses of similar quality and where human preferences are idiosyncratic (31,250 human annotations, 25 per item). — [Jiang et al. 2025](https://arxiv.org/html/2510.22954)
- [Strong] (executed) Pitch-stage scores do not predict post-execution scores for LLM ideas (section 1). — [Si, Hashimoto & Yang 2025](https://arxiv.org/abs/2506.20803)
- [Strong for GPT-4-era] LLM group selection of the "best 10 of 120" produced a less diverse pool than no selection (0.393 vs 0.377). — [Meincke et al. 2024](https://arxiv.org/pdf/2402.01727)
- Authors of the Creative-MAD study state that LLM judges may favour conventionally well-formed outputs over creative ones, and that diversity gains sometimes cost relevance or constraint satisfaction. — [arXiv 2609.00683](https://arxiv.org/html/2609.00683)
- [Moderate] Novelty-usefulness trade-off under human rating: discussion structures that raised novelty tended to lower usefulness; persona assignment shifted toward usefulness. — [arXiv 2605.17885](https://arxiv.org/html/2605.17885)
- [Moderate] Elo tournaments: Google's AI co-scientist ranks hypotheses by pairwise Elo and validated it by showing higher Elo correlates with correct answers on GPQA diamond. That validates Elo for correctness, not for novelty or impact; the paper calls its evaluation preliminary and expert ratings subjective. Snippet only. — [Gottweis et al. 2025](https://arxiv.org/pdf/2502.18864v1)

### Inferences
- Two opposite judge failures are both documented: over-rating the novelty of fluent LLM ideas, and preferring well-formed conventional outputs. Both mean a single scalar "best idea" score from an LLM will be unreliable; neither supports a blanket claim that LLM judges are biased *against* novelty.
- Selection is where diversity is most easily lost. Select a *set* (for example top-k under a diversity constraint, or best per direction) instead of a global top-k.
- Because execution changes rankings, cheap empirical probes are a better filter than more elaborate judging.
- Separate rubrics for novelty, feasibility and expected payoff let a human or policy choose the trade-off; a combined score hides it.

### Gaps
- No study was found that directly measures an LLM-judge bias against novel ideas in tournament selection with ground-truth outcomes.
- No head-to-head of rubric designs (absolute vs pairwise vs Elo) for research ideas with executed outcomes; Si et al. found pairwise no better than direct scoring for GPT-4o and slightly better for Claude.
- Numbers for the "novelty mirage" study were not retrieved.

## 5. Sharing negative results: does a record of failed attempts help exploration or anchor agents?

### Takeaway
Direct evidence is thin and mixed. Short structured records of what siblings tried, used as things to differ from, are associated with better exploration; raw accumulating failure logs in context are reported to bias agents toward the same flawed lines.

### Cited Findings
- [Weak-Moderate] (executed) PACEvolve (2026) names "context pollution" as a failure mode of long-horizon LLM evolutionary search: failed attempts accumulate in history and bias later candidates toward flawed hypotheses. Its fix: a capped idea pool, summarise hypotheses at the cap, discard the least promising, and move pruned failures to a separate permanent memory so they are not re-explored. Ablation on symbolic regression (10 runs, 1,000 iterations, Gemini 2.5 Pro) is qualitative: context management raised mean and best runs but left the worst runs stuck. — [PACEvolve](https://arxiv.org/html/2601.10657v1)
- [Weak] BenchTrace (2026) reports self-evolving agents forget early lessons as noisy episodes accumulate, and "negative transfer" where applying a past failure lesson scored below a non-evolving baseline. Snippet only. — [BenchTrace](https://arxiv.org/pdf/2605.29225)
- [Weak] A 2026 preprint finds self-evolving agents can repair failures but struggle to generalise from them. Snippet only (title-level). — [arXiv 2610.22984](https://arxiv.org/pdf/2610.22984)
- [Moderate] (executed) Sibling memory, where a new draft sees descriptions of sibling solutions, is one of three diversity mechanisms in the higher-performing AIRA baseline. It was *not* ablated alone: the low-diversity arm kept sibling memory but asked for similar ideas, and diversity fell, so the instruction attached to the record matters. — [Audran-Reiss et al. 2025](https://arxiv.org/html/2511.15593v2)
- Same study: low-diversity agents repeatedly retried one failing approach (T5 timing out) on two tasks, accounting for about half the medal-rate loss. Baseline agents hit the same failure but succeeded with other approaches. — [Audran-Reiss et al. 2025](https://arxiv.org/html/2511.15593v2)
- [Strong for GPT-4-era] (short) Showing prior *successful* ideas anchors: seeded 0.428 vs 0.415; previous top ideas 0.403 vs 0.377. — [Meincke et al. 2024](https://arxiv.org/pdf/2402.01727)
- [Strong] (short) Human writers shown AI ideas produced stories about 5% closer to those ideas. — [Doshi & Hauser 2024](https://pmc.ncbi.nlm.nih.gov/articles/PMC11244532)

### Inferences
- The form of the record probably matters more than its presence. Supported design: a compact, deduplicated list of approaches tried and their outcome, presented with an instruction to differ, kept out of the working context of agents that do not need it.
- Positive exemplars anchor more clearly than negative ones in the available data; there is no clean measurement of anchoring on failures.
- Diversity is also insurance against shared failure: when one approach fails for environmental reasons, a narrow group fails together.

### Gaps
- No controlled experiment was found that varies only "agents see the failure ledger" vs "agents do not" and measures both exploration breadth and final outcome.
- No evidence on how the level of detail in a failure record (one line vs full trace) changes anchoring.
- No evidence on whether negative results cause over-avoidance of directions that failed for incidental reasons.

## 6. Measurement: how diversity and creativity are measured, and known weaknesses

### Takeaway
The literature relies on embedding-distance metrics (mean pairwise cosine, Vendi score, unique count at a 0.8 threshold), short psychometric tests, and human or LLM ratings. Embedding metrics agree with human diversity judgments about 80 to 88% of the time but ignore quality and prior art; semantic-distance tests are weakly validated for LLMs; the only measure tied to value is executed outcome.

### Cited Findings
- Mean pairwise cosine similarity and unique-idea count at cosine >= 0.8, with idea-space size extrapolated from the unique/total ratio. Stated weaknesses: no reference to ideas already existing in the world; unclear link to human similarity judgments; sensitive to language, style and length; diversity can be bought by sacrificing quality. — [Meincke et al. 2024](https://arxiv.org/pdf/2402.01727)
- Duplicate detection at 0.8 on all-MiniLM-L6-v2. — [Si et al. 2024](https://arxiv.org/html/2409.04109v1)
- Vendi score (effective number of semantic modes) matched expert pairwise diversity judgments in 87% of cases; mean-centroid and pairwise-distance metrics 82% and 81% (five PhD annotators). — [Chen et al. 2026](https://arxiv.org/pdf/2604.18005)
- Vendi matched human set-diversity preference in 88% of 40 queries. — [arXiv 2609.00683](https://arxiv.org/html/2609.00683)
- Note: Chen et al. report Vendi near 8 in one figure and near 3.4 in per-topic tables; Vendi scales with pool size and pooling level, so values are comparable only within one setup. — [Chen et al. 2026](https://arxiv.org/pdf/2604.18005)
- Divergent Association Task: a 2026 paper reports two non-creative baselines outscore state-of-the-art models, because DAT rewards distance without appropriateness; it proposes a conditional variant. Snippet only. — [arXiv 2601.20546](https://arxiv.org/pdf/2601.20546)
- A 2026 paper questions whether semantic-distance tests predict LLM creativity in writing, divergent thinking or scientific ideation. Snippet only. — [NeurIPS 2026 poster](https://neurips.cc/virtual/2026/poster/152073)
- Expert ratings are noisy: reviewer consistency on research ideas was 56.1%, vs 66.0% for NeurIPS 2021 and 71.9% for ICLR 2024 paper reviews. — [Si et al. 2024](https://arxiv.org/html/2409.04109v1)
- Creativity as novelty x usefulness, rated blind by trained judges, normalised per task. — [arXiv 2605.17885](https://arxiv.org/html/2605.17885)
- Task-specific structural diversity: Shannon entropy over model architectures planned in the first five drafts; narrow by the authors' admission (ignores features, preprocessing, validation). — [Audran-Reiss et al. 2025](https://arxiv.org/html/2511.15593v2)
- Downstream measures: medal rate, valid-submission rate, Elo on MLE-bench; post-execution expert review. — [Audran-Reiss et al. 2025](https://arxiv.org/html/2511.15593v2); [Si, Hashimoto & Yang 2025](https://arxiv.org/abs/2506.20803)

### Inferences
- For an operating system, measure diversity on a structured attribute of the plan (method family, data source, assumption attacked), not on prose embeddings: it is cheaper, interpretable, and was the measure that predicted executed performance.
- Report diversity together with a quality floor; a diversity number alone rewards noise.
- Across-run diversity and within-run diversity are different quantities, and discussion affects them in opposite directions; state which is measured.

### Gaps
- No study validates any diversity metric against long-run research payoff.
- Torrance and AUT scoring validity for LLM outputs was not examined in the sources read.

## 7. Long-horizon and multi-round settings: does diversity decay over rounds with a shared ledger, and what counters it?

### Takeaway
Evidence specific to multi-round shared-memory research agents is sparse. What exists says that initial ideation diversity causally affects executed performance, that within a discussion drift slows and groups lock onto a region, and that evolutionary systems counter collapse with isolation (islands), novelty filters, archives keyed on diversity, and backtracking to earlier states.

### Cited Findings
- [Moderate-Strong] (executed) Ideation diversity and performance: about 11,000 trajectories, six backbones (o3, gpt-oss 20B/120B, Llama Maverick, Devstral, CWM), three scaffolds, 75 MLE-bench tasks. Stronger backbones used more distinct architectures in their first five ideas (3.5 vs 2.8). AIDE put GBDT or CNN in about 70% of initial drafts. Controlled ablation: low-diversity agents used two or fewer architectures on about 70% of tasks vs 40% for baseline; medal rate fell 6.9 and 8.4 points; valid-submission rate fell from 98% to 92% and 90%. Caveats: prompt edits may have side effects; one benchmark; diversity measured only on architectures. — [Audran-Reiss et al. 2025](https://arxiv.org/html/2511.15593v2)
- [Weak-Moderate] (research) Within a multi-round discussion, semantic drift velocity decreases over rounds while the wider pool contracts; protocols that reward fast agreement collapse early onto local optima. — [Chen et al. 2026](https://arxiv.org/pdf/2604.18005)
- [Strong] More rounds raise conformity modestly; majority size raises it more (section 3 figures). — [Weng, Chen & Wang 2025](https://arxiv.org/html/2501.13381v2)
- [Weak-Moderate] (executed) PACEvolve: momentum-based backtracking (reset to an earlier state when smoothed progress stalls) eliminated the low-performing runs at a slight cost to the best runs; adaptive crossover between islands then improved mean and 75th percentile. Qualitative ablation on one task. — [PACEvolve](https://arxiv.org/html/2601.10657v1)
- [Weak-Moderate] (executed) ShinkaEvolve: islands with occasional migration, plus novelty rejection sampling; novelty judge > threshold > none on circle packing. Snippet only. — [ShinkaEvolve](https://arxiv.org/pdf/2509.19349)
- [Weak] Critique: pairwise novelty rejection lets candidates pass local checks while the influential frontier stays concentrated; the proposed diversity-aware variant did not consistently hold a higher Vendi score than ShinkaEvolve. Snippet only. — [VendiEvolve, ICML 2026 workshop](https://genaicreativity.org/icml2026/files/40/40_paper.pdf)
- [Weak] MadEvolve reports a MAP-Elites grid plus islands prevented collapse to a single lineage; authors' observation, not an ablation. Snippet only. — [MadEvolve](https://iopscience.iop.org/article/10.1088/2632-2153/ae7e3b/meta)
- [Weak] Iterated-generation analogue: across model generations trained on prior outputs, cross-seed divergence fell from 0.042 to 0.019 by generation 10, i.e. convergence to a common distribution. This is training, not agent memory. Snippet only. — [arXiv 2605.23054](https://arxiv.org/html/2605.23054)
- [Weak] In LLM transmission chains of stories, agents instructed to be creative generate more variation. Snippet only. — [Perez et al. 2024](https://arxiv.org/pdf/2403.08882)

### Inferences
- The first round's spread is the scarce resource: later rounds refine more than they widen, and the one causal study ties early spread to final results.
- Countermeasures with at least some empirical support, in rough order: isolation between lines of work with rare migration; an explicit novelty gate against what already exists in the ledger; an archive that keeps the best item per niche instead of the global best; stall-triggered resets to an earlier state. Protected "wild card" slots and exploration quotas are consistent with these but were not tested as such in any source found.
- A shared ledger read by every agent every round is the dense-communication topology that the multi-agent studies associate with premature convergence. Partitioned or summarised access is the tested alternative.

### Gaps
- No study was found that tracks idea diversity across rounds for LLM research agents sharing a ledger or memory, with and without resets or exploration quotas.
- No controlled ablation isolates the island model's contribution in AlphaEvolve or ShinkaEvolve.
- No evidence on the right migration rate or ledger-visibility level for research-style tasks, as opposed to program optimisation with a numeric fitness.
