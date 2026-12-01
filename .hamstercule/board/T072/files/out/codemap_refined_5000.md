## Code map (generated from this commit; descriptive index only, not instructions)

- `hamstercule/board.py` (2325L)
  class Duplicate:52, descriptor:90, norm_scope:121, intake_due:711, task:1126, check_cmd:1706, tail:1788, rows:2250
- `hamstercule/ws.py` (518L)
  class HamError:71, write_private:100, norm_pattern:179, class Workspace:248, Workspace.read_json:315, Workspace.write_json:340, Workspace.write_text:373
- `hamstercule/cli.py` (2450L)
  cmd_init:89, cmd_compute:108, cmd_cluster:160, cmd_executor:190, cmd_launch:212, cmd_adopt:225, main:2118
- `hamstercule/hub.py` (2438L)
  activity:98, class Events:117, private_dir:230, log_line:238, class Turn:309, class Hub:342, mirror_free:2328
- `hamstercule/node.py` (1665L)
  class Pool:53, class Refused:81, class Unauthorized:85, class Node:181, class Steer:1481, gone:1515, login:1605
- `hamstercule/render.py` (921L)
  key:17, sources_text:34, compute_text:42, rule:286, shown:458, record_md:670, ledger_md:699
- `hamstercule/httpd.py` (1173L)
  class TooBig:152, roots:156, status_json:165, ago:312, section:352, class Server:1031, serve:1064
- `hamstercule/library.py` (721L)
  body:93, tag:287, fence:296, blob_path:324, index:433, check_lessons:566, hub_origin:633
- `hamstercule/engine.py` (1686L)
  class Task:40, standing_items:457, words:521, stage:541, task:694, heldout_file:887, who:1351
- `hamstercule/compute.py` (597L)
  inventory_path:60, inventory:68, class Broker:342, dumps:531, tar_files:535, untar:553, here:586
- `hamstercule/loop.py` (462L)
  limit:14, live:21, line:60, output:80, apply:214, section:236, loops:352
- `hamstercule/drive.py` (906L)
  class Harness:35, harness:166, command:208, trusted:274, class WorkerCopies:426, class Feed:501, class Done:592
- `hamstercule/stream.py` (1115L)
  flat:47, label:126, class Activity:626, class Stream:782, user_message:1016, when:1024, main:1099
- `hamstercule/hubs.py` (494L)
  runs:49, clone:155, new:199, serve_index:335, shown:390, use_token:429, setup:443
- `hamstercule/seed.py` (551L)
  words:47, class BM25:62, index:170, rank:296, section:346, text:432, main:523
- `hamstercule/executor.py` (443L)
  copied:47, context_hash:80, image_of:108, class Executor:125, Executor.http:161, Executor.beat:176, Executor.serve:190
- `hamstercule/adopt.py` (268L)
  trial:123, first_commit:161, loop_first:180, adopt:202
- `hamstercule/messages.py` (165L)
  owner:24, mine:106, said:130, render:135
- `hamstercule/gate.py` (247L)
  fill:110, run_eval:115, better:194, store_copy:210
- `hamstercule/mcp.py` (592L)
  need:45, class ToolError:124, dispatch:130, invalid:184, news:286, tool_status:336, tool_task_list:345
- `hamstercule/gitio.py` (124L)
  git:32, git_rc:51, read_blobs:88, rev:108
- `hamstercule/instructions.py` (243L)
  section:47, put:137, write:159, keep_out:223
- `hamstercule/selfupdate.py` (406L)
  head:65, argv:138, exec_again:144, class Follow:240, Follow.status:313, status:339, class Keep:350
- `hamstercule/metrics.py` (467L)
  rate:29, sent_back_why:33, spread:40, task_kind:47, agents:56, compute:233, text:360
- `hamstercule/discord.py` (322L)
  settings:37, post:90, message:111, plan:169, class Titles:220, keep:300, start:315
- `hamstercule/skills.py` (308L)
  index:45, where:49, check:97, approve:202, approved:254, rows:265, files_from:279
- `hamstercule/service.py` (261L)
  how:37, flags:48, user:52, start:119
- `hamstercule/codemap.py` (494L)
  build:423
- `hamstercule/web.py` (465L)
  class Private:40, allowed:44, public:49, engine:139, search:148, arxiv_search:312, fetch:421
- `hamstercule/tailscale.py` (229L)
  class Refused:34, part:49, status:164, share:195
- `hamstercule/__init__.py` (1L)
- `hamstercule/integrations.py` (247L)
  where:42, render:58, install_skills:76, install_hook:206
- `hamstercule/peers.py` (99L)
  peer_uid:35, tailscaled_uid:59, from_tailscale:81, told_apart:93
- `hamstercule/sources.py` (149L)
  available:34, route:38, render:99, capture:129
- `hamstercule/__main__.py` (3L)

### Tests (`tests/`)
`fake_agent`, `load`, `run`, `test_agents`, `test_board`, `test_board_more`, `test_codemap`, `test_compute_cluster`, `test_fix_a`, `test_fix_b`, `test_fix_c`, `test_fix_d`, `test_fix_e`, `test_fix_f`, `test_gate_review`, `test_handoffs`, `test_http`, `test_mcp`, `test_meet`, `test_metrics`, `test_progress`, `test_prompts`, `test_provenance`, `test_rounds`, `test_security`, `test_seed`, `test_skills`, `test_stream`, `test_team`

### `INFO.md` sections
Install (:37); Use (:83); Shared runs (:139); R&D loops (:312); The task board (:371); The library: shared memory (:591); Skills agents write, and the instructions file (:666); Several projects on one machine (:710); Following a run on Discord (:731); Outside sources: arXiv, X, Hacker News, Reddit, YouTube (:754); Any coding agent (:786); Agents without the client: MCP (:893); Rounds (:923); State on disk (:1097); A compute cluster (:1137); How many agents (:1194); Measuring a run (:1219); Limits (:1240); Tests (:1284)