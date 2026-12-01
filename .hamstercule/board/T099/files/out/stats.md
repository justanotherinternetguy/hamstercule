# T099 pack_stats

## held_out: 13 tasks, 255 hunks

where the hunks lie: {'module level': 0.149, 'class body, outside any method': 0.039, 'function <= 80 lines': 0.643, 'function > 80 lines': 0.165, 'non-python file': 0.004}

| order | k=1 hunks / tasks | k=3 | k=5 | k=10 | first changed function's rank: median, tasks with none |
|---|---|---|---|---|---|
| today | 0.11 / 9 | 0.216 / 12 | 0.251 / 13 | 0.373 / 13 | 1, 0 |
| bm25 | 0.157 / 10 | 0.318 / 13 | 0.431 / 13 | 0.49 / 13 | 1, 0 |
| named | 0.137 / 8 | 0.325 / 12 | 0.384 / 12 | 0.569 / 13 | 1, 0 |

## all: 52 tasks, 841 hunks

where the hunks lie: {'function <= 80 lines': 0.612, 'non-python file': 0.096, 'module level': 0.127, 'function > 80 lines': 0.139, 'class body, outside any method': 0.025}

| order | k=1 hunks / tasks | k=3 | k=5 | k=10 | first changed function's rank: median, tasks with none |
|---|---|---|---|---|---|
| today | 0.105 / 23 | 0.187 / 36 | 0.227 / 39 | 0.29 / 41 | 1, 11 |
| bm25 | 0.111 / 31 | 0.222 / 37 | 0.295 / 41 | 0.335 / 41 | 1.0, 8 |
| named | 0.084 / 25 | 0.212 / 36 | 0.272 / 39 | 0.369 / 41 | 1.0, 8 |

## Held-out tasks: function hits

| task | hunks | where | changed functions | today@3 | named@3 | named top 3 |
|---|---|---|---|---|---|---|
| T074 | 10 | {'module level': 2, 'class body, outside any method': 1, 'function <= 80 lines': 7} | hamstercule/stream.py:Stream.on_claude, hamstercule/stream.py:main, hamstercule/stream.py:replay | 4 | 6 | hamstercule/stream.py:replay; hamstercule/stream.py:main; tests/run.py:main |
| T077 | 17 | {'module level': 2, 'function <= 80 lines': 14, 'function > 80 lines': 1} | hamstercule/metrics.py:agent_lines, hamstercule/metrics.py:agents, hamstercule/metrics.py:agents.totals, hamstercule/metrics.py:compute, tests/test_metrics.py:Compute.test_runs_are_reported_with_what_became_of_their_work | 3 | 4 | hamstercule/hub.py:measure; hamstercule/metrics.py:agents.totals; hamstercule/metrics.py:agent_lines |
| T078 | 6 | {'module level': 3, 'function > 80 lines': 2, 'function <= 80 lines': 1} | hamstercule/metrics.py:agent_lines, hamstercule/metrics.py:compute | 1 | 1 | tests/test_stream.py:program; hamstercule/metrics.py:agent_lines; hamstercule/hub.py:init |
| T075 | 36 | {'module level': 5, 'function <= 80 lines': 22, 'function > 80 lines': 7, 'class body, outside any method': 2} | hamstercule/stream.py:_commands, hamstercule/stream.py:_merge, hamstercule/stream.py:_program, hamstercule/stream.py:_rules_digest, hamstercule/stream.py:_scan ... | 1 | 11 | hamstercule/stream.py:_scan; hamstercule/stream.py:_commands; hamstercule/stream.py:_stage |
| T076 | 22 | {'module level': 4, 'function > 80 lines': 2, 'function <= 80 lines': 13, 'class body, outside any method': 3} | hamstercule/stream.py:_program, hamstercule/stream.py:_rules_digest, hamstercule/stream.py:shell_kinds, tests/test_stream.py:Classify.test_what_v1_could_tell_v2_tells_the_same, tests/test_stream.py:Measure.test_the_classifiers_rules_are_pinned | 2 | 10 | hamstercule/stream.py:_commands; hamstercule/stream.py:_program; hamstercule/stream.py:shell_kinds |
| T081 | 25 | {'module level': 4, 'function <= 80 lines': 21} | hamstercule/selfupdate.py:Follow.bundle, hamstercule/selfupdate.py:Follow.poll, hamstercule/selfupdate.py:Follow.status, hamstercule/selfupdate.py:Keep.__init__, hamstercule/selfupdate.py:Keep.report ... | 0 | 3 | hamstercule/selfupdate.py:trial; hamstercule/selfupdate.py:switch; hamstercule/selfupdate.py:exec_again |
| T082 | 24 | {'function <= 80 lines': 17, 'function > 80 lines': 4, 'module level': 3} | hamstercule/cli.py:cmd_status, hamstercule/httpd.py:agent_card, hamstercule/httpd.py:agents_now, hamstercule/httpd.py:make_handler.Handler.do_GET, hamstercule/httpd.py:status_html ... | 2 | 4 | hamstercule/httpd.py:make_handler.Handler.do_GET; hamstercule/selfupdate.py:Follow.bundle_path; hamstercule/hub.py:Hub.on_register |
| T087 | 29 | {'module level': 4, 'function <= 80 lines': 12, 'function > 80 lines': 13} | hamstercule/codemap.py:_docs, hamstercule/codemap.py:_parse_python, hamstercule/codemap.py:_sanitize_line, hamstercule/codemap.py:_symbols, hamstercule/codemap.py:build ... | 13 | 17 | hamstercule/codemap.py:build; hamstercule/hub.py:Hub.cfg; hamstercule/codemap.py:_parse_python |
| T088 | 14 | {'module level': 3, 'function <= 80 lines': 11} | hamstercule/seed.py:_indexes, hamstercule/seed.py:mentions, hamstercule/seed.py:rank, hamstercule/seed.py:rrf | 4 | 6 | hamstercule/seed.py:rank; hamstercule/seed.py:rrf; tests/test_seed.py:Seed.test_replay |
| T089 | 15 | {'function <= 80 lines': 11, 'non-python file': 1, 'module level': 3} | hamstercule/board.py:issue, hamstercule/instructions.py:section, hamstercule/instructions.py:write, hamstercule/ws.py:Workspace.__init__ | 5 | 7 | hamstercule/board.py:issue; hamstercule/instructions.py:write; hamstercule/metrics.py:arms_of |
| T083 | 34 | {'function <= 80 lines': 23, 'function > 80 lines': 6, 'module level': 2, 'class body, outside any method': 3} | hamstercule/cli.py:cmd_agent, hamstercule/cli.py:main, hamstercule/node.py:Node.ask, hamstercule/node.py:Node.beat, hamstercule/node.py:Node.idle ... | 11 | 11 | hamstercule/cli.py:cmd_agent; hamstercule/node.py:Node.serve; hamstercule/cli.py:cmd_executor |
| T085 | 14 | {'function > 80 lines': 7, 'function <= 80 lines': 6, 'module level': 1} | hamstercule/cli.py:cmd_hub, hamstercule/cli.py:main, hamstercule/httpd.py:code_line, hamstercule/httpd.py:status_json, hamstercule/hub.py:Hub.ahead_of ... | 6 | 0 | hamstercule/hub.py:Hub.record_code; hamstercule/hub.py:Hub.node_codes; hamstercule/selfupdate.py:Keep.commit |
| T084 | 9 | {'module level': 2, 'function <= 80 lines': 6, 'class body, outside any method': 1} | hamstercule/node.py:Node.ask, hamstercule/node.py:Node.prepare, hamstercule/node.py:Node.reprompt, hamstercule/node.py:exclude_locally | 3 | 3 | hamstercule/node.py:Node.prepare; hamstercule/board.py:prompt; hamstercule/render.py:prompt |

## Pre-first-edit reads

| task | reads | median lines | total lines | > 80 lines | test files | in a seed file | touch a function the task changed |
|---|---|---|---|---|---|---|---|
| T057 | 4 | 41.0 | 194 | 1 | 3 | 1 | 2 |
| T060 | 8 | 38.0 | 408 | 1 | 2 | 7 | 5 |
| T061 | 5 | 80 | 488 | 2 | 4 | 1 | 1 |
| T074 | 11 | 26 | 409 | 1 | 1 | 11 | 4 |
| T077 | 5 | 153 | 1020 | 4 | 2 | 5 | 4 |
| T084 | 4 | 52.5 | 509 | 1 | 4 | 3 | 0 |

searches: {'n': 34, 'matches_median': 3.5, 'multi_file': 9, 'no_match': 1}

code2test: held-out {'n': 12, 'top5': 11, 'link': 10, 'link_adds': 0}, all {'n': 37, 'top5': 20, 'link': 22, 'link_adds': 7, 'either': 27}

- T007: changed ['tests/test_handoffs.py', 'tests/test_prompts.py', 'tests/test_rounds.py'], top5 [], linked ['tests/test_agents.py', 'tests/test_rounds.py'], adds ['tests/test_rounds.py']
- T022: changed ['tests/test_board.py'], top5 [], linked ['tests/test_agents.py', 'tests/test_board.py'], adds ['tests/test_board.py']
- T025: changed ['tests/test_agents.py'], top5 [], linked ['tests/test_agents.py', 'tests/test_rounds.py'], adds ['tests/test_agents.py']
- T036: changed ['tests/test_board_more.py'], top5 [], linked ['tests/test_board.py', 'tests/test_board_more.py'], adds ['tests/test_board_more.py']
- T037: changed ['tests/fake_agent.py', 'tests/test_board.py', 'tests/test_team.py'], top5 [], linked ['tests/test_board.py', 'tests/test_board_more.py'], adds ['tests/test_board.py']
- T048: changed ['tests/test_agents.py', 'tests/test_progress.py', 'tests/test_stream.py'], top5 [], linked ['tests/test_agents.py', 'tests/test_board.py'], adds ['tests/test_agents.py']
- T060: changed ['tests/test_seed.py'], top5 [], linked ['tests/test_board.py', 'tests/test_fix_e.py', 'tests/test_rounds.py', 'tests/test_seed.py'], adds ['tests/test_seed.py']
- T089: changed ['tests/test_seed.py'], top5 [], linked ['tests/test_board.py', 'tests/test_fix_d.py', 'tests/test_metrics.py', 'tests/test_rounds.py'], adds []
