"""Vault Lens LLM extractor: the mention scorer's production replacement.

Same proposal interface as extract.propose — title candidates in, scored
proposals out, each carrying verbatim quotes for the deterministic
verification gate in extract.verify_proposals. The difference is candidate
generation: instead of spotting exact title strings in the text, an LLM
reads each note and judges which other notes it is substantively connected
to, so connections survive the target's name never appearing (the redacted
hold-out case, where the keyword baseline scores recall 0.00).

Configuration (env vars):
  VAULT_LENS_LLM_BASE_URL  OpenAI-compatible base (default
                           http://localhost:1234/v1, LM Studio's local endpoint)
  VAULT_LENS_LLM_MODEL     model id (default huihui-mistral-small-3.2-24b)
  VAULT_LENS_LLM_API_KEY   bearer key (default "lm-studio", its placeholder)
  VAULT_LENS_LLM_PROXY     proxy for reaching the endpoint, if any;
                           default "none" (direct connection).

Usage:
  llm_extract.py <vault_dir> [--store <store_dir>] [--accept 0.75] [--limit 20]
"""
from __future__ import annotations

import json
import os
import re
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(__file__).rsplit("/", 1)[0])
from ingest import parse_note, cypher_str, title_index, resolve  # noqa: E402
from extract import body_of, verify_proposals  # noqa: E402

DEFAULT_MODEL = "huihui-mistral-small-3.2-24b-instruct-2506-abliterated-v2"
MAX_BODY_CHARS = 5000


def llm_config() -> dict:
    proxy = os.environ.get("VAULT_LENS_LLM_PROXY") or "none"
    return {
        "base_url": (os.environ.get("VAULT_LENS_LLM_BASE_URL")
                     or os.environ.get("OPENAI_BASE_URL")
                     or "http://localhost:1234/v1"),
        "model": os.environ.get("VAULT_LENS_LLM_MODEL", DEFAULT_MODEL),
        "api_key": (os.environ.get("VAULT_LENS_LLM_API_KEY")
                    or os.environ.get("OPENAI_API_KEY")
                    or "lm-studio"),
        "proxy": proxy,
    }


def chat(messages: list, cfg: dict, max_tokens: int = 1200) -> str:
    handlers = []
    if cfg["proxy"] and cfg["proxy"] != "none":
        handlers.append(urllib.request.ProxyHandler({"http": cfg["proxy"], "https": cfg["proxy"]}))
    else:
        handlers.append(urllib.request.ProxyHandler({}))
    opener = urllib.request.build_opener(*handlers)
    payload = json.dumps({
        "model": cfg["model"], "temperature": 0, "max_tokens": max_tokens,
        "messages": messages,
    }).encode("utf-8")
    req = urllib.request.Request(
        cfg["base_url"].rstrip("/") + "/chat/completions",
        data=payload,
        headers={"Content-Type": "application/json",
                 "Authorization": f"Bearer {cfg['api_key']}"},
    )
    with opener.open(req, timeout=300) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    return data["choices"][0]["message"]["content"] or ""


def parse_json_array(text: str) -> list:
    start, end = text.find("["), text.rfind("]")
    if start == -1 or end <= start:
        return []
    try:
        out = json.loads(text[start:end + 1])
    except json.JSONDecodeError:
        return []
    return out if isinstance(out, list) else []


PROMPT = """You are mapping connections between notes in a personal knowledge vault.

Below is one note, titled "{title}". Here is its text:

---
{body}
---

Here are the titles of the other notes in the vault:
{candidates}

Which of those notes is this note substantively connected to — shared subject
matter, one discussing or building on the other, a work and its author, a work
and a theme it explores — whether or not the title is ever mentioned in the
text? Judge from meaning, not keyword overlap. It is fine to return an empty
list if nothing is genuinely connected.

Reply with ONLY a JSON array, no other text. One object per connection:
[{{"to": "<exact title from the list>", "confidence": <0.0 to 1.0>,
   "quote": "<a short passage copied EXACTLY, word for word, from the note text above that shows the connection>"}}]

Confidence: 0.9+ = the connection is unmistakable, 0.75 = strong, 0.5 =
plausible but debatable. Do not invent quotes; copy them character for
character or leave the connection out."""


def propose_llm(vault_dir: str, cfg: dict | None = None):
    cfg = cfg or llm_config()
    root = Path(vault_dir)
    notes = {}
    for p in sorted(root.rglob("*.md")):
        n = parse_note(p, root)
        notes[n["key"]] = (p, n)
    idx = title_index([n for _, n in notes.values()])
    keys = set(notes)
    all_titles = sorted(idx.keys())
    proposals = []
    for skey, (path, note) in notes.items():
        body = body_of(path)
        linked = set(note["links"])
        candidates = [t for t in all_titles
                      if t != note["title"] and t not in linked and len(t) >= 4]
        if not candidates:
            continue
        prompt = PROMPT.format(title=note["title"], body=body[:MAX_BODY_CHARS],
                               candidates="\n".join(f"- {t}" for t in candidates))
        raw = chat([{"role": "user", "content": prompt}], cfg)
        for item in parse_json_array(raw):
            if not isinstance(item, dict):
                continue
            target = item.get("to")
            if target not in candidates:
                continue
            tkey = resolve(target, idx, keys)
            if tkey is None or tkey == skey:
                continue
            try:
                conf = float(item.get("confidence", 0))
            except (TypeError, ValueError):
                continue
            conf = round(min(1.0, max(0.0, conf)), 2)
            quote = str(item.get("quote", "")).strip()
            target_body = body_of(notes[tkey][0])
            first_line = next((l.strip() for l in target_body.splitlines()
                               if l.strip() and not l.lstrip().startswith("#")), "")
            proposals.append({"from": note["title"], "to": target,
                              "from_key": skey, "to_key": tkey,
                              "confidence": conf, "mentions": 0,
                              "evidence": " ".join(quote.split())[:200],
                              "quote_from": quote, "quote_to": first_line[:200]})
    proposals.sort(key=lambda p: (-p["confidence"], p["from_key"], p["to_key"]))
    return proposals, len(notes)


if __name__ == "__main__":
    args = sys.argv[1:]
    vault = args[0]
    store = args[args.index("--store") + 1] if "--store" in args else None
    accept = float(args[args.index("--accept") + 1]) if "--accept" in args else 0.75
    limit = int(args[args.index("--limit") + 1]) if "--limit" in args else 20
    cfg = llm_config()
    if "--model" in args:
        cfg["model"] = args[args.index("--model") + 1]
    print(f"LLM scorer: {cfg['model']} @ {cfg['base_url']}")
    proposals, n_notes = propose_llm(vault, cfg)
    accepted = [p for p in proposals if p["confidence"] >= accept]
    print(f"{n_notes} notes scanned -> {len(proposals)} proposals, {len(accepted)} at >= {accept}")
    for p in proposals[:limit]:
        mark = "ACCEPT" if p["confidence"] >= accept else "review"
        print(f"  [{mark} {p['confidence']}] {p['from']} -> {p['to']} :: ...{p['evidence']}...")
    # The quote gate runs on every run, dry or stored (same rule as extract.py).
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
                f"scorer: 'llm', quote_from: {cypher_str(p['quote_from'])}, "
                f"quote_to: {cypher_str(p['quote_to'])}}}]->(b)"
            )
            made += 1
        db.close()
        print(f"Wrote {made} PROPOSED edges to {store}")
