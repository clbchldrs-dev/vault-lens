My 3 favorite books don't have a lot in common. So I built a Relate graph to connect my reading notes to literary tropes—and find the links I never made.

## Inspiration

I keep my reading notes in a Markdown vault, and I link them by hand when a connection jumps out at me. Most connections never jump. They sit in the prose: a theme two books share, an argument one author makes that another answers a century later, a cluster of notes on Japanese literature quietly drifting away from everything else I read. The vault held the structure the whole time. My linking habit was the bottleneck.

Michael Hunger describes the Relate pattern as taking a real thing, making it a graph, and putting the graph where the questions are. My reading life was the real thing within reach, and my questions were simple ones. How does this book reach that one? Which note holds my whole shelf together? What have I been reading in isolation without noticing—and where do those personal notes touch 3,800 years of shared storytelling tropes?

## What it does

**Act 1 — Vault Lens (`vault-lens/`):** ingests a folder of Markdown notes into Relate as typed nodes — `Work`, `Author`, `Theme`, `Note` — each addressed by a unique relative `key`. Body `[[wikilinks]]` become `LINKS_TO` ground-truth edges, and frontmatter authorship becomes `WRITTEN_BY` edges. On top of that graph it runs shortest-path traversal (`path`), bridge rankings via Brandes betweenness centrality (`bridges`), and disconnected component detection (`orphans`) to surface isolated clusters — plus a `repair` view comparing explicit-only topology against explicit + `PROPOSED` edges.

The headline piece is the extractor. A deterministic mention baseline (`extract.py`) and an OpenAI-compatible semantic LLM pass (`llm_extract.py`) share the exact same proposal interface. Every proposed edge carries a confidence score and verbatim quotes (`quote_from` and `quote_to`), and a deterministic checker (`verify_proposals`) checks both quotes against the actual note bodies — YAML frontmatter never counts — before anything is written. Passing proposals enter the graph idempotently as `PROPOSED` edges with `quote_from`, `quote_to`, and `scorer` persisted on the relationship, following the **Judgment Ledger** pattern from Michael Hunger's `relate-ideas` vault.

A hold-out evaluation harness (`eval_holdout.py`) grades both extractors. It strips a seeded quarter of the ground-truth links from a copy of the vault, optionally redacting every plain mention of the target in the body while protecting frontmatter and surviving `[[wikilinks]]`, and scores both pre-gate and post-gate recovery.

**Act 2 — Tropes Wedge (`tropes/`):** distills a bounded slice of [All The Tropes](https://allthetropes.org) (CC BY-SA 4.0) via the MediaWiki Action API into a sibling Relate store using the same `Work` and `Trope` graph conventions — 8 works across ~3,800 years (*The Epic of Gilgamesh* to *The Avengers*) connected through 2,417 tropes.

## How we built it

Relate carries the whole storage story. The CLI (v1.4.0) and the Python `relate-db` package read and write the same embedded stores, so ingest, traversal queries, extraction, and evaluation all run locally against persistent directories on disk (`store/vault/` and `tropes/store/tropes/`). No external database server or cloud vector store is required; the LLM scorer speaks standard OpenAI-compatible HTTP over Python's stdlib (`urllib`), running against a local model or a bring-your-own API key.

The sample vault is 31 hand-written literary notes — Dostoevsky, Camus, Tolstoy, Frankl, a Japanese cluster with Bashō and Sei Shōnagon — built with known ground truth: a designed five-note island, one deliberately isolated note (`Reading Beowulf`), and one theme note (`Nihilism`) written to be the bridge. It also ships in Relate's native markdown snapshot layout (`sample-vault-native/`) so judges can open the identical 31-node, 118-link, 9-authorship graph with a single `relate` command. My real vault stays private; a copy of it served as the field test.

## Challenges we ran into

The first eval lied to me. Stripping a `[[Title]]` wikilink leaves the title word sitting in the prose, so the mention-based extractor "recovered" hidden links by simple eyesight and posted 1.00 recall. Adding `--redact` removed every plain mention of the target and dropped the keyword baseline to `0.00` — and exposed a second bug where naive string replacement could corrupt surviving wikilinks like `[[The Death of Ivan Ilyich]]` when redacting `Death`.

Wikilink span masking solved a subtle phantom hit too. On the densely linked sample vault, the mention baseline initially reported one proposal — which turned out to be `"Death"` matching inside `[[The Death of Ivan Ilyich]]`. Masking `[[...]]` spans dropped the control vault cleanly to zero proposals.

Real vaults are also messier than samples. Mine holds 154 files under 151 unique titles, and matching edges on `title` initially fanned proposals out across duplicate-title nodes. Moving node identity to a vault-relative `key` and adding path/stem/case-insensitive link resolution reconciled the real vault 1:1:1 — jumping resolved links from 14 to 87, and making 42 verified proposals write exactly 42 idempotent `PROPOSED` edges.

Finally, running a local 24B model on the redacted hold-out benchmark surfaced honest accuracy/latency trade-offs: 18m59s for 31 notes, over-proposing (0.19 precision floor against human-typed ground truth), and paraphrasing 14 of 105 quotes that our non-negotiable deterministic gate rightly dropped.

## Accomplishments that we're proud of

Every number comes from a repeatable run:

- **Sample vault (custom ingest & native snapshot):** 31 notes, 118 `LINKS_TO`, 9 `WRITTEN_BY`, 0 unresolved. `The Brothers Karamazov` reaches `The Stranger` in 3 hops (`Nihilism → The Myth of Sisyphus`), and `Nihilism` tops betweenness at `78.4`, surfacing the 5-note Japanese island and `Reading Beowulf` as orphans.
- **Real-vault field test (154 files, 151 unique titles):** 87 `LINKS_TO` resolved, 182 mention proposals → 42 at `>= 0.75` → 42 quote-gate passed → 42 `PROPOSED` edges written idempotently (1:1:1).
- **Redacted hold-out eval (`seed 42`, 29 stripped links):** keyword baseline scores **0.00** recall (0 proposals); the LLM scorer (`huihui-mistral-small-3.2-24b`) recovers **0.69** recall pre-gate (20/29) and **0.48** recall accepted `>= 0.75` post-gate (14/29).
- **Act 2 Tropes store (`tropes/`):** 2,425 nodes (8 `Work`, 2,417 `Trope`), 3,126 `FEATURES` edges. `The Epic of Gilgamesh` connects to `The Avengers (2012 film)` in **2 hops** via `Worthy Opponent`, and to `Star Wars` in **2 hops** via `We Are as Mayflies`.

## What we learned

Evaluation design decides what a score means. A hold-out that leaks answers through plain mentions measures eyesight; building a redacted harness and a deterministic quote-verification gate turned an empty baseline into a real test of semantic inference and grounded evidence.

Verification scales trust. A proposal carrying verbatim quotes from both files — verified deterministically against the note bodies — is cheap for a human to audit, and storing those judgments as edges turns the graph itself into an inspectable ledger.

## What's next

Verify the live Relate repair run (`lens.py repair`) and MCP workflow (`relate serve`) on the merged submission bundle, link Act 1 reading notes outward into the Act 2 tropes graph so personal vaults and cultural motifs live in one queryable traversal, and record the 90-second demo video ahead of the Dec 10 submission.
