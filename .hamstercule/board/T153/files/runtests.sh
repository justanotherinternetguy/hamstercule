set -x
python3 -m unittest tests.test_codemap tests.test_prompts 2>&1 | tail -20
cp hamstercule/codemap.py /tmp/cm_new.py
cp .hamstercule/board/T153/files/in/codemap_old.py hamstercule/codemap.py
echo "=== old codemap.py against the new test ==="
python3 -m unittest tests.test_codemap.CodeMap.test_symbol_count_never_falls_as_the_budget_rises_from_4500 2>&1 | tail -8
cp /tmp/cm_new.py hamstercule/codemap.py
