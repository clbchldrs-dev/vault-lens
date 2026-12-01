"""Fetch a bounded slice of All The Tropes via the MediaWiki Action API.

Source: https://allthetropes.org/w/api.php (Miraheze-hosted MediaWiki).
License: site content is CC BY-SA 4.0 (confirmed via API siteinfo rightsinfo
and https://allthetropes.org/wiki/All_The_Tropes:Copyrights). Attribution:
"All The Tropes contributors, allthetropes.org" — see NIGHT-LOG.md.

What this does:
  1. Downloads wikitext for a fixed list of work pages (+ their trope
     subpages, one level deep, when the work page links to them).
  2. Collects every wikilink target on those pages as a candidate.
  3. Batch-fetches each candidate's categories; a candidate counts as a
     Trope when it carries a category naming tropes and is NOT itself
     categorised as a Work.

Everything is cached under data/ so re-runs make zero network requests.
Politeness: descriptive User-Agent, 1s between requests, ~30 requests total.
"""
import json
import re
import time
import urllib.parse
import urllib.request
from pathlib import Path

API = "https://allthetropes.org/w/api.php"
UA = "VaultLensResearch/0.1 (hackathon project; contact: clbchldrs-dev)"
HERE = Path(__file__).resolve().parent.parent
DATA = HERE / "data"

WORKS = [
    # (page title, era label, approx. year for display)
    ("The Epic of Gilgamesh", "Ancient Mesopotamia", -1800),
    ("The Odyssey", "Ancient Greece", -750),
    ("Beowulf", "Early medieval", 1000),
    ("Hamlet", "Early modern", 1603),
    ("The Lord of the Rings", "Modern literature", 1954),
    ("Star Wars", "Modern film", 1977),
    ("The Avengers (2012 film)", "Superhero film", 2012),
    ("A Song of Ice and Fire", "Contemporary literature", 1996),
]

WIKILINK = re.compile(r"\[\[([^\]|#]+)(?:[|#][^\]]*)?\]\]")
SKIP_PREFIXES = ("Category:", "File:", "Image:", "Media:", "Special:", "Help:",
                 "Template:", "User:", "Talk:", "Wikipedia:", "All The Tropes:")


def api_get(params: dict) -> dict:
    params = {**params, "format": "json"}
    url = API + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=60) as resp:
        return json.loads(resp.read().decode("utf-8"))


def fetch_pages(titles: list[str]) -> dict:
    """title -> {title (resolved), wikitext} for the given pages."""
    out = {}
    for i in range(0, len(titles), 50):
        batch = titles[i:i + 50]
        d = api_get({
            "action": "query", "prop": "revisions", "rvprop": "content",
            "rvslots": "main", "redirects": "1", "titles": "|".join(batch),
        })
        for page in d["query"]["pages"].values():
            if "revisions" not in page:
                continue
            out[page["title"]] = page["revisions"][0]["slots"]["main"]["*"]
        time.sleep(1)
    return out


def fetch_categories(titles: list[str]) -> dict:
    """title -> [category titles], following redirects, batched 50/request."""
    out = {}
    titles = sorted(set(titles))
    for i in range(0, len(titles), 50):
        batch = titles[i:i + 50]
        cont = {}
        while True:
            d = api_get({
                "action": "query", "prop": "categories", "cllimit": "500",
                "redirects": "1", "titles": "|".join(batch), **cont,
            })
            for page in d["query"]["pages"].values():
                cats = [c["title"] for c in page.get("categories", [])]
                out.setdefault(page["title"], []).extend(cats)
            if "continue" in d:
                cont = d["continue"]
                time.sleep(1)
            else:
                break
        time.sleep(1)
    return out


def main():
    DATA.mkdir(parents=True, exist_ok=True)
    cache = DATA / "works_raw.json"
    if cache.exists():
        works = json.loads(cache.read_text())
        print(f"cache hit: {len(works)} work pages")
    else:
        works = fetch_pages([w[0] for w in WORKS])
        # One level of trope subpages: [[Work Title/Tropes ...]] links.
        subpages = set()
        for title, wt in works.items():
            for target in WIKILINK.findall(wt):
                if target.startswith(title + "/") and "trope" in target.lower():
                    subpages.add(target)
        if subpages:
            print(f"following {len(subpages)} trope subpages")
            works.update(fetch_pages(sorted(subpages)))
        cache.write_text(json.dumps(works))
        print(f"fetched {len(works)} pages -> {cache}")

    # Candidates: every link target on work pages, minus namespaced cruft.
    candidates = set()
    for wt in works.values():
        for target in WIKILINK.findall(wt):
            target = target.strip()
            if not target or target.startswith(SKIP_PREFIXES):
                continue
            if "/" in target:  # subpages of other works, YMMV pages, etc.
                continue
            candidates.add(target)
    print(f"candidate link targets: {len(candidates)}")

    cat_cache = DATA / "categories.json"
    if cat_cache.exists():
        cats = json.loads(cat_cache.read_text())
        print(f"cache hit: categories for {len(cats)} pages")
    else:
        cats = fetch_categories(sorted(candidates))
        cat_cache.write_text(json.dumps(cats))
        print(f"fetched categories for {len(cats)} pages -> {cat_cache}")

    def is_trope(title: str) -> bool:
        cs = cats.get(title, [])
        if "Category:Work" in cs:
            return False
        return any("trope" in c.lower() for c in cs)

    tropes = sorted(t for t in candidates if is_trope(t))
    (DATA / "tropes_index.json").write_text(json.dumps(
        {"works": [w[0] for w in WORKS], "tropes": tropes}, indent=1))
    print(f"classified tropes: {len(tropes)}")


if __name__ == "__main__":
    main()
