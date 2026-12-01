# Baseline detail

Observed attempts, not confirmed filesystem effects. First edit is the first recognized edit relative to first timestamped log event; n/a means unavailable. Runtime is provider result duration_ms, not lease-to-submit. R/S/E/X/O/U/M are mutually exclusive read/search/edit/run/other/unknown/mixed categories.

| Program | Log | Calls | R | S | E | X | O | U | M | First edit s | Provider runtime s |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| claude | T001.do.1.json | 115 | 14 | 3 | 1 | 0 | 1 | 30 | 66 | 171.788 | 362.466 |
| claude | T002.do.1.json | 60 | 6 | 4 | 0 | 0 | 0 | 17 | 33 | 73.506 | 542.359 |
| claude | T008.do.1.json | 10 | 1 | 0 | 0 | 0 | 0 | 3 | 6 | n/a | 112.648 |
| claude | T010.do.1.json | 8 | 0 | 0 | 0 | 0 | 0 | 4 | 4 | n/a | 61.049 |
| claude | T013.do.1.json | 59 | 7 | 2 | 11 | 0 | 1 | 13 | 25 | 270.371 | 1245.632 |
| claude | T013.do.2.json | 31 | 7 | 0 | 0 | 0 | 0 | 10 | 14 | 40.679 | 246.046 |
| claude | T014.do.1.json | 11 | 1 | 0 | 0 | 0 | 0 | 2 | 8 | n/a | 87.423 |
| claude | T016.do.1.json | 6 | 0 | 0 | 0 | 0 | 0 | 1 | 5 | n/a | 32.316 |
| claude | T017.do.1.json | 80 | 15 | 3 | 18 | 0 | 0 | 14 | 30 | 391.906 | 898.194 |
| claude | T020.do.1.2.json | 83 | 12 | 0 | 10 | 0 | 0 | 33 | 28 | 79.757 | 944.709 |
| claude | T020.do.1.json | 89 | 10 | 1 | 39 | 0 | 0 | 8 | 31 | 150.888 | n/a |
| claude | T030.do.1.json | 12 | 2 | 0 | 0 | 0 | 0 | 2 | 8 | n/a | 62.446 |
| claude | T032.do.1.json | 27 | 3 | 1 | 1 | 0 | 0 | 5 | 17 | 144.37 | 158.739 |
| claude | T033.do.1.json | 14 | 2 | 0 | 1 | 0 | 0 | 2 | 9 | 104.472 | 114.723 |
| claude | T036.do.1.json | 36 | 6 | 1 | 1 | 0 | 0 | 10 | 18 | 97.415 | 286.778 |
| claude | T037.do.1.json | 64 | 12 | 2 | 0 | 0 | 0 | 25 | 25 | n/a | 496.528 |
| claude | T038.do.1.json | 17 | 1 | 0 | 0 | 0 | 0 | 4 | 12 | n/a | 92.718 |
| claude | T041.do.1.json | 5 | 1 | 0 | 0 | 0 | 0 | 2 | 2 | n/a | 34.087 |
| claude | T045.do.1.json | 23 | 1 | 0 | 0 | 0 | 0 | 8 | 14 | n/a | 174.05 |
| claude | T046.do.1.2.json | 38 | 4 | 3 | 7 | 0 | 1 | 3 | 20 | 114.301 | 429.069 |
| claude | T046.do.1.json | 53 | 10 | 1 | 4 | 0 | 0 | 14 | 24 | 176.735 | n/a |
| claude | T048.do.1.json | 45 | 14 | 0 | 1 | 0 | 0 | 11 | 19 | 204.834 | 430.951 |
| codex | T004.do.1.2.json | 11 | 1 | 0 | 0 | 1 | 0 | 4 | 5 | n/a | n/a |
| codex | T004.do.1.json | 9 | 2 | 2 | 0 | 0 | 0 | 1 | 4 | n/a | n/a |
| codex | T004.do.2.json | 9 | 1 | 0 | 0 | 0 | 0 | 4 | 4 | n/a | n/a |
| codex | T005.do.1.json | 13 | 4 | 3 | 0 | 0 | 4 | 1 | 1 | n/a | n/a |
| codex | T006.do.1.json | 10 | 1 | 0 | 2 | 0 | 2 | 2 | 3 | n/a | n/a |
| codex | T011.do.1.json | 6 | 0 | 1 | 0 | 0 | 0 | 1 | 4 | n/a | n/a |
| codex | T012.do.1.json | 12 | 0 | 0 | 2 | 0 | 0 | 2 | 8 | n/a | n/a |
| codex | T013.do.1.json | 16 | 4 | 2 | 1 | 1 | 1 | 0 | 7 | n/a | n/a |
| codex | T018.do.1.json | 27 | 3 | 2 | 6 | 2 | 2 | 1 | 11 | n/a | n/a |
| codex | T019.do.1.json | 9 | 1 | 0 | 2 | 1 | 1 | 0 | 4 | n/a | n/a |
| codex | T021.do.2.json | 17 | 0 | 5 | 2 | 1 | 0 | 2 | 7 | n/a | n/a |
| codex | T022.do.1.json | 17 | 0 | 1 | 3 | 0 | 0 | 0 | 13 | n/a | n/a |
| codex | T023.do.1.2.json | 3 | 0 | 0 | 0 | 0 | 0 | 0 | 3 | n/a | n/a |
| codex | T023.do.1.json | 6 | 1 | 1 | 0 | 0 | 0 | 1 | 3 | n/a | n/a |
| codex | T025.do.1.json | 16 | 1 | 0 | 6 | 2 | 0 | 0 | 7 | n/a | n/a |
| codex | T026.do.2.json | 10 | 1 | 0 | 3 | 1 | 1 | 1 | 3 | n/a | n/a |
| codex | T027.do.1.json | 15 | 1 | 0 | 4 | 2 | 0 | 1 | 7 | n/a | n/a |
| codex | T028.do.1.json | 13 | 1 | 1 | 3 | 1 | 1 | 0 | 6 | n/a | n/a |
| codex | T029.do.1.2.json | 11 | 6 | 1 | 2 | 0 | 2 | 0 | 0 | n/a | n/a |
| codex | T029.do.1.json | 11 | 0 | 0 | 2 | 1 | 2 | 1 | 5 | n/a | n/a |
| codex | T029.do.2.json | 10 | 3 | 1 | 2 | 0 | 2 | 0 | 2 | n/a | n/a |
| codex | T031.do.1.json | 18 | 5 | 3 | 1 | 0 | 5 | 0 | 4 | n/a | n/a |
| codex | T034.do.1.json | 22 | 4 | 0 | 6 | 2 | 0 | 0 | 10 | n/a | n/a |
| codex | T034.do.2.json | 24 | 8 | 1 | 3 | 1 | 2 | 1 | 8 | n/a | n/a |
| codex | T044.do.1.json | 19 | 2 | 0 | 4 | 2 | 0 | 2 | 9 | n/a | n/a |
| codex | T049.do.1.json | 18 | 1 | 0 | 2 | 0 | 2 | 2 | 11 | n/a | n/a |
| agy | T003.do.1.json | 22 | 15 | 7 | 0 | 0 | 0 | 0 | 0 | n/a | n/a |
| agy | T007.do.1.json | 67 | 38 | 12 | 8 | 0 | 0 | 4 | 5 | n/a | n/a |
| agy | T009.do.1.json | 31 | 16 | 4 | 6 | 2 | 0 | 0 | 3 | n/a | n/a |
| agy | T015.do.1.json | 37 | 17 | 7 | 7 | 0 | 0 | 2 | 4 | n/a | n/a |
| agy | T017.do.1.json | 91 | 47 | 10 | 28 | 0 | 4 | 0 | 2 | n/a | n/a |
| agy | T020.do.2.json | 85 | 45 | 1 | 20 | 0 | 11 | 6 | 2 | n/a | n/a |
| agy | T021.do.1.json | 44 | 17 | 18 | 5 | 2 | 1 | 1 | 0 | n/a | n/a |
| agy | T024.do.1.json | 34 | 19 | 6 | 1 | 0 | 0 | 2 | 6 | n/a | n/a |
| agy | T026.do.1.json | 35 | 18 | 9 | 2 | 0 | 2 | 1 | 3 | n/a | n/a |
| agy | T035.do.1.json | 27 | 11 | 4 | 8 | 0 | 1 | 3 | 0 | n/a | n/a |
| agy | T042.do.1.json | 51 | 26 | 11 | 4 | 0 | 1 | 6 | 3 | n/a | n/a |
| agy | T043.do.1.json | 11 | 7 | 1 | 0 | 0 | 1 | 1 | 1 | n/a | n/a |
| agy | T048.do.2.json | 71 | 35 | 14 | 17 | 1 | 0 | 0 | 4 | n/a | n/a |

## Hub lease windows

First-file delay is heartbeat receipt minus lease time. It may include a failed edit or a temporary file. Repeated leases and cross-node takeovers are separate rows; no zero is substituted for missing calls.

| Task | Program / node | Lease epoch | Submitted after s | Observed calls | First files after s |
|---|---|---:|---:|---:|---:|
| T001.do | claude / claude-laptop-3dcff640 | 1796127786 | 364 | 115 | 363 |
| T002.do | claude / claude-laptop-3dcff640 | 1796127786 | 545 | 56 | n/a |
| T003.do | agy / agy-laptop-d7271a4f | 1796127986 | n/a | 21 | n/a |
| T004.do | codex / codex-laptop-7104f128 | 1796128096 | n/a | 8 | n/a |
| T004.do | codex / codex-laptop-7104f128 | 1796128326 | 146 | 8 | n/a |
| T005.do | codex / codex-laptop-7104f128 | 1796128031 | 65 | 12 | n/a |
| T006.do | codex / codex-laptop-7104f128 | 1796128151 | 82 | 5 | 45 |
| T008.do | claude / claude-laptop-3dcff640 | 1796128170 | 116 | 9 | n/a |
| T009.do | agy / agy-laptop-d7271a4f | 1796128233 | 200 | 29 | n/a |
| T007.do | agy / agy-laptop-d7271a4f | 1796128331 | 702 | 65 | n/a |
| T010.do | claude / claude-laptop-3dcff640 | 1796128502 | 65 | n/a | n/a |
| T011.do | codex / codex-laptop-7104f128 | 1796128502 | n/a | 2 | n/a |
| T012.do | codex / codex-laptop-7104f128 | 1796128575 | 210 | 10 | 71 |
| T013.do | codex / codex-laptop-7104f128 | 1796128575 | n/a | 13 | n/a |
| T014.do | claude / claude-laptop-3dcff640 | 1796128576 | 91 | 10 | n/a |
| T015.do | agy / agy-laptop-d7271a4f | 1796128667 | 388 | 37 | n/a |
| T016.do | claude / claude-laptop-3dcff640 | 1796128720 | 35 | n/a | n/a |
| T013.do | claude / claude-laptop-3dcff640 | 1796128755 | 1249 | 56 | 422 |
| T013.do | claude / claude-laptop-3dcff640 | 1796138749 | 250 | 24 | n/a |
| T017.do | agy / agy-laptop-d7271a4f | 1796129313 | n/a | 90 | n/a |
| T018.do | codex / codex-laptop-7104f128 | 1796129690 | 302 | 20 | 137 |
| T019.do | codex / codex-laptop-7104f128 | 1796129690 | 54 | n/a | n/a |
| T020.do | claude / claude-laptop-3dcff640 | 1796129784 | n/a | 88 | 197 |
| T020.do | claude / claude-laptop-3dcff640 | 1796137640 | 949 | 79 | 244 |
| T021.do | agy / agy-laptop-d7271a4f | 1796129992 | 406 | 44 | n/a |
| T022.do | codex / codex-laptop-7104f128 | 1796130004 | 265 | 12 | 151 |
| T017.do | claude / claude-laptop-3dcff640 | 1796137640 | 903 | 77 | 425 |
| T021.do | codex / codex-laptop-7104f128 | 1796137641 | 115 | 10 | n/a |
| T024.do | agy / agy-laptop-d7271a4f | 1796137681 | 330 | 34 | n/a |
| T025.do | codex / codex-laptop-7104f128 | 1796138012 | 223 | 9 | 74 |
| T026.do | agy / agy-laptop-d7271a4f | 1796138194 | 280 | 35 | n/a |
| T027.do | codex / codex-laptop-7104f128 | 1796138320 | 151 | 10 | 72 |
| T020.do | agy / agy-laptop-d7271a4f | 1796138749 | 916 | 82 | n/a |
| T026.do | codex / codex-laptop-7104f128 | 1796138749 | 91 | 6 | 67 |
| T028.do | codex / codex-laptop-7104f128 | 1796138831 | 100 | 6 | 61 |
| T029.do | codex / codex-laptop-7104f128 | 1796138956 | n/a | 8 | 74 |
| T029.do | codex / codex-laptop-7104f128 | 1796139149 | 0 | n/a | n/a |
| T030.do | claude / claude-laptop-3dcff640 | 1796139042 | 66 | 12 | n/a |
| T031.do | codex / codex-laptop-7104f128 | 1796139216 | 71 | 8 | n/a |
| T032.do | claude / claude-laptop-3dcff640 | 1796139287 | 161 | 24 | n/a |
| T033.do | claude / claude-laptop-3dcff640 | 1796139980 | 117 | 10 | n/a |
| T034.do | codex / codex-laptop-7104f128 | 1796140020 | 408 | 15 | 224 |
| T034.do | codex / codex-laptop-7104f128 | 1796140476 | 140 | 14 | n/a |
| T035.do | agy / agy-laptop-d7271a4f | 1796140020 | 341 | 23 | n/a |
| T041.do | claude / claude-laptop-3dcff640 | 1796140097 | 37 | 4 | n/a |
| T042.do | agy / agy-laptop-d7271a4f | 1796140407 | 467 | 50 | n/a |
| T036.do | claude / claude-laptop-3dcff640 | 1796140664 | 292 | 32 | 132 |
| T044.do | codex / codex-laptop-7104f128 | 1796140847 | 221 | 16 | 139 |
| T037.do | claude / claude-laptop-3dcff640 | 1796141001 | 501 | 62 | n/a |
| T045.do | claude / claude-laptop-3dcff640 | 1796141516 | 177 | 20 | n/a |
| T038.do | claude / claude-laptop-3dcff640 | 1796141576 | 96 | 12 | n/a |
| T046.do | claude / claude-laptop-3dcff640 | 1796141698 | n/a | 46 | 204 |
| T046.do | claude / claude-laptop-3dcff640 | 1796143915 | 432 | 33 | 124 |
| T048.do | claude / claude-laptop-3dcff640 | 1796143915 | 434 | 40 | n/a |
| T048.do | agy / agy-laptop-d7271a4f | 1796144398 | 532 | 68 | n/a |
| T049.do | codex / codex-laptop-7104f128 | 1796144621 | 125 | 12 | 70 |

## Sent back attribution

| Task | Last submitted program / node before return | Reason |
|---|---|---|
| T004 | codex / codex-laptop-7104f128 | conflict |
| T021 | agy / agy-laptop-d7271a4f | check |
| T020 | claude / claude-laptop-3dcff640 | check |
| T013 | claude / claude-laptop-3dcff640 | conflict |
| T026 | agy / agy-laptop-d7271a4f | conflict |
| T029 | codex / codex-laptop-7104f128 | other |
| T034 | codex / codex-laptop-7104f128 | check |
| T048 | claude / claude-laptop-3dcff640 | check |
