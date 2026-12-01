#!/bin/sh
# Run with T044's diff (`git show 83ab5f6 --format=`) saved as t044.patch beside this script, then removed.
unset HAM_ROOT
patch -p1 < .hamstercule/board/T037/files/t044.patch && python3 tests/run.py -j 16 2>&1 | tail -15
