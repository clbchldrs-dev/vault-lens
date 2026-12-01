# Vault Lens

**The graph you never made:** turn Markdown vaults into Relate graphs that propose quote-verified missing links, expose bridge notes, and surface isolated clusters.

A vault grows link by link, only where the author happened to notice a connection. The rest of the structure sits latent in the prose: themes shared across books, arguments answering each other across centuries, whole clusters drifting away from the mainland. Vault Lens ingests a folder of Markdown notes into [Relate](https://relatedb.ai) — Neo4j's embedded graph database — and reads that structure back out.

Michael Hunger's pattern for Relate projects: *take a real thing, make it a graph, put the graph where the questions are.* Two acts live under one roof here:

1. **Act 1 (`vault-lens/`)** — your own Markdown reading vault: ingest, missing-edge inference (`extract.py` + `llm_extract.py`), deterministic quote verification, hold-out evaluation, and graph queries (`lens.py`).
2. **Act 2 (`../tropes/`)** — a distilled public cultural graph from [All The Tropes](https://allthetropes.org) (CC BY-SA 4.0): 8 works across ~3,800 years (*The Epic of Gilgamesh* to *The Avengers*) and 2,417 tropes in the same `Work` / `Trope` graph conventions.

## What Act 1 does

**Ingest (`src/ingest.py`).** Notes become typed nodes — `Work`, `Author`, `Theme`, `Note` — from frontmatter, each keyed uniquely by vault-relative path (`key`) so duplicate titles in real vaults never multiply edges. Body `[[wikilinks]]` (path-qualified, title, stem, or case-insensitive) become `LINKS_TO` ground-truth edges; a work's `author:` field becomes a `WRITTEN_BY` edge.

**Graph queries (`src/lens.py`).** All three queries read ground-truth edges by default and accept `--include-proposed` to overlay staged proposals consistently:
- `path` — shortest path between any two notes, printed step by step.
- `bridges` — bridge notes by Brandes betweenness centrality: the notes whose removal splits the vault.
- `orphans` — disconnected components: clusters and singletons cut off from the mainland.
- `repair` — compares explicit-only component counts against explicit + `PROPOSED` topology and lists cluster-bridging proposals.

**Extractors & deterministic quote gate (`src/extract.py`, `src/llm_extract.py`).**
- `src/extract.py` provides the deterministic mention baseline (scanning note bodies outside `[[wikilink]]` spans) and the `verify_proposals` gate.
- `src/llm_extract.py` swaps an OpenAI-compatible LLM scorer behind the same proposal interface (`VAULT_LENS_LLM_BASE_URL`, `VAULT_LENS_LLM_MODEL`, `VAULT_LENS_LLM_API_KEY`, with `OPENAI_BASE_URL` / `OPENAI_API_KEY` fallbacks — bring-your-own-key or local LM Studio).
- Every proposal carries a confidence score and verbatim quotes (`quote_from` and `quote_to`). `verify_proposals` checks both against the note **bodies** (YAML frontmatter never counts) before any `PROPOSED` edge is written idempotently into the store with `quote_from`, `quote_to`, and `scorer` persisted on the relationship.

That staging design follows the **Judgment Ledger** pattern from Michael Hunger's [relate-ideas](https://github.com/jexp/relate-ideas) vault: model judgments stored as edges on the data they judged, inspectable via provenance queries.

**Hold-out evaluation (`src/eval_holdout.py`).** Strips a seeded random 25% of ground-truth wikilinks from a vault copy and scores recovery pre-gate and post-gate. `--redact` also replaces every remaining plain mention of the target in the note body (leaving frontmatter and surviving `[[wikilinks]]` intact), forcing inference from meaning instead of string matching.

## Setup (under 5 minutes)

```bash
# Relate CLI v1.4.0
curl -sSfL https://relatedb.ai/install.sh | bash

# Python side (Python 3.9+, stdlib-only LLM HTTP client)
python3 -m venv .venv && .venv/bin/pip install relate-db

# Ingest the sample vault into a store
.venv/bin/python src/ingest.py sample-vault store/sample

# The traversal queries (add --include-proposed after running extraction)
.venv/bin/python src/lens.py store/sample path "The Brothers Karamazov" "The Stranger"
.venv/bin/python src/lens.py store/sample bridges
.venv/bin/python src/lens.py store/sample orphans

# Mention baseline extractor + quote gate
.venv/bin/python src/extract.py sample-vault --store store/sample --accept 0.75

# Semantic LLM extractor (configure OPENAI_API_KEY / VAULT_LENS_LLM_* or local LM Studio)
.venv/bin/python src/llm_extract.py sample-vault --store store/sample --accept 0.75

# Before/after topology repair summary
.venv/bin/python src/lens.py store/sample repair

# Hold-out eval (redacted mode is the honest test)
.venv/bin/python src/eval_holdout.py sample-vault --seed 42 --redact --scorer mention
.venv/bin/python src/eval_holdout.py sample-vault --seed 42 --redact --scorer llm

# Unit & stub tests
.venv/bin/python tests/test_llm_stub.py
.venv/bin/python -m unittest discover -s tests -v
```

**Zero-tooling option:** `sample-vault-native/` lays the same 31 notes out in Relate's native markdown snapshot format — folder as label (`Work/`, `Author/`, `Theme/`, `Note/`), frontmatter as properties, frontmatter wikilink lists as typed relationships:

```bash
relate --snapshot-format markdown --markdown-body-properties text \
  --database sample-vault-native "MATCH (n) RETURN count(n) AS nodes"
# -> {"nodes":31} (31 nodes: Work 10, Author 5, Theme 9, Note 7; 118 LINKS_TO, 9 WRITTEN_BY)
```

Custom `ingest.py` stays justified on real vaults — inline body wikilinks, path-style links, duplicate note titles, missing frontmatter — while `sample-vault-native/` lets judges inspect the identical sample graph with one Relate command.

## Verified results

### Act 1 — Vault Lens (`vault-lens/`)

| Check | Result |
| --- | --- |
| Sample vault ingest (`ingest.py` & `sample-vault-native/`) | 31 notes (Work 10, Author 5, Theme 9, Note 7), 118 `LINKS_TO`, 9 `WRITTEN_BY`, 0 unresolved |
| Path: `The Brothers Karamazov` → `The Stranger` | 3 hops via `Nihilism` → `The Myth of Sisyphus` |
| Top bridge note | `Nihilism`, betweenness `78.4` |
| Orphan clusters | 5-note Japanese cluster + `Reading Beowulf` |
| Sample-vault mention-scorer control (after `[[...]]` masking) | `0` proposals (already densely linked) |
| Real-vault ingest & mention extract (private vault, not in repo) | 154 files (151 unique titles), 87 `LINKS_TO` (`0` ambiguous); 182 proposals → 42 at `>= 0.75` → 42 gate-passed → 42 `PROPOSED` edges (`1:1:1`, idempotent) |
| Hold-out eval (`seed 42`, 29 stripped): mention baseline (naive) | 29 proposals — TP 29, FP 0, precision `1.00`, recall `1.00` (plain-mention leak) |
| Hold-out eval (`seed 42`, 29 stripped): mention baseline (redacted) | **0** proposals — precision `n/a`, recall **`0.00`** |
| Hold-out eval (`seed 42`, 29 stripped): LLM scorer, all (`huihui-mistral-small-3.2-24b` via LM Studio) | 105 raw (TP 20, precision `0.19`, recall **`0.69`**) · 91 post-gate (TP 15, precision `0.16`, recall `0.52`) |
| Hold-out eval (`seed 42`, 29 stripped): LLM scorer, accepted `>= 0.75` | 84 raw (TP 16, precision `0.19`, recall `0.55`) · 78 post-gate (TP 14, precision `0.18`, recall **`0.48`**) |
| LLM CLI end-to-end check (3-note scratch vault) | 4 proposed at `>= 0.75`, 4/4 gate-passed, 4 `PROPOSED` edges persisted with `scorer='llm'` and quotes |

Honest caveats on the local 24B eval run: `18m59s` wall time for 31 notes (`~37s/call`), `0.19` precision is a floor (unlinked plausible connections absent from ground truth count as false positives), and the deterministic quote gate rejected 14 of 105 proposals (including 5 true positives) when the model paraphrased instead of copying verbatim.

### Act 2 — Tropes Wedge (`../tropes/`)

| Check | Result |
| --- | --- |
| Corpus slice (8 works across ~3,800 years) | 2,425 nodes (`8` `Work` + `2,417` `Trope`), 3,126 `FEATURES` edges; 520 tropes shared by `>= 2` works |
| Path: `The Epic of Gilgamesh` → `The Avengers (2012 film)` | **2 hops** via `Worthy Opponent` |
| Path: `The Epic of Gilgamesh` → `Star Wars` | **2 hops** via `We Are as Mayflies` |
| Path: `The Odyssey` → `A Song of Ice and Fire` | **2 hops** via `You Can't Go Home Again` |
| Top bridge trope | `Too Dumb to Live` (betweenness `25,644.8`, 6 works) |

```bash
# Query the prebuilt Act 2 store directly
.venv/bin/python ../tropes/src/query.py ../tropes/store/tropes path "The Epic of Gilgamesh" "The Avengers (2012 film)"
.venv/bin/python ../tropes/src/query.py ../tropes/store/tropes bridges 10
```

## Status

Working and verified: `ingest.py`, `extract.py`, `llm_extract.py`, `lens.py` (`path`, `bridges`, `orphans`, `--include-proposed`), `eval_holdout.py`, `sample-vault-native/`, `tests/test_llm_stub.py`, and the sibling `../tropes/` slice (`fetch_att.py`, `distill.py`, `query.py`, `store/tropes/`).

Added and unit-tested locally (stub `FakeRelateDB`), queued for live Relate store verification: `lens.py repair` and `tests/test_vault_lens.py`. Pending: MCP check (`relate serve`).

## License & Attribution

- **Code (`vault-lens/`):** Apache License 2.0 (see [LICENSE](LICENSE)).
- **Act 2 Tropes Data (`../tropes/`):** Derived from [All The Tropes](https://allthetropes.org) contributors via the MediaWiki Action API, licensed under [Creative Commons Attribution-ShareAlike 4.0 International (CC BY-SA 4.0)](https://creativecommons.org/licenses/by-sa/4.0/). Each `Trope` node carries `source: 'All The Tropes'`, `license: 'CC BY-SA 4.0'`, and its page `url`.
