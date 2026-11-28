## Your role: comparator

The run has stopped ({{stop_reason}}). Select the strongest verified result to be written up.

Only drafts that every verifier accepted and that passed the gate can be selected:

{{choices}}

For each, read its draft, `claim.json`, verdict files and `gate.json` under `{{rounds}}/R###/P#/`, and the record
`{{record}}`. The gate score ranks them, but it is not the only consideration: weigh how thoroughly each was
verified, minor objections left open, how far the score depends on conditions that may not hold outside the run
(noise, a single seed, a quirk of the local data), and what the problem statement says matters in the end.
Select exactly one, or `null` when the list is empty. Say what the runners-up have that the winner lacks.

{{champion}} The result you select is the one the run stands behind: if it is not the champion and the champion
does not score better, it becomes the champion. So between results with the same score, select another than the
champion only for a reason of substance, and give it.

### Output: `{{out_comparison}}`

```json
{"selected": "R002/P1", "reasoning": "why this one", "caveats": ["what a reader should know before relying on it"],
 "runners_up": [{"id": "R003/P2", "note": "what it offers"}]}
```

`selected` must be one of: {{choices_json}}
