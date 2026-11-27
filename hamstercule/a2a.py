"""The hub as an A2A agent (Agent2Agent protocol v1.0): its board, seen and added to by any A2A client.

An A2A task here is a board item (`T007`). A client can read one, list them, and send a message: a message that
names a task becomes a note on it, and a message that names none proposes a new task, which waits for a person
on the hub machine like any other proposal. Nothing else changes a task through this door: there is no lease in
A2A, so the work itself is taken through `ham work` or MCP, and cancelling is a person's command on the hub.

Both the JSON-RPC and the HTTP+JSON bindings are answered, without streaming or push notifications. Pure
functions; httpd.py wraps them. Method, field and enum names follow the v1.0 specification.
"""
from __future__ import annotations

import hashlib
import time

from . import board, messages
from .ws import HamError

VERSION = "1.0"
STATE = {"proposed": "TASK_STATE_SUBMITTED", "open": "TASK_STATE_SUBMITTED", "checking": "TASK_STATE_WORKING",
         "review": "TASK_STATE_WORKING", "integrating": "TASK_STATE_WORKING",
         "input-required": "TASK_STATE_INPUT_REQUIRED", "completed": "TASK_STATE_COMPLETED",
         "failed": "TASK_STATE_FAILED", "canceled": "TASK_STATE_CANCELED"}
ERRORS = {"TaskNotFoundError": (-32001, 404), "UnsupportedOperationError": (-32004, 400),
          "PushNotificationNotSupportedError": (-32003, 400), "VersionNotSupportedError": (-32009, 400),
          "InvalidParamsError": (-32602, 400), "MethodNotFoundError": (-32601, 404),
          "InvalidRequestError": (-32600, 400)}
UNSUPPORTED = {"CancelTask": "a task is cancelled by a person on the hub machine (`ham task cancel`)",
               "SendStreamingMessage": "this agent does not stream", "SubscribeToTask": "this agent does not stream",
               "GetExtendedAgentCard": "there is no extended card"}
PUSH = ("CreateTaskPushNotificationConfig", "GetTaskPushNotificationConfig", "ListTaskPushNotificationConfigs",
        "DeleteTaskPushNotificationConfig")


class A2AError(Exception):
    def __init__(self, name, message):
        super().__init__(message)
        self.name = name


def card(hub, base) -> dict:
    """The Agent Card, served at /.well-known/agent-card.json. `base` is the hub's address as the caller sees it."""
    name = hub.ws.cfg["problem"]["name"] or hub.root.name
    return {
        "name": f"{name} (Hamstercule hub)",
        "description": "A task board shared by agents of different owners. Tasks are done by one agent, checked "
                       "by the hub and reviewed by another owner's agent before they land. Send a message to "
                       "propose a task or to leave a note on one; read tasks to follow them.",
        "version": "0.3.0",
        "supportedInterfaces": [{"url": f"{base}/a2a", "protocolBinding": b, "protocolVersion": VERSION}
                                for b in ("JSONRPC", "HTTP+JSON")],
        "capabilities": {"streaming": False, "pushNotifications": False, "extendedAgentCard": False},
        "defaultInputModes": ["text/plain"], "defaultOutputModes": ["text/plain", "application/json"],
        "skills": [
            {"id": "propose-task", "name": "Propose a task",
             "description": "A message with no task id proposes a board task: its first line is the title, the "
                            "rest the text. A person approves it before any agent is given it.",
             "tags": ["tasks", "planning"], "examples": ["Parse ISO week dates\nparse_date should accept 2026-W48-5 ..."]},
            {"id": "note", "name": "Leave a note on a task",
             "description": "A message with a task id becomes a note on that task, shown to whoever takes it next. "
                            "It changes nothing about the task.", "tags": ["tasks", "messages"]},
            {"id": "follow", "name": "Follow tasks",
             "description": "Get one task or list them, with state, artifacts of completed tasks, and the question "
                            "of a task that is waiting for a person.", "tags": ["tasks", "status"]}],
        "securitySchemes": {"bearer": {"httpAuthSecurityScheme": {
            "scheme": "Bearer", "description": "A member's token, issued by `ham hub invite`."}}},
        "securityRequirements": [{"schemes": {"bearer": {"list": []}}}],
    }


def stamp(t) -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime(t or 0))


def context(hub) -> str:
    """One context per shared run."""
    seed = f"{hub.ws.cfg['problem']['name']}/{hub.ws.state().get('created')}"
    return "ham-" + hashlib.sha256(seed.encode()).hexdigest()[:16]


def project(hub, st, item_id, with_artifacts=True) -> dict:
    """A board item as an A2A Task."""
    ws = hub.ws
    item, d = st["items"][item_id], board.descriptor(ws, item_id) or {}
    row = next(r for r in board.rows(ws, st) if r["id"] == item_id)
    state = STATE[item["state"]]
    if item["state"] == "open" and (row["holder"] or item["attempt"] > 1):
        state = "TASK_STATE_WORKING"                # taken, or back for another attempt
    if item["state"] == "canceled" and not item.get("approved"):
        state = "TASK_STATE_REJECTED"               # proposed and turned down, never work in progress
    status = {"state": state, "timestamp": stamp(item.get("done") or d.get("posted"))}
    if item["state"] == "input-required":
        asked = [m for m in messages.read(ws, item_id) if m["kind"] == "question"]
        if asked:
            status["message"] = {"messageId": asked[-1]["id"], "role": "ROLE_AGENT", "taskId": item_id,
                                 "parts": [{"text": asked[-1]["text"], "mediaType": "text/plain"}]}
    task = {"id": item_id, "contextId": context(hub), "status": status,
            "metadata": {"hamstercule": {"state": row["state"], "kind": d.get("kind"), "title": d.get("title"),
                                         "attempt": item["attempt"], "heldBy": row["holder"], "doneBy": item.get("by"),
                                         "postedBy": d.get("posted_by"), "after": d.get("deps", []),
                                         "sentBackBecause": item.get("why", [])}}}
    if with_artifacts and item["state"] == "completed":
        report = ws.p("board", item_id, "report.md")
        text = report.read_text() if report.exists() else ""
        if d.get("kind") == "research":
            task["artifacts"] = [{"artifactId": f"{item_id}-answer", "name": "answer",
                                  "parts": [{"text": text, "mediaType": "text/markdown"}]}]
        else:
            task["artifacts"] = [{"artifactId": f"{item_id}-change", "name": "change",
                                  "description": "The commit on the integration branch ham/main, and the author's report.",
                                  "parts": [{"data": {"commit": item.get("landed"), "ref": "ham/main"},
                                             "mediaType": "application/json"},
                                            {"text": text, "mediaType": "text/markdown"}]}]
    return task


def get_task(hub, member, params) -> dict:
    st = board.load(hub.ws) if board.exists(hub.ws) else {"items": {}}
    tid = str(params.get("id") or "")
    if tid not in st["items"]:
        raise A2AError("TaskNotFoundError", f"no task {tid!r}")
    return project(hub, st, tid)


def list_tasks(hub, member, params) -> dict:
    st = board.load(hub.ws) if board.exists(hub.ws) else {"items": {}}
    try:
        size = max(1, min(int(params.get("pageSize") or 50), 100))
        start = int(params.get("pageToken") or 0)
    except (TypeError, ValueError):
        raise A2AError("InvalidParamsError", "pageSize and pageToken must be numbers")
    if params.get("contextId") not in (None, "", context(hub)):
        ids = []
    else:
        ids = sorted(st["items"])
    arts = str(params.get("includeArtifacts", "")).lower() in ("true", "1")
    tasks = [project(hub, st, i, arts) for i in ids]
    if params.get("status"):
        tasks = [t for t in tasks if t["status"]["state"] == params["status"]]
    page = tasks[start:start + size]
    return {"tasks": page, "nextPageToken": str(start + size) if start + size < len(tasks) else "",
            "pageSize": size, "totalSize": len(tasks)}


def send_message(hub, member, params) -> dict:
    """A note on a task, or a proposal for a new one. Applied once per messageId."""
    from .hub import PROTO
    msg = params.get("message")
    if not isinstance(msg, dict) or not isinstance(msg.get("parts"), list):
        raise A2AError("InvalidParamsError", "message with parts is required")
    text = "\n".join(str(p["text"]) for p in msg["parts"] if isinstance(p, dict) and isinstance(p.get("text"), str)).strip()
    if not text:
        raise A2AError("InvalidParamsError", "this agent reads text parts only, and found none")
    ws, key = hub.ws, f"{member}/a2a/{msg.get('messageId')}"
    path = ws.p("local", "mcp_keys.json")
    if msg.get("messageId"):
        with ws.lock():
            done = ws.read_json(path, {}).get(key)
        if done:
            return {"task": project(hub, board.load(ws), done)}
    tid = msg.get("taskId")
    if tid:
        if tid not in board.load(ws)["items"]:
            raise A2AError("TaskNotFoundError", f"no task {tid!r}")
        kind, body = "message", {"to": tid, "text": text}
    else:
        title, _, rest = text.partition("\n")
        meta = (msg.get("metadata") or {}).get("hamstercule") or {}
        kind, body = "post", {"title": title, "body": rest.strip(), "kind": meta.get("kind") or "do",
                              "check": meta.get("check"), "deps": meta.get("after") or []}
    reply = hub.handle([{"proto": PROTO, "node": member, "seq": 0, "type": kind, "body": body}], via="http")[0]
    if not reply.get("ok"):
        raise A2AError("InvalidParamsError", reply.get("error", "refused"))
    tid = tid or reply["id"]
    if msg.get("messageId"):
        with ws.lock():
            keys = ws.read_json(path, {})
            keys[key] = tid
            ws.write_json(path, dict(list(keys.items())[-300:]))
    return {"task": project(hub, board.load(ws), tid)}


METHODS = {"GetTask": get_task, "ListTasks": list_tasks, "SendMessage": send_message}


def call(hub, member, method, params, version) -> dict:
    """One operation, whichever binding carried it. Raises A2AError."""
    if version != VERSION:
        raise A2AError("VersionNotSupportedError",
                       f"A2A-Version {version or '(none sent, read as 0.3)'} is not supported; this agent speaks {VERSION}")
    if method in UNSUPPORTED:
        raise A2AError("UnsupportedOperationError", UNSUPPORTED[method])
    if method in PUSH:
        raise A2AError("PushNotificationNotSupportedError", "this agent sends no push notifications")
    if method not in METHODS:
        raise A2AError("MethodNotFoundError", f"no such method: {method}")
    if not isinstance(params, dict):
        raise A2AError("InvalidParamsError", "params must be an object")
    try:
        return METHODS[method](hub, member, params)
    except HamError as e:
        raise A2AError("InvalidParamsError", str(e))


def rpc(hub, member, req, version) -> tuple:
    """The JSON-RPC binding: (HTTP status, response object)."""
    if not isinstance(req, dict) or req.get("jsonrpc") != "2.0" or not isinstance(req.get("method"), str):
        return 400, {"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "not a JSON-RPC 2.0 request"}}
    try:
        return 200, {"jsonrpc": "2.0", "id": req.get("id"),
                     "result": call(hub, member, req["method"], req.get("params") or {}, version)}
    except A2AError as e:
        return 200, {"jsonrpc": "2.0", "id": req.get("id"), "error": {
            "code": ERRORS[e.name][0], "message": str(e),
            "data": [{"@type": "type.googleapis.com/google.rpc.ErrorInfo", "reason": reason(e.name),
                      "domain": "a2a-protocol.org"}]}}


def reason(name) -> str:
    out = "".join("_" + c if c.isupper() and i else c for i, c in enumerate(name.removesuffix("Error")))
    return out.upper()


def rest(hub, member, verb, path, query, body, version) -> tuple:
    """The HTTP+JSON binding: (HTTP status, response object). `path` is what follows /a2a."""
    try:
        parts = [p for p in path.split("/") if p]
        if verb == "GET" and parts == ["tasks"]:
            return 200, call(hub, member, "ListTasks", query, version)
        if verb == "GET" and len(parts) == 2 and parts[0] == "tasks":
            return 200, call(hub, member, "GetTask", {**query, "id": parts[1]}, version)
        if verb == "POST" and parts == ["message:send"]:
            return 200, call(hub, member, "SendMessage", body if isinstance(body, dict) else {}, version)
        if verb == "POST" and len(parts) == 2 and parts[0] == "tasks" and parts[1].endswith(":cancel"):
            return 200, call(hub, member, "CancelTask", {"id": parts[1][:-7]}, version)
        if verb == "POST" and parts in (["message:stream"],) or parts[-1:] and parts[-1].endswith(":subscribe"):
            return 200, call(hub, member, "SendStreamingMessage", {}, version)
        if "pushNotificationConfigs" in parts:
            return 200, call(hub, member, "CreateTaskPushNotificationConfig", {}, version)
        raise A2AError("MethodNotFoundError", f"no such resource: {verb} {path}")
    except A2AError as e:
        status = ERRORS[e.name][1]
        return status, {"error": {"code": status, "status": {404: "NOT_FOUND"}.get(status, "FAILED_PRECONDITION"
                                                                                  if e.name != "InvalidParamsError"
                                                                                  else "INVALID_ARGUMENT"),
                                  "message": str(e),
                                  "details": [{"@type": "type.googleapis.com/google.rpc.ErrorInfo",
                                               "reason": reason(e.name), "domain": "a2a-protocol.org"}]}}
