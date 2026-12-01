"""Stub smoke test for the LLM scorer: no endpoint involved.

Monkeypatches llm_extract.chat with canned responses and checks that
propose_llm (a) emits proposals in the shared interface shape, (b) drops
titles outside the candidate list, (c) clamps confidence, and (d) produces
quotes the verification gate can check — a fabricated quote must fail it.

Run: .venv/bin/python tests/test_llm_stub.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
import llm_extract  # noqa: E402
from extract import verify_proposals  # noqa: E402

VAULT = str(Path(__file__).resolve().parent.parent / "sample-vault")

CANNED = {
    # A real connection with a verbatim quote from the note's own text
    # (and an over-range confidence to exercise the clamp).
    "The Brothers Karamazov": (
        '[{"to": "Guilt and Redemption", "confidence": 1.4, '
        '"quote": "a murder mystery wrapped around a theological argument"}]'
    ),
    # One invented target (not a candidate) + one fabricated quote.
    "The Stranger": (
        '[{"to": "No Such Note", "confidence": 0.9, "quote": "x"}, '
        '{"to": "Existentialism", "confidence": 0.8, "quote": "this sentence was never written"}]'
    ),
}


def fake_chat(messages, cfg, max_tokens=1200):
    prompt = messages[0]["content"]
    for title, reply in CANNED.items():
        if f'titled "{title}"' in prompt:
            return reply
    return "[]"


def main():
    llm_extract.chat = fake_chat
    proposals, n = llm_extract.propose_llm(VAULT, cfg={"model": "stub"})
    assert n == 31, n
    tos = {(p["from"], p["to"]) for p in proposals}
    assert ("The Brothers Karamazov", "Guilt and Redemption") in tos, tos
    assert all(p["to"] != "No Such Note" for p in proposals), "off-list title leaked"
    kar = next(p for p in proposals if p["from"] == "The Brothers Karamazov")
    assert kar["confidence"] == 1.0, kar["confidence"]  # 1.4 clamped
    assert kar["from_key"] and kar["to_key"], "keys missing from proposal"
    passed, dropped = verify_proposals(VAULT, proposals)
    passed_pairs = {(p["from"], p["to"]) for p in passed}
    dropped_pairs = {(p["from"], p["to"]) for p in dropped}
    assert ("The Brothers Karamazov", "Guilt and Redemption") in passed_pairs, passed_pairs
    assert ("The Stranger", "Existentialism") in dropped_pairs, dropped_pairs  # fabricated quote
    print(f"stub smoke OK: {len(proposals)} proposals, gate passed {len(passed)}, dropped {len(dropped)}")


if __name__ == "__main__":
    main()
