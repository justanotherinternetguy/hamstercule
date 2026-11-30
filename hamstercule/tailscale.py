"""Sharing the hub's machine on Tailscale from `ham`, through Tailscale's API: `ham hub invite` shares it with the
person invited, `ham hub remove` takes the share back, `ham hub people` says who accepted.

A share gives that person this one machine and nothing else of the tailnet. Tailscale lets only a person share a
machine, so the API needs an access token of yours: Settings, Keys, "Generate access token" in the admin console.
A scoped token or an OAuth client is refused ("API access token must be user-owned"). That token can do whatever
you can in the admin console, and it expires (within 90 days; `ham` warns two weeks before). It is set once per
machine with `ham hub setup` and kept in ~/.config/hamstercule/tailscale.json, readable only by you. Once it has
expired, or Tailscale refuses it, `ham hub invite` and `ham hub remove` ask for a new one and carry on. Without
one, `ham` says what to share by hand in the admin console instead."""
from __future__ import annotations

import json
import os
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path

from .ws import HamError

CONSOLE = "https://login.tailscale.com/admin"
KEYS_PAGE = f"{CONSOLE}/settings/keys"


class Refused(HamError):
    """Tailscale's API refused the token: it expired, was revoked, or is not a person's own."""


def api_base() -> str:
    return os.environ.get("HAM_TAILSCALE_API", "https://api.tailscale.com/api/v2").rstrip("/")


def cred_path() -> Path:
    return Path(os.environ.get("HAM_CONFIG_DIR") or "~/.config/hamstercule").expanduser() / "tailscale.json"


def credentials() -> dict:
    try:
        return json.loads(cred_path().read_text())
    except (OSError, ValueError):
        return {}


def save_credentials(api_key, expires=None) -> Path:
    path = cred_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump({"api_key": api_key, "expires": expires}, f)
    os.chmod(path, 0o600)
    return path


def token(cred=None) -> str:
    cred = cred or credentials()
    if not cred.get("api_key"):
        raise HamError("Tailscale's API is not set up on this machine: `ham hub setup`")
    return cred["api_key"]


def key_info(api_key) -> dict:
    """What Tailscale says of an access token: whether it is limited to some scopes and when it expires. A token
    made with "Generate access token" can do everything, and Tailscale lists that as the scopes "all" and
    "all:read"; a scoped one lists only what it may do (e.g. "devices:core")."""
    key_id = api_key.split("-")[2] if api_key.count("-") >= 3 else ""
    got = _request("GET", f"{api_base()}/tailnet/-/keys/{key_id}", None, {"Authorization": f"Bearer {api_key}"}) or {}
    scopes = got.get("scopes") or []
    return {"expires": got.get("expires"), "scoped": bool(scopes) and "all" not in scopes, "type": got.get("keyType")}


def days_left(now=None):
    """Days until the token expires (below 0 once it has), or None when that is not known."""
    exp = credentials().get("expires")
    try:
        return (time.mktime(time.strptime(exp[:19], "%Y-%m-%dT%H:%M:%S")) - time.timezone - (now or time.time())) / 86400
    except (TypeError, ValueError):
        return None


def expired(now=None) -> bool:
    left = days_left(now)
    return left is not None and left < 0


def expiry_warning(now=None) -> str:
    """A sentence when the token has expired or soon will, else ''."""
    left, exp = days_left(now), str(credentials().get("expires"))[:10]
    if left is None or left >= 14:
        return ""
    if left < 0:
        return (f"the Tailscale access token on this machine expired on {exp}: `ham hub invite` asks for a new one "
                f"(make it at {KEYS_PAGE}), or set it with `ham hub setup`")
    return (f"the Tailscale access token on this machine expires on {exp}, in {int(left)} day(s). After that "
            f"`ham hub invite` asks for a new one; to renew it now, make one at {KEYS_PAGE}, then `ham hub setup`")


def _request(method, url, data=None, headers=None):
    req = urllib.request.Request(url, method=method, data=data, headers=headers or {})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            body = r.read()
            return json.loads(body) if body.strip() else None
    except urllib.error.HTTPError as e:
        with e:
            try:
                why = json.loads(e.read() or b"{}").get("message")
            except ValueError:
                why = None
        if e.code in (401, 403) or "user-owned" in (why or ""):
            raise Refused(f"Tailscale's API refused the token ({e.code}{': ' + why if why else ''}): it has expired or "
                          "been revoked, or it is a scoped one. Sharing a machine needs an access token of your own: "
                          f"{KEYS_PAGE}, Generate access token; then `ham hub setup`")
        raise HamError(f"Tailscale's API answered {e.code}{': ' + why if why else ''}")
    except (urllib.error.URLError, OSError) as e:
        raise HamError(f"cannot reach Tailscale's API: {getattr(e, 'reason', e)}")


def call(method, path, body=None):
    data = json.dumps(body).encode() if body is not None else None
    return _request(method, f"{api_base()}{path}", data,
                    {"Authorization": f"Bearer {token()}", **({"Content-Type": "application/json"} if data else {})})


def status() -> dict:
    """`tailscale status --json`, or {} when Tailscale is not here or not running."""
    for exe in ("tailscale", "/Applications/Tailscale.app/Contents/MacOS/Tailscale"):
        try:
            p = subprocess.run([exe, "status", "--json"], capture_output=True, text=True, timeout=20)
        except (OSError, subprocess.TimeoutExpired):
            continue
        try:
            return json.loads(p.stdout) if p.stdout.strip() else {}
        except ValueError:
            return {}
    return {}


def this_device() -> str:
    """This machine's device ID for the API (its stable node ID)."""
    dev = os.environ.get("HAM_TAILSCALE_DEVICE") or (status().get("Self") or {}).get("ID")
    if not dev:
        raise HamError("Tailscale is not running on this machine (`tailscale status`), so it cannot be shared")
    return dev


def configured() -> bool:
    return bool(credentials())


def invites(device=None) -> list:
    got = call("GET", f"/device/{device or this_device()}/device-invites")     # null when there are none
    return got if isinstance(got, list) else (got or {}).get("invites") or (got or {}).get("deviceInvites") or []


def share(email=None, device=None) -> dict:
    """Share this machine with one person. With an email Tailscale sends them the invite; either way the invite's
    link is in `inviteUrl`. An invite to that email already open or accepted is used again, not doubled."""
    device = device or this_device()
    if email:
        for inv in invites(device):
            if str(inv.get("email") or "").lower() == email.lower():
                return inv
    got = call("POST", f"/device/{device}/device-invites", [{"email": email} if email else {}])
    inv = (got[0] if got else {}) if isinstance(got, list) else ((got or {}).get("invites") or [got or {}])[0]
    if not inv.get("id"):
        raise HamError("Tailscale made no invite")
    return inv


def unshare(invite_id):
    """Revoke a share: once revoked, its person cannot reach this machine, even if they had accepted it."""
    try:
        call("DELETE", f"/device-invites/{invite_id}")
    except HamError as e:
        if "answered 404" not in str(e):        # gone already
            raise


def accepted_by(inv) -> str:
    """The Tailscale login that accepted an invite, or '' while nobody has."""
    by = inv.get("acceptedBy") or {}
    return (by.get("loginName") or by.get("email") or "accepted") if inv.get("accepted") or by else ""


def self_login() -> str:
    """The Tailscale login this machine is signed in as."""
    st = status()
    uid = str((st.get("Self") or {}).get("UserID", ""))
    return ((st.get("User") or {}).get(uid) or {}).get("LoginName", "")
