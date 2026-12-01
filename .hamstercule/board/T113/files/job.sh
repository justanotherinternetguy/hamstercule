#!/bin/sh
# T113 check: the seed tests, then the pack replay over ham/main 53bc0b3's landed tasks.
set -x
python3 --version
python3 tests/test_seed.py -v 2>&1 | tail -40
python3 -m hamstercule.seed replay --repo .hamstercule/board/T113/files/_in/repo.bundle \
  --board .hamstercule/board/T113/files/_in/board --out .hamstercule/board/T113/files/out/replay_plain.json > /dev/null
python3 -m hamstercule.seed replay --repo .hamstercule/board/T113/files/_in/repo.bundle \
  --board .hamstercule/board/T113/files/_in/board --pack 6000 --out .hamstercule/board/T113/files/out/replay_pack6000.json
