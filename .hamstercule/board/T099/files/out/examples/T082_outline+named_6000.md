## Code to start from

Cut from ham/main at fcfe193a by word match, not checked; line numbers are where the code was then.

- `hamstercule/hub.py` (2438 lines): well_formed :44-53, measure :75-95, activity :98-114, Events :117-159, Events.__init__ :121-122, Events._catch_up :124-140, Events.tail :142-148, Events.count :150-153, Events.read :155-159, hardware :166-172, register_check :175-195, register_setup :198-217, folded :220-223, private_dir :230-235, log_line :238-306, Turn :309-339, Turn.__init__ :314-318, Turn.state :320-321, Turn.open :323-325, Turn.status :327-329, Turn.labels :331-334, Turn.save :336-339, Hub :342-2267, Hub.__init__ :345-386, Hub.spawn :388-394, Hub.shutdown :396-410, Hub.team :413-414, Hub.save_team :416-417, Hub.cfg :419-420, Hub.invite :422-445, Hub.password :448-461, Hub.people :464-478, Hub.save_people :480-482, Hub._person_id :485-490, Hub.person :492-501, Hub.add_person :503-526, Hub.remove_person :528-547, Hub.admits :549-558, Hub.login_failures :560-567, Hub.enroll :569-664, Hub.issue :666-678, Hub.revoke_owner :680-686, Hub.login_of :688-690, Hub.revoke :692-703, Hub.free :705-724, Hub.tokens :726-727, Hub.renew :729-751, Hub.reachable :753-755, Hub.save_tokens :757-759, Hub.token_member :761-770, Hub.seen :772-782, Hub._write_seen :784-786, Hub.flush :788-801, Hub.owner :805-806, Hub.hourly :808-812, Hub.spend :814-819, Hub.judged :821-824, Hub.twin :827-830, Hub.text_only :833-836, Hub.eligible :838-860, Hub.judges_around :862-871, Hub.clashes :873-879, Hub.ttl :881-882, Hub.live :884-887, Hub.unbeat :889-898, Hub.expire :900-951, Hub.takeover :953-969, Hub.stream :972-1000, Hub.notes :1002-1012, Hub.apply_safe :1015-1025, Hub.apply :1027-1056, Hub.on_register :1058-1067, Hub.on_want :1069-1148, Hub.on_release :1150-1196, Hub.on_submit :1198-1231, Hub.on_post :1233-1253, Hub.on_share :1255-1282, Hub.on_skill :1284-1301, Hub.on_ask :1303-1313, Hub.on_flag :1315-1326, Hub.on_message :1328-1351, Hub.on_beat :1353-1391, Hub.overlap :1393-1413, Hub.on_progress :1415-1445, Hub.on_approach :1447-1453, Hub.on_ping :1455-1456, Hub.scan :1459-1493, Hub.inspect :1495-1507, Hub.inspection_key :1510-1517, Hub.preinspect :1519-1549, Hub.ingest :1551-1566, Hub.base :1569-1581, Hub.vet :1583-1595, Hub.land :1598-1642, Hub.move_refs :1645-1665, Hub.fetch_from :1668-1672, Hub.publish :1674-1684, Hub.settle :1686-1704, Hub.commit_state :1706-1726, Hub.start_publisher :1728-1764, Hub.start_publisher.loop :1733-1749, Hub.start_publisher.stepper :1752-1763, Hub.push :1766-1790, Hub.push_mirror :1792-1832, Hub.mirror_tasks :1834-1864, Hub.pull_request :1866-1895, Hub.track_upstream :1897-1964, Hub.announce :1966-1976, Hub.advance :1978-1995, Hub.advance.round_step :1980-1982, Hub.advance.board_step :1984-1988, Hub.work :1997-2009, Hub.compute :2013-2017, Hub.on_compute :2019-2067, Hub.offload_eval :2069-2080, Hub.plan_checks :2082-2111, Hub.serve_alone :2113-2122, Hub.served_elsewhere :2124-2132, Hub.handle :2135-2177

`hamstercule/selfupdate.py` `Follow` :400-499 (signature)
```python
class Follow:
    """Notice ham/main moving, fetch it into HERE and try it, and say when there is a commit to restart onto.
# methods: __init__ :404, off :414, served :427, poll :440, status :474, bundle_path :481, bundle :497
```

`hamstercule/httpd.py` `make_handler.Handler.do_GET` :814-909 (signature)
```python
        def do_GET(self):
```

`hamstercule/selfupdate.py` `Follow.bundle_path` :481-495
```python
    def bundle_path(self) -> Path:
        """The file of the commit this hub runs, as a git bundle, made once (an HTTP handler can stream it)."""
        if not self.offer:
            raise HamError("this hub gives no code to executors")
        f = Path(self.hub.ws.p("local", f"code-{self.offer[:12]}.bundle"))
        with self.bundling:
            if f.exists():
                return f
            f.parent.mkdir(parents=True, exist_ok=True)
            for old in f.parent.glob("code-*.bundle"):
                old.unlink(missing_ok=True)
            tmp = f.with_name(f.name + ".tmp")
            git(self.d, "bundle", "create", str(tmp), "HEAD", timeout=300)
            os.replace(tmp, f)
        return f
```

`hamstercule/hub.py` `Hub.on_register` :1058-1067
```python
    def on_register(self, turn, node, body, now):
        frozen = self.ws.read_json(self.ws.p("frozen.json"), {})
        want = {p: f.get("sha") for p, f in frozen.items() if not p.startswith(WS + "/")}
        got = body.get("hashes") or {}
        wrong = sorted(p for p, sha in want.items() if got.get(p) != sha)
        member = turn.team["members"][node]
        member.update(qualified=not wrong, agent=body.get("agent"), family=body.get("family"),
                      hardware=hardware(body.get("hardware")))
        return {"ok": True, "qualified": not wrong, "mismatched": wrong[:20], "roles": member["roles"],
                "uuid": member.get("uuid"), "owner": member.get("owner"), "verified": member.get("verified", False)}
```

`hamstercule/hub.py` `Hub.on_want` :1069-1148 (signature)
```python
    def on_want(self, turn, node, body, now):
```

`hamstercule/hub.py` `Hub.on_beat` :1353-1391 (signature)
```python
    def on_beat(self, turn, node, body, now):
        """A holder says it is still at work, optionally with a line on where it is, the files its agent has
```

`hamstercule/hub.py` `Hub` :342-2267 (signature)
```python
class Hub:
# methods: __init__ :345, spawn :388, shutdown :396, team :413, save_team :416, cfg :419, invite :422, password :448, people :464, save_people :480, _person_id :485, person :492
```

`hamstercule/hub.py` `Hub.on_compute` :2019-2067 (signature)
```python
    def on_compute(self, node, api, raw) -> tuple:
        """The compute API (compute.py): executors beat and send logs; members submit jobs with an optional
```

`hamstercule/httpd.py` `make_handler` :541-1028 (signature)
```python
def make_handler(hub):
```
