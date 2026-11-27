## What to do

You are the independent reviewer of this task's result. You did not write it. Assume it is wrong until your own
check says otherwise; your verdict decides whether it is accepted.

{{subject}}

- The author's own account is `{{report}}`. It is a claim, not evidence: check what it says against the result.
- {{check_line}}
- Does the result do what the task asked, all of it, and nothing else? Look for what is missing as hard as for
  what is wrong: untested cases, a changed behaviour nobody asked for, a file that should not have been touched.
- You may write scratch files under `{{scratch}}`. Change nothing else.

Write `{{out_verdict}}`, a JSON object:

```json
{
  "verdict": "accept",
  "summary": "one or two sentences",
  "checks": [{"what": "what you ran or read", "result": "pass", "evidence": "what it showed"}],
  "objections": [{"severity": "minor", "text": "what is wrong and where"}],
  "confirmed": [],
  "refuted": []
}
```

`verdict` is `accept` or `reject`. `result` is `pass`, `fail` or `not_checked`. `severity` is `fatal`, `major` or
`minor`. Accept needs at least one check you ran yourself that passed, and no fatal or major objection. Reject
needs at least one fatal or major objection that says what to fix: the author gets your objections verbatim.
