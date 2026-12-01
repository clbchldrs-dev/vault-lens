"""Hold-out edge eval: strip known wikilinks, ask the extractor to find them.

Ground truth = the sample vault's typed wikilinks. We copy the vault, remove
a seeded random 25% of the link edges from the body text, run the extractor
on the stripped copy, and score its proposals against the removed edges:

  recall    = recovered stripped edges / total stripped edges
  precision = proposals that are real ground-truth edges / all proposals
              (counted at the extractor's accept bar and overall)

Scores print twice: pre-gate (the scorer's raw proposals) and post-gate
(after extract.verify_proposals drops unverifiable quotes).

Run: eval_holdout.py <vault_dir> [--seed 42] [--strip 0.25] [--accept 0.75]
     [--redact] [--scorer mention|llm]
"""
from __future__ import annotations

import random
import re
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(__file__).rsplit("/", 1)[0])
from ingest import parse_note  # noqa: E402
from extract import propose, verify_proposals  # noqa: E402

WIKILINK = re.compile(r"\[\[([^\]|#]+)((?:[|#])[^\]]*)?\]\]")


def redact_mentions(text: str, dst: str) -> str:
    """Replace plain mentions of dst with [redacted] — BODY only.

    Frontmatter is left untouched, [[wikilink]] spans are protected verbatim
    (redacting "Death" must not corrupt a surviving [[The Death of Ivan
    Ilyich]] link), and matching is word-bounded and case-insensitive, so
    recovery requires inference from context, not keyword spotting."""
    fm, body = "", text
    if text.startswith("---"):
        end = text.find("\n---", 3)
        if end != -1:
            fm, body = text[:end + 4], text[end + 4:]
    pat = re.compile(rf"(?<!\w){re.escape(dst)}(?!\w)", re.IGNORECASE)
    out, pos = [], 0
    for m in WIKILINK.finditer(body):
        out.append(pat.sub("[redacted]", body[pos:m.start()]))
        out.append(m.group(0))
        pos = m.end()
    out.append(pat.sub("[redacted]", body[pos:]))
    return fm + "".join(out)


def main():
    args = sys.argv[1:]
    vault = args[0]
    seed = int(args[args.index("--seed") + 1]) if "--seed" in args else 42
    frac = float(args[args.index("--strip") + 1]) if "--strip" in args else 0.25
    accept = float(args[args.index("--accept") + 1]) if "--accept" in args else 0.75
    redact = "--redact" in args
    scorer = args[args.index("--scorer") + 1] if "--scorer" in args else "mention"

    paths = sorted(Path(vault).rglob("*.md"))
    ground_truth = set()
    for p in paths:
        n = parse_note(p)
        for t in n["links"]:
            if t != n["title"]:
                ground_truth.add((n["title"], t))

    rng = random.Random(seed)
    stripped = set(rng.sample(sorted(ground_truth), int(len(ground_truth) * frac)))

    work = Path("/tmp/holdout-vault")
    shutil.rmtree(work, ignore_errors=True)
    shutil.copytree(vault, work)
    by_title = {parse_note(p)["title"]: p for p in sorted(work.rglob("*.md"))}
    for src, dst in stripped:
        p = by_title[src]
        text = p.read_text(encoding="utf-8")
        text = WIKILINK.sub(lambda m: m.group(1) if m.group(1) == dst else m.group(0), text)
        if redact:
            text = redact_mentions(text, dst)
        p.write_text(text, encoding="utf-8")

    if scorer == "llm":
        from llm_extract import propose_llm, llm_config
        print(f"scorer: llm ({llm_config()['model']})")
        proposals, n_notes = propose_llm(str(work))
    else:
        proposals, n_notes = propose(str(work))
    surviving = ground_truth - stripped

    def score(pool):
        tp = sum(1 for p in pool if (p["from"], p["to"]) in stripped)
        fp = sum(1 for p in pool if (p["from"], p["to"]) not in ground_truth)
        dup = sum(1 for p in pool if (p["from"], p["to"]) in surviving)
        # No scored proposals means precision is undefined — report n/a,
        # never a flattering 1.00 for emitting nothing.
        prec = tp / (tp + fp) if (tp + fp) else None
        rec = tp / len(stripped) if stripped else 0.0
        return tp, fp, dup, prec, rec

    def show(label, pool):
        tp, fp, dup, prec, rec = score(pool)
        prec_s = f"{prec:.2f}" if prec is not None else "n/a"
        print(f"  {label}: TP {tp} | FP {fp} | already-linked {dup} | precision {prec_s} | recall {rec:.2f}")

    # Score twice: the scorer's raw output, and what survives the
    # quote-verification gate — a proposal with an invented quote earns
    # nothing post-gate.
    gated, _dropped = verify_proposals(str(work), proposals)
    gated_acc = [p for p in gated if p["confidence"] >= accept]
    acc_p = [p for p in proposals if p["confidence"] >= accept]
    print(f"vault: {n_notes} notes, ground-truth edges: {len(ground_truth)}, stripped: {len(stripped)} (seed {seed})")
    show(f"all proposals ({len(proposals)})", proposals)
    show(f"all proposals, post-gate ({len(gated)})", gated)
    show(f"accepted >= {accept} ({len(acc_p)})", acc_p)
    show(f"accepted >= {accept}, post-gate ({len(gated_acc)})", gated_acc)


if __name__ == "__main__":
    main()
