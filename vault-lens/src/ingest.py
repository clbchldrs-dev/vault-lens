"""Vault Lens ingest: a folder of Markdown notes -> a Relate graph.

Nodes: one per note, labeled by frontmatter `type` (Work / Author / Theme / Note).
Every node carries a unique `key`: its vault-relative path without the .md
suffix (e.g. "health/Cookbook", or just "Cookbook" at the root). Titles are
display text only — real vaults repeat them (154 files, 151 unique titles in
Caleb's), so every edge is matched on `key`, never on `title`. A bare
wikilink title that matches several notes resolves deterministically to the
first key in sorted order; a path-qualified link ([[folder/Note]]) resolves
to exactly that note.

Edges:
  LINKS_TO    - from [[wikilinks]] in the body (ground truth, deduped)
  WRITTEN_BY  - Work -> Author, from frontmatter `author:` matching an author note's title
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

WIKILINK = re.compile(r"\[\[([^\]|#]+)(?:[|#][^\]]*)?\]\]")
LABEL = {"work": "Work", "author": "Author", "theme": "Theme", "note": "Note"}


def note_key(path: Path, vault_root: Path | None = None) -> str:
    """Deterministic unique key for a note: vault-relative path, .md stripped."""
    p = path.relative_to(vault_root) if vault_root is not None else Path(path.name)
    return p.with_suffix("").as_posix()


def parse_note(path: Path, vault_root: Path | None = None) -> dict:
    text = path.read_text(encoding="utf-8")
    meta = {}
    body = text
    if text.startswith("---"):
        end = text.find("\n---", 3)
        if end != -1:
            fm = text[3:end]
            body = text[end + 4:]
            for line in fm.splitlines():
                if ":" in line:
                    k, v = line.split(":", 1)
                    meta[k.strip()] = v.strip().strip("'\"")
    title = meta.get("title") or path.stem.replace("-", " ").title()
    return {
        "title": title,
        "key": note_key(path, vault_root),
        "type": meta.get("type", "note").lower(),
        "author": meta.get("author"),
        "year": meta.get("year"),
        "file": path.name,
        "links": sorted(set(WIKILINK.findall(body))),
    }


def cypher_str(s: str) -> str:
    return "'" + (s.replace("\\", "\\\\").replace("'", "\\'")
                   .replace("\n", "\\n").replace("\r", "\\r")) + "'"


def title_index(notes: list) -> dict:
    """title -> sorted list of keys carrying that title."""
    idx = {}
    for n in notes:
        idx.setdefault(n["title"], []).append(n["key"])
    return {t: sorted(ks) for t, ks in idx.items()}


def resolve(target: str, idx: dict, keys: set) -> str | None:
    """Resolve a wikilink/author target to exactly one note key, or None.

    Deterministic order: (1) exact key (path-qualified link), (2) exact
    title — first key in sorted order when the title repeats, (3) filename
    stem ([[the-brothers-karamazov]]) when exactly one note has that stem,
    (4) case-insensitive title when exactly one note carries it. Ambiguous
    fallbacks resolve to None rather than guessing."""
    if target in keys:
        return target
    matches = idx.get(target)
    if matches:
        return matches[0]
    stem = [k for k in keys if k.rsplit("/", 1)[-1] == target]
    if len(stem) == 1:
        return stem[0]
    ci = [k for t, ks in idx.items() if t.lower() == target.lower() for k in ks]
    if len(ci) == 1:
        return ci[0]
    return None


def ingest(vault_dir: str, store_dir: str) -> dict:
    import relate

    root = Path(vault_dir)
    notes = [parse_note(p, root) for p in sorted(root.rglob("*.md"))]
    idx = title_index(notes)
    keys = {n["key"] for n in notes}
    db = relate.connect(store_dir)
    db.execute("MATCH (n) DETACH DELETE n")
    for n in notes:
        label = LABEL.get(n["type"], "Note")
        props = (f"title: {cypher_str(n['title'])}, key: {cypher_str(n['key'])}, "
                 f"file: {cypher_str(n['file'])}, type: {cypher_str(n['type'])}")
        if n["year"]:
            props += f", year: {cypher_str(str(n['year']))}"
        db.execute(f"CREATE (:{label} {{{props}}})")
    links_made = unresolved = written_by = ambiguous = 0
    for n in notes:
        for target in n["links"]:
            if "/" not in target and len(idx.get(target, [])) > 1:
                ambiguous += 1
            tkey = resolve(target, idx, keys)
            if tkey is None:
                unresolved += 1
                continue
            if tkey == n["key"]:
                continue
            db.execute(
                f"MATCH (a {{key: {cypher_str(n['key'])}}}), (b {{key: {cypher_str(tkey)}}}) "
                "CREATE (a)-[:LINKS_TO]->(b)"
            )
            links_made += 1
        if n["author"]:
            akey = resolve(n["author"], idx, keys)
            if akey is not None and akey != n["key"]:
                db.execute(
                    f"MATCH (a {{key: {cypher_str(n['key'])}}}), (b {{key: {cypher_str(akey)}}}) "
                    "CREATE (a)-[:WRITTEN_BY]->(b)"
                )
                written_by += 1
    db.close()
    return {"notes": len(notes), "links": links_made, "written_by": written_by,
            "unresolved_links": unresolved, "ambiguous_links": ambiguous}


if __name__ == "__main__":
    vault, store = sys.argv[1], sys.argv[2]
    print(ingest(vault, store))
