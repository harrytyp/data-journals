#!/usr/bin/env python3
"""Read data/candidates.json and write data/discovery_summary.md."""
import json
import sys
from pathlib import Path

MAX_ROWS = 100

data_path = Path("data/candidates.json")
if not data_path.exists():
    print("No candidates.json found, nothing to summarize.")
    sys.exit(0)

d = json.loads(data_path.read_text())

generated = d.get("generated", "unknown")
candidates = d.get("candidates", [])
count = d.get("candidates_count", len(candidates))
saved = d.get("saved_count", len(candidates))
min_hits = d.get("min_hits", "?")
phrases = d.get("phrases", [])

lines = []
lines.append("## 🔍 Data Journal Discovery Candidates")
lines.append("")
lines.append(f"Generated: {generated}")
lines.append("")
lines.append(f"Method: OpenAlex works phrase search ({', '.join(phrases)}), grouped by journal; "
             f"min. {min_hits} matching works per journal; journals already in the registry excluded.")
lines.append("")
lines.append(f"### Candidates needing verification ({count}, showing {min(count, MAX_ROWS)})")
lines.append("")
lines.append("| ISSN | Journal | Publisher | Data-paper works (descriptor / paper / article / note) | Works | Share % |")
lines.append("|------|---------|-----------|--------------------------------------------------------|-------|---------|")

for c in candidates[:MAX_ROWS]:
    issn = c.get("issn", "?")
    title = (c.get("journal_title") or "?").replace("|", "\\|")
    publisher = (c.get("publisher") or "?").replace("|", "\\|")
    hits = c.get("data_paper_hits") or {}
    hit_str = " / ".join(str(hits.get(p, 0)) for p in phrases) if phrases else "?"
    works = c.get("works_count", "?")
    share = c.get("hit_share_pct")
    share_str = f"{share}" if share is not None else "?"
    lines.append(f"| {issn} | {title} | {publisher} | {hit_str} | {works} | {share_str} |")

if count > MAX_ROWS:
    lines.append("")
    lines.append(f"_… and {count - MAX_ROWS} more in `data/candidates.json`._")

lines.append("")
lines.append("---")
lines.append("")
lines.append("_Run `python scripts/discover_candidates.py` locally for full details._")
lines.append("_All candidates require manual verification per the CONTRIBUTING.md criteria "
             "(named data-paper article type, peer review, citable). Phrase hits are only a "
             "pre-filter — they do not prove that a journal offers a data-paper article type._")

body = "\n".join(lines) + "\n"
Path("data/discovery_summary.md").write_text(body, encoding="utf-8")
print(f"Written data/discovery_summary.md ({len(body)} chars)")
