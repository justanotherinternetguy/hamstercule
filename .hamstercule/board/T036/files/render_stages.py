"""Run the loop test, keeping each stage's first rendered prompt (loop 1, track a, and loop 2's brainstorm)."""
import os, shutil, sys, unittest
from pathlib import Path
root = Path(__file__).resolve().parents[4]
sys.path[:0] = [str(root / "tests"), str(root)]
out = Path(sys.argv[1]); out.mkdir(parents=True, exist_ok=True)
import test_board_more
from hamstercule import board
orig, kept = board.prompt, set()
def spy(ws, st, t, errors):
    text = orig(ws, st, t, errors)
    tag = (board.descriptor(ws, t.ctx["item"]) or {}).get("loop") or {}
    name = f"L{tag.get('n')}-{tag.get('track') or '-'}-{tag.get('stage')}.md"
    if tag and name not in kept and tag.get("track") in (None, "a"):
        kept.add(name); (out / name).write_text(text)
    return text
board.prompt = spy
os.environ.pop("HAM_ROOT", None)
r = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromName(
    "test_board_more.Behaviours.test_two_tracks_repeat_with_feedback_then_stop"))
print(sorted(kept))
sys.exit(0 if r.wasSuccessful() else 1)
