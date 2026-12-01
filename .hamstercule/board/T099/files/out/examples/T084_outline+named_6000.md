## Code to start from

Cut from ham/main at 9b8daff0 by word match, not checked; line numbers are where the code was then.

- `hamstercule/node.py` (1806 lines): find_node :37-42, Pool :53-89, Pool.__init__ :61-65, Pool.room :67-69, Pool.take :71-78, Pool.give :80-84, Pool.pause :86-89, Refused :92-93, Unauthorized :96-97, read_plain :104-114, clear :117-124, write_plain :127-139, exclude_locally :142-152, link_into :155-160, unpack :166-189, Node :195-1618, Node.__init__ :204-223, Node.__getattr__ :227-233, Node.use :235-242, Node.migrate :244-252, Node.load :254-283, Node.save :285-286, Node.locked :291-327, Node.edit :330-337, Node.leases :339-342, Node.genuine :344-355, Node.sync :358-383, Node.wait_published :385-397, Node.materialise :399-407, Node.archive :409-410, Node.send :413-423, Node._send :425-452, Node.http :454-471, Node.renew :475-493, Node.push_remote :495-496, Node.code_report :499-506, Node.named :509-513, Node.get_code :515-523, Node.net :525-528, Node.register :531-567, Node.setup_here :569-586, Node.score_here :588-601, Node.worktree :603-612, Node.discard :614-629, Node.draft_trees :631-665, Node.next :668-681, Node.idle :683-707, Node.moves_to :709-714, Node.ask :716-750, Node.prepare :752-794, Node.prompt :797-798, Node.submit :800-837, Node.stage :839-869, Node.reprompt :871-876, Node.release :878-886, Node.drop :888-894, Node.unlink :896-914, Node.done_with :916-923, Node.serve :925-1115, Node.serve.unauthorized :934-938, Node.serve.work :940-1021, Node.serve.heard :1023-1025, Node.serve.reached :1027-1031, Node.drain :1117-1142, Node.move :1144-1171, Node.shutdown :1173-1182, Node.refused :1184-1207, Node.headless :1209-1239, Node.headless.remember :1225-1227, Node.sessions :1241-1258, Node.resumable :1260-1275, Node.ready :1277-1290, Node.progress :1292-1297, Node.beat :1299-1320, Node.progress_file :1324-1338, Node.scan :1340-1365, Node.worked :1367-1372, Node.touched :1374-1378, Node.cursor :1381-1393, Node.events :1395-1403, Node.inbox :1405-1408, Node.notes :1410-1417, Node.watch :1419-1451, Node.put_blob :1453-1464, Node.get_blob :1466-1473, Node.compute_run :1475-1537, Node.share :1539-1558, Node.recall :1560-1563, Node.read :1565-1585, Node.message :1587-1590, Node.question :1592-1600, Node.flag :1602-1610, Node.post :1612-1618, Steer :1622-1653, Steer.__init__ :1628-1629, Steer.due :1631-1647, Steer.delivered :1649-1653, gone :1656-1675, describe :1678-1723, auth_env :1726-1729, code_url :1732-1733, clone :1736-1743, login :1746-1763, join :1766-1806
- `tests/test_team.py` (1390 lines): test_git :33-34, sh :37-38, stop :41-48, project :51-63, Team :66-115, Team.__init__ :69-81, Team.add :83-93, Team.events :95-96, Team.play :98-110, Team.close :112-115, Shared :118-906, Shared.setUp :119-121, Shared.team :123-126, Shared.test_three_nodes_work_a_shared_run_to_the_end :128-170, Shared.test_the_http_api_and_the_status_page :172-186, Shared.test_submission_outside_the_allow_list_is_refused :188-225

`hamstercule/node.py` `Node.prepare` :752-794 (signature)
```python
    def prepare(self, lease, held=False, tar=None) -> dict:
        """The worktree and prompt of a lease. A lease this node already holds is left exactly as it is: an agent
```

`hamstercule/board.py` `prompt` :1585-1688 (signature)
```python
def prompt(ws, st, t, errors) -> str:
```

`hamstercule/render.py` `prompt` :133-170
```python
def prompt(ws, st, t, errors) -> str:
    """The complete instructions for one task, written to .hamstercule/prompts/<task id>.md."""
    r = st["round"]
    rd = ws.p("rounds", rid(r))
    lim = ws.cfg["limits"]
    slot = t.ctx.get("slot") or {}
    d = ws.directions().get(slot.get("direction"), {})
    values = {
        "task_id": t.id, "role": t.role, "root": ROOT, "ws": ws.dir, "ham": HAMCMD, "round": r, "R": rid(r),
        "problem": ws.p("problem.md"), "metric": metric_line(ws), "champion": champion_line(st, apart(t)),
        "eval_cmd": ws.cfg["eval"]["cmd"], "record": ws.p("record.md"), "ledger": ws.p("ledger.md"),
        "literature": ws.p("literature"), "rounds": ws.p("rounds"), "rd": rd,
        "prover_minutes": lim["prover_minutes"], "verifier_minutes": lim["verifier_minutes"],
        "outputs": "\n".join(f"- `{p}`" for p in t.outputs.values()),
        "slot": slot.get("slot", ""), "slot_dir": ws.abs(slot["dir"]) if slot else "",
        "work": ws.abs(slot["work"]) if slot else "",
        "note": slot.get("note") or "(none)",
        "direction_id": d.get("id", ""), "direction_title": d.get("title", ""), "direction_claim": d.get("claim", ""),
        "max_provers": ws.cfg["round"]["provers"], "max_entries": ws.cfg["round"]["max_ledger_entries"],
        "protected": ", ".join(ws.cfg["eval"]["protected"]) or "(none listed)",
    }
    for k, p in t.outputs.items():
        values[f"out_{k}"] = p
    values.update(EXTRA.get(t.role, lambda *a: {})(ws, st, t, values))
    values["other_code"] = other_code(ws)
    values["compute"] = compute_text(ws, full=True)
    rec = (st.get("tasks") or {}).get(t.id) or {}
    mine = Path(values["slot_dir"]) / "lessons.json" if t.role == "prover" else None
    from . import messages
    values["closing"] = closing(ws, rules(ws, st, t), rec.get("lessons"), mine,
                                messages.render(ws, t.id, "Where earlier holders of this task left it"))
    body = fill((HERE / "prompts" / f"{t.role}.md").read_text(), values)
    text = fill((HERE / "prompts" / "_frame.md").read_text(), {**values, "body": body})
    if errors:
        text += ("\n\n## This is a retry\n\nA previous attempt at this task left output the harness could not accept:\n\n"
                 + "\n".join(f"- {e}" for e in errors[:12])
                 + "\n\nKeep whatever earlier work is sound (files may already exist at the output paths) and fix these.\n")
    return portable(ws, text, keep=True)
```

`tests/test_node_update.py` `StaleNodeGating.want` :587-590 (signature)
```python
    def want(self, who, code=None):
```
