# Tropes Act 2 — Night Log (Dec 1, 2026, overnight run)

**Status: BUILT AND VERIFIED.** A bounded All The Tropes slice is distilled into a
Relate store; path and bridge queries run against it. All numbers below were
produced by running the code, then cross-checked with independent Cypher counts.

## 1. Source recon — All The Tropes (allthetropes.org)

**Sanctioned routes found (three, all documented by the site itself):**
- **MediaWiki Action API** — `https://allthetropes.org/w/api.php` (the wiki runs
  on Miraheze; MediaWiki 1.46.3). This is the route used: ordinary read API,
  descriptive User-Agent (`VaultLensResearch/0.1 … contact: clbchldrs-dev`),
  1s between requests, ~75 requests total for the whole slice.
- **Full XML content dumps** — per the site's own page
  `All The Tropes:Content Dumps`: Miraheze provides current-revision XML dumps
  on request; Special:Export covers small page sets. Not needed at this scale.
- WikiTeam dump tools are also explicitly blessed by that page.

**License (verified two ways):** API `siteinfo/rightsinfo` returns
"Creative Commons Attribution-ShareAlike 4.0 International (CC BY-SA 4.0)", and
`All The Tropes:Copyrights` states the same (all site text CC BY-SA 4.0, also
offered under CC BY-SA 3.0 as a compatibility mode; images are per-file and are
NOT used here). **Attribution requirement:** credit All The Tropes and its
contributors, link the license, share derivatives alike. The store honours this
in-band: every Trope node carries `source: 'All The Tropes'`,
`license: 'CC BY-SA 4.0'`, and a `url` back to its page. (Contrast: TV Tropes
proper is CC BY-NC-SA with no official dump — the fork was the right call.)

## 2. What was built (`~/workspace/relate-hackathon/tropes/`)

- `src/fetch_att.py` — downloader/parser front end. Fetches wikitext for 8 work
  pages plus their trope subpages (13 pages total, cached in `data/works_raw.json`),
  collects all 2,843 wikilink targets, then batch-fetches each target's categories
  (`data/categories.json`) and classifies a target as a Trope when it carries a
  category naming tropes and is **not** itself categorised `Category:Work`.
  (Work pages carry `Category:Trope Makers`, so the Work exclusion is load-bearing.)
  Re-runs hit the cache and make zero network requests.
- `src/distill.py` — builds the Relate store from the cache (no network).
  Model mirrors Vault Lens conventions (`title` + `type` properties):
  `(:Work {title, type:'work', era, year})-[:FEATURES]->(:Trope {title, type:'trope', source, license, url})`.
  Build took 2m10s (one Cypher statement per node/edge, same idiom as vault-lens ingest).
- `src/query.py` — `path` (Cypher `shortestPath`) and `bridges`
  (Brandes betweenness, unweighted/undirected, same approach as vault-lens lens.py).
- `store/tropes/` — the persistent Relate store (152K on disk).

**The slice — 8 works across ~3,800 years:** The Epic of Gilgamesh (c. 1800 BCE),
The Odyssey, Beowulf, Hamlet, The Lord of the Rings, Star Wars,
The Avengers (2012 film), A Song of Ice and Fire.

## 3. Verified numbers

Store counts (built counts, then re-counted independently — they agree):

| | |
|---|---|
| Work nodes | 8 |
| Trope nodes | 2,417 |
| **Total nodes** | **2,425** |
| FEATURES edges | 3,126 |
| Tropes appearing in ≥2 works (the connective tissue) | 520 |
| Tropes appearing in ≥4 works | 44 |

Per-work trope counts: ASOIAF 899 · LOTR 652 · Avengers 588 · Star Wars 517 ·
Hamlet 160 · Beowulf 118 · Odyssey 105 · Gilgamesh 87.

**Shortest paths (Cypher `shortestPath`, run live):**
- Gilgamesh → The Avengers (2012): **2 hops via "Worthy Opponent"** — Enkidu's trope
  is the bridge between the oldest epic and the superhero film.
- Gilgamesh → Star Wars: **2 hops via "We Are as Mayflies"** — mortality, the epic's
  central theme, is the shared node.
- The Odyssey → A Song of Ice and Fire: 2 hops via "You Can't Go Home Again".

**Top bridge tropes (betweenness, top of 2,417):**
Too Dumb to Live 25,644.8 (6 works) · Captain Obvious 22,839.6 (5) · Badass 20,662.8 (5) ·
Badass Boast 19,037.1 (5) · Big Damn Heroes 18,931.7 (5) · Deadpan Snarker 18,931.7 (5) ·
Badass Normal 17,218.2 (5) · then a 4-work tier at 14,689.5 including Big Bad,
Chekhov's Gun, The Dragon, and The Hero.

## 4. Honest caveats

- Classification is category-based, so a few index/navigation pages with trope
  categories ride along as Trope nodes; precision was spot-checked (Gilgamesh's
  87 include Walking the Earth, Immortality Seeker, Worthy Opponent — all real
  tropes of the epic). No hand-audit of all 2,417 was done.
- Franchise pages (Star Wars) aggregate many films; that is the wiki's own
  structure, not a parsing artifact.
- Trope→Trope edges (supertrope/subtrope) were deliberately left out of this
  slice; the bipartite Work–Trope graph already carries the path/bridge demos.
  Trope pages are the obvious next fetch if Act 2 grows.

## 5. Blockers

None. No GitHub repo created, Devpost untouched, per instructions.
