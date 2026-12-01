#!/bin/sh
# Run one test_team test 5 times with this change, and 5 times on the integration branch without it.
T=test_team.ServedCode.test_joining_with_an_address_and_a_password_and_working_through_the_hub_alone
here=$(pwd); base=${TMPDIR:-/tmp}/base
cp -r "$here" "$base" && (cd "$base" && patch -s -R -p1 < .hamstercule/board/T013/files/t013.patch) || exit 1
for d in "$here" "$base"; do
  ok=0; for i in 1 2 3 4 5; do (cd "$d" && python3 tests/run.py -j 1 $T >/dev/null 2>&1) && ok=$((ok+1)); done
  echo "$d: $ok/5 passed"
done
