#!/usr/bin/env python3
"""
Data Journal Discovery — evidence-based (OpenAlex works phrase search)

Instead of scanning the full OpenAlex sources list (which only finds
library-science journals with "data" in their title), candidates are seeded
from publications that actually look like data papers: works whose title or
abstract mentions one of the data-paper article types. The journals behind
those works are the candidate pool.

Every candidate still requires manual verification against CONTRIBUTING.md
(named data-paper article type in the author guidelines, peer review,
citable, pure/mixed).

Usage:
    python discover_candidates.py [--min-hits 2] [--max 500]

--min-hits: minimum number of phrase-hit works for a journal to be listed
            (default: 2)
--max:      maximum number of candidates written to data/candidates.json
            (default: 500)

Environment:
    OPENALEX_API_KEY  optional OpenAlex API key (free) for a dedicated budget
    OPENALEX_MAILTO   optional contact e-mail for the OpenAlex polite pool
"""

import argparse
import csv
import json
import os
import re
import sys
import time
from datetime import date, datetime, timedelta

try:
    import requests
except ImportError:
    sys.exit("pip install requests")

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.realpath(os.path.join(HERE, ".."))
CSV_PATH = os.path.join(ROOT, "data_journals_characteristics.csv")
CANDIDATES_PATH = os.path.join(ROOT, "data", "candidates.json")
UA = "DataJournalRegistry/1.0 (https://github.com/harrytyp/data-journals)"

API_BASE = "https://api.openalex.org"
PHRASES = ["data descriptor", "data paper", "data article", "data note"]
PER_PAGE = 200
START_YEAR = 2012
MAX_DEPTH = 3


def normalize_title(s):
    return re.sub(r"[^a-z0-9]", "", (s or "").lower())


def load_existing():
    """Return (normalized ISSN set, normalized title set) from the registry."""
    issns = set()
    titles = set()
    try:
        with open(CSV_PATH, encoding="utf-8") as f:
            for row in csv.DictReader(f):
                issn = (row.get("ISSN") or "").strip()
                if issn and issn != "(pending)":
                    issns.add(issn.replace("-", "").upper())
                title = (row.get("journal_title") or "").strip()
                if title:
                    titles.add(normalize_title(title))
    except FileNotFoundError:
        pass
    return issns, titles


class BudgetExhausted(Exception):
    pass


def api_get(path, params):
    p = dict(params)
    if os.environ.get("OPENALEX_MAILTO"):
        p["mailto"] = os.environ["OPENALEX_MAILTO"]
    if os.environ.get("OPENALEX_API_KEY"):
        p["api_key"] = os.environ["OPENALEX_API_KEY"]
    url = API_BASE + path
    for attempt in range(4):
        r = requests.get(url, params=p, headers={"User-Agent": UA}, timeout=60)
        if r.status_code == 200:
            return r.json()
        if r.status_code == 429:
            body = ""
            try:
                body = r.json().get("message", "")
            except Exception:
                pass
            if "budget" in body.lower() or "Insufficient" in body:
                raise BudgetExhausted(body[:200])
            wait = min(int(r.headers.get("Retry-After") or 10), 120)
            print(f"  HTTP 429, waiting {wait}s (attempt {attempt + 1}/4)")
            time.sleep(wait)
            continue
        r.raise_for_status()
    raise BudgetExhausted("rate limitation (429) persisted")


def _phrase_window(phrase, dfrom, dto, depth, groups):
    """Query one date window via group_by; split the window if it hits the 200-group cap."""
    data = api_get("/works", {
        "filter": (f'title_and_abstract.search:"{phrase}",'
                   f"from_publication_date:{dfrom},"
                   f"to_publication_date:{dto}"),
        "group_by": "primary_location.source.id",
        "per-page": PER_PAGE,
    })
    bucket = data.get("group_by", []) or []
    if len(bucket) >= PER_PAGE and depth < MAX_DEPTH:
        mid = dfrom + (dto - dfrom) // 2
        _phrase_window(phrase, dfrom, mid, depth + 1, groups)
        _phrase_window(phrase, mid + timedelta(days=1), dto, depth + 1, groups)
        return
    for g in bucket:
        sid = (g.get("key") or "").split("/")[-1]
        if not sid.startswith("S"):
            continue
        entry = groups.setdefault(sid, {"name": g.get("key_display_name", "") or "", "hits": {}})
        entry["hits"][phrase] = entry["hits"].get(phrase, 0) + g.get("count", 0)


def discover_phrase_groups():
    """Return {source_id: {"name": ..., "hits": {phrase: count}}}."""
    groups = {}
    today = date.today()
    for phrase in PHRASES:
        for year in range(START_YEAR, today.year + 1):
            dfrom = date(year, 1, 1)
            dto = min(date(year, 12, 31), today)
            _phrase_window(phrase, dfrom, dto, 0, groups)
            time.sleep(0.15)
        n = sum(1 for v in groups.values() if phrase in v["hits"])
        print(f"  '{phrase}': {n} journal(s) with hits")
    return groups


def fetch_sources(sids):
    """Fetch OpenAlex source metadata for a list of source ids, in batches."""
    sources = {}
    sids = list(sids)
    batch_size = 25
    for i in range(0, len(sids), batch_size):
        batch = sids[i:i + batch_size]
        params = {
            "filter": "ids.openalex:" + "|".join(batch),
            "per-page": batch_size,
            "select": "id,display_name,issn,issn_l,works_count,"
                      "host_organization_name,homepage_url,type",
        }
        try:
            data = api_get("/sources", params)
            for s in data.get("results", []):
                sources[s["id"].split("/")[-1]] = s
        except BudgetExhausted:
            raise
        except Exception as e:  # unexpected filter syntax -> fall back per id
            print(f"  warning: source batch {i // batch_size + 1}: {e}")
            for sid in batch:
                if sid in sources:
                    continue
                try:
                    sources[sid] = api_get("/sources/" + sid, {})
                except BudgetExhausted:
                    raise
                except Exception as e2:
                    print(f"  warning: source {sid}: {e2}")
                time.sleep(0.1)
        time.sleep(0.2)
    return sources


def main():
    parser = argparse.ArgumentParser(description="Discover data-journal candidates (evidence-based)")
    parser.add_argument("--min-hits", type=int, default=2,
                        help="minimum number of data-paper-phrase works (default: 2)")
    parser.add_argument("--max", type=int, default=500,
                        help="maximum candidates written to candidates.json (default: 500)")
    args = parser.parse_args()

    print("=" * 60)
    print("Data Journal Discovery — data-paper evidence (OpenAlex)")
    print(f"  {datetime.now().isoformat()}")
    print(f"  Phrases: {', '.join(PHRASES)}")
    print(f"  Min hits: {args.min_hits}")
    print("=" * 60)

    existing_issns, existing_titles = load_existing()
    print(f"  Already in registry: {len(existing_issns)} ISSNs / {len(existing_titles)} titles")

    try:
        groups = discover_phrase_groups()
        print(f"  Journals behind phrase hits: {len(groups)}")

        shortlisted = {sid: v for sid, v in groups.items()
                       if sum(v["hits"].values()) >= args.min_hits}
        print(f"  Journals with >= {args.min_hits} hits: {len(shortlisted)}")

        sources = fetch_sources(shortlisted.keys())
        print(f"  Source records resolved: {len(sources)}")
    except BudgetExhausted as e:
        print(f"  ⚠ OpenAlex budget/rate limit: {e}")
        print("  Keeping existing data/candidates.json unchanged.")
        return 0

    candidates = []
    for sid, info in shortlisted.items():
        src = sources.get(sid)
        if not src:
            continue
        if src.get("type") != "journal":
            continue
        issn_list = [i for i in (src.get("issn") or []) if i]
        if not issn_list:
            continue
        title = src.get("display_name") or info.get("name") or "?"
        if any(i.replace("-", "").upper() in existing_issns for i in issn_list):
            continue
        if normalize_title(title) in existing_titles:
            continue

        hits = info["hits"]
        total = sum(hits.values())
        works = src.get("works_count") or 0
        share = round(100.0 * total / works, 3) if works else None
        candidates.append({
            "issn": src.get("issn_l") or issn_list[0],
            "issns": sorted(issn_list),
            "journal_title": title,
            "publisher": src.get("host_organization_name") or "?",
            "url": src.get("homepage_url") or "",
            "works_count": works,
            "data_paper_hits": {p: hits.get(p, 0) for p in PHRASES},
            "total_hits": total,
            "hit_share_pct": share,
            "source_id": sid,
        })

    candidates.sort(key=lambda c: (-c["total_hits"], -(c["hit_share_pct"] or 0), c["journal_title"]))
    total_candidates = len(candidates)
    saved = candidates[:args.max]

    output = {
        "generated": datetime.now().isoformat(),
        "method": "OpenAlex works phrase search (title+abstract) grouped by source, per-year windows",
        "phrases": PHRASES,
        "min_hits": args.min_hits,
        "journals_scanned": len(groups),
        "existing_count": len(existing_issns),
        "candidates_count": total_candidates,
        "saved_count": len(saved),
        "candidates": saved,
        "note": "Alle Kandidaten benötigen manuelle Prüfung pro CONTRIBUTING.md-Kriterien "
                "(benannter Data-Paper-Artikeltyp, Peer Review, zitierfähig).",
    }
    os.makedirs(os.path.dirname(CANDIDATES_PATH), exist_ok=True)
    with open(CANDIDATES_PATH, "w", encoding="utf-8") as f:
        json.dump(output, f, ensure_ascii=False, indent=2)

    print(f"\n  → {total_candidates} candidate(s), {len(saved)} saved to {CANDIDATES_PATH}")
    for c in saved[:20]:
        h = c["data_paper_hits"]
        print(f"  {c['total_hits']:4d} hits | {c['issn']:<10} {c['journal_title'][:55]:<55} "
              f"| works {c['works_count']} | share {c['hit_share_pct']}% | "
              f"dd{h['data descriptor']} dp{h['data paper']} da{h['data article']} dn{h['data note']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
