"""Vault Lens queries: path / bridges / orphans / repair over an ingested Relate store.

Usage:
  lens.py <store> path "The Brothers Karamazov" "The Stranger" [--include-proposed]
  lens.py <store> bridges [--include-proposed]
  lens.py <store> orphans [--include-proposed]
  lens.py <store> repair

All three queries read ground-truth edges (LINKS_TO, WRITTEN_BY) by default;
--include-proposed adds the PROPOSED layer consistently in all three.
"""
from __future__ import annotations

import sys
from collections import defaultdict, deque

sys.path.insert(0, str(__file__).rsplit("/", 1)[0])
from ingest import cypher_str  # noqa: E402


def load_graph(db, include_proposed: bool = False):
    """Nodes are addressed by their unique `key` (vault-relative path);
    titles are display text and may repeat. Returns (info, adj, by_title)
    where info maps key -> {title, type} and by_title maps title -> [keys].

    Only ground-truth edges (LINKS_TO, WRITTEN_BY) load by default;
    include_proposed adds the PROPOSED layer so a repair run's effect on
    bridges/orphans is measurable — the same switch cmd_path uses, so all
    three queries always describe the same graph."""
    info = {}
    by_title = {}
    for r in db.execute("MATCH (n) RETURN n.key AS key, n.title AS title, n.type AS type"):
        k = r.get("key") or r["title"]  # stores written before keys existed
        info[k] = {"title": r["title"], "type": r["type"]}
        by_title.setdefault(r["title"], []).append(k)
    for ks in by_title.values():
        ks.sort()
    rels = "LINKS_TO|WRITTEN_BY|PROPOSED" if include_proposed else "LINKS_TO|WRITTEN_BY"
    edges = set()
    for r in db.execute(f"MATCH (a)-[:{rels}]-(b) "
                        "RETURN coalesce(a.key, a.title) AS a, coalesce(b.key, b.title) AS b"):
        if r["a"] == r["b"]:
            continue  # self-loop: a 1-element frozenset would crash the unpack
        edges.add(frozenset((r["a"], r["b"])))
    adj = defaultdict(set)
    for e in edges:
        a, b = tuple(e)
        adj[a].add(b)
        adj[b].add(a)
    return info, adj, by_title


def display(info, by_title, key):
    title = info[key]["title"]
    if len(by_title.get(title, [])) > 1:
        return f"{title} [{key}]"
    return title


def cmd_path(db, src, dst, include_proposed: bool = False):
    info, adj, by_title = load_graph(db, include_proposed)

    def resolve_arg(name):
        if name in info:
            return name
        matches = by_title.get(name)
        return matches[0] if matches else None

    skey, dkey = resolve_arg(src), resolve_arg(dst)
    if skey is None or dkey is None:
        print(f"No path between {src!r} and {dst!r} — they live in different clusters.")
        return
    # Stores written before keys existed have no `key` property; match those
    # on title instead.
    has_keys = list(db.execute("MATCH (n) RETURN count(n.key) AS c"))[0]["c"] > 0
    prop = "key" if has_keys else "title"
    sval = skey if has_keys else info[skey]["title"]
    dval = dkey if has_keys else info[dkey]["title"]
    # Same edge set load_graph uses: ground truth only, unless PROPOSED is on.
    hop = "[*]" if include_proposed else "[:LINKS_TO|WRITTEN_BY*]"
    rows = list(db.execute(
        f"MATCH p = shortestPath((a {{{prop}: {cypher_str(sval)}}})-{hop}-(b {{{prop}: {cypher_str(dval)}}})) "
        "RETURN [n IN nodes(p) | coalesce(n.key, n.title)] AS chain"
    ))
    if not rows:
        print(f"No path between {src!r} and {dst!r} — they live in different clusters.")
        return
    chain = rows[0]["chain"]
    names = [display(info, by_title, k) for k in chain]
    print(f"{len(chain) - 1} hops: " + " -> ".join(names))


def betweenness(nodes, adj):
    """Brandes' algorithm, unweighted, undirected."""
    cb = {v: 0.0 for v in nodes}
    for s in nodes:
        stack, pred = [], {v: [] for v in nodes}
        sigma = dict.fromkeys(nodes, 0.0); sigma[s] = 1.0
        dist = dict.fromkeys(nodes, -1); dist[s] = 0
        q = deque([s])
        while q:
            v = q.popleft(); stack.append(v)
            for w in adj[v]:
                if dist[w] < 0:
                    dist[w] = dist[v] + 1; q.append(w)
                if dist[w] == dist[v] + 1:
                    sigma[w] += sigma[v]; pred[w].append(v)
        delta = dict.fromkeys(nodes, 0.0)
        while stack:
            w = stack.pop()
            for v in pred[w]:
                delta[v] += (sigma[v] / sigma[w]) * (1.0 + delta[w])
            if w != s:
                cb[w] += delta[w]
    return {k: v / 2.0 for k, v in cb.items()}


def cmd_bridges(db, include_proposed: bool = False):
    info, adj, _by_title = load_graph(db, include_proposed)
    scores = betweenness(set(info), adj)
    print("Bridge notes (betweenness — the notes holding the vault together):")
    for key, score in sorted(scores.items(), key=lambda kv: -kv[1])[:5]:
        if score > 0:
            print(f"  {display(info, _by_title, key)} [{info[key]['type']}] — {score:.1f}")


def components(nodes, adj) -> list[set[str]]:
    """Connected components sorted largest-first."""
    seen, comps = set(), []
    for v in nodes:
        if v in seen:
            continue
        comp, q = set(), deque([v])
        while q:
            x = q.popleft()
            if x in comp:
                continue
            comp.add(x)
            q.extend(adj[x] - comp)
        seen |= comp
        comps.append(comp)
    comps.sort(key=len, reverse=True)
    return comps


def cmd_orphans(db, include_proposed: bool = False):
    info, adj, by_title = load_graph(db, include_proposed)
    comps = components(set(info), adj)
    if not comps:
        print("0 cluster(s); empty store.")
        return
    print(f"{len(comps)} cluster(s); mainland = {len(comps[0])} notes.")
    for comp in comps[1:]:
        kind = "isolated note" if len(comp) == 1 else "orphan cluster"
        names = sorted(display(info, by_title, k) for k in comp)
        print(f"  {kind} ({len(comp)}): " + ", ".join(names))


def cmd_repair(db):
    """Compare explicit-only topology vs repaired topology with PROPOSED edges."""
    info_before, adj_before, by_title_before = load_graph(db, include_proposed=False)
    comps_before = components(set(info_before), adj_before)
    info_after, adj_after, _ = load_graph(db, include_proposed=True)
    comps_after = components(set(info_after), adj_after)

    proposed_rows = list(db.execute(
        "MATCH (a)-[r:PROPOSED]->(b) "
        "RETURN coalesce(a.key, a.title) AS a_key, coalesce(b.key, b.title) AS b_key, "
        "a.title AS a, b.title AS b, r.confidence AS conf, r.scorer AS scorer"
    ))
    orphans_before = sum(len(c) for c in comps_before[1:]) if comps_before else 0
    orphans_after = sum(len(c) for c in comps_after[1:]) if comps_after else 0

    print("Topology repair summary:")
    print(
        f"  Before (explicit): {len(comps_before)} cluster(s), "
        f"mainland = {len(comps_before[0]) if comps_before else 0}, "
        f"orphan notes = {orphans_before}"
    )
    print(
        f"  After (+PROPOSED): {len(comps_after)} cluster(s), "
        f"mainland = {len(comps_after[0]) if comps_after else 0}, "
        f"orphan notes = {orphans_after} "
        f"({len(proposed_rows)} PROPOSED edge(s))"
    )
    if comps_before and comps_after:
        comp_id_before = {k: idx for idx, comp in enumerate(comps_before) for k in comp}
        cross = [
            r for r in proposed_rows
            if comp_id_before.get(r["a_key"]) != comp_id_before.get(r["b_key"])
        ]
        if cross:
            print("  Cluster-bridging PROPOSED edges:")
            for r in cross:
                a_name = display(info_before, by_title_before, r["a_key"]) if r["a_key"] in info_before else r["a"]
                b_name = display(info_before, by_title_before, r["b_key"]) if r["b_key"] in info_before else r["b"]
                scorer = r.get("scorer") or "proposed"
                conf = r.get("conf")
                conf_s = f"{conf:.2f}" if isinstance(conf, (int, float)) else str(conf)
                print(f"    {a_name} -[{scorer} {conf_s}]-> {b_name}")


if __name__ == "__main__":
    import relate

    argv = [a for a in sys.argv[1:] if a != "--include-proposed"]
    include_proposed = len(argv) != len(sys.argv[1:])
    store, cmd = argv[0], argv[1]
    db = relate.connect(store)
    if cmd == "path":
        cmd_path(db, argv[2], argv[3], include_proposed)
    elif cmd == "bridges":
        cmd_bridges(db, include_proposed)
    elif cmd == "orphans":
        cmd_orphans(db, include_proposed)
    elif cmd == "repair":
        cmd_repair(db)
    else:
        db.close()
        raise SystemExit(f"Unknown command {cmd!r}; expected path | bridges | orphans | repair")
    db.close()
