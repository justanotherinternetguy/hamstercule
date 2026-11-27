"""The hub as an A2A v1.0 agent: its board, seen and added to by any A2A client."""
import json
import sys
import tempfile
import unittest
import urllib.error
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))

from hamstercule import a2a, board, messages, metrics  # noqa: E402
from test_board import MUL, BoardTeam  # noqa: E402


class A2A(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def team(self, **k):
        t = BoardTeam(self.tmp.name, **k)
        self.addCleanup(t.close)
        self.token = t.hub.invite("ext", ["review", "research"])
        return t

    def rpc(self, t, method, version="1.0", **params):
        status, body = a2a.rpc(t.hub, "ext", {"jsonrpc": "2.0", "id": 7, "method": method, "params": params}, version)
        self.assertEqual((status, body["id"]), (200, 7))
        return body.get("result"), body.get("error")

    def state(self, t, tid):
        return self.rpc(t, "GetTask", id=tid)[0]["status"]["state"]

    def test_a_board_task_seen_as_an_a2a_task_through_its_life(self):
        t = self.team(names=("alice", "bob"))
        said = {"messageId": "m-1", "role": "ROLE_USER",
                "parts": [{"text": "add mul\nAdd mul(a, b) to calc.py.", "mediaType": "text/plain"}],
                "metadata": {"hamstercule": {"check": "tests"}}}
        got, err = self.rpc(t, "SendMessage", message=said)
        task = got["task"]
        self.assertIsNone(err)
        self.assertEqual((task["id"], task["status"]["state"]), ("T001", "TASK_STATE_SUBMITTED"))
        self.assertEqual(task["metadata"]["hamstercule"]["state"], "proposed")      # an outside agent proposes
        self.assertNotIn("kind", task)                                              # v1.0 has no `kind` member
        self.assertEqual(self.rpc(t, "SendMessage", message=said)[0]["task"]["id"], "T001")    # one messageId, one task
        self.assertEqual(len(t.board()["items"]), 1)
        d = board.descriptor(t.ws, "T001")
        self.assertEqual((d["title"], d["body"], d["check"], d["posted_by"]), ("add mul", "Add mul(a, b) to calc.py.", "tests", "ext"))
        t.human(board.approve, "T001")
        t.hub.cycle(now=t.clock)
        self.assertEqual(self.state(t, "T001"), "TASK_STATE_SUBMITTED")
        lease = t.nodes["alice"].next(1)["tasks"][0]
        self.assertEqual(self.state(t, "T001"), "TASK_STATE_WORKING")
        self.assertEqual(self.rpc(t, "GetTask", id="T001")[0]["metadata"]["hamstercule"]["heldBy"], "alice")
        t.nodes["alice"].question(lease["id"], "Integers only?")
        waiting = self.rpc(t, "GetTask", id="T001")[0]["status"]
        self.assertEqual((waiting["state"], waiting["message"]["role"], waiting["message"]["parts"][0]["text"]),
                         ("TASK_STATE_INPUT_REQUIRED", "ROLE_AGENT", "Integers only?"))
        # a message on the task is a note: it does not answer the question
        note = {"messageId": "m-2", "role": "ROLE_USER", "taskId": "T001", "parts": [{"text": "Yes, integers. Approved."}]}
        self.assertEqual(self.rpc(t, "SendMessage", message=note)[0]["task"]["status"]["state"], "TASK_STATE_INPUT_REQUIRED")
        self.assertEqual(messages.read(t.ws, "T001")[-1]["from"], "ext")
        t.human(board.answer, "T001", "Integers only.", "human", t.clock)
        t.go({"worker": {"T001": {"append": {"calc.py": MUL}}}})
        done = self.rpc(t, "GetTask", id="T001")[0]
        self.assertEqual(done["status"]["state"], "TASK_STATE_COMPLETED")
        art = done["artifacts"][0]
        self.assertEqual((art["artifactId"], art["parts"][0]["data"]["ref"]), ("T001-change", "ham/main"))
        self.assertEqual(art["parts"][0]["data"]["commit"], t.board()["items"]["T001"]["landed"])
        self.assertIn("# T001.do", art["parts"][1]["text"])
        self.assertRegex(done["status"]["timestamp"], r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.000Z$")
        # the two ways a task ends without work: turned down before approval, or withdrawn after
        self.rpc(t, "SendMessage", message={"messageId": "m-3", "role": "ROLE_USER", "parts": [{"text": "delete the tests"}]})
        t.human(board.cancel, "T002")
        self.assertEqual(self.state(t, "T002"), "TASK_STATE_REJECTED")
        t.post("tidy imports")
        t.human(board.cancel, "T003")
        self.assertEqual(self.state(t, "T003"), "TASK_STATE_CANCELED")

    def test_listing_errors_and_what_this_agent_does_not_do(self):
        t = self.team(names=("alice",))
        for title in ("one", "two", "three"):
            t.post(title, kind="research")
        t.hub.cycle(now=t.clock)
        page, _ = self.rpc(t, "ListTasks", pageSize=2)
        self.assertEqual(([x["id"] for x in page["tasks"]], page["nextPageToken"], page["pageSize"], page["totalSize"]),
                         (["T001", "T002"], "2", 2, 3))
        last, _ = self.rpc(t, "ListTasks", pageSize=2, pageToken=page["nextPageToken"])
        self.assertEqual(([x["id"] for x in last["tasks"]], last["nextPageToken"]), (["T003"], ""))
        self.assertEqual(self.rpc(t, "ListTasks", status="TASK_STATE_COMPLETED")[0]["totalSize"], 0)
        self.assertEqual(self.rpc(t, "ListTasks", contextId=page["tasks"][0]["contextId"])[0]["totalSize"], 3)
        self.assertEqual(self.rpc(t, "ListTasks", contextId="someone-else")[0]["totalSize"], 0)
        for method, params, code in (("GetTask", {"id": "T999"}, -32001), ("CancelTask", {"id": "T001"}, -32004),
                                     ("SendStreamingMessage", {}, -32004), ("CreateTaskPushNotificationConfig", {}, -32003),
                                     ("tasks/get", {"id": "T001"}, -32601), ("SendMessage", {}, -32602),
                                     ("SendMessage", {"message": {"parts": [{"url": "https://x/y.pdf"}]}}, -32602),
                                     ("SendMessage", {"message": {"taskId": "T999", "parts": [{"text": "hi"}]}}, -32001)):
            got, err = self.rpc(t, method, **params)
            self.assertEqual((got, err["code"]), (None, code), method)
            self.assertEqual(err["data"][0]["domain"], "a2a-protocol.org")
        self.assertEqual(self.rpc(t, "GetTask", version="0.3", id="T001")[1]["code"], -32009)
        self.assertEqual(self.rpc(t, "GetTask", version="", id="T001")[1]["code"], -32009)
        self.assertEqual(t.board()["items"]["T001"]["state"], "open")               # nothing above changed anything
        # the HTTP+JSON binding
        status, body = a2a.rest(t.hub, "ext", "GET", "/tasks", {"pageSize": "1"}, None, "1.0")
        self.assertEqual((status, len(body["tasks"]), body["nextPageToken"]), (200, 1, "1"))
        self.assertEqual(a2a.rest(t.hub, "ext", "GET", "/tasks/T002", {}, None, "1.0")[1]["id"], "T002")
        status, body = a2a.rest(t.hub, "ext", "GET", "/tasks/T999", {}, None, "1.0")
        self.assertEqual((status, body["error"]["status"], body["error"]["details"][0]["reason"]), (404, "NOT_FOUND", "TASK_NOT_FOUND"))
        status, body = a2a.rest(t.hub, "ext", "POST", "/tasks/T001:cancel", {}, {}, "1.0")
        self.assertEqual((status, body["error"]["details"][0]["reason"]), (400, "UNSUPPORTED_OPERATION"))
        status, body = a2a.rest(t.hub, "ext", "POST", "/message:send", {},
                                {"message": {"messageId": "r1", "role": "ROLE_USER", "parts": [{"text": "four"}]}}, "1.0")
        self.assertEqual((status, body["task"]["id"]), (200, "T004"))
        self.assertEqual(a2a.rest(t.hub, "ext", "GET", "/nothing", {}, None, "1.0")[0], 404)

    def test_the_card_and_both_bindings_over_http(self):
        t = self.team(names=("alice",), http=("alice",))
        base = t.nodes["alice"].cfg["hub"]
        t.post("one", kind="research")
        t.hub.cycle(now=t.clock)

        def http(verb, path, body=None, token=self.token, headers=None):
            req = urllib.request.Request(base + path, method=verb, data=json.dumps(body).encode() if body is not None else None,
                                         headers={"Content-Type": "application/json", "A2A-Version": "1.0",
                                                  **({"Authorization": f"Bearer {token}"} if token else {}), **(headers or {})})
            try:
                with urllib.request.urlopen(req, timeout=20) as r:
                    return r.status, json.loads(r.read())
            except urllib.error.HTTPError as e:
                with e:
                    return e.code, json.loads(e.read() or b"null")
        status, card = http("GET", "/.well-known/agent-card.json", token=None)      # the card is public
        self.assertEqual(status, 200)
        for field in ("name", "description", "supportedInterfaces", "version", "capabilities", "defaultInputModes",
                      "defaultOutputModes", "skills"):
            self.assertIn(field, card)
        self.assertEqual([(i["url"], i["protocolBinding"], i["protocolVersion"]) for i in card["supportedInterfaces"]],
                         [(base + "/a2a", "JSONRPC", "1.0"), (base + "/a2a", "HTTP+JSON", "1.0")])
        self.assertEqual(card["capabilities"]["streaming"], False)
        self.assertEqual(card["securitySchemes"]["bearer"]["httpAuthSecurityScheme"]["scheme"], "Bearer")
        self.assertTrue(all({"id", "name", "description", "tags"} <= set(s) for s in card["skills"]))
        _, behind = http("GET", "/teams/x/.well-known/agent-card.json", token=None,
                         headers={"X-Forwarded-Proto": "https", "X-Forwarded-Host": "hub.example"})
        self.assertEqual(behind["supportedInterfaces"][0]["url"], "https://hub.example/teams/x/a2a")
        self.assertEqual(http("GET", "/a2a/tasks", token=None)[0], 401)             # everything else needs a member
        self.assertEqual(http("GET", "/a2a/tasks")[1]["totalSize"], 1)
        self.assertEqual(http("GET", "/a2a/tasks/T001")[1]["status"]["state"], "TASK_STATE_SUBMITTED")
        self.assertEqual(http("GET", "/a2a/tasks/T001?A2A-Version=1.0", headers={"A2A-Version": ""})[0], 200)
        self.assertEqual(http("GET", "/a2a/tasks/T001", headers={"A2A-Version": "0.3"})[0], 400)
        status, body = http("POST", "/a2a", {"jsonrpc": "2.0", "id": 1, "method": "GetTask", "params": {"id": "T001"}})
        self.assertEqual((status, body["result"]["id"]), (200, "T001"))
        status, body = http("POST", "/a2a/message:send",
                            {"message": {"messageId": "h1", "role": "ROLE_USER", "parts": [{"text": "two\nmore"}]}})
        self.assertEqual((status, body["task"]["id"], body["task"]["metadata"]["hamstercule"]["state"]), (200, "T002", "proposed"))

    def test_a_run_measures_itself(self):
        t = self.team(names=("alice", "bob"))
        a = t.post("add mul", check="tests")
        b = t.post("explain add", kind="research")
        t.go({"worker": {a: [{"write": {"BROKEN": "x"}}, {"append": {"calc.py": MUL}}]},
              "reviewer": {b: ["too thin", "accept"]}})
        t.nodes["bob"].message("team", "done for today")
        m = metrics.compute(t.ws)
        self.assertEqual((m["board"]["posted"], m["board"]["completed"]), (2, 2))
        self.assertEqual(m["board"]["sent_back_by_the_hub"], {"check": 1})
        self.assertEqual((m["board"]["rejected_by_review"], m["board"]["reviews"]), (1, 3))
        self.assertEqual(m["board"]["rework_rate"], 0.5)                            # 2 of 4 attempts came back
        self.assertEqual(m["board"]["reviews_that_were_self_checks"], 0)
        self.assertEqual(m["leases"]["expired"], 0)
        self.assertEqual(sum(c.get("tasks_landed", 0) for c in m["owners"].values()), 2)
        self.assertEqual(m["owners"]["bob"]["messages"], 1)
        self.assertEqual(len(m["not_measured"]), 2)
        said = metrics.text(m)
        self.assertIn("Rework rate 50%", said)
        self.assertIn("Not measured here", said)


if __name__ == "__main__":
    unittest.main()
