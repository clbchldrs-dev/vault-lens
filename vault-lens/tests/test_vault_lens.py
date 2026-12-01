"""Unit tests for Vault Lens ingest, extractor, quote gate, lens, and hold-out eval."""
from __future__ import annotations

import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import llm_extract  # noqa: E402
from eval_holdout import redact_mentions  # noqa: E402
from extract import propose, verify_proposals  # noqa: E402
from ingest import note_key, parse_note, resolve, title_index  # noqa: E402
from lens import betweenness, cmd_path, cmd_repair, components, load_graph  # noqa: E402

SAMPLE_VAULT = ROOT / "sample-vault"


class FakeRelateDB:
    """Minimal Cypher query stub matching refresh-2's key-addressed lens queries."""

    def __init__(self, nodes: list[dict], rels: list[dict]):
        self.nodes = nodes
        self.rels = rels

    def execute(self, query: str):
        if "RETURN n.key AS key, n.title AS title, n.type AS type" in query:
            return list(self.nodes)
        if "RETURN count(n.key) AS c" in query:
            return [{"c": sum(1 for n in self.nodes if n.get("key") is not None)}]
        if "MATCH (a)-[r:PROPOSED]->(b)" in query:
            return [
                {
                    "a_key": r["a_key"],
                    "b_key": r["b_key"],
                    "a": r["a_title"],
                    "b": r["b_title"],
                    "conf": r.get("confidence", 0.8),
                    "scorer": r.get("scorer", "llm"),
                }
                for r in self.rels
                if r["type"] == "PROPOSED"
            ]
        if "MATCH (a)-[:" in query:
            allowed = {"LINKS_TO", "WRITTEN_BY"}
            if "PROPOSED" in query:
                allowed.add("PROPOSED")
            return [
                {"a": r["a_key"], "b": r["b_key"]}
                for r in self.rels
                if r["type"] in allowed
            ]
        if "shortestPath(" in query:
            # Determine edge filter from hop pattern
            allowed = {"LINKS_TO", "WRITTEN_BY"}
            if "-[*]-" in query:
                allowed.add("PROPOSED")
            # Parse start/end key from query
            import re
            vals = re.findall(r"\{(?:key|title):\s*'([^']+)'\}", query)
            if len(vals) != 2:
                return []
            start, end = vals
            adj = {}
            for r in self.rels:
                if r["type"] in allowed and r["a_key"] != r["b_key"]:
                    adj.setdefault(r["a_key"], set()).add(r["b_key"])
                    adj.setdefault(r["b_key"], set()).add(r["a_key"])
            from collections import deque
            parent = {start: None}
            q = deque([start])
            while q:
                cur = q.popleft()
                if cur == end:
                    chain = [end]
                    while parent[chain[-1]] is not None:
                        chain.append(parent[chain[-1]])
                    chain.reverse()
                    return [{"chain": chain}]
                for nxt in sorted(adj.get(cur, ())):
                    if nxt not in parent:
                        parent[nxt] = cur
                        q.append(nxt)
            return []
        raise AssertionError(f"Unexpected Cypher query in FakeRelateDB: {query}")


class TestIngest(unittest.TestCase):
    def test_sample_vault_loads_cleanly_with_zero_unresolved(self):
        paths = sorted(SAMPLE_VAULT.rglob("*.md"))
        notes = [parse_note(p, SAMPLE_VAULT) for p in paths]
        self.assertEqual(len(notes), 31)
        idx = title_index(notes)
        keys = {n["key"] for n in notes}
        self.assertEqual(len(keys), 31)
        unresolved = []
        link_count = 0
        for n in notes:
            for link in n["links"]:
                tkey = resolve(link, idx, keys)
                if tkey is None:
                    unresolved.append((n["title"], link))
                elif tkey != n["key"]:
                    link_count += 1
        self.assertEqual(unresolved, [])
        self.assertEqual(link_count, 118)

    def test_duplicate_titles_get_distinct_keys_and_deterministic_resolution(self):
        with tempfile.TemporaryDirectory() as tmp:
            v = Path(tmp)
            (v / "a").mkdir()
            (v / "b").mkdir()
            (v / "a" / "notes.md").write_text("---\ntitle: Notes\n---\nAlpha body.", encoding="utf-8")
            (v / "b" / "notes.md").write_text("---\ntitle: Notes\n---\nBeta body.", encoding="utf-8")
            (v / "index.md").write_text(
                "---\ntitle: Index\n---\nSee [[b/notes]] and bare [[Notes]].",
                encoding="utf-8",
            )
            notes = [parse_note(p, v) for p in sorted(v.rglob("*.md"))]
            idx = title_index(notes)
            keys = {n["key"] for n in notes}
            self.assertEqual(keys, {"a/notes", "b/notes", "index"})
            self.assertEqual(idx["Notes"], ["a/notes", "b/notes"])
            self.assertEqual(resolve("b/notes", idx, keys), "b/notes")
            self.assertEqual(resolve("Notes", idx, keys), "a/notes")
            self.assertEqual(note_key(v / "a" / "notes.md", v), "a/notes")


class TestExtractAndGate(unittest.TestCase):
    def test_wikilink_masking_prevents_subtitle_false_positive_and_sample_is_zero(self):
        with tempfile.TemporaryDirectory() as tmp:
            v = Path(tmp)
            (v / "death.md").write_text(
                "---\ntitle: Death\n---\nMortality forces every human project to reckon with limits.",
                encoding="utf-8",
            )
            (v / "ivan.md").write_text(
                "---\ntitle: The Death of Ivan Ilyich\n---\nTolstoy traces a dying judge confronting emptiness.",
                encoding="utf-8",
            )
            (v / "reader.md").write_text(
                "---\ntitle: Reader Note\n---\nI finished [[The Death of Ivan Ilyich]] late last night.",
                encoding="utf-8",
            )
            proposals, n_notes = propose(str(v))
            self.assertEqual(n_notes, 3)
            pairs = {(p["from"], p["to"]) for p in proposals}
            self.assertNotIn(("Reader Note", "Death"), pairs)

        sample_proposals, sample_n = propose(str(SAMPLE_VAULT))
        self.assertEqual(sample_n, 31)
        self.assertEqual(sample_proposals, [])

    def test_quote_gate_rejects_frontmatter_and_fabricated_quotes(self):
        with tempfile.TemporaryDirectory() as tmp:
            v = Path(tmp)
            (v / "a.md").write_text(
                "---\ntitle: Source Note\nauthor: Fyodor Dostoevsky\n---\n"
                "Ivan argues that without immortality everything is permitted.",
                encoding="utf-8",
            )
            (v / "b.md").write_text(
                "---\ntitle: Target Note\n---\n"
                "Camus confronts the absurd without appealing to divine authority.",
                encoding="utf-8",
            )
            passed, dropped = verify_proposals(str(v), [
                {
                    "from_key": "a",
                    "to_key": "b",
                    "from": "Source Note",
                    "to": "Target Note",
                    "quote_from": "author: Fyodor Dostoevsky",  # frontmatter cheat!
                    "quote_to": "Camus confronts the absurd",
                },
                {
                    "from_key": "a",
                    "to_key": "b",
                    "from": "Source Note",
                    "to": "Target Note",
                    "quote_from": "Ivan argues that without immortality",
                    "quote_to": "Hallucinated sentence not in file",
                },
                {
                    "from_key": "a",
                    "to_key": "b",
                    "from": "Source Note",
                    "to": "Target Note",
                    "quote_from": "Ivan argues that without immortality",
                    "quote_to": "Camus confronts the absurd without appealing to divine authority.",
                },
            ])
            self.assertEqual(len(dropped), 2)
            self.assertEqual(len(passed), 1)

    def test_llm_scorer_propose_llm_key_contract_and_gate(self):
        with tempfile.TemporaryDirectory() as tmp:
            v = Path(tmp)
            (v / "a.md").write_text(
                "---\ntitle: First Note\n---\nThe judge proclaims war is the ultimate trade of man.",
                encoding="utf-8",
            )
            (v / "b.md").write_text(
                "---\ntitle: Second Note\n---\nThe Inquisitor argues humanity gladly trades freedom for bread.",
                encoding="utf-8",
            )
            orig_chat = llm_extract.chat

            def fake_chat(messages, cfg, max_tokens=1200):
                if 'titled "First Note"' in messages[0]["content"]:
                    return json.dumps([{
                        "to": "Second Note",
                        "confidence": 1.25,
                        "quote": "war is the ultimate trade of man.",
                    }])
                return "[]"

            try:
                llm_extract.chat = fake_chat
                proposals, n = llm_extract.propose_llm(str(v), cfg={"model": "stub"})
            finally:
                llm_extract.chat = orig_chat

            self.assertEqual(n, 2)
            self.assertEqual(len(proposals), 1)
            self.assertEqual(proposals[0]["from_key"], "a")
            self.assertEqual(proposals[0]["to_key"], "b")
            self.assertEqual(proposals[0]["confidence"], 1.0)
            passed, dropped = verify_proposals(str(v), proposals)
            self.assertEqual(len(passed), 1)
            self.assertEqual(dropped, [])


class TestHoldoutEval(unittest.TestCase):
    def test_redact_preserves_frontmatter_and_surviving_wikilinks(self):
        raw = (
            "---\ntitle: The Death of Ivan Ilyich\n---\n"
            "Reading Death alongside [[The Death of Ivan Ilyich]] reveals death as a mirror."
        )
        redacted = redact_mentions(raw, "Death")
        self.assertIn("title: The Death of Ivan Ilyich", redacted)
        self.assertIn("[[The Death of Ivan Ilyich]]", redacted)
        self.assertIn("Reading [redacted] alongside [[The Death of Ivan Ilyich]] reveals [redacted] as a mirror.", redacted)

    def test_sample_vault_stripped_mention_baseline_matches_night_log(self):
        # Verify the mention scorer produces 0 false positives on the intact sample vault
        # (and 0 proposals if all plain mentions are redacted).
        with tempfile.TemporaryDirectory() as tmp:
            dst = Path(tmp) / "v"
            import shutil
            shutil.copytree(SAMPLE_VAULT, dst)
            for p in sorted(dst.rglob("*.md")):
                text = p.read_text(encoding="utf-8")
                for n in [parse_note(q, dst) for q in sorted(dst.rglob("*.md"))]:
                    if n["title"] != parse_note(p, dst)["title"]:
                        text = redact_mentions(text, n["title"])
                p.write_text(text, encoding="utf-8")
            proposals, _ = propose(str(dst))
            self.assertEqual(proposals, [])


class TestLensAndRepair(unittest.TestCase):
    def test_explicit_vs_proposed_topology_and_repair(self):
        db = FakeRelateDB(
            nodes=[
                {"key": "a", "title": "A", "type": "work"},
                {"key": "b", "title": "B", "type": "theme"},
                {"key": "c", "title": "C", "type": "note"},
            ],
            rels=[
                {"a_key": "a", "b_key": "b", "a_title": "A", "b_title": "B", "type": "LINKS_TO"},
                {"a_key": "a", "b_key": "a", "a_title": "A", "b_title": "A", "type": "LINKS_TO"},
                {
                    "a_key": "b",
                    "b_key": "c",
                    "a_title": "B",
                    "b_title": "C",
                    "type": "PROPOSED",
                    "scorer": "llm",
                    "confidence": 0.85,
                },
            ],
        )
        info_e, adj_e, _ = load_graph(db, include_proposed=False)
        comps_e = components(set(info_e), adj_e)
        self.assertEqual(len(comps_e), 2)

        buf_e = io.StringIO()
        with redirect_stdout(buf_e):
            cmd_path(db, "A", "C", include_proposed=False)
        self.assertIn("No path between", buf_e.getvalue())

        info_p, adj_p, _ = load_graph(db, include_proposed=True)
        comps_p = components(set(info_p), adj_p)
        self.assertEqual(len(comps_p), 1)
        scores = betweenness(set(info_p), adj_p)
        self.assertGreater(scores["b"], 0.0)

        buf_p = io.StringIO()
        with redirect_stdout(buf_p):
            cmd_path(db, "A", "C", include_proposed=True)
        self.assertIn("2 hops: A -> B -> C", buf_p.getvalue())

        buf_r = io.StringIO()
        with redirect_stdout(buf_r):
            cmd_repair(db)
        out = buf_r.getvalue()
        self.assertIn("Before (explicit): 2 cluster(s), mainland = 2, orphan notes = 1", out)
        self.assertIn("After (+PROPOSED): 1 cluster(s), mainland = 3, orphan notes = 0 (1 PROPOSED edge(s))", out)
        self.assertIn("B -[llm 0.85]-> C", out)


if __name__ == "__main__":
    unittest.main()
