"""Keyless web search + page text extraction for the Panel "分析" flow.

DuckDuckGo's HTML endpoint is parsed with a regex so the plugin keeps its
promise of no new dependencies and no API key.  ponytail: one provider only —
if DDG starts blocking, replace `search()` with a real search API here and the
rest of the analyse flow keeps working.
"""
from __future__ import annotations

import html as _html
import re
from typing import Any
from urllib.parse import parse_qs, unquote, urlparse

from providers.net import client

_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
)
_RESULT_RE = re.compile(
    r'<a[^>]+class="result__a"[^>]*href="([^"]+)"[^>]*>(.*?)</a>', re.S | re.I
)
_SNIPPET_RE = re.compile(r'class="result__snippet"[^>]*>(.*?)</a>', re.S | re.I)
_DROP_RE = re.compile(r"<(script|style|noscript|svg)[^>]*>.*?</\1>", re.S | re.I)
_TAG_RE = re.compile(r"<[^>]+>")
_WS_RE = re.compile(r"[ \t\r\f\v]+")
_NL_RE = re.compile(r"\n{3,}")


def _text(raw: str) -> str:
    flat = _TAG_RE.sub(" ", _DROP_RE.sub(" ", raw or ""))
    return _WS_RE.sub(" ", _html.unescape(flat)).strip()


def _unwrap(href: str) -> str:
    """DDG wraps outbound links as /l/?uddg=<encoded>; unwrap when present."""
    if href.startswith("//"):
        href = "https:" + href
    try:
        qs = parse_qs(urlparse(href).query)
        if "uddg" in qs:
            return unquote(qs["uddg"][0])
    except Exception:
        pass
    return href


def search(query: str, limit: int = 5, timeout: float = 15.0) -> list[dict[str, str]]:
    """Return [{title, url, snippet}] for one query. Empty list on failure."""
    q = (query or "").strip()
    if not q:
        return []
    try:
        with client(timeout=timeout) as c:
            resp = c.post(
                "https://html.duckduckgo.com/html/",
                data={"q": q, "kl": "cn-zh"},
                headers={"User-Agent": _UA, "Referer": "https://duckduckgo.com/"},
            )
        if resp.status_code != 200:
            return []
        body = resp.text
    except Exception:
        return []

    links = _RESULT_RE.findall(body)
    snippets = _SNIPPET_RE.findall(body)
    out: list[dict[str, str]] = []
    for idx, (href, title) in enumerate(links[: max(1, limit)]):
        url = _unwrap(href)
        if not url.startswith("http"):
            continue
        out.append(
            {
                "title": _text(title)[:120],
                "url": url,
                "snippet": _text(snippets[idx])[:400] if idx < len(snippets) else "",
            }
        )
    return out


def read_page(url: str, max_chars: int = 1400, timeout: float = 12.0) -> str:
    """Flatten one page to plain text. Empty string when it cannot be read."""
    if not url.startswith("http"):
        return ""
    try:
        with client(timeout=timeout) as c:
            resp = c.get(url, headers={"User-Agent": _UA})
        if resp.status_code != 200 or "html" not in resp.headers.get("content-type", "html"):
            return ""
        text = _text(resp.text)
    except Exception:
        return ""
    text = _NL_RE.sub("\n\n", _WS_RE.sub(" ", text).replace("\n ", "\n"))
    return text.strip()[:max_chars]


def research(
    queries: list[str], *, per_query: int = 4, pages: int = 2
) -> dict[str, Any]:
    """Run several queries, dedupe hits, and read the top `pages` pages.

    Returns {"queries": [...], "results": [{title,url,snippet,text}], "errors": [...]}
    """
    seen: dict[str, dict[str, Any]] = {}
    errors: list[str] = []
    used: list[str] = []
    for q in (queries or [])[:5]:
        q = (q or "").strip()
        if not q:
            continue
        used.append(q)
        hits = search(q, limit=per_query)
        if not hits:
            errors.append(f"「{q}」未取到结果")
            continue
        for hit in hits:
            if hit["url"] not in seen:
                seen[hit["url"]] = {**hit, "text": ""}

    results = list(seen.values())[: max(1, pages) * 3]
    for item in results[: max(1, pages)]:
        item["text"] = read_page(item["url"])
    return {"queries": used, "results": results, "errors": errors}


if __name__ == "__main__":  # one runnable check: parsing + live fetch
    assert _unwrap("//duckduckgo.com/l/?uddg=https%3A%2F%2Fa.com%2Fb") == "https://a.com/b"
    assert _text("<p>hi <b>there</b></p>") == "hi there"
    got = search("瑞幸咖啡 杯套 设计", limit=3)
    print("search hits:", len(got))
    for g in got:
        print(" -", g["title"][:40], "|", g["url"][:60])
    pack = research(["瑞幸咖啡 联名 杯套"], per_query=2, pages=1)
    print("research:", len(pack["results"]), "results,", len(pack["errors"]), "errors")
    if pack["results"]:
        print("first text:", pack["results"][0]["text"][:120])
