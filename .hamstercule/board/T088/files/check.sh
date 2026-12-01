#!/bin/sh
# The new seed tests, the same tests against the old seed.py (expected to fail), and the replay on the landed tasks.
F=.hamstercule/board/T088/files
set -x
python3 -m unittest tests.test_seed -v 2>&1 | tail -15
mkdir -p /tmp/t088old && rm -rf /tmp/t088old/* && cp -r hamstercule tests /tmp/t088old/ && cp $F/in/seed_old.py /tmp/t088old/hamstercule/seed.py
(cd /tmp/t088old && python3 -m unittest -v tests.test_seed.Seed.test_a_file_the_title_names_stays_first_over_a_busy_body tests.test_seed.Seed.test_a_task_naming_no_file_finds_the_module_its_docstring_and_history_match 2>&1 | tail -20)
python3 -m hamstercule.seed replay --repo $F/in/repo.bundle --board $F/in/board --out $F/out/replay_new.json
(cd /tmp/t088old && python3 -m hamstercule.seed replay --repo $OLDPWD/$F/in/repo.bundle --board $OLDPWD/$F/in/board --out $OLDPWD/$F/out/replay_old.json)
