## What changed

Restored the earlier attempt's orchestrator defaults in ws.DEFAULTS and its commented template entry: Claude sonnet, Codex gpt-6-luna, agy flash, all at low effort. Existing configs inherit these defaults; an explicit orchestrator table replaces them. Other roles are unchanged.

Updated the earlier Codex choice from gpt-5.4-mini to gpt-6-luna. The installed Codex model catalog lists Luna as fast and affordable with low-effort support. OpenAI's current documentation confirms the CLI name and the retirement of GPT-5.4 mini for ChatGPT sign-in: https://learn.chatgpt.com/docs/models .

## How it was checked

Ran two focused tests on pve2-cpu through ham compute run --heavy (job Jdb41cdb273d6): both passed. The board test creates a worker question and checks that the resulting steer task carries the model and effort for all three drivers, then checks explicit config overrides. It also checks that the worker retains its default selection.

The second test is the Git mirror test implicated in the previous rejection; it passed on this worktree. No mirror code or existing checks were changed. Full suite left to the hub as instructed. Output: files/focused-check.txt. No model inference calls were made.
