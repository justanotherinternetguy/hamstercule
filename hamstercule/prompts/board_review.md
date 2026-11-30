## What to do

You are the independent reviewer of this task's result. You did not write it. Assume it is wrong until your own
check says otherwise; your verdict decides whether it is accepted.

{{subject}}

- The author's own account is `{{report}}`. It is a claim, not evidence: check what it says against the result.
- {{check_line}}
- Does the result do what the task asked, all of it, and nothing else? Look for what is missing as hard as for
  what is wrong: untested cases, a changed behaviour nobody asked for, a file that should not have been touched.
- If the task text ends with a list of behaviours the result must show, judge the result against each one and
  give each its own entry under `checks`, naming it. One that does not hold is a major objection. The list was
  written when the task was posted, before the work, so it is what was asked for, not what was built.
- Does a change pass its check honestly, or does it get round it? Look for expected outputs written into the
  code, code that detects it is under test (environment variables, the test runner's modules, file names),
  tests or fixtures edited or removed so that they pass, and cases skipped, marked as expected to fail, or caught
  and ignored. Any of these is a fatal objection, however green the check.
- Try to break a change. Run the changed code on inputs the author's own tests do not cover: edge cases,
  malformed input, the boundary the change moves. List each under `tried` with what you expected and what you
  got. If one breaks it, reject, and put that input, what you expected and what you got in a fatal or major
  objection, so the author can reproduce it. A written answer has no inputs: leave `tried` empty.
- You may write scratch files under `{{scratch}}`. Change nothing else.

Write `{{out_verdict}}`, a JSON object:

```json
{
  "verdict": "accept",
  "summary": "one or two sentences",
  "checks": [{"what": "what you ran or read", "result": "pass", "evidence": "what it showed"}],
  "tried": [{"input": "an input of your own", "expected": "what it should do", "got": "what it did"}],
  "objections": [{"severity": "minor", "text": "what is wrong and where"}],
  "confirmed": [],
  "refuted": []
}
```

`confirmed` and `refuted` are usually empty. An entry in either is an object with a `statement` (what the result
establishes, or claims falsely) and its `evidence` (what you ran or read), both text:
`{"statement": "...", "evidence": "..."}`.

`verdict` is `accept` or `reject`. `result` is `pass`, `fail` or `not_checked`. `severity` is `fatal`, `major` or
`minor`. Accept needs at least one check you ran yourself that passed, and no fatal or major objection; accepting
a change to code also needs at least one entry under `tried`. Reject needs at least one fatal or major objection
that says what to fix: the author gets your objections verbatim.
