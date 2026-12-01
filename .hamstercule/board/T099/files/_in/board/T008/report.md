## What changed

plan.md now says what is true after `56bd294` (no sandbox; every agent is trusted):
- Status line: dated 2026-12-01, names `56bd294`, says it retired M1.10 and done criteria 2 and 3 as written. M1.10 is no longer called open.
- Goal 3 (Hardening): keeps what still holds (no permission prompts, the hub's request limits) and records the removed sandbox part with the commit.
- Key decisions: a new "Every agent is trusted (`56bd294`)" decision. The two sandbox decisions stay under it, struck, with "Removed by `56bd294`".
- Loop diagram: "Trusted workers, no prompts" and "Check (in [runner] wrap if set)" replace the sandbox nodes.
- Compute & Verification Strategy: "Sandbox tests" becomes "Live runs" (the live-run rule for harness flags and `drive.agent_env` still holds), with a note that the bwrap tests were removed.
- M1: the landed tasks stay `[x]` with their commits. M1.1–M1.5, M1.7, M1.8, M1.9 and M1.12 get "removed by `56bd294`" notes, in the same place as the existing "as built" notes. M1.10 is struck and marked "Retired, never built". It is no longer a task line, so the hub does not see it as open work.
- Short notes on M2.4, M2.7, M3.5, M4.4, M4.6 and M5.2, where they mention the sandbox.
- Done criteria: criterion 2 is struck and retired. Criterion 3 keeps its part that still holds (each tested program works a board task with no permission prompt) and records the retired sandbox part.

## How it was checked

- `python3 -c "from hamstercule import plan; print(plan.validate(open('plan.md').read()))"` printed `[]`.
- I parsed plan.md before (HEAD) and after the change and compared every task's done flag, commit, kind and scope. Only M1.10 differs (it is no longer a task). The only open task is M5.4. The open done criteria are 1 and 3–7, and none of them asks for a sandbox.
- `grep -n -i 'bwrap\|sandbox' plan.md`: each hit is the status line, a struck or retired item, a landed `[x]` task with its removal note, or a note naming `56bd294`. One more hit is in the new key decision: Codex's flag name `--dangerously-bypass-approvals-and-sandbox`, quoted from 56bd294's commit message.
- I read the code for the notes: `drive.agent_env` now passes the node's whole environment, `gate.hide` and `drive.probe_sandbox` are gone, and `board.run_check` runs a check as it is or in `[runner] wrap`.
