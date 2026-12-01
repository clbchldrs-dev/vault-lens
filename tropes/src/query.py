"""Queries over the tropes store: shortest path + bridge tropes (betweenness).

Usage:
  query.py <store> path "The Epic of Gilgamesh" "The Avengers (2012 film)"
  query.py <store> bridges [n]
Betweenness is Brandes' algorithm (unweighted, undirected), same
implementation approach as vault-lens/src/lens.py.
"""
import sys
from collections import defaultdict, deque

import relate

sys.path.insert(0, str(__file__).rsplit("/", 1)[0])
from distill import cypher_str  # noqa: E402


def cmd_path(db, src, dst):
    rows = list(db.execute(
        f"MATCH p = shortestPath((a {{title: {cypher_str(src)}}})-[*]-(b {{title: {cypher_str(dst)}}})) "
        "RETURN [n IN nodes(p) | n.title] AS chain"
    ))
    if not rows:
        print(f"No path between {src!r} and {dst!r}.")
        return
    chain = rows[0]["chain"]
    print(f"{len(chain) - 1} hops: " + " -> ".join(chain))


def load_adj(db):
    nodes = {r["title"]: r["type"] for r in
             db.execute("MATCH (n) RETURN n.title AS title, n.type AS type")}
    adj = defaultdict(set)
    for r in db.execute("MATCH (a)-[:FEATURES]-(b) RETURN a.title AS a, b.title AS b"):
        adj[r["a"]].add(r["b"])
        adj[r["b"]].add(r["a"])
    return nodes, adj


def betweenness(nodes, adj):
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
                delta[v] += (sigma[v] / sigma[w]) * (1 + delta[w])
            if w != s:
                cb[w] += delta[w]
    return {v: c / 2 for v, c in cb.items()}


def cmd_bridges(db, top_n):
    nodes, adj = load_adj(db)
    cb = betweenness(nodes, adj)
    ranked = sorted(cb.items(), key=lambda kv: -kv[1])
    print(f"Top {top_n} bridge tropes (of {sum(1 for t in nodes.values() if t == 'trope')} trope nodes):")
    shown = 0
    for title, score in ranked:
        if nodes[title] != "trope":
            continue
        works = len(adj[title])
        print(f"  {score:9.1f}  {title}  (in {works} works)")
        shown += 1
        if shown >= top_n:
            break


if __name__ == "__main__":
    store = sys.argv[1]
    db = relate.connect(store)
    if sys.argv[2] == "path":
        cmd_path(db, sys.argv[3], sys.argv[4])
    elif sys.argv[2] == "bridges":
        cmd_bridges(db, int(sys.argv[3]) if len(sys.argv) > 3 else 15)
    db.close()
