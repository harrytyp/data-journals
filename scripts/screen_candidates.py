#!/usr/bin/env python3
"""Screen open discovery candidates for a named data-paper article type.

Reads  data/candidates.json        (discovery output)
       data/candidate_review.json  (optional human/agent verdict ledger)
Writes data/candidate_screen.json  (machine pre-screen evidence)

For every candidate whose ISSN is not yet in candidate_review.json it fetches
the homepage, follows up to 4 author-guideline/submission links and looks for
one of the data-paper phrases ("data descriptor", "data paper", "data article",
"data note").  Results are evidence only; criterion 2 of CONTRIBUTING.md still
needs a human/agent look at the quoted page.

Statuses: guideline_evidence | no_evidence | inaccessible
"""
import html
import json
import os
import re
import urllib.parse
from concurrent.futures import ThreadPoolExecutor, as_completed

import requests

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
CANDIDATES = os.path.join(ROOT, "data", "candidates.json")
REVIEW = os.path.join(ROOT, "data", "candidate_review.json")
SCREEN = os.path.join(ROOT, "data", "candidate_screen.json")
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")
PHRASE_RE = re.compile(r"\bdata[\s-]*(paper|papers|descriptor|descriptors|article|articles|note|notes)\b", re.I)
LINK_KW = re.compile(r"(author|guideline|instruction|submission|article[-_ ]?type|for\s+authors|"
                     r"contribut|hinweis|autoren|guide|information\s+for)", re.I)
A_TAG = re.compile(r"<a\b[^>]*?href\s*=\s*[\"']([^\"']+)[\"'][^>]*>(.*?)</a>", re.I | re.S)
TAG_RE = re.compile(r"<script\b.*?</script>|<style\b.*?</style>|<[^>]+>", re.I | re.S)


def clean_text(s):
    return re.sub(r"\s+", " ", html.unescape(TAG_RE.sub(" ", s)))


def get(session, url):
    try:
        r = session.get(url, timeout=15, allow_redirects=True, headers={"User-Agent": UA})
        if r.status_code != 200:
            return None, f"HTTP {r.status_code}"
        ctype = r.headers.get("content-type", "")
        if "html" not in ctype and "text" not in ctype:
            return None, f"content-type {ctype[:40]}"
        return r.text[:2_000_000], None
    except Exception as e:
        return None, type(e).__name__


def guideline_links(base_url, page_html):
    out = []
    for href, label in A_TAG.findall(page_html):
        txt = clean_text(label)[:120]
        if LINK_KW.search(href) or LINK_KW.search(txt):
            full = urllib.parse.urljoin(base_url, html.unescape(href))
            if full.startswith("http") and full not in out and not full.lower().endswith((".pdf", ".doc", ".docx")):
                out.append(full)
    return out


def find_matches(text):
    res = []
    for m in PHRASE_RE.finditer(text):
        res.append(text[max(0, m.start() - 70):m.end() + 90].strip())
        if len(res) >= 3:
            break
    return res


def scan_one(item):
    issn = item.get("issn") or ""
    url = item.get("url") or ""
    rec = {"issn": issn, "journal_title": item.get("journal_title"),
           "publisher": item.get("publisher"), "homepage": url,
           "status": "inaccessible", "pages_checked": [], "matches": [], "errors": []}
    if not url:
        rec["errors"].append("no homepage url")
        return rec
    s = requests.Session()
    page, err = get(s, url)
    if page is None:
        rec["errors"].append(f"home: {err}")
        return rec
    rec["pages_checked"].append(url)
    hits = find_matches(clean_text(page))
    if hits:
        rec["matches"].append({"url": url, "snippets": hits})
    for link in guideline_links(url, page)[:4]:
        if link in rec["pages_checked"]:
            continue
        sub, _ = get(s, link)
        if sub is None:
            continue
        rec["pages_checked"].append(link)
        hits2 = find_matches(clean_text(sub))
        if hits2:
            rec["matches"].append({"url": link, "snippets": hits2})
    rec["status"] = "guideline_evidence" if rec["matches"] else "no_evidence"
    return rec


def main():
    if not os.path.exists(CANDIDATES):
        print("data/candidates.json missing, nothing to screen.")
        return 0
    candidates = json.load(open(CANDIDATES, encoding="utf-8")).get("candidates", [])
    reviewed = set()
    if os.path.exists(REVIEW):
        try:
            reviewed = {r["issn"] for r in json.load(open(REVIEW, encoding="utf-8")).get("reviews", [])}
        except Exception as e:
            print("warning: could not read candidate_review.json:", e)
    todo = [c for c in candidates if c.get("issn") not in reviewed]
    print(f"candidates: {len(candidates)} | already reviewed: {len(candidates) - len(todo)} | to screen: {len(todo)}")
    if not todo:
        return 0

    results = []
    with ThreadPoolExecutor(max_workers=8) as ex:
        futs = [ex.submit(scan_one, c) for c in todo]
        for f in as_completed(futs):
            try:
                results.append(f.result())
            except Exception as e:
                results.append({"issn": "", "status": "inaccessible", "errors": [type(e).__name__]})
    results.sort(key=lambda r: r.get("issn", ""))
    out = {
        "candidates_screened": len(results),
        "with_guideline_evidence": sum(1 for r in results if r["status"] == "guideline_evidence"),
        "results": results,
    }
    with open(SCREEN, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    print(f"screened {len(results)} -> evidence {out['with_guideline_evidence']} | {SCREEN}")
    for r in results:
        if r["status"] == "guideline_evidence":
            print(f'  {r["issn"]} {r["journal_title"]}: {r["matches"][0]["url"]}')
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
