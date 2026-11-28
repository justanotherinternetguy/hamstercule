# Full rounds against the two controls: stopped early

2026-11-28, `main` at `8cd2573`. Three setups on a shortest-tour problem, three provers, Sonnet, four rounds
planned. Stopped at the owner's word before it finished, so this is not a result.

- **Pilot, 200 cities** (`tsp200-pilot.txt`): every setup reached the same tour, 10,859.834, very probably the
  optimum. Agent calls to reach it: 12 ("random"), 21 ("independent"), 44 (full rounds, which lost one draft to a
  stalled agent). One run each. The full-rounds run was cut short in round 4 by my moving its folder.
- **1,000 cities** (`tsp1000-stopped-at-half.txt`): six runs stopped in round 2 or 3. Best verified tours:
  full rounds 23,062 and 23,136; "independent" 23,088 and 23,137; "random" 23,195 and 23,141. The two full-rounds
  runs differ from each other by as much as the setups differ, so nothing separates them.
- Full rounds used about 16 agent calls a round, the controls 12 to 13.
- In both 1,000-city full-rounds runs the round-1 champion came from the exploring slot.
- Every prover in every setup used the same method family (iterated local search with 2-opt and Or-opt).
- A control round also got the stall ladder's combining slot, which it should not have.
