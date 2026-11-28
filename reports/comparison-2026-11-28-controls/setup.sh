#!/bin/sh
# setup.sh <arm> <n>: a fresh copy of the problem, configured for one arm of the comparison
set -e
S=$(dirname "$(readlink -f "$0")"); H=/home/thinkies/NewGit/hamstercule; arm=$1; n=$2; D=$S/main/$arm-$n
rm -rf "$D"; mkdir -p "$D"; cp -r "$S/${TEMPLATE:-template1000}" "$D/proj"; cd "$D/proj"; git init -q
$H/bin/ham init --name tsp1000 --mode min --eval 'python3 tools/score.py {artifact}' > /dev/null
cp problem.md .hamstercule/problem.md
ARM=$arm python3 - <<'PY'
import os
from pathlib import Path
p = Path(".hamstercule/config.toml"); s = p.read_text()
control = {"full": "", "independent": "independent", "random": "random"}[os.environ["ARM"]]
for old, new in (('protected = []', 'protected = ["tools/score.py", "data/cities.json"]'),
                 ('rounds = 6', 'rounds = 4'), ('survey = ["internal", "external"]', 'survey = []'),
                 ('max_ledger_entries = 6', 'max_ledger_entries = 3'),
                 ('prover_minutes = 45', 'prover_minutes = 6'), ('verifier_minutes = 20', 'verifier_minutes = 5'),
                 ('control = "" ', f'control = "{control}" '),
                 ('[models]', '[models]\ndefault = { model = "sonnet" }'),
                 ('args = ["--permission-mode", "acceptEdits"]', 'args = ["--permission-mode", "acceptEdits", "--plugin-dir", "/home/thinkies/NewGit/hamstercule"]'),
                 ('task_timeout = 10800', 'task_timeout = 1500')):
    assert s.count(old) == 1, old
    s = s.replace(old, new)
p.write_text(s)
PY
git add -A; git commit -qm init
$H/bin/ham freeze > /dev/null; $H/bin/ham baseline baseline.json
