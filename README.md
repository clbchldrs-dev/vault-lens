# Vault Lens

**The graph you never made:** turn Markdown vaults into Relate graphs that propose quote-verified missing links, expose bridge notes, and surface isolated clusters.

A submission to the [Relate by Neo4j Hackathon](https://relate.devpost.com/).

## Layout

- **`vault-lens/` — Act 1.** Your own Markdown vault as a graph: ingest, missing-edge inference (mention baseline + LLM scorer), a deterministic quote-verification gate, hold-out evaluation, topology repair, and graph queries. Start with [`vault-lens/README.md`](vault-lens/README.md) — quickstart, verified numbers, and the eval methodology live there.
- **`tropes/` — Act 2.** A distilled public cultural graph: 8 works from *The Epic of Gilgamesh* to *The Avengers* and 2,417 tropes from [All The Tropes](https://allthetropes.org), in the same `Work` / `Trope` graph conventions. See `tropes/NIGHT-LOG.md` for the build record.

## License

Code is Apache-2.0 (see `vault-lens/LICENSE`). The tropes dataset is derived from All The Tropes and is CC BY-SA 4.0; attribution is recorded on the data itself and in `tropes/`.
