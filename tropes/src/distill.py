"""Distill the cached All The Tropes slice into a Relate store.

Graph model (mirrors Vault Lens conventions — `title` + `type` properties):
  (:Work  {title, type:'work',  era, year})-[:FEATURES]->(:Trope {title, type:'trope'})
Trope nodes carry source/license properties: content is from All The Tropes
(allthetropes.org), CC BY-SA 4.0, retrieved via the MediaWiki Action API.

Reads only the local cache written by fetch_att.py — no network access.
Usage: distill.py [store_dir]
"""
import json
import re
import sys
from pathlib import Path

import relate

HERE = Path(__file__).resolve().parent.parent
DATA = HERE / "data"
sys.path.insert(0, str(HERE.parent / "vault-lens" / "src"))
from fetch_att import WORKS  # noqa: E402  (same folder actually; fallback below)

WIKILINK = re.compile(r"\[\[([^\]|#]+)(?:[|#][^\]]*)?\]\]")
SKIP_PREFIXES = ("Category:", "File:", "Image:", "Media:", "Special:", "Help:",
                 "Template:", "User:", "Talk:", "Wikipedia:", "All The Tropes:")


def cypher_str(s: str) -> str:
    return "'" + s.replace("\\", "\\\\").replace("'", "\\'") + "'"


def main():
    store_dir = sys.argv[1] if len(sys.argv) > 1 else str(HERE / "store" / "tropes")
    pages = json.loads((DATA / "works_raw.json").read_text())
    tropes = set(json.loads((DATA / "tropes_index.json").read_text())["tropes"])

    # Attribute every fetched page (work page + its trope subpages) to a work.
    work_pages = {w[0]: [] for w in WORKS}
    for title, wt in pages.items():
        for work_title, _era, _year in WORKS:
            if title == work_title or title.startswith(work_title + "/"):
                work_pages[work_title].append(wt)
                break
        else:
            print(f"WARNING: page {title!r} not attributed to any work")

    work_tropes = {}
    for work_title, era, year in WORKS:
        found = set()
        for wt in work_pages[work_title]:
            for target in WIKILINK.findall(wt):
                target = target.strip()
                if target in tropes and "/" not in target:
                    found.add(target)
        work_tropes[work_title] = found

    all_tropes = sorted(set().union(*work_tropes.values()))
    db = relate.connect(store_dir)
    db.execute("MATCH (n) DETACH DELETE n")
    for work_title, era, year in WORKS:
        db.execute(
            f"CREATE (:Work {{title: {cypher_str(work_title)}, type: 'work', "
            f"era: {cypher_str(era)}, year: {year}}})"
        )
    for t in all_tropes:
        db.execute(
            f"CREATE (:Trope {{title: {cypher_str(t)}, type: 'trope', "
            f"source: 'All The Tropes', license: 'CC BY-SA 4.0', "
            f"url: {cypher_str('https://allthetropes.org/wiki/' + t.replace(' ', '_'))}}})"
        )
    edges = 0
    for work_title, found in work_tropes.items():
        for t in sorted(found):
            db.execute(
                f"MATCH (w:Work {{title: {cypher_str(work_title)}}}), (t:Trope {{title: {cypher_str(t)}}}) "
                "CREATE (w)-[:FEATURES]->(t)"
            )
            edges += 1

    counts = {
        "works": list(db.execute("MATCH (w:Work) RETURN count(w) AS c"))[0]["c"],
        "tropes": list(db.execute("MATCH (t:Trope) RETURN count(t) AS c"))[0]["c"],
        "edges": list(db.execute("MATCH ()-[r:FEATURES]->() RETURN count(r) AS c"))[0]["c"],
    }
    db.close()
    print(json.dumps({"built": counts, "edges_created": edges,
                      "per_work": {w: len(s) for w, s in work_tropes.items()}},
                     indent=1))


if __name__ == "__main__":
    main()
