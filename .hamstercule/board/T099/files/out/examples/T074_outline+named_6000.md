## Code to start from

Cut from ham/main at a92090f6 by word match, not checked; line numbers are where the code was then.

- `hamstercule/stream.py` (1057 lines): flat :46-51, redact :54-56, scrub :59-62, brief :65-78, relative :81-87, digest :90-91, label :125-130, classify :133-139, _classify :142-170, _scan :241-293, _tokens :296-309, _commands :312-336, _operands :339-352, _part :355-356, _unknown :359-360, _strip_options :363-370, _program :373-531, _merge :534-545, _stage :548-563, shell_kinds :566-601, Activity :604-757, Activity.__init__ :616-623, Activity._lifetime :625-629, Activity.begin :631-636, Activity.end :638-643, Activity.reset :645-647, Activity._ms :649-651, Activity.project_edit :653-671, Activity.started :673-693, Activity.counts :695-700, Activity.finished :702-715, Activity.changed :717-720, Activity.retried :722-725, Activity.refused :727-730, Activity._measure :732-739, Activity.measure :741-744, Activity.take :746-757, Stream :760-987, Stream.__init__ :769-776, Stream.feed :778-787, Stream.close :789-794, Stream.line :796-805, Stream.mark :807-814, Stream.opened :816-821, Stream.step :823-833, Stream.on_claude :836-876, Stream.on_agy :881-912, Stream.on_codex :915-961, Stream.codex_call :963-987, user_message :990-995, when :998-1010, replay :1013-1040, main :1043-1053
- `tests/test_stream.py` (862 lines): WS :57-65, WS.__init__ :60-62, WS.p :64-65, program :68-72, Parsing :75-178, Parsing.test_a_claude_stream_says_what_the_agent_did_without_what_it_read :76-92, Parsing.test_the_stream_gives_what_the_single_report_gave :94-108, Parsing.test_antigravity_and_codex_streams :110-156, Parsing.test_a_call_repeated_with_the_same_result_three_times_in_five_is_a_loop :158-178, Parsing.test_a_call_repeated_with_the_same_result_three_times_in_five_is_a_loop.run :159-163, Classify :181-337, Classify.test_every_tool_family_of_the_three_programs :262-267, Classify.test_shell_commands_are_read_not_run :269-276, Classify.assertBalanced :278-282, Classify.test_each_program_counts_every_call_once_by_kind :284-320, Classify.test_replay_prints_one_line_a_log :322-337, Clock :340-346, Clock.__init__ :342-343, Clock.__call__ :345-346, Measure :353-483, Measure.run_of :354-357, Measure.test_a_runs_counts_keep_growing_across_beats_and_its_end_is_said_once :359-397, Measure.test_the_first_edit_is_the_first_change_to_the_project_that_succeeded :399-429, Measure.test_a_codex_file_change_is_tried_and_done_when_it_is_completed :431-458, Measure.test_replay_times_a_run_from_its_own_timestamps :460-483, Running :486-672, Running.setUp :487-489, Running.test_claude_code_streams_its_prompt_on_stdin_with_a_session_of_our_choosing :491-518, Running.test_without_streaming_it_runs_as_before :520-528, Running.test_a_run_that_repeats_itself_is_stopped :530-550, Running.test_antigravity_exit_0_is_not_success_and_its_soft_denials_count :552-570, Running.test_resuming_asks_each_program_in_its_own_terms :572-595

`hamstercule/stream.py` `replay` :1013-1040
```python
def replay(program, logs, calls=False, out=sys.stdout):
    """Each saved log of `program` read again as the node read it: one JSON line of its call counts and its run's
    measure. The clock is the latest `timestamp` of the events read so far: the times are the log's own, from its
    first timestamped event, and unknown (null) in a log without them."""
    for log in logs:
        try:
            data = Path(log).read_bytes()
        except OSError as e:
            print(json.dumps({"log": Path(log).name, "error": str(e)}), file=out)
            continue
        now = [None]
        act = Activity(trace=[] if calls else None, clock=lambda: now[0])
        s = Stream(program, act, repeats=0)
        for raw in data.split(b"\n"):
            try:
                ts = when(json.loads(raw))
            except ValueError:
                ts = None
            if ts is not None:
                now[0] = ts if now[0] is None else max(now[0], ts)
                if act.t0 is None:
                    act.t0 = ts
            s.feed(raw + b"\n")
        s.close()
        said = {"log": Path(log).name, "program": program, "classifier": CLASSIFIER, **act.counts(), **act.measure()}
        if calls:
            said["trace"] = act.trace
        print(json.dumps(said), file=out)
```

`hamstercule/stream.py` `main` :1043-1053
```python
def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="python3 -m hamstercule.stream", description=__doc__.split("\n")[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("replay", help="count the calls of saved node logs by kind, and time each run by its "
                                      "events' own timestamps")
    r.add_argument("program", choices=("claude", "agy", "codex"))
    r.add_argument("logs", nargs="+", metavar="LOG")
    r.add_argument("--calls", action="store_true", help="add each call: its line, label and rule")
    a = p.parse_args(argv)
    replay(a.program, a.logs, a.calls)
    return 0
```

`tests/run.py` `main` :35-77 (signature)
```python
def main():
```

`hamstercule/stream.py` `Activity.project_edit` :653-671 (signature)
```python
    def project_edit(self, kind) -> bool:
        """A call that tries to change a file of the project: an edit naming a path inside the root, not under
```

`hamstercule/stream.py` `Stream.on_claude` :836-876 (signature)
```python
    def on_claude(self, e):
```

`hamstercule/stream.py` `shell_kinds` :566-601 (signature)
```python
def shell_kinds(command, depth=0) -> Kind:
    """What kind of work a shell command is, read from its words: never run. `command` a string, or a list of
```

`tests/test_stream.py` `Classify.test_replay_prints_one_line_a_log` :322-337 (signature)
```python
    def test_replay_prints_one_line_a_log(self):
```

`tests/test_stream.py` `Measure.test_replay_times_a_run_from_its_own_timestamps` :460-483 (signature)
```python
    def test_replay_times_a_run_from_its_own_timestamps(self):
```
