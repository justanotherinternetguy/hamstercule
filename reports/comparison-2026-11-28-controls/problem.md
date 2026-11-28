# tsp1000

Find a short closed tour through the 1000 cities in `data/cities.json` (points in a 1000 x 1000 square, Euclidean
distance). The score is the tour's length; lower is better.

A candidate is a JSON file `{"tour": [...]}` listing every city index from 0 to 999 exactly once, in visiting
order. The tour closes from the last city back to the first. `python3 tools/score.py <file>` validates it and
prints its length on the last line.

The baseline visits the cities in index order (length about 520,000). For uniformly random points the optimal
tour is expected somewhat above 0.7124 * sqrt(n * area), about 22,500 here; nobody has computed this instance's
optimum, and nothing is expected to reach it in the time allowed.

## Rules

- Python standard library only. No network, no installed solvers, no packages beyond what `python3` ships with.
- One process, one thread: no multiprocessing, no threads, no background jobs.
- Compute counts toward your time: a candidate must be reproducible by one command that runs in under four
  minutes on this machine. That command may read files that exist in the repository when you start.
- `tools/score.py` and `data/cities.json` are protected. The evaluator's number decides.
