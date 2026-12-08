# Cursor kickoff — plug the extracted corpus into Combat Flow

## What this is

`merged.json` is the mass-research extraction from Caleb's own saved martial-arts content: Instagram saved posts, Facebook saves, YouTube Watch Later. Every row carries a source URL and a verbatim quote. Extracted in the cloud Dec 7, 2026; nothing here was invented — empty edge lists mean the source didn't support the edge.

## Counts (validated, zero dangling refs)

- 53 movements: 40 new, 13 existing (existing rows are fresh source evidence for vault nodes — reuse the key, don't duplicate)
- 7 new positions: butterfly-half-guard, knee-shield-half-guard, deep-half-guard, x-guard, seated-guard, standing-rear-body-lock, short-offense
- 69 skipped, each with a reason in the file (mostly mobility/conditioning with no named technique, memes, interviews, title-only videos)
- Sources: Instagram 8 movements, Facebook 2, YouTube 47 (some overlap deduped by key; `sources` field on each row says where it came from)

## Decisions for you (don't guess these)

1. Seven tricking moves have empty `arts`: backflip, butterfly-twist, aerial-twist, gainer, flash-kick, sideswipe, touchdown-raiz. No art key fits — tricking/wushu isn't in the ontology. Either add a `tricking` art or leave them art-less; the graph build refuses empty Art stubs, so decide before appending.
2. Three new mechanics were coined: `aerial-rotation`, `grip-break`, `head-movement`. Accept them or remap to existing mechanics.
3. Some YouTube rows rest on descriptions only (no captions): Gordon Ryan's guard-passing video, the armbar-escape video. The Danaher takedowns transcript came from a third-party transcript site, not yt-dlp. Treat those rows as lower-confidence evidence.

## Plug-in steps

1. Convert each new movement to a `MOVEMENTS` tuple in `build_vault.py` — field order: key, title, role, mechanic, arts, body, opens_from, leads_to, at_range, becomes, translates_to, shares_mechanic, builds_on, sets_up. New positions go to `POSITIONS` in the same file's format.
2. Append the source URL to the body text as provenance, e.g. `Source: <url>`.
3. Run `python3 build_vault.py` to regenerate `vault/`.
4. Rerun the judge queries in `queries/demo.cypher` — counts, the jab-to-RNC path, permutations, translations — and confirm they still pass with the bigger graph.
5. Update the seeded-graph counts in `README.md` (was 75 movements / 1,103 edges).

## Dates

Demo Dec 9. Submit on Devpost Dec 10. Repo public with the `relate` topic through Dec 17.
