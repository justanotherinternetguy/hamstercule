"""Searching the web and reading pages, for agents whose own program has no tool for it.

Most agent programs search and fetch on their own (Claude Code, Codex with `web_search="live"`, Antigravity,
Cursor, Droid, Kimi, Amp). Some do not (pi; Qwen Code and Hermes without a search key). `ham search` and
`ham fetch` give every agent the same two things through its shell.

Search needs an engine that answers programs. A keyless page such as DuckDuckGo's often answers a script with a
bot challenge instead, so a member with a key sets one (Brave, Tavily, Exa) or names a SearXNG server they run.
Whatever answers, a challenge, a login wall or an empty page is reported as an error, never as a result."""
from __future__ import annotations

import html
import json
import os
import re
import shutil
import subprocess
import urllib.error
import urllib.parse
import urllib.request
from html.parser import HTMLParser

from .ws import HamError

UA = "Mozilla/5.0 (X11; Linux x86_64; rv:140.0) Gecko/20100101 Firefox/140.0"
TIMEOUT = 25
MAX_BYTES = 15 * 1024 * 1024
BLOCKED = ("verify you are human", "are you a robot", "just a moment...", "checking your browser",
           "attention required! | cloudflare", "access denied", "log in to continue", "sign in to continue",
           "enable javascript and cookies to continue", "unusual traffic", "anomaly-modal")


def _get(url, headers=None, data=None, method=None) -> tuple[int, str, bytes]:
    req = urllib.request.Request(url, data=data, method=method, headers={"User-Agent": UA, **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            return r.status, r.headers.get("Content-Type", ""), r.read(MAX_BYTES)
    except urllib.error.HTTPError as e:
        with e:
            return e.code, e.headers.get("Content-Type", ""), e.read(200_000)
    except (urllib.error.URLError, OSError) as e:
        raise HamError(f"could not reach {urllib.parse.urlsplit(url).netloc}: {getattr(e, 'reason', e)}")


def blocked(text) -> bool:
    low = text[:4000].lower()
    return any(m in low for m in BLOCKED)


# --------------------------------------------------------------------------- search

def engine(environ=os.environ) -> str:
    """Which engine `ham search` uses here, from the keys this member has set."""
    for name, key in (("brave", "BRAVE_API_KEY"), ("tavily", "TAVILY_API_KEY"), ("exa", "EXA_API_KEY"),
                      ("searxng", "SEARXNG_URL")):
        if environ.get(key, "").strip():
            return name
    return "duckduckgo"


def search(query, n=10, environ=os.environ, get=_get) -> dict:
    """{engine, results: [{title, url, snippet}]}. Raises HamError with the fix when nothing usable came back."""
    which, q = engine(environ), str(query).strip()
    if not q:
        raise HamError("usage: ham search WORDS")
    if which == "brave":
        status, _, body = get("https://api.search.brave.com/res/v1/web/search?" + urllib.parse.urlencode({"q": q, "count": min(n, 20)}),
                              {"Accept": "application/json", "X-Subscription-Token": environ["BRAVE_API_KEY"].strip()})
        d = _json(status, body, "Brave")
        rows = [{"title": r.get("title"), "url": r.get("url"), "snippet": r.get("description")}
                for r in (d.get("web") or {}).get("results", [])]
    elif which == "tavily":
        status, _, body = get("https://api.tavily.com/search", {"Content-Type": "application/json",
                              "Authorization": "Bearer " + environ["TAVILY_API_KEY"].strip()},
                              json.dumps({"query": q, "max_results": min(n, 20)}).encode(), "POST")
        rows = [{"title": r.get("title"), "url": r.get("url"), "snippet": r.get("content")}
                for r in _json(status, body, "Tavily").get("results", [])]
    elif which == "exa":
        status, _, body = get("https://api.exa.ai/search", {"Content-Type": "application/json",
                              "x-api-key": environ["EXA_API_KEY"].strip()},
                              json.dumps({"query": q, "numResults": min(n, 20), "contents": {"text": {"maxCharacters": 400}}}).encode(), "POST")
        rows = [{"title": r.get("title"), "url": r.get("url"), "snippet": r.get("text")}
                for r in _json(status, body, "Exa").get("results", [])]
    elif which == "searxng":
        base = environ["SEARXNG_URL"].strip().rstrip("/")
        status, _, body = get(base + "/search?" + urllib.parse.urlencode({"q": q, "format": "json"}))
        rows = [{"title": r.get("title"), "url": r.get("url"), "snippet": r.get("content")}
                for r in _json(status, body, "SearXNG").get("results", [])]
    else:
        status, _, body = get("https://html.duckduckgo.com/html/?" + urllib.parse.urlencode({"q": q}))
        text = body.decode("utf-8", "replace")
        if status != 200 or blocked(text) or "anomaly" in text:
            raise HamError("DuckDuckGo answered with a bot check instead of results. Set a search key for `ham "
                           "search` (BRAVE_API_KEY, TAVILY_API_KEY or EXA_API_KEY) or SEARXNG_URL, or use your agent "
                           "program's own web search")
        rows = ddg_results(text)
    rows = [{k: " ".join(str(v or "").split()) for k, v in r.items()} for r in rows if r.get("url")][:n]
    if not rows:
        raise HamError(f"{which} returned no results for {q!r}")
    return {"engine": which, "results": rows}


def _json(status, body, who) -> dict:
    if status in (401, 403):
        raise HamError(f"{who} refused the key (HTTP {status}); check it")
    if status == 429:
        raise HamError(f"{who} rate limit (HTTP 429); stop searching for a while")
    try:
        d = json.loads(body)
    except ValueError:
        raise HamError(f"{who} did not answer with JSON (HTTP {status})")
    if status != 200 or not isinstance(d, dict):
        raise HamError(f"{who} answered HTTP {status}")
    return d


def ddg_results(page) -> list:
    out = []
    for m in re.finditer(r'<a[^>]+class="result__a"[^>]+href="([^"]+)"[^>]*>(.*?)</a>(.*?)(?=<a[^>]+class="result__a"|$)',
                         page, re.S):
        href, title, rest = m.groups()
        qs = urllib.parse.parse_qs(urllib.parse.urlsplit(html.unescape(href)).query)
        url = qs.get("uddg", [html.unescape(href)])[0]
        snip = re.search(r'class="result__snippet"[^>]*>(.*?)</a>', rest, re.S)
        clean = lambda s: html.unescape(re.sub(r"<[^>]+>", "", s or ""))
        out.append({"title": clean(title), "url": url, "snippet": clean(snip.group(1) if snip else "")})
    return out


# --------------------------------------------------------------------------- reading a page

class _Text(HTMLParser):
    """A page as readable text: headings, paragraphs, list items and links kept, scripts and chrome dropped."""
    SKIP = {"script", "style", "noscript", "svg", "nav", "footer", "header", "aside", "form", "template", "iframe"}
    BLOCK = {"p", "div", "section", "article", "br", "tr", "li", "pre", "blockquote", "table", "main",
             "h1", "h2", "h3", "h4", "h5", "h6", "dd", "dt"}

    def __init__(self, base):
        super().__init__(convert_charrefs=True)
        self.base, self.out, self.skip, self.title, self.href = base, [], 0, "", None
        self._in_title = False

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag in self.SKIP:
            self.skip += 1
        if tag == "title":
            self._in_title = True
        if self.skip:
            return
        if tag in self.BLOCK:
            self.out.append("\n")
        if tag in ("h1", "h2", "h3", "h4"):
            self.out.append("#" * int(tag[1]) + " ")
        if tag == "li":
            self.out.append("- ")
        if tag == "a" and a.get("href") and not a["href"].startswith(("#", "javascript:")):
            self.href = urllib.parse.urljoin(self.base, a["href"])
            self.out.append("[")

    def handle_endtag(self, tag):
        if tag in self.SKIP and self.skip:
            self.skip -= 1
        if tag == "title":
            self._in_title = False
        if self.skip:
            return
        if tag == "a" and self.href:
            self.out.append(f"]({self.href})")
            self.href = None
        if tag in self.BLOCK:
            self.out.append("\n")

    def handle_data(self, data):
        if self._in_title:
            self.title += data
        elif not self.skip:
            self.out.append(data)

    def text(self):
        raw = "".join(self.out).replace("[]", "")
        lines = [" ".join(line.split()) for line in raw.splitlines()]
        out, blank = [], False
        for line in lines:
            if not line or re.fullmatch(r"\[\]\(\S+\)", line):
                blank = bool(out)
                continue
            if blank:
                out.append("")
            out.append(line)
            blank = False
        return "\n".join(out)


def fetch(url, get=_get) -> dict:
    """{url, title, type, text} for one page: HTML as readable text, plain text and JSON as they are, a PDF
    through `pdftotext` where it is installed. A bot check or a login wall is an error, not a page."""
    if not re.match(r"https?://", str(url)):
        raise HamError(f"not a web address: {url}")
    status, ctype, body = get(url)
    if status >= 400:
        raise HamError(f"{url}: HTTP {status}")
    kind = ctype.split(";")[0].strip().lower()
    if kind == "application/pdf" or body[:5] == b"%PDF-":
        if not shutil.which("pdftotext"):
            raise HamError(f"{url} is a PDF and pdftotext is not installed; download it (curl -o paper.pdf URL) and "
                           "read it with your own tools")
        p = subprocess.run(["pdftotext", "-layout", "-", "-"], input=body, capture_output=True, timeout=120)
        return {"url": url, "title": "", "type": "pdf", "text": p.stdout.decode("utf-8", "replace")}
    charset = re.search(r"charset=([\w-]+)", ctype)
    text = body.decode(charset.group(1) if charset else "utf-8", "replace")
    if kind in ("text/html", "application/xhtml+xml") or text.lstrip()[:15].lower().startswith(("<!doctype html", "<html")):
        parser = _Text(url)
        parser.feed(text)
        title, text = " ".join(parser.title.split()), parser.text()
        kind = "html"
    else:
        title = ""
    if blocked(title + "\n" + text) or len(text.strip()) < 40:
        raise HamError(f"{url} served a bot check, a login wall or an empty page instead of its content; try your "
                       "agent program's own fetch tool, or `ham capture` for X, Reddit and Hacker News")
    return {"url": url, "title": title, "type": kind, "text": text}
