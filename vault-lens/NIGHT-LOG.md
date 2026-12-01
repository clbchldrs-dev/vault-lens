# Night log — Vault Lens

## 2026-12-01 ~01:00 ET — docs agent (native vault + drafts)

**Files written:**
- `sample-vault-native/` — the 31 sample notes re-laid for Relate's native markdown codec: type folders (Work/ 10, Author/ 5, Theme/ 9, Note/ 7), frontmatter scalars (type/title/author/year) as properties, body wikilinks converted to a `LINKS_TO` frontmatter list with path-style targets, work authorship as a `WRITTEN_BY` list. Converter totals: 118 LINKS_TO entries + 9 WRITTEN_BY entries — identical to the custom ingest's verified counts.
- `README.md` — setup (<5 min), the three queries, extractor + quote gate, eval, native-open option, verified-numbers table, Judgment Ledger framing, honest status section.
- `DEVPOST-STORY-DRAFT.md` — all seven template sections drafted from verified facts only; LLM scorer, repair run, and tropes layer written as in-progress/planned.

**Native-open check (actually run):**
- Command: `relate --snapshot-format markdown --markdown-body-properties text --database sample-vault-native "MATCH (n) RETURN count(n) AS nodes"`
- Output: `{"nodes":31}` — required 31, got 31.
- Label breakdown: Work 10, Author 5, Theme 9, Note 7. Relationship counts: LINKS_TO 118, WRITTEN_BY 9 — the codec reproduces the custom ingest's graph exactly.
- Codec notes: first open records its settings under `.relate/` in the folder (plus `.cypherlite.lock` / `.cypherlite.writer` markers), so later opens need no flags; read-only queries left the markdown files byte-unchanged (verified by diff against a scratch copy).
- Original `sample-vault/` untouched: still 31 flat .md files, no store artifacts.

**Blockers:** none. Devpost and GitHub untouched, per instructions — both drafts are files only.

## 2026-12-01 ~01:05 ET — build agent (dedupe fix + LLM scorer)

Scope: (1) duplicate-title dedupe fix, (2) LLM scorer behind the proposal
interface + redacted hold-out eval. Mid-build, Gemini's engineering review
(~/workspace/relate-hackathon/GEMINI-REVIEW-RESULTS.md) landed and
reordered the work: eval-harness fixes first, then extractor/lens fixes,
then the eval. All numbers below were produced by running the code in
this session.

**Files changed:**
- `src/ingest.py` — every note gets a unique `key` (vault-relative path,
  .md stripped); nodes store `key`; all edges MATCH on `key`, never title.
  `resolve()` is deterministic: exact key → exact title (first sorted key)
  → unique filename stem → unique case-insensitive title. `cypher_str`
  now escapes newlines. Ingest reports `ambiguous_links` (bare titles
  matching several notes; count only — resolution picks the first key).
- `src/extract.py` — proposals are key-addressed (`from_key`/`to_key`);
  mention scan masks [[wikilink]] spans before matching; the quote gate
  checks note BODIES only (frontmatter never counts) and runs on every
  invocation, dry runs included; PROPOSED writes are idempotent (existing
  PROPOSED layer deleted first) and persist `quote_from`, `quote_to`,
  and `scorer` on the edge.
- `src/lens.py` — graph is key-addressed with title fallback for pre-key
  stores; all three queries take `--include-proposed` and default to
  ground-truth edges only (previously `path` silently traversed PROPOSED
  while bridges/orphans ignored them); self-loops can no longer crash
  load_graph.
- `src/eval_holdout.py` — redaction rewritten: body only, [[...]] spans
  protected verbatim, word-bounded, case-insensitive; precision reports
  `n/a` when a pool has no scored proposals (was a flattering 1.00);
  scores print pre-gate and post-gate (verify_proposals wired in);
  `--scorer mention|llm` added.
- `src/llm_extract.py` — NEW. LLM scorer over the same proposal
  interface: per note, the model gets the body + candidate titles and
  returns scored connections with verbatim quotes; off-list titles are
  dropped, confidence is clamped, and the same quote gate decides what
  becomes an edge. OpenAI-compatible client (urllib, no new deps).
  Env config: VAULT_LENS_LLM_BASE_URL / VAULT_LENS_LLM_MODEL /
  VAULT_LENS_LLM_API_KEY / VAULT_LENS_LLM_PROXY, with OPENAI_BASE_URL /
  OPENAI_API_KEY as fallbacks. Default endpoint: LM Studio on the Mac
  mini via the tailnet proxy (http_proxy port swapped to 3130 →
  http://mini-tailnet:1234/v1).
- `tests/test_llm_stub.py` — NEW. Stubbed-transport smoke test: proposal
  shape, off-list rejection, confidence clamp, gate pass/drop. Passes.

**Job 1 — dedupe fix, verified.**
Pre-fix reproduction (original code): real-vault extract reported "44 at
>= 0.75, wrote 44" but the store held **46 PROPOSED edges** — title-keyed
MATCH fanned out across duplicate-title nodes. Duplicated titles in
~/workspace/vault: 'Agents' ×2, 'Readme' ×2, 'Design State' ×2 (154
files, 151 unique titles).

Sample vault, post-fix (must-not-change numbers — all identical):
31 notes, 118 links, 9 written_by, 0 unresolved; path Karamazov→Stranger
= 3 hops via Nihilism → The Myth of Sisyphus; top bridge Nihilism 78.4;
orphans = Japanese cluster (5) + Reading Beowulf. Lens also verified
against the pre-key committed store (store/vault) via the title fallback.

Real vault (~/workspace/vault), post-fix:
- Ingest: 154 notes, 87 LINKS_TO, 21 unresolved, 0 ambiguous.
  (Dedupe-only build measured 74 links / 34 unresolved; the stem +
  case-insensitive resolution from Gemini's ingest finding accounts for
  the rest. The original code resolved 14.)
- Extract (mention scorer): 154 notes scanned → 182 proposals, 42 at
  >= 0.75; quote gate 42 passed / 0 dropped; **store holds exactly 42
  PROPOSED edges after two consecutive --store runs** (idempotent).
  Proposals == gate-passed == edges in store: reconciled 1:1:1.
  (The dedupe-only build measured 191 proposals / 47 accepted; wikilink
  masking removed the in-link pseudo-mentions — see below.)

**Gemini review items — disposition.**
- Eval redaction corrupting surviving wikilinks/frontmatter: FIXED.
- Precision 1.00 on empty pools: FIXED (n/a).
- Eval never applied the quote gate: FIXED (pre/post-gate scores).
- Mention scan matching inside [[wikilinks]]: FIXED (span masking).
  Empirical confirmation: the sample vault's one control proposal
  (Suffering and Meaning → Death) rested entirely on "Death" inside
  [[The Death of Ivan Ilyich]]; post-fix the control run yields 0
  proposals. BUILD-QUEUE's "1 proposal — correct" note is superseded:
  the proposal was the bug's artifact.
- Quote gate reading frontmatter: FIXED (body only).
- Gate skipped on dry runs: FIXED (runs always).
- Quotes not persisted on PROPOSED edges: FIXED (round-trip verified by
  reading r.quote_from / r.quote_to / r.scorer back from the store).
- PROPOSED writes not idempotent: FIXED (two runs → 42 edges, above).
- Lens split-brain on PROPOSED + self-loop crash: FIXED
  (--include-proposed on all three queries; self-loops skipped).
- Path/stem/case wikilink resolution: FIXED in resolve().
- Scorer seam: llm_extract.propose_llm mirrors propose()'s interface and
  the eval selects via --scorer. One deviation, deliberate:
  verify_proposals stays an explicit step rather than folding inside
  propose() — both CLIs and the eval call it visibly, which keeps
  pre-gate numbers reportable.

**Corrected-harness keyword baselines (seed 42, 29 stripped).**
Old harness measured: naive recall 1.00 (30 proposals, FP 1); redacted
recall 0.00 (1 proposal, FP 1; accepted-pool precision printed as 1.00).
Corrected harness:
- Naive: 29 proposals — TP 29, FP 0, precision 1.00, recall 1.00,
  pre-gate and post-gate identical. (Still leak-by-design: stripping
  leaves the title as plain text. The redacted variant is the honest
  benchmark.)
- Redacted: **0 proposals** — precision n/a, **recall 0.00**. This is
  the baseline the LLM scorer is measured against.

**LLM endpoint check.**
GET http://mini-tailnet:1234/v1/models through the tailnet proxy
answered with 12 models. Chat smoke test: the default model
(huihui-mistral-small-3.2-24b-instruct-2506-abliterated-v2) returned a
clean JSON array; thinkingmachines/inkling-2-mini spent its whole token
budget in reasoning_content and returned empty content, so it is not
the default.

**LLM redacted hold-out eval (corrected harness, seed 42, 29 stripped).**
Model: huihui-mistral-small-3.2-24b-instruct-2506-abliterated-v2 via
LM Studio on the mini. Wall time 18m59s for 31 notes (~37s/call — budget
demo scripts accordingly).
- All proposals (105): TP 20, FP 85, precision 0.19, **recall 0.69**
- All proposals, post-gate (91): TP 15, FP 76, precision 0.16, recall 0.52
- Accepted >= 0.75 (84): TP 16, FP 68, precision 0.19, recall 0.55
- Accepted >= 0.75, post-gate (78): TP 14, FP 64, precision 0.18,
  recall 0.48

Against the corrected keyword baseline (redacted recall 0.00, zero
proposals), the LLM scorer recovers 20 of the 29 hidden edges — the
inference layer works. Two honest costs, both visible in the numbers:
(1) precision is low — the local 24B model over-proposes (105 proposals
for 31 notes); note the eval counts every proposal absent from ground
truth as FP, including connections a human might accept but the author
never typed, so 0.19 is a floor, not a verdict. (2) The quote gate
dropped 14 of 105 proposals, 5 of them TPs — the model paraphrases
quotes it was told to copy verbatim, and the gate does not negotiate.
Post-gate accepted recall is 0.48 vs the baseline's 0.00.

**LLM CLI end-to-end check** (3-note scratch vault: The Hobbit /
J R R Tolkien / The Reluctant Hero, no wikilinks): ingest wrote the
WRITTEN_BY edge from frontmatter; llm_extract proposed 4 edges, all
>= 0.75, gate 4 passed / 0 dropped, and the store holds exactly those 4
PROPOSED edges with scorer='llm' and quotes persisted. All four are
semantically correct connections.

**Blockers:** none. Not done here (out of this task's scope): the
topology repair run, MCP check, README/story updates for the new
numbers, and the public repo (Caleb's call). BUILD-QUEUE's status block
still shows pre-tonight wording — worth a refresh pass with these
numbers.

## VM verification of refresh-3 (Dec 1, ~02:23 ET, Quill)

Merged mini/VM tree verified end-to-end on the VM with live Relate:
- Tests: stub smoke OK; unittest 8/8 OK.
- Sample vault: ingest 31 notes / 118 links / 9 WRITTEN_BY, 0 unresolved; native Relate open identical (31/118/9); path Karamazov→Stranger 3 hops via Nihilism → The Myth of Sisyphus; top bridge Nihilism 78.4; orphans = 5-note Japanese cluster + Reading Beowulf.
- Real vault (~/workspace/vault): 154 notes → 87 LINKS_TO → 182 proposals, 42 at ≥0.75 → quote gate 42 passed / 0 dropped → exactly 42 PROPOSED edges (1:1:1 reconciled).
- Repair (real vault): before 94 clusters / mainland 60 / 94 orphan notes → after (+PROPOSED) 75 clusters / mainland 79 / 75 orphan notes. 19 notes pulled into the mainland by proposed edges.
