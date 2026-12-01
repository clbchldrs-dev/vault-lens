# Vault Lens — build queue (staged Nov 30, 23:31 ET)

Concept and judging map: `../project-sketch.md`. Working deadline **Thu Dec 10** (submit before the yurt trip).

## Status (updated Nov 30, 23:40 ET — steps 0–4 DONE, verified by running)
- Devpost registration: DONE (Nov 27, clbchldrs-dev, solo).
- Relate: CLI v1.4.0 installed (~/.local/bin/relate) + Python package relate-db in .venv. Store persists; CLI and Python read the same store.
- Sample vault: 31 notes written and machine-verified (0 dangling links; Japanese cluster truly orphaned; Beowulf note isolated).
- Ingest + all three queries run end-to-end on the real sample vault: 31 notes, 118 links, 9 WRITTEN_BY. Path Karamazov->Stranger = 3 hops via The Myth of Sisyphus (the 4-hop theme chain also exists). Top bridge: Nihilism (betweenness 78.4). Orphans: the 5-note Japanese cluster + Reading Beowulf.
- Extractor v1 DONE (Nov 30, 23:45 ET): mention-based scorer behind the proposal interface (confidence + evidence snippet; >= threshold writes PROPOSED edges). Control test on the sample vault: 1 proposal (already densely linked — correct). Real test on Caleb's vault copy: 151 notes -> 172 proposals, 44 at >= 0.75. The production step is swapping the scorer for an LLM pass over the same interface.
- Remaining: step 5 (MCP wrapper — note: Relate ships its own MCP server; check before building), step 6 (README), step 7 (video), step 8 (submit).
- Public GitHub repo: NOT created. Creating it is a publish action — Caleb's call, and it interacts with his pending GitHub-cleanup plan. Local work proceeds regardless.

## Steps, in order
0. **Install/verify Relate** (embedded) on the VM or mini; confirm a store can be created, written, and queried. Record the exact install path in the README as it's proven.
1. **Ingest**: parse a folder of Markdown notes → nodes (Note) + ground-truth edges from wikilinks (LINKS_TO). Frontmatter (author/work/theme) → Work/Author/Theme nodes + WRITTEN_BY / EXPLORES edges.
2. **Extractor (the headline feature)**: LLM pass over note text proposes EXPLORES / INFLUENCED_BY edges with a confidence score; proposals above the bar auto-accept, the rest list for approval. Pitch line: "the graph you never made."
3. **The three demo queries**, CLI first:
   - Shortest path between two works/notes, printed step by step.
   - Bridge notes (betweenness) — "which note splits the vault if deleted?"
   - Orphan clusters — components disconnected from the mainland.
4. **Sample vault**: hand-write ~30–50 literary-bookshelf notes (works, authors, themes) — small, honest sample data. Caleb's real vault never enters the repo.
5. **MCP wrapper**: thin server exposing the three queries so an agent can ask them.
6. **README + reproducibility**: setup from a clean clone in under 5 minutes; the persistent store ships in `store/` for judges to inspect.
7. **Demo video** (Dec 9): load vault → Karamazov→Camus path → orphan cluster → bridge note. 90 seconds.
8. **Submit on Devpost Dec 10.** Repo public with the `relate` topic through Dec 17.

## Schedule pressure (honest)
- Dec 1 morning is already spoken for: ASTS resume + Lee blurb (his top quest).
- Build window is Dec 1–6 in desk blocks around coaching (Mon/Wed/Fri) and BJJ. Dec 5 is the promotion party; Dec 11–13 is the trip.
- Slippage rule: if step 3 isn't end-to-end by Dec 6, cut the MCP wrapper (step 5) before cutting the extractor — the extractor is the pitch.
