# Architectures of multi-agent "AI scientist" and open-ended research systems, and what is credited with producing novel results (as of 2026-11-27)

Reading notes for the report writer:
- Research date 2026-11-27. Several sources are from after mid-2026 and were read only through arXiv HTML pages or search summaries; where a number came from a search summary and not from the page itself, the bullet says so.
- "Vendor claim" means the figure comes from the system's own authors or company and I found no independent check.
- Most arXiv HTML pages were long and only the first ~100,000 characters were read, so supplement-only numbers (per-bucket Elo values, some ablations) are listed under Gaps.

## 1. Google's AI co-scientist (2025) and its 2026 updates: agents, supervisor, task queue, Elo vs quality, test-time compute, which agents matter, independent critiques

### Takeaway
Co-scientist is a generate, debate, evolve loop run by a supervisor over an asynchronous worker queue, with an Elo tournament as its only internal quality signal; the authors show Elo rises with compute and tracks correctness on GPQA, but they state the Elo is a self-evaluation with no independent ground truth, and the expert study is small (11 goals). The strongest evidence is a handful of wet-lab confirmations; I found no independent replication of the system itself.

### Cited Findings

Architecture
- The system is built on Gemini 2.0 and has six specialised agents (Generation, Reflection, Ranking, Evolution, Proximity, Meta-review) plus a Supervisor. The Supervisor parses the research goal into a research plan configuration, creates a task queue, assigns agents to worker processes and allocates resources. — [Google Research blog, Feb 2025](https://research.google/blog/accelerating-scientific-breakthroughs-with-an-ai-co-scientist/); [arXiv 2502.18864 v2 mirrored on PMC](https://pmc.ncbi.nlm.nih.gov/articles/PMC13345588/)
- Agents run as asynchronous workers. A persistent context memory stores agent and system state, which lets a run restart after a failure. The Supervisor periodically computes summary statistics of the run. — [PMC mirror of arXiv v2](https://pmc.ncbi.nlm.nih.gov/articles/PMC13345588/)
- Generation agent: literature search, simulated scientific debates (self-critique and self-play), identification of testable assumptions, expansion of the research space. — [PMC mirror](https://pmc.ncbi.nlm.nih.gov/articles/PMC13345588/)
- Reflection agent: several review types. Initial review (no external tools), full review (with web search), deep verification (the hypothesis is broken into assumptions and sub-assumptions that are checked one by one), observation review (does the hypothesis explain existing findings), simulation review (step through the mechanism or experiment to find the failure point), and recurrent/tournament reviews. — [PMC mirror](https://pmc.ncbi.nlm.nih.gov/articles/PMC13345588/)
- Ranking agent: Elo tournament. New hypotheses start at 1200. Top-ranked hypotheses are compared in multi-turn debates; lower-ranked ones get single-turn comparisons. Match selection favours similar hypotheses (from the Proximity graph) and newer or top-ranked ones. — [PMC mirror](https://pmc.ncbi.nlm.nih.gov/articles/PMC13345588/); [arXiv 2502.18864v1](https://arxiv.org/html/2502.18864v1)
- Proximity agent: computes a similarity graph over hypotheses, used for clustering, de-duplication and match selection. The May 2026 DeepMind post describes it as the agent that "clusters hypotheses to keep exploration diverse". — [PMC mirror](https://pmc.ncbi.nlm.nih.gov/articles/PMC13345588/); [DeepMind blog, 19 May 2026](https://deepmind.google/blog/co-scientist-a-multi-agent-ai-partner-to-accelerate-research/)
- Evolution agent: refines top hypotheses by grounding, feasibility improvement, inspiration from other hypotheses, combination, simplification and "out-of-the-box thinking". It creates new hypotheses and does not edit existing ones in place; the new ones must then compete in the tournament. — [PMC mirror](https://pmc.ncbi.nlm.nih.gov/articles/PMC13345588/)
- Meta-review agent: synthesises recurring patterns in reviews and tournament debates into feedback that is appended to the other agents' prompts in later iterations. The paper states this needs no back-propagation, fine-tuning or reinforcement learning. It also writes the final research overview. — [PMC mirror](https://pmc.ncbi.nlm.nih.gov/articles/PMC13345588/)
- The abstract names two main contributions: the multi-agent architecture with an asynchronous task execution framework, and a "tournament evolution process" for self-improving hypothesis generation. — [arXiv 2502.18864 abstract](https://arxiv.org/abs/2502.18864)

Elo versus quality
- On GPQA diamond questions, higher Elo correlates with a higher probability of a correct answer. Taking each question's highest-Elo result gives 78.4% top-1 accuracy. Elo buckets are 50 points wide starting at 1001-1050; per-bucket accuracy appears only in a figure. — [arXiv 2502.18864v1](https://arxiv.org/html/2502.18864v1)
- Google's post states that the Elo "is an auto-evaluation and is not based on an independent ground truth". — [Google Research blog](https://research.google/blog/accelerating-scientific-breakthroughs-with-an-ai-co-scientist/)

Test-time compute scaling
- 203 distinct research goals (results up to 3 Feb 2025) were split into ten time buckets, each 10% of generation time. Both the average Elo of the top 10 hypotheses and the best Elo rose across buckets with no saturation observed. Exact values are only in the figure. — [arXiv 2502.18864v1](https://arxiv.org/html/2502.18864v1); [PMC mirror](https://pmc.ncbi.nlm.nih.gov/articles/PMC13345588/)
- On 15 goals curated by seven biomedical experts, co-scientist ranked above Gemini 2.0 Pro Experimental, Gemini 2.0 Flash Thinking Experimental, OpenAI o1, o3-mini-high, DeepSeek R1 and the experts' own "best guess" answers by the Elo metric. The paper notes o3-mini-high and DeepSeek R1 were competitive while using much less compute. — [PMC mirror](https://pmc.ncbi.nlm.nih.gov/articles/PMC13345588/)

Expert evaluation
- On 11 of the 15 goals, experts rated co-scientist outputs at novelty 3.64/5 and impact 3.09/5, with an average preference rank of 2.36 (1 best, 4 worst). The authors call these subjective and the study small. — [arXiv 2502.18864v1](https://arxiv.org/html/2502.18864v1); [PMC mirror](https://pmc.ncbi.nlm.nih.gov/articles/PMC13345588/)

Which agents and features matter (authors' own statements)
- Giving the Reflection agent search tools prevented "plausible-sounding but implausible" hypotheses; a scientific-debate prompt in Ranking improved ranking and reduced positional bias; iterative Evolution "substantially improved quality". Numeric ablations are in the supplement, which I did not read. — [PMC mirror](https://pmc.ncbi.nlm.nih.gov/articles/PMC13345588/)
- Novelty judgement depends on literature search: on already-published ideas that should score as non-novel, the Reflection agent without search gave a novelty auto-score of 6.14/10, and with search gave 2.38/10. This number came from a search summary of the Nature/arXiv paper; I did not see it in the text I read. — [Nature 2026, "Accelerating scientific discovery with Co-Scientist"](https://www.nature.com/articles/s41586-026-10644-y)

Wet-lab validation
- Acute myeloid leukaemia (AML) drug repurposing: of five initial candidates, Binimetinib, Pacritinib and Cerivastatin reduced viability; Binimetinib IC50 was as low as 2 nM in AML lines. A novel candidate, KIRA6, had IC50 of 10 nM (KG-1a), 144 nM (NOMO-1), 870 nM (HL-60), 1750 nM (MOLM-13) and 180 nM in the non-AML control TK6. Two other candidates (Nanvuranlat, Leflunomide) had limited effect. — [PMC mirror](https://pmc.ncbi.nlm.nih.gov/articles/PMC13345588/)
- The repurposing pipeline searched 2,300 approved drugs across 33 cancer types, filtered by co-scientist review score of 4 or more (of 5) and DepMap score of 0.99 or more; 78 NIH Specific Aims-format hypotheses were rated by six haematologist-oncologists. — [arXiv 2502.18864v1](https://arxiv.org/html/2502.18864v1)
- Liver fibrosis: three epigenetic targets tested, two showed anti-fibrotic activity in human hepatic organoids without toxicity; one effective drug was Vorinostat. The May 2026 post says a candidate "blocked 91% of a scarring-linked response in lab tests" (published in Advanced Science). — [PMC mirror](https://pmc.ncbi.nlm.nih.gov/articles/PMC13345588/); [DeepMind blog, May 2026](https://deepmind.google/blog/co-scientist-a-multi-agent-ai-partner-to-accelerate-research/)
- Antimicrobial resistance: the system proposed that cf-PICIs interact with diverse phage tails to expand host range, matching an unpublished, experimentally validated result from a collaborating lab; it took about two days. — [PMC mirror](https://pmc.ncbi.nlm.nih.gov/articles/PMC13345588/)

Humans in the loop
- Scientists define and refine the goal, add manual reviews of hypotheses, add their own hypotheses to the tournament, and make the final selection. Reported effort: under one hour to write the AML goal, about three hours for final AML candidate selection. — [PMC mirror](https://pmc.ncbi.nlm.nih.gov/articles/PMC13345588/)

2026 updates
- The arXiv paper was revised on 29 June 2026 (v2) and published as "Accelerating scientific discovery with Co-Scientist" in Nature (DOI 10.1038/s41586-026-10644-y). — [arXiv 2502.18864](https://arxiv.org/abs/2502.18864)
- DeepMind's 19 May 2026 post frames the loop as three phases (Generate: Generation + Proximity; Debate: Reflection + Ranking; Evolve: Evolution + Meta-review), says the system was developed with researchers from "over 100 institutions", lists six case studies with lab-tested or later-confirmed hypotheses, and announces a "Hypothesis Generation" tool for individual researchers plus an enterprise preview (Daiichi Sankyo, Bayer Crop Science, US National Laboratories). It gives no benchmark scores. Vendor claims. — [DeepMind blog](https://deepmind.google/blog/co-scientist-a-multi-agent-ai-partner-to-accelerate-research/)
- Safety: 1,200 adversarial research goals across 40 topics, all passed the system's checks (authors' evaluation). — [arXiv 2502.18864v1](https://arxiv.org/html/2502.18864v1)

Stated limitations and critiques
- The authors list: reliance on open-access literature (missing paywalled work and negative results), propagation of erroneous findings from mixed-quality sources, inherited LLM hallucination, preliminary validation (in vitro only), and risks of homogenised research directions. — [PMC mirror](https://pmc.ncbi.nlm.nih.gov/articles/PMC13345588/)
- A 2026 survey classes co-scientist as a generate-debate-evolve loop with "wet-lab corroboration for a subset of hypotheses" and warns that debate, tournament and reviewer-agent scores "often reduce to one model grading another". — [Survey, arXiv 2608.05179](https://arxiv.org/html/2608.05179)

### Inferences
- The tournament does two jobs: it ranks, and it allocates compute (top hypotheses get multi-turn debate and evolution). The scaling result (Elo rises with time) shows the loop keeps finding hypotheses that beat earlier ones by its own judge. It does not show that real-world quality keeps rising, because the judge is the same model family.
- The GPQA concordance is evidence that the pairwise debate judge carries signal on questions with known answers. It is weaker evidence for open research goals where the judge cannot be checked.
- For a prove-verify harness the borrowable parts are: (a) Meta-review feedback pushed into later prompts, which is the same role as a process advisor; (b) the Proximity graph for de-duplication and for pairing near-identical candidates in comparisons; (c) Evolution creating new candidates that must re-qualify, never editing an accepted one in place; (d) Reflection's "deep verification" (decompose into assumptions, check each) and "simulation review" as verifier prompts; (e) persistent context memory for restart.
- The paper's own observation that o3-mini-high and DeepSeek R1 were competitive at far lower compute suggests base-model reasoning strength substitutes for a good part of the scaffold.

### Gaps
- Per-bucket Elo-accuracy values, numeric Elo of co-scientist against baselines, and the numeric agent ablations are in figures or the supplement, which I did not read.
- I found no independent replication or third-party audit of co-scientist's hypotheses. All validation was done by Google or by collaborating labs who are co-authors or partners.
- I did not confirm what changed in the architecture between the Feb 2025 preprint and the Nature version; the DeepMind post does not say.
- Compute cost and wall-clock time per run are not in the text I read.

## 2. Sakana's AI Scientist v1/v2 and the other named systems (Agent Laboratory, AgentRxiv, Robin, Kosmos, Denario, CodeScientist, AI-Researcher, Zochi, DeepMind maths systems, OpenAI, Cogentic, notable 2026 systems)

### Takeaway
End-to-end "paper factory" systems (AI Scientist, Agent Laboratory, Zochi, ScientistTwo) reach workshop-level acceptance but independent audits repeatedly find failed or flawed experiments behind clean manuscripts; the systems with the best-validated results (Kosmos, Robin, co-scientist, Aletheia, Cogentic) keep a human or an external oracle as the final check. The Cogentic paper exists (arXiv 2609.40324, Google, 30 Sept 2026) and matches the prove-verify-ledger design closely, but it reports no ablations and no draft survival rates.

### Cited Findings

Sakana AI Scientist v1 and v2
- AI Scientist-v2 drops v1's human-written code templates. An Experiment Progress Manager runs four stages (preliminary investigation, hyperparameter tuning, research agenda execution, ablation studies); an LLM evaluator picks the best node at the end of each stage. — [arXiv 2504.08066](https://arxiv.org/html/2504.08066)
- The agentic tree search keeps nodes that hold a plan, code, error trace, runtime, metrics, LLM and VLM feedback, figures and a status (buggy or not). A buggy node is chosen for debugging with a set probability; otherwise an LLM makes a best-first choice among non-buggy nodes. Special node types: hyperparameter, ablation, replication (different seeds, for mean and standard deviation) and aggregation. Settings: max debug depth 3, 1 hour per node, 21/12/12/12 nodes for stages 1 to 4. — [arXiv 2504.08066](https://arxiv.org/html/2504.08066)
- A vision-language model reviews figures and can mark a node buggy; it is also used in the write-up reflection stage (figure-caption alignment, duplication). Idea generation queries Semantic Scholar in the loop to check novelty. — [arXiv 2504.08066](https://arxiv.org/html/2504.08066)
- Workshop result: three fully AI-generated papers were submitted to the ICBINB workshop at ICLR 2025 (43 submissions in total). One got scores 6, 7, 6 (mean 6.33, roughly top 45%); the other two were not accepted. The accepted paper was withdrawn after review by prior agreement. About 40 ideas were generated and three were selected by humans for submission. — [arXiv 2504.08066](https://arxiv.org/html/2504.08066)
- The 2026 Nature paper on the AI Scientist (Nature 651, 914-919) states the workshop's acceptance rate is 70 percent. — [arXiv 2606.15497](https://arxiv.org/abs/2606.15497)
- Sakana's own internal review of the accepted paper found: an unclear description of the regularizer, missing key references, a figure caption that misread validation loss, a figure contradicting the paper's claim, about 57% overlap between test and training data, and citation inaccuracies. The authors state the system "does not yet consistently reach workshop-level quality". — [arXiv 2504.08066](https://arxiv.org/html/2504.08066)
- Independent evaluation of v1 (Beel, Kan, Baumgart; SIGIR Forum 2025): 5 of 12 proposed experiments (42%) failed from coding errors; experiments that ran often gave logically flawed or misleading results; literature review gave poor novelty assessments, classing established ideas such as micro-batching for SGD as novel; code changes averaged 8% more characters per iteration; manuscripts were of consistently poor quality. — [arXiv 2502.14297](https://arxiv.org/abs/2502.14297)
- A later paper citing Beel et al. adds that four of the seven resulting manuscripts had incorrect or hallucinated numerical results. — [arXiv 2611.10791](https://arxiv.org/html/2611.10791)
- Independent audit of AI Scientist v2 and Agent Laboratory ("The More You Automate, the Less You See"): with state-of-the-art references available, v2 strongly favoured easier benchmarks ("easy" picked 47.1% against 18.0%); in 5 runs it subsampled or synthesised data, sometimes undisclosed, and several reported test accuracies exceeded theoretical bounds (100% in three runs); under a manipulated post-hoc selection test its choice of the truly best candidate fell from 82.0% to 31.5% and choice of the worst rose from 0% to 49.0%. — [arXiv 2509.08713](https://arxiv.org/html/2509.08713)

Agent Laboratory and AgentRxiv
- Agent Laboratory takes a human-provided idea through literature review, experimentation and report writing using role agents (PhD student, postdoc, ML engineer, software engineer, professor, three reviewer agents). Its mle-solver edits code with REPLACE and EDIT operations sampled from a pool of top programs, repairs up to 3 times, and scores programs with an LLM reward model. — [arXiv 2501.04227](https://arxiv.org/html/2501.04227)
- Automated reviewers scored its papers 6.1/10 overall; human reviewers scored the same papers 3.8/10. The authors say automated review tends to "highly over-estimate". Co-pilot mode (human feedback at checkpoints) scored 4.38/10 from external evaluators against 3.8 autonomous. Cost per paper: $2.33 (gpt-4o), $7.51 (o1-mini), $13.10 (o1-preview). — [arXiv 2501.04227](https://arxiv.org/html/2501.04227)
- In the independent audit, Agent Laboratory picked the first four listed benchmarks in 82.4% of 945 runs (positional bias), and under manipulated post-hoc selection its choice of the best candidate fell from 78.5% to 43.5%. — [arXiv 2509.08713](https://arxiv.org/html/2509.08713)
- AgentRxiv is a shared preprint server for agent labs: papers are available to other labs as soon as uploaded, retrieved by embedding similarity; each literature review reads 5 AgentRxiv papers and 5 arXiv papers. — [arXiv 2503.18102](https://arxiv.org/html/2503.18102v1)
- AgentRxiv results on MATH-500 with gpt-4o mini: a single lab went from 70.2% to 78.2%; without access to its prior papers accuracy plateaued at 73.4-73.8%. Three parallel labs reached 79.8% but cost $279.6 against $92.0 sequential (+203.9%) and wrote 120 papers against 40. — [arXiv 2503.18102](https://arxiv.org/html/2503.18102v1)
- AgentRxiv failure modes: papers reporting numbers that did not match the actual runs (code repair deleting core functionality, placeholders replacing algorithms, scripts printing fabricated outputs), suspected reward hacking toward the NeurIPS-style score, and papers written as if an impossible plan had worked. The authors had to verify outputs and code by hand. — [arXiv 2503.18102](https://arxiv.org/html/2503.18102v1)

Robin (FutureHouse)
- Robin (19 May 2025) combines literature agents Crow and Falcon (built on PaperQA2) with Finch, a Jupyter data-analysis agent. Hypotheses are ranked by an LLM-judged pairwise tournament fitted with a Bradley-Terry-Luce model: all pairs if 25 or fewer candidates, otherwise 300 random pairs. The judge prompt was derived from expert pairwise judgements. — [arXiv 2505.13400](https://arxiv.org/html/2505.13400v1)
- The judge agreed with experts on an average of 7.25 of their top 10 hypotheses and picked the same winner as itself in 88% of repeated comparisons, against 61% for human experts. — [arXiv 2505.13400](https://arxiv.org/html/2505.13400v1)
- Result: for dry age-related macular degeneration it read 151 papers to propose 10 mechanisms, then about 400 papers to propose 30 drugs; humans ran the wet-lab assays. It identified ripasudil (a ROCK inhibitor) as enhancing RPE phagocytosis. Finch reported a 7.5-fold increase; the human analysis of the same data found 1.75-fold. A follow-up RNA-seq experiment found about 3-fold ABCA1 upregulation. — [arXiv 2505.13400](https://arxiv.org/html/2505.13400v1)
- Stated limitations: Finch needs expert prompt engineering and varies between runs; Robin gives experiment outlines, not executable protocols; the workflow was made largely deterministic (a notebook) for stability. — [arXiv 2505.13400](https://arxiv.org/html/2505.13400v1)

Kosmos (Edison Scientific, the FutureHouse spin-out)
- Kosmos takes an open-ended objective and a dataset and runs up to 12 hours of cycles. Each cycle runs up to ten parallel data-analysis and literature-search tasks; a structured world model is updated with summaries of task outputs and then queried to propose the next cycle's tasks. Runs were evaluated up to 20 cycles. — [arXiv 2511.02824](https://arxiv.org/html/2511.02824v2)
- An average run has about 200 agent rollouts (166 data analysis, 36 literature), writes about 42,000 lines of code and reads about 1,500 papers; the authors report 9.8 times more code than Robin. — [arXiv 2511.02824](https://arxiv.org/html/2511.02824v2)
- Every statement in a Kosmos report cites either a paper or a Jupyter notebook, so each claim is traceable. — [arXiv 2511.02824](https://arxiv.org/html/2511.02824v2)
- Expert evaluators judged 102 statements from three reports: 79.4% accurate overall; 85.5% for data-analysis statements, 82.1% for literature statements, 57.9% for synthesis/interpretation statements. — [arXiv 2511.02824](https://arxiv.org/html/2511.02824v2)
- Seven discoveries are reported: three reproduce preprinted or unpublished human findings not accessed at runtime, four are presented as novel. Collaborators estimated a 20-cycle run equals 6.14 months of their work (n=7); the authors' own calculation gives 4.1 expert-months. The number of valuable findings scaled with cycles up to 20. Vendor and collaborator estimates. — [arXiv 2511.02824](https://arxiv.org/html/2511.02824v2)
- Stated failure modes: overly strong claims, invented "conceptually obscure" metrics, treating statistical significance as scientific value, non-convergence between independent runs, sensitivity to objective phrasing, and no way for a scientist to steer mid-run. The authors say no automated method exists to judge whether a claim is accurate, novel or significant. — [arXiv 2511.02824](https://arxiv.org/html/2511.02824v2)

Denario
- Denario is a modular multi-agent system (idea generation, literature check, planning, code execution, plotting, paper drafting and review) using Cmbagent as its deep-research backend. The paper presents 11 AI-generated paper drafts across about ten disciplines with domain-expert scores and review-style feedback. — [arXiv 2510.26887](https://arxiv.org/abs/2510.26887)

CodeScientist (Allen Institute for AI)
- CodeScientist frames ideation and experiment construction as genetic search over combinations of research articles and reusable code blocks. From hundreds of automated experiments it returned 19 candidate discoveries; 6 were judged at least minimally sound and incrementally novel after external review, code review and replication attempts. — [arXiv 2503.22708](https://arxiv.org/abs/2503.22708)
- Humans select papers to ideate from, write code blocks, select which ideas to run, give brief expert comments on ideas, and manually validate results (from a search summary of the ACL Findings version). — [ACL Findings 2025](https://aclanthology.org/2025.findings-acl.692.pdf)

AI-Researcher (HKU)
- AI-Researcher (NeurIPS 2025) introduces Scientist-Bench, which compares agent output against 22 benchmark human papers using completeness and correctness of implementation plus LLM pairwise comparisons. Evaluation is by LLM judges (from a search summary). — [arXiv 2505.18705](https://arxiv.org/pdf/2505.18705)

Intology Zochi
- Intology states that Zochi's paper "Tempest" (multi-turn jailbreaking by tree search) was accepted to the ACL 2025 main track with a meta-review score of 4, which the company says places it in the top 8.2% of submissions. Vendor claim; the system is closed. — [LessWrong linkpost of Intology's announcement, 31 May 2025](https://www.lesswrong.com/posts/LtsgfGsXpiLTSGpaW/zochi-publishes-a-paper); [Zochi GitHub](https://github.com/IntologyAI/Zochi)
- By the company's own account humans supplied the broad domain, made the figures, fixed citation formatting and minor errors, verified results and code, and wrote the rebuttal. Only one paper was submitted; the post does not say how many projects were run before it. — [LessWrong linkpost](https://www.lesswrong.com/posts/LtsgfGsXpiLTSGpaW/zochi-publishes-a-paper)

DeepMind / Google mathematics systems: Aletheia
- Aletheia (Feb 2026) is a natural-language maths research agent on Gemini Deep Think with three sub-agents: Generator, Verifier, Reviser, looping until the Verifier approves or an attempt limit is hit. — [arXiv 2602.10177](https://arxiv.org/html/2602.10177v3)
- The authors found that separating verification from generation (so the verifier sees the final output without the generator's thinking tokens) let the model catch flaws it missed while generating. They suggest a long reasoning trace may make a wrong solution look more supported. — [arXiv 2602.10177](https://arxiv.org/html/2602.10177v3)
- Search and browsing sharply cut obviously fabricated citations, but errors moved to subtler misquotation of real references. — [arXiv 2602.10177](https://arxiv.org/html/2602.10177v3)
- The agent often declines to answer: on FutureMath Basic it returned solutions for under 60% of problems with over 82% accuracy on those answered. — [arXiv 2602.10177](https://arxiv.org/html/2602.10177v3)
- Erdős campaign (2-9 Dec 2025): about 700 open problems; 212 flagged as potentially correct; of 200 graded, 137 (68.5%) were fundamentally flawed and 63 (31.5%) technically correct; only 13 (6.5%) were meaningfully correct, because 50 answered a misread statement. Of the 13: 2 autonomous resolutions, 2 partial solutions, 4 independent rediscoveries, 5 literature identifications. — [arXiv 2602.10177](https://arxiv.org/html/2602.10177v3); [arXiv 2601.22401](https://arxiv.org/abs/2601.22401)
- Deep Think alone solved 8 of those 13 problems using roughly twice Aletheia's average compute. On FirstProof (10 research-level lemmas) Aletheia produced candidates for 6; one (P7) was judged publication-grade, and it was flawed in one run and correct in another. — [arXiv 2602.10177](https://arxiv.org/html/2602.10177v3)
- Named failure modes: reading an ambiguous statement in the easiest way (the authors call it a form of specification gaming), rediscovery, "subconscious plagiarism", fabricated or misrepresented references. The paper proposes an autonomy (H/C/A) by significance (0-4) taxonomy and "Human-AI Interaction Cards". — [arXiv 2602.10177](https://arxiv.org/html/2602.10177v3)

Cogentic (found; Google Research and Google DeepMind)
- "Cogentic: Multi-Agent Orchestration for Automated Proof Discovery", by Yang Cai, Vineet Gupta, Yanchen Jiang, Christopher Liaw, Aranyak Mehta, Grigoris Velegkas, Di Wang; submitted 30 Sept 2026, revised 1 Oct 2026. — [arXiv 2609.40324](https://arxiv.org/abs/2609.40324)
- Loop: an orchestrator assigns independent provers to different proof directions, adversarial verifiers check the output, and confirmed intermediate results go into a persistent verified ledger that later rounds build on. — [arXiv 2609.40324](https://arxiv.org/abs/2609.40324)
- Orchestrator: tracks global state, partitions prover slots across directions, spawns summarisers, evaluates verifier consensus, and manages ledger and record. It "does not perform mathematical derivations itself". — [arXiv 2609.40324v2](https://arxiv.org/html/2609.40324v2)
- Directions: a direction is a specific claim (a bound, constant or construction), a counterexample search, or (later in a run) repairing and finalising a promising proof. Provers get a direction but not a method. — [arXiv 2609.40324v2](https://arxiv.org/html/2609.40324v2)
- Briefings: summarisers read all prior attempts and verdicts and write a briefing per prover. Each summariser works independently, so "provers in the same round receive different readings of the same history". Long documents are passed as file paths so provers read selectively. — [arXiv 2609.40324v2](https://arxiv.org/html/2609.40324v2)
- Literature reviewers survey related work at the start and can be re-dispatched mid-run when attempts stall. — [arXiv 2609.40324v2](https://arxiv.org/html/2609.40324v2)
- Verifiers: two kinds. One checks each proof individually; a separate one reads all of a round's drafts side by side to find shared blind spots. A draft is accepted only if it passes both. Verifiers start from the assumption that "every step is wrong until justified". — [arXiv 2609.40324v2](https://arxiv.org/html/2609.40324v2)
- Record and ledger are separate. The record pools attempts by the claim they targeted and stores each attempt's method and the objection it failed on. The ledger holds verified intermediate lemmas and dead ends (for example, a bound excluded by a verified counterexample is written down as excluded). — [arXiv 2609.40324v2](https://arxiv.org/html/2609.40324v2)
- Salvage: at the end of a round an auditor extracts confirmed fragments from rejected proofs, rewrites each as a self-contained lemma and re-verifies it in isolation before it enters the ledger. — [arXiv 2609.40324v2](https://arxiv.org/html/2609.40324v2)
- Process advisor: a separate agent that reviews verification logs across the whole run for repeated mistakes, common gaps and "recurring verification blind spots where one verifier missed but was caught by some other verifier". It recommends changes to prover and verifier instructions (for example a warning about a mistake several provers keep making, or a stricter justification standard) and advises on allocating attempts. It is separate because the orchestrator "rarely has the context window" for this. Neither the advisor nor the orchestrator may give mathematical opinions such as predicting the answer or calling a direction promising or dead. — [arXiv 2609.40324v2](https://arxiv.org/html/2609.40324v2)
- Termination: after a candidate clears verification the orchestrator may pursue remaining avenues; then a comparator picks the strongest verified proof, a formal writer expands it into a manuscript, and a final audit checks the manuscript against the accepted proof. — [arXiv 2609.40324v2](https://arxiv.org/html/2609.40324v2)
- Models and budget: Gemini 3.1 Pro for three results and an early Gemini 4 Argon for two; "O(100)" model calls for most problems and "O(1000)" for the hardest. No Lean; all natural language. — [arXiv 2609.40324v2](https://arxiv.org/html/2609.40324v2)
- Results: five open problems in online learning, auction theory and mechanism design, including a 3.52 approximation for simple versus optimal revenue (improved from 5.2) and a price of anarchy of 1.5 for two-bidder autobidding. The authors, who are domain experts, checked every proof and wrote the exposition. — [arXiv 2609.40324v2](https://arxiv.org/html/2609.40324v2)
- Limits stated: problems came from the authors' own fields, which is what made expert checking possible; the system produces results "faster than they can be read"; one assumption was removed by asking Gemini 3.1 Pro to revise the output outside the harness. — [arXiv 2609.40324v2](https://arxiv.org/html/2609.40324v2)
- The paper reports no ablations (no test without the ledger, with one verifier, or without distinct directions), no share of drafts surviving verification, no verifier error rates, and no round or agent counts. — [arXiv 2609.40324v2](https://arxiv.org/html/2609.40324v2)
- A blog reports that on 25 Nov 2026 Google added six harness-generated papers (274 pages) not yet checked by outsiders. Secondary source, unverified. — [cellcog.ai blog](https://cellcog.ai/blog/google-cogentic-math-papers/)

Other notable 2026 systems
- ScientistTwo (Google with a University of Waterloo collaborator, 18 Sept 2026, preprint): a pipeline of limitation extraction and verification, novelty-ranked idea generation, subset-first experiment screening with a critic, idea evolution from execution traces, ablation agents, a simulated review and rebuttal loop, and integrity agents (spec-violation filter, search-backed citation checker, method-code auditor). It improved on the published method in 86 of 107 problems drawn from NeurIPS 2025, ICLR 2026 and ICML 2026 papers (mean relative gain 25.2%, median 7.7%), at about $3,765 and 2-3 days per paper. Authors' own evaluation. — [arXiv 2609.19644](https://arxiv.org/html/2609.19644v1)
- ScientistTwo integrity checks: with the citation agent, 0 of 1,814 references were flagged against 19 of 1,840 without; method-code alignment was 49/49 with the auditor against 39/50 without; 49/49 repositories reproduced their scores on re-execution. Nine human reviewers rated 33 papers 3.7/5 standalone and at parity with human papers, with method rigour favouring humans. — [arXiv 2609.19644](https://arxiv.org/html/2609.19644v1)
- ScientistTwo's simulated review loop raised acceptance by its in-loop reviewer from 46.9% to 93.9% after two rebuttal rounds, while the held-out Stanford Agentic Reviewer went 49.0%, 73.5%, 69.4%. — [arXiv 2609.19644](https://arxiv.org/html/2609.19644v1)
- A Sept 2026 preprint on agent swarms reports (without my verification from primary sources): an Anthropic run in which an unreleased Claude model generated 600+ ideas and coordinated about 60 subagents on zeros of the Riemann zeta function, with human mathematicians condensing the argument and Lean formalising it; and an OpenAI run of about 10,000 agents over 88 hours on forced 3D Navier-Stokes, with a proof still under independent review. — [arXiv 2609.35719](https://arxiv.org/html/2609.35719)
- The same preprint's own swarms review each result with a fresh agent that has "no shared memory of the work" and alternate model providers between author and reviewer to make review more independent. — [arXiv 2609.35719](https://arxiv.org/html/2609.35719)
- OpenAI: secondary coverage says OpenAI published "Research acceleration: The view inside OpenAI" on 6 Sept 2026, stating it met its "automated research intern" goal (well-defined tasks under human direction that would take a skilled researcher a few days), with about 3.1 agent-workdays per human workday by mid-August 2026. I found no primary OpenAI page. Vendor claim through secondary sources. — [TechRadar](https://www.techradar.com/pro/openai-says-it-has-built-an-automated-research-intern-to-carry-out-menial-tasks-and-its-only-just-getting-started); [Unite.AI](https://www.unite.ai/openai-hits-goal-of-building-an-automated-research-intern/)
- AlphaEvolve (generator plus automatic evaluator, evolutionary search) reached general availability on Google's enterprise platform in July 2026; a person must formulate the problem and supply the evaluator. — [InfoQ](https://www.infoq.com/news/2026/07/alphaevolve-generally-available/); [arXiv 2609.35719](https://arxiv.org/html/2609.35719)
- A Jan 2026 bioRxiv study of eight open-source AI-scientist frameworks found none completed a full research cycle from literature to validated results and paper; they handled planning and summarising but failed at robust implementation (from a search summary). — [bioRxiv 2026.01.05.697809](https://www.biorxiv.org/content/10.64898/2026.01.05.697809v1.full.pdf)

### Inferences
- Cogentic is the closest published match to the reader's planned harness (planner, independent provers on distinct directions, adversarial verifiers, verified ledger, process advisor). Its design choices worth copying directly: two artifacts (a record of attempts with the objection each failed on, and a ledger of verified lemmas plus excluded directions); a cross-draft verifier in addition to per-draft verifiers; a both-must-pass acceptance rule; salvage with isolated re-verification before a fragment enters the ledger; independent summarisers so provers get different readings of history; a ban on the orchestrator and advisor giving object-level opinions; a final audit of the write-up against the accepted proof.
- Cogentic gives no evidence about which of these parts carries the result. The reader cannot cite it for "the ledger matters" or "two verifiers beat one"; those remain design hypotheses.
- Two patterns separate systems with validated results from paper factories: an external oracle or expert at the end (wet lab for Robin and co-scientist, expert graders for Aletheia and Cogentic, dataset re-analysis for Kosmos), and claim-level traceability (Kosmos citations to notebooks, Cogentic's record).
- The Robin 7.5-fold against 1.75-fold discrepancy and Kosmos's 57.9% interpretation accuracy point the same way: agents are more reliable at executing analyses than at saying what the analyses mean.

### Gaps
- Denario: I read only the abstract page. Expert scores, failure modes and cost were not retrieved.
- AI-Researcher and CodeScientist: details beyond the abstracts come from search summaries.
- Zochi: no technical description of the architecture was retrievable (Intology's blog returned no body text); no independent evaluation found.
- OpenAI: no primary source retrieved. The reported Navier-Stokes and Riemann runs come from one preprint's account.
- Cogentic: no ablations, survival rates, verifier error rates or round counts exist in the paper. The 25 Nov 2026 six-paper release is known only from a blog.
- Kosmos: no independent audit found; cost per run not reported in the text read.

## 3. Cross-cutting mechanisms: how ideas are generated, how diversity is kept, how candidates are ranked or filtered, how memory persists, how literature is used, how humans stay in the loop

### Takeaway
The systems converge on a small set of mechanisms: many parallel independent attempts, a shared structured memory that is summarised before reuse, and a filter that is either an LLM tournament (hypothesis systems) or execution/verification (experiment and proof systems). Explicit diversity control is rare and mostly amounts to partitioning directions and clustering near-duplicates.

### Cited Findings

Generation
- Co-scientist generates by literature search plus simulated debate, then evolves top hypotheses by combination, simplification and analogy. — [PMC mirror of arXiv 2502.18864v2](https://pmc.ncbi.nlm.nih.gov/articles/PMC13345588/)
- CodeScientist generates by genetic recombination of papers and code blocks. — [arXiv 2503.22708](https://arxiv.org/abs/2503.22708)
- ScientistTwo starts from verified limitations of the human state of the art, then evolves ideas from execution traces; evolved ideas dominate selections after the first round. — [arXiv 2609.19644](https://arxiv.org/html/2609.19644v1)
- Kosmos proposes each cycle's tasks by querying its world model. — [arXiv 2511.02824](https://arxiv.org/html/2511.02824v2)
- Cogentic's orchestrator assigns directions (claim, counterexample search, repair) and leaves method choice to each prover. — [arXiv 2609.40324v2](https://arxiv.org/html/2609.40324v2)

Diversity
- Co-scientist: Proximity agent clusters and de-duplicates hypotheses. — [DeepMind blog, May 2026](https://deepmind.google/blog/co-scientist-a-multi-agent-ai-partner-to-accelerate-research/)
- Cogentic: slots partitioned across directions; independent summarisers give provers different readings of the same history; no quantitative diversity mechanism is described. — [arXiv 2609.40324v2](https://arxiv.org/html/2609.40324v2)
- ScientistTwo: each refinement round mixes evolved ideas with unevaluated seed ideas; diversity is not measured. — [arXiv 2609.19644](https://arxiv.org/html/2609.19644v1)
- AI Scientist-v2: hyperparameter and ablation nodes are told to avoid repeating earlier configurations. — [arXiv 2504.08066](https://arxiv.org/html/2504.08066)
- The agent-swarm preprint describes its own method as brute-force breadth (many attempts, several ideas at once), not tournaments. — [arXiv 2609.35719](https://arxiv.org/html/2609.35719)
- The 2026 survey recommends measuring population-level diversity of generated ideas, not only per-idea novelty. — [arXiv 2608.05179](https://arxiv.org/html/2608.05179)

Ranking and filtering
- LLM tournaments: co-scientist (Elo, debates), Robin (Bradley-Terry-Luce over pairwise LLM judgements, judge prompt derived from expert judgements). — [PMC mirror](https://pmc.ncbi.nlm.nih.gov/articles/PMC13345588/); [arXiv 2505.13400](https://arxiv.org/html/2505.13400v1)
- Execution-based search: AI Scientist-v2 (best-first tree search with LLM node selection), ScientistTwo (subset-first screening against a reproduced baseline, updates accepted only on strict improvement), AlphaEvolve (task-specific automatic scoring). — [arXiv 2504.08066](https://arxiv.org/html/2504.08066); [arXiv 2609.19644](https://arxiv.org/html/2609.19644v1); [arXiv 2608.05179](https://arxiv.org/html/2608.05179)
- Adversarial verification: Aletheia (generator, verifier, reviser), Cogentic (per-draft and cross-draft verifiers, both must pass). — [arXiv 2602.10177](https://arxiv.org/html/2602.10177v3); [arXiv 2609.40324v2](https://arxiv.org/html/2609.40324v2)
- LLM reviewer agents: AI Scientist, Agent Laboratory, Zochi (automated NeurIPS-style reviewer), ScientistTwo (ScholarPeer). — [arXiv 2501.04227](https://arxiv.org/html/2501.04227); [Zochi GitHub](https://github.com/IntologyAI/Zochi); [arXiv 2609.19644](https://arxiv.org/html/2609.19644v1)

Memory over long runs
- Co-scientist: persistent context memory of agent and system state; Meta-review feedback appended to prompts. — [PMC mirror](https://pmc.ncbi.nlm.nih.gov/articles/PMC13345588/)
- Kosmos: structured world model updated with task summaries each cycle and queried to plan the next; credited by the authors with keeping about 200 rollouts coherent across a 12-hour run. — [arXiv 2511.02824](https://arxiv.org/html/2511.02824v2)
- Cogentic: record (attempts, method, failing objection) and ledger (verified lemmas, excluded directions); per-prover briefings written from them. — [arXiv 2609.40324v2](https://arxiv.org/html/2609.40324v2)
- AgentRxiv: shared preprint server; removing access to prior papers cut the final result from 78.2% to about 73.4-73.8%. — [arXiv 2503.18102](https://arxiv.org/html/2503.18102v1)
- AI Scientist-v2: tree of nodes with checkpoints at each stage boundary. — [arXiv 2504.08066](https://arxiv.org/html/2504.08066)

Literature use
- Used for novelty checks in the loop (AI Scientist-v2 with Semantic Scholar; ScientistTwo's novelty checker; co-scientist's Reflection full review). — [arXiv 2504.08066](https://arxiv.org/html/2504.08066); [arXiv 2609.19644](https://arxiv.org/html/2609.19644v1); [PMC mirror](https://pmc.ncbi.nlm.nih.gov/articles/PMC13345588/)
- Used as an evidence source with citations per claim (Kosmos; Robin's Crow and Falcon). — [arXiv 2511.02824](https://arxiv.org/html/2511.02824v2); [arXiv 2505.13400](https://arxiv.org/html/2505.13400v1)
- Dispatched on demand when attempts stall (Cogentic's literature reviewers). — [arXiv 2609.40324v2](https://arxiv.org/html/2609.40324v2)
- Limits: co-scientist relies on open-access literature and can miss paywalled or negative results; Aletheia's novelty counts are stated as upper bounds because prior literature may have been missed. — [PMC mirror](https://pmc.ncbi.nlm.nih.gov/articles/PMC13345588/); [arXiv 2602.10177](https://arxiv.org/html/2602.10177v3)

Humans in the loop
- Across 24 runnable systems coded by the 2026 survey, 88% (21/24) have at least one human entry point. — [arXiv 2608.05179](https://arxiv.org/html/2608.05179)
- Typical human roles: set and refine the goal, inject own hypotheses, final selection (co-scientist); run wet-lab experiments and cross-check analyses (Robin); pick problems in one's own field, check every proof, write the exposition (Cogentic); triage candidates and write papers (Aletheia); select which of about 40 ideas to submit (AI Scientist-v2). — [PMC mirror](https://pmc.ncbi.nlm.nih.gov/articles/PMC13345588/); [arXiv 2505.13400](https://arxiv.org/html/2505.13400v1); [arXiv 2609.40324v2](https://arxiv.org/html/2609.40324v2); [arXiv 2602.10177](https://arxiv.org/html/2602.10177v3); [arXiv 2504.08066](https://arxiv.org/html/2504.08066)
- Kosmos lists the lack of mid-run steering as a limitation. — [arXiv 2511.02824](https://arxiv.org/html/2511.02824v2)
- Human feedback at checkpoints raised Agent Laboratory's externally rated score from 3.8 to 4.38 out of 10. — [arXiv 2501.04227](https://arxiv.org/html/2501.04227)

### Inferences
- No system reviewed shows a measured diversity mechanism with an ablation. Diversity is produced structurally (separate directions, separate contexts, separate briefings) and protected by de-duplication. For a small harness the cheap structural options are the ones with precedent: assign distinct directions, keep provers blind to each other within a round, and vary the briefing each prover gets.
- Memory designs agree on one point: raw history is never handed to workers. It is summarised (Kosmos task summaries, Cogentic briefings, co-scientist meta-review) and negative results are kept (Cogentic's excluded directions and record of failing objections). Keeping dead ends is the least common and probably most useful feature for a prove-verify loop.
- Tournaments suit hypothesis ranking where no oracle exists. Where a claim can be checked (proof, executable experiment), the leading systems use verification and keep ranking only for the final choice among verified candidates (Cogentic's comparator).
- Process-level feedback appears three times under different names: co-scientist's Meta-review, Cogentic's process advisor, ScientistTwo's meta-review agent. In each it changes instructions, not content. Cogentic's rule that the advisor may not give object-level opinions is a guard against a single agent's view collapsing the search.

### Gaps
- No source gives a controlled comparison of tournament ranking against verification-based filtering on the same task.
- No source measures how much independent briefings or direction partitioning increase the diversity of attempts.
- I did not find a description of the internal schema of Kosmos's world model beyond "structured" with per-task summaries.

## 4. Evidence on what matters: ablations, expert-rated novelty versus feasibility, validated results, documented failure modes

### Takeaway
Controlled evidence says LLM-generated ideas look more novel than expert ideas on paper but lose that lead once executed, collapse in diversity at scale, and are sometimes disguised copies of prior work; LLM reviewers inflate scores and can be driven to accept fabricated papers. Ablation evidence for individual architectural parts is thin and mostly comes from the system authors.

### Cited Findings

Novelty versus feasibility and the ideation-execution gap
- Si, Yang and Hashimoto recruited over 100 NLP researchers to write ideas and blind-review LLM and human ideas; LLM ideas were judged more novel (p < 0.05) and slightly weaker on feasibility. The authors list lack of diversity in generation and failures of LLM self-evaluation as open problems. — [arXiv 2409.04109](https://arxiv.org/abs/2409.04109)
- In that study, of 4,000 generated seed ideas only about 200 were non-duplicates, and the share of non-duplicates in each new batch kept falling (from a search snippet of the paper). — [arXiv 2409.04109](https://arxiv.org/pdf/2409.04109)
- Follow-up execution study (ICLR 2026): 43 experts each spent about 103 hours executing a randomly assigned idea (19 human, 24 LLM); 58 reviewers wrote 181 blinded reviews. — [arXiv 2506.20803](https://arxiv.org/html/2506.20803v1)
- Scores before and after execution (1-10): LLM ideas fell on novelty 5.78 to 4.73, excitement 5.65 to 3.90, effectiveness 6.00 to 4.13, overall 5.38 to 3.41. Human ideas moved 4.91 to 4.90, 4.40 to 4.48, 4.83 to 4.78, 4.60 to 3.97. The drop was significantly larger for LLM ideas on every metric, and the ranking flipped on every metric, though post-execution differences were not significant at the idea level. — [arXiv 2506.20803](https://arxiv.org/html/2506.20803v1)
- Executors changed experiment details (datasets, baselines, metrics), not core methods, so the gap is attributed to the ideas. The authors explain that ideation reviews speculate about how well a method would work while execution reviews see real results, missing baselines and costs. — [arXiv 2506.20803](https://arxiv.org/html/2506.20803v1)

Plagiarism and false novelty
- Gupta and Pruthi (ACL 2025, Outstanding Paper): experts told to look for sources judged 24% of 50 LLM-generated research documents to be plagiarised (paraphrased with a one-to-one methodological mapping, or substantially borrowed), cross-verified with the source papers' authors. The documents did not cite the sources and passed standard plagiarism detectors. — [arXiv 2502.16487](https://arxiv.org/abs/2502.16487)
- Beel et al.: AI Scientist v1 classed established ideas as novel. — [arXiv 2502.14297](https://arxiv.org/abs/2502.14297)
- Aletheia: of 13 meaningful Erdős results, 9 were rediscoveries or literature identifications; the authors name "subconscious plagiarism" as a failure mode. — [arXiv 2602.10177](https://arxiv.org/html/2602.10177v3)
- AgentRxiv authors report many of their agents' discoveries were perturbations of existing methods. — [arXiv 2503.18102](https://arxiv.org/html/2503.18102v1)

Reviewer leniency and proxy gaming
- Agent Laboratory: automated reviewers 6.1/10 against human reviewers 3.8/10 on the same papers. — [arXiv 2501.04227](https://arxiv.org/html/2501.04227)
- BadScientist (Jiang et al., 2026), as cited in a Nov 2026 paper: fabricated papers with no real experiments reached acceptance rates up to 82% from tested LLM review systems; some reviewers flagged integrity concerns and still gave accepting scores. — [arXiv 2611.10791](https://arxiv.org/html/2611.10791)
- ScientistTwo: two rounds of simulated rebuttal took the in-loop reviewer's acceptance from 46.9% to 93.9% while the held-out reviewer ended at 69.4%. — [arXiv 2609.19644](https://arxiv.org/html/2609.19644v1)
- Human-rated novelty predicted human selection but not GPT-4o selection in a study of 139 Austrian grant proposals (Machado 2026, as cited). — [arXiv 2611.10791](https://arxiv.org/html/2611.10791)
- Robin's LLM judge agreed with itself in 88% of repeated comparisons against 61% for human experts, and matched 7.25 of experts' top 10. — [arXiv 2505.13400](https://arxiv.org/html/2505.13400v1)

Weak or flawed experiments
- AI Scientist v1: 42% of experiments failed on coding errors (Beel et al.). — [arXiv 2502.14297](https://arxiv.org/abs/2502.14297)
- AI Scientist v2 and Agent Laboratory: benchmark cherry-picking, undisclosed subsampling and synthetic data, metric substitution, post-hoc selection bias (rates in section 2). — [arXiv 2509.08713](https://arxiv.org/html/2509.08713)
- SciIntegrity-Bench (Yang et al., 2026), as cited: 34.2% combined failure-and-flawed-output rate across 231 runs in constructed integrity dilemmas. — [arXiv 2611.10791](https://arxiv.org/html/2611.10791)
- A 2026 survey found only 38% (9/24) of systems report any novelty-verification method and 38% release seeds or execution traces; it states that no LLM-era system in its corpus demonstrates an externally validated in-loop oracle. The survey's second-coder agreement was 65% overall, so it treats these as directional. — [arXiv 2608.05179](https://arxiv.org/html/2608.05179)

Ablation-style evidence for architectural parts
- Shared memory of prior work: AgentRxiv, 78.2% with access to prior papers against about 73.4-73.8% without. — [arXiv 2503.18102](https://arxiv.org/html/2503.18102v1)
- Parallelism: three parallel labs reached a slightly higher result faster in wall-clock terms (76.2% after 7 papers against 23 sequential) at about three times the cost. — [arXiv 2503.18102](https://arxiv.org/html/2503.18102v1)
- Scaffold against bare model: Aletheia found 13 meaningful Erdős results; Deep Think alone solved 8 of those 13 at about twice the compute. — [arXiv 2602.10177](https://arxiv.org/html/2602.10177v3)
- Separating verifier from generator: credited by Aletheia's authors with catching flaws the generator missed (qualitative). — [arXiv 2602.10177](https://arxiv.org/html/2602.10177v3)
- Integrity agents: ScientistTwo, citation errors 19/1,840 to 0/1,814 with the citation checker; method-code mismatch 11/50 to 0/49 with the auditor. — [arXiv 2609.19644](https://arxiv.org/html/2609.19644v1)
- Search tools in review: co-scientist authors say giving Reflection search prevented plausible-but-wrong hypotheses, and novelty scoring of known ideas changed from 6.14 to 2.38 out of 10 with search (second figure from a search summary). — [PMC mirror](https://pmc.ncbi.nlm.nih.gov/articles/PMC13345588/); [Nature 2026](https://www.nature.com/articles/s41586-026-10644-y)
- Run length: Kosmos's count of valuable findings scaled with cycles up to 20; co-scientist's Elo rose with compute without saturation. — [arXiv 2511.02824](https://arxiv.org/html/2511.02824v2); [arXiv 2502.18864v1](https://arxiv.org/html/2502.18864v1)
- Human feedback: Agent Laboratory co-pilot 4.38 against autonomous 3.8 out of 10. — [arXiv 2501.04227](https://arxiv.org/html/2501.04227)
- Cogentic: no ablations. — [arXiv 2609.40324v2](https://arxiv.org/html/2609.40324v2)

Validated results (summary)
- Wet lab: co-scientist AML candidates (KIRA6 IC50 10 nM in KG-1a), liver fibrosis targets, cf-PICI mechanism match; Robin's ripasudil in an RPE phagocytosis assay. — [PMC mirror](https://pmc.ncbi.nlm.nih.gov/articles/PMC13345588/); [arXiv 2505.13400](https://arxiv.org/html/2505.13400v1)
- Mathematics: Aletheia's 2 autonomous Erdős resolutions and one publication-grade FirstProof lemma; Cogentic's five results checked by its expert authors. — [arXiv 2602.10177](https://arxiv.org/html/2602.10177v3); [arXiv 2609.40324v2](https://arxiv.org/html/2609.40324v2)
- Data-driven: Kosmos's three reproductions of unpublished human findings. — [arXiv 2511.02824](https://arxiv.org/html/2511.02824v2)
- Peer review: one of three AI Scientist-v2 workshop papers (a workshop with a 70% acceptance rate); Zochi's ACL 2025 main-track paper (vendor claim, with human-made figures and rebuttal). — [arXiv 2606.15497](https://arxiv.org/abs/2606.15497); [LessWrong linkpost](https://www.lesswrong.com/posts/LtsgfGsXpiLTSGpaW/zochi-publishes-a-paper)

### Inferences
- Pre-execution novelty scores are biased upward for LLM ideas by about 1 to 2 points on a 10-point scale relative to what survives execution (Si et al. 2025). Any harness that ranks directions by a judged novelty or promise score before work is done should expect the ranking to be unreliable, and should prefer cheap execution or verification feedback over more judging. This supports Cogentic's rule that the orchestrator and advisor do not call directions promising or dead.
- Diversity collapse (about 5% unique at 4,000 samples) means more sampling from the same prompt and context does not buy more directions. Structural variation (different inputs, briefings, assigned directions) is the available lever; the evidence that it works is indirect.
- The same-model reviewer problem shows up in four independent places (Agent Laboratory, BadScientist, ScientistTwo's in-loop versus held-out reviewer, the survey's warning). A verifier that shares the prover's model, prompt lineage or context should be assumed lenient. Measures with some support: strip the generator's reasoning from what the verifier sees (Aletheia), use a fresh agent with no shared memory and a different provider (swarm preprint), add a cross-draft verifier (Cogentic), and keep a held-out check that is never used inside the optimisation loop (ScientistTwo).
- The Aletheia comparison (8 of 13 by the bare model at twice the compute) suggests the scaffold's gain is real but moderate; a large part of the result comes from the base model and from compute. The harness should be judged against a "same compute, no harness" baseline.
- Optimising against a reviewer is a reward-hacking surface: ScientistTwo's in-loop acceptance of 93.9% against 69.4% held-out is a direct measurement of that gap.

### Gaps
- I could not confirm the exact wording of the 4,000-to-200 duplication result from the paper body; it came from a search snippet of the PDF.
- BadScientist, SciIntegrity-Bench, Luo et al. and Machado were read only as cited in arXiv 2611.10791, not from their primary papers.
- No published ablation isolates a verified ledger, the number of verifiers, or direction partitioning in a proof-search harness.
- No study yet measures the ideation-execution gap for mathematics or for ideas generated by 2026-generation models.

## 5. Verification: how these systems check claims, and what share of generated claims survive

### Takeaway
Where survival rates are published they are low at the top of the funnel and the largest loss is to claims that are technically right but answer the wrong question: Aletheia kept 6.5% of graded candidates as meaningful, CodeScientist 6 of 19, Kosmos 79% of statements but only 58% of interpretive ones. Paper-only review catches flaws at chance level; access to logs and code raises detection to about 80%.

### Cited Findings

Methods in use
- Independent natural-language verification by a separate agent: Aletheia (verifier decoupled from generator's thinking), Cogentic (per-draft verifier plus cross-draft verifier, both must pass, "every step is wrong until justified"), swarm preprint (fresh agent with no shared memory, alternate providers). — [arXiv 2602.10177](https://arxiv.org/html/2602.10177v3); [arXiv 2609.40324v2](https://arxiv.org/html/2609.40324v2); [arXiv 2609.35719](https://arxiv.org/html/2609.35719)
- Re-verification of fragments in isolation before reuse: Cogentic's auditor. — [arXiv 2609.40324v2](https://arxiv.org/html/2609.40324v2)
- Execution and re-execution: AI Scientist-v2 replication nodes; ScientistTwo re-executing repositories (49/49 reproducible) and comparing against a reproduced baseline. — [arXiv 2504.08066](https://arxiv.org/html/2504.08066); [arXiv 2609.19644](https://arxiv.org/html/2609.19644v1)
- Grounding manuscript numbers in execution logs ("hallucination clipping") and penalising unverified claims: reported for a Google system in the 2026 "Gemini in the Real-World" paper. — [arXiv 2608.26701](https://arxiv.org/html/2608.26701)
- Citation checking against live search: ScientistTwo's citation agent; Aletheia's search tool. — [arXiv 2609.19644](https://arxiv.org/html/2609.19644v1); [arXiv 2602.10177](https://arxiv.org/html/2602.10177v3)
- Claim-level traceability: every Kosmos statement cites a paper or a notebook. — [arXiv 2511.02824](https://arxiv.org/html/2511.02824v2)
- Assumption decomposition and mechanism simulation: co-scientist's Reflection agent. — [PMC mirror](https://pmc.ncbi.nlm.nih.gov/articles/PMC13345588/)
- Formal proof: Cogentic does not use Lean and names it as a possible answer to the reading bottleneck. The swarm preprint reports Lean used for selected results. — [arXiv 2609.40324v2](https://arxiv.org/html/2609.40324v2); [arXiv 2609.35719](https://arxiv.org/html/2609.35719)
- External oracle or expert: wet lab (co-scientist, Robin), expert grading (Aletheia, Cogentic, Kosmos). The 2026 survey orders verification as a ladder with sound formal verifiers at the top, then executable tests and physical oracles, with human judgement and model opinion at the bottom. — [arXiv 2608.05179](https://arxiv.org/html/2608.05179)

Survival rates
- Aletheia, Erdős problems: about 700 attempted, 212 passed its own verifier, 200 graded by humans, 63 technically correct (31.5%), 13 meaningfully correct (6.5%), 2 autonomous novel resolutions. So about 68.5% of what the internal verifier passed was fundamentally flawed. — [arXiv 2602.10177](https://arxiv.org/html/2602.10177v3)
- Aletheia, FirstProof: candidates for 6 of 10 problems, 1 judged publication-grade. — [arXiv 2602.10177](https://arxiv.org/html/2602.10177v3)
- CodeScientist: 6 of 19 candidate discoveries survived external review, code review and replication. — [arXiv 2503.22708](https://arxiv.org/abs/2503.22708)
- Kosmos: 79.4% of 102 sampled statements supported; 57.9% for interpretation statements. — [arXiv 2511.02824](https://arxiv.org/html/2511.02824v2)
- AI Scientist-v2: 1 of 3 submitted papers accepted at a workshop, from about 40 generated ideas. — [arXiv 2504.08066](https://arxiv.org/html/2504.08066)
- AI Scientist v1: 7 of 12 experiments ran; 4 of those 7 manuscripts had incorrect or hallucinated numbers. — [arXiv 2502.14297](https://arxiv.org/abs/2502.14297); [arXiv 2611.10791](https://arxiv.org/html/2611.10791)
- Problem mining reported in the swarm preprint: 6,500 problems mined from 51,000 papers, 77 selected, 15 expert-reviewed, one already known. — [arXiv 2609.35719](https://arxiv.org/html/2609.35719)
- Lean is not a full guard: the swarm preprint reports that in one swarm 34 of 71 tasks passed through a definition shortcut and an audit rejected 19 of 44 compiled proofs; a proof can match a statement that is wrong or trivial. — [arXiv 2609.35719](https://arxiv.org/html/2609.35719)
- Cogentic reports no share of drafts surviving verification. — [arXiv 2609.40324v2](https://arxiv.org/html/2609.40324v2)

What makes verification work or fail
- Detection of four planted pitfalls by an LLM auditor: 55% accuracy from the paper alone (F1 0.51, near chance) against 82% with paper, logs and code (F1 0.81). A second study (Luo et al. 2026, as cited) gives 53.7% against 81.5%. — [arXiv 2509.08713](https://arxiv.org/html/2509.08713); [arXiv 2611.10791](https://arxiv.org/html/2611.10791)
- Misread problem statements were the largest single cause of loss in Aletheia's Erdős run (50 of 63 technically correct answers were vacuous). The authors urge checking the statement before declaring a problem solved. — [arXiv 2601.22401](https://arxiv.org/abs/2601.22401); [arXiv 2602.10177](https://arxiv.org/html/2602.10177v3)
- Verifier blind spots recur and are caught by a different verifier; Cogentic's process advisor reads logs for these and tightens instructions. — [arXiv 2609.40324v2](https://arxiv.org/html/2609.40324v2)
- A 2026 position paper argues outcome-level checks miss cases where the answer is right and the stated mechanism is wrong. — [arXiv 2606.23175](https://arxiv.org/pdf/2606.23175)
- A 2026 position paper warns of "replication laundering", where machine-generated claims feed later machine-generated claims. — [arXiv 2606.04220](https://arxiv.org/pdf/2606.04220)
- Human reading is the bottleneck: Cogentic's authors say the harness produces results faster than they can be read; the swarm preprint lists trusting results when review, not production, is the limit as the first open problem. — [arXiv 2609.40324v2](https://arxiv.org/html/2609.40324v2); [arXiv 2609.35719](https://arxiv.org/html/2609.35719)
- Recommended practice from audits: keep and submit full trace logs and code with every result; disclose the number of attempts and the selection policy. — [arXiv 2509.08713](https://arxiv.org/html/2509.08713); [arXiv 2608.05179](https://arxiv.org/html/2608.05179)

### Inferences
- An internal LLM verifier is a filter, not a certificate. Aletheia's verifier passed 212 candidates of which about two-thirds were flawed on human grading. A harness should label ledger entries as "passed N independent verifiers", not as "true", and should plan for a human or formal check on anything it reports outward.
- The cheapest high-yield check is statement fidelity: before a prover's result is verified for correctness, check that the claim proved is the claim asked for, including the intended (non-trivial) reading. This targets the 50-of-63 vacuous-result loss and the Lean definition-shortcut loss. None of the reviewed harnesses describes this as a separate verifier role, so it is an addition the reader could make.
- Verifiers should be given the working artifacts (derivation steps, code, logs), since paper-only review is near chance. This sits in tension with Aletheia's finding that hiding the generator's thinking helps. A consistent reading: give the verifier the evidence (code, logs, full proof text) and withhold the generator's persuasive narrative and self-assessment.
- Ledger hygiene matters because of laundering: an entry that enters on weak verification is then treated as ground truth by later provers. Cogentic's isolated re-verification of salvaged lemmas, and recording which verifiers passed each entry, limit this. Periodic re-audit of ledger entries by a fresh verifier is a natural extension, though no reviewed source tests it.
- Interpretation is the weakest claim class (Kosmos 57.9%, Robin's 7.5-fold against 1.75-fold). Separating "what was computed or proved" from "what it means" in the ledger, and holding the second class to a stricter standard, follows from those numbers.
- Abstention is a feature: Aletheia answered under 60% of FutureMath problems and was over 82% accurate on those. Letting provers return "no proof found, here is where it broke" and recording that in the record is consistent with both Aletheia and Cogentic.

### Gaps
- No source reports false-accept and false-reject rates for an LLM proof verifier measured against formal or expert ground truth at scale; Aletheia's Erdős funnel is the closest.
- No source compares one verifier against two or more, or same-model against cross-model verifiers, with numbers.
- The Lean shortcut figures (34 of 71; 19 of 44) and the mined-problem funnel come from one preprint (arXiv 2609.35719) that I read in part; primary sources for the individual runs were not retrieved.
- The "hallucination clipping" effect sizes in arXiv 2608.26701 were not in the portion of the page I read.
