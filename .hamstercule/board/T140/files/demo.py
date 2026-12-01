"""Print the per-program A/B block text for the synthetic 20-unit fixture of test (b) (10 before, 10 after T119)."""
import sys, tempfile, unittest
from pathlib import Path
sys.path[:0] = [str(Path.cwd()), str(Path.cwd() / "tests")]
import test_metrics
from hamstercule import metrics

t = test_metrics.Arms("test_versions_are_kept_apart")
t.setUp()
T = metrics.AMEND_SPLIT_T
cells = [{"seed": c.startswith("seed_on"), "map": "map_on" in c} for c in metrics.CELLS]
ev = []
for k in range(20):
    arms = cells[k % 4]
    ev += t.run_(k + 1, f"T{200 + k}", arms=arms, fe=(30000 if arms["seed"] else 60000) + 500 * k,
                 difficulty="medium", t=T - 100 + k if k < 10 else T + k)
out = metrics.agent_lines(metrics.mask(metrics.agents(t.ws, ev)))
start = next(i for i, x in enumerate(out) if x.startswith("  claude v2 A/B"))
end = next(i for i, x in enumerate(out) if x.startswith("  all programs"))
print("\n".join(out[start:end]))
t.doCleanups()
