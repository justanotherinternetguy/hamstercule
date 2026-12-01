#!/bin/sh
# The seed tests, then the two new ones against the old seed.py (both expected to fail there).
F=.hamstercule/board/T088/files
python3 -m unittest tests.test_seed 2>&1 | tail -4
rm -rf /tmp/t088old && mkdir -p /tmp/t088old && cp -r hamstercule tests /tmp/t088old/ && cp $F/in/seed_old.py /tmp/t088old/hamstercule/seed.py
(cd /tmp/t088old && python3 -m unittest tests.test_seed.Seed.test_a_file_the_title_names_stays_first_over_a_busy_body tests.test_seed.Seed.test_a_task_naming_no_file_finds_the_module_its_docstring_and_history_match 2>&1 | grep -E "^(FAIL|OK|Ran|AssertionError)")
python3 .hamstercule/board/T088/files/probe.py
