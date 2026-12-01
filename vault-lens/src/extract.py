"""Vault Lens extractor: propose the edges the author never typed.

For every note, scan the body for mentions of other notes' titles that are
NOT already wikilinked. Each mention becomes a proposal with a confidence
score and a text evidence snippet:

  confidence = 0.5 base for one mention, +0.15 per extra mention (cap 0.9),
               +0.1 if the mention sits in a heading.

Proposals at or above --accept are written to the store as PROPOSED edges;
the rest print for human review. (The production version swaps this scorer
for an LLM pass over the same interface: title candidates in, scored
proposals out.)

Usage:
  extract.py <vault_dir> [--store <store_dir>] [--accept 0.75] [--limit 20]
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(__file__).rsplit("/", 1)[0])
from ingest import parse_note, cypher_str, title_index, resolve  # noqa: E402

WIKILINK = re.compile(r"\[\[([^\]|#]+)(?:[|#][^\]]*)?\]\]")


def body_of(path: Path) -> str:
    text = path.read_text(encoding="utf-8")
    if text.startswith("---"):
        end = text.find("\n---", 3)
        if end != -1:
            return text[end + 4:]
    return text


def propose(vault_dir: str):
    root = Path(vault_dir)
    paths = sorted(root.rglob("*.md"))
    notes = {}
    for p in paths:
        n = parse_note(p, root)
        notes[n["key"]] = (p, n)
    idx = title_index([n for _, n in notes.values()])
    keys = set(notes)
    # Mention targets are titles; a duplicated title proposes an edge to its
    # canonical note (first key in sorted order) — deterministic, one edge.
    titles = sorted(idx.keys(), key=len, reverse=True)
    proposals = []
    for skey, (path, note) in notes.items():
        title = note["title"]
        body = body_of(path)
        # Mask existing [[wikilink]] spans (same length, so offsets stay
        # valid): a title string inside a link to another note — "Death"
        # inside [[The Death of Ivan Ilyich]] — is not a mention.
        masked = WIKILINK.sub(lambda m: " " * (m.end() - m.start()), body)
        linked = set(note["links"])
        headings = "\n".join(l for l in masked.splitlines() if l.lstrip().startswith("#"))
        for target in titles:
            tkey = resolve(target, idx, keys)
            if tkey is None or tkey == skey or target in linked or len(target) < 4:
                continue
            hits = [m.start() for m in re.finditer(rf"(?<!\w){re.escape(target)}(?!\w)", masked)]
            if not hits:
                continue
            conf = min(0.9, 0.5 + 0.15 * (len(hits) - 1))
            if re.search(rf"(?<!\w){re.escape(target)}(?!\w)", headings):
                conf = min(0.95, conf + 0.1)
            start = max(0, hits[0] - 40)
            snippet = " ".join(body[start:hits[0] + len(target) + 40].split())
            # Verbatim quotes for the verification gate: a slice of the source
            # body around the mention, and the target note's first body line.
            q_start = max(0, hits[0] - 80)
            quote_from = body[q_start:hits[0] + len(target) + 80]
            target_body = body_of(notes[tkey][0])
            first_line = next((l.strip() for l in target_body.splitlines()
                               if l.strip() and not l.lstrip().startswith("#")), "")
            proposals.append({"from": title, "to": target,
                              "from_key": skey, "to_key": tkey,
                              "confidence": round(conf, 2),
                              "mentions": len(hits), "evidence": snippet,
                              "quote_from": quote_from, "quote_to": first_line[:200]})
    proposals.sort(key=lambda p: (-p["confidence"], -p["mentions"], p["from_key"], p["to_key"]))
    return proposals, len(notes)


def verify_proposals(vault_dir: str, proposals: list) -> tuple:
    """Quote-verification gate: a proposal survives only if its quote_from is
    a verbatim substring of the source note's BODY and its quote_to is a
    verbatim substring of the target note's BODY (frontmatter never counts —
    a quote that only exists in metadata is not evidence). Deterministic —
    an LLM that invents a quote loses the edge, no judgment call involved."""
    texts = {}
    root = Path(vault_dir)
    for p in sorted(root.rglob("*.md")):
        n = parse_note(p, root)
        texts[n["key"]] = body_of(p)
    passed, dropped = [], []
    for prop in proposals:
        src = texts.get(prop.get("from_key"), "")
        dst = texts.get(prop.get("to_key"), "")
        if prop.get("quote_from") and prop["quote_from"] in src and \
           prop.get("quote_to") and prop["quote_to"] in dst:
            passed.append(prop)
        else:
            dropped.append(prop)
    return passed, dropped


if __name__ == "__main__":
    args = sys.argv[1:]
    vault = args[0]
    store = args[args.index("--store") + 1] if "--store" in args else None
    accept = float(args[args.index("--accept") + 1]) if "--accept" in args else 0.75
    limit = int(args[args.index("--limit") + 1]) if "--limit" in args else 20
    proposals, n_notes = propose(vault)
    accepted = [p for p in proposals if p["confidence"] >= accept]
    print(f"{n_notes} notes scanned -> {len(proposals)} proposals, {len(accepted)} at >= {accept}")
    for p in proposals[:limit]:
        mark = "ACCEPT" if p["confidence"] >= accept else "review"
        print(f"  [{mark} {p['confidence']}] {p['from']} -> {p['to']} (x{p['mentions']}) :: ...{p['evidence']}...")
    # The quote gate runs on every run, dry or stored — an [ACCEPT] line
    # above is a scorer claim, not a verified edge, until the gate passes it.
    accepted, rejected = verify_proposals(vault, accepted)
    print(f"Quote gate: {len(accepted)} passed, {len(rejected)} dropped (unverifiable quotes)")
    if store:
        import relate
        db = relate.connect(store)
        # Idempotent: a re-run replaces the PROPOSED layer, never duplicates it.
        db.execute("MATCH ()-[r:PROPOSED]->() DELETE r")
        made = 0
        for p in accepted:
            db.execute(
                f"MATCH (a {{key: {cypher_str(p['from_key'])}}}), (b {{key: {cypher_str(p['to_key'])}}}) "
                f"CREATE (a)-[:PROPOSED {{confidence: {p['confidence']}, mentions: {p['mentions']}, "
                f"scorer: 'mention', quote_from: {cypher_str(p['quote_from'])}, "
                f"quote_to: {cypher_str(p['quote_to'])}}}]->(b)"
            )
            made += 1
        db.close()
        print(f"Wrote {made} PROPOSED edges to {store}")
