# Combat Flow

**Positions are permutations of six fundamentals. Movements mutate them. A jab can become a grab.**

Martial arts as a directed Relate graph: the six BJJ fundamentals are the basis; named variants hang off them via `PERMUTATION_OF`; movements carry `OPENS_FROM` → `LEADS_TO` mutations; `TRANSLATES_TO` / `SHARES_MECHANIC` / `BECOMES` make arts and skills comparable.

Hunger's pattern: *take a real thing, make it a graph, put the graph where the questions are.* The real thing is the fight state machine. The questions are drill lines, cognates, and finish paths — *from jab, how do I reach rear naked choke?* / *what does osoto-gari become in wrestling?*

| Criterion (100) | How this entry earns it |
| --- | --- |
| Relate & connected context (30) | Native markdown vault opens with one `relate` command; demo Cypher is multi-hop on typed edges (`BECOMES`, `PERMUTATION_OF`, `TRANSLATES_TO`, mutation pairs) |
| Functionality (25) | Seeded graph + verified path / permutation / art-bridge / skill-network queries below |
| Usefulness (20) | Beneficiary: coaches & students mapping drill trees and cognates across unarmed + armed arts |
| Docs & reproducibility (15) | This README; clone → query in minutes |
| Creativity (10) | Six-fundamental basis + punch→grab morph + cross-art skill network — not another RAG chat wrapper |

## Ontology (typed, deliberate)

| Label | Meaning |
| --- | --- |
| `Art` | Unarmed + armed systems (`armed: true/false`); seed spans grappling, striking, hybrid, and weapon arts |
| `Range` | Fight phase: striking / clinch / ground |
| `Position` | Shared state; six carry `fundamental:true` + `rank` 1–6 |
| `Movement` | Action that mutates position (jab, collar-tie, osoto, RNC) |

| Relationship | Meaning |
| --- | --- |
| `PERMUTATION_OF` | Named variant of a fundamental (half guard → closed guard) |
| `OPENS_FROM` / `LEADS_TO` | Movement mutates pre-state → post-state |
| `TRANSITIONS_TO` | Positional proceed (pass, sweep, escape, advance) |
| `BECOMES` | Morph without reset — **jab → collar-tie (grab)** |
| `TRANSLATES_TO` | Same mechanic, other art's name (osoto ↔ outside trip) |
| `SHARES_MECHANIC` | Skill-network comparison edge |
| `BUILDS_ON` / `SETS_UP` | Prerequisite and setup chains |
| `IN_ART` / `POSITION_IN_ART` | Curriculum membership |
| `AT_RANGE` / `IN_RANGE` | Phase membership |

Spec: [`ontology/combat-flow.ontology.yaml`](ontology/combat-flow.ontology.yaml) (Neo4j Ontology Graph Spec 1.1.0).

**Six fundamentals (rank = control hierarchy):** Back Control → Mount → Knee on Belly → Side Control → North-South → Closed Guard.

## Setup (< 3 minutes)

```bash
# Relate CLI (v1.5.0+)
curl -sSfL https://relatedb.ai/install.sh | bash
relate --version

# Regenerate the native vault (optional — vault/ is already seeded)
python3 build_vault.py
```

## Judge explore — open the graph with zero Python

```bash
# Counts
relate --snapshot-format markdown --markdown-body-properties text \
  --database vault \
  "MATCH (n) RETURN labels(n)[0] AS label, count(*) AS n ORDER BY label"

# The pitch: jab becomes grab
relate --snapshot-format markdown --markdown-body-properties text \
  --database vault \
  "MATCH (j:Movement {key:'jab'})-[:BECOMES]->(g:Movement) RETURN j.title, g.title"

# A kick becomes uchi-mata when they grab the leg
relate --snapshot-format markdown --markdown-body-properties text \
  --database vault \
  "MATCH (k:Movement)-[:BECOMES]->(u:Movement {key:'uchi-mata'}) RETURN k.title, u.title"

# Six fundamentals
relate --snapshot-format markdown --markdown-body-properties text \
  --database vault \
  "MATCH (p:Position {fundamental:true}) RETURN p.rank, p.title ORDER BY p.rank"

# Permutations of the six
relate --snapshot-format markdown --markdown-body-properties text \
  --database vault \
  "MATCH (p:Position)-[:PERMUTATION_OF]->(f:Position {fundamental:true}) RETURN f.rank AS rank, f.title AS fundamental, collect(p.title) AS permutations ORDER BY rank"

# Movements mutate positions
relate --snapshot-format markdown --markdown-body-properties text \
  --database vault \
  "MATCH (m:Movement)-[:OPENS_FROM]->(a:Position), (m)-[:LEADS_TO]->(b:Position) WHERE a.key <> b.key RETURN m.title, a.title AS from_pos, b.title AS to_pos LIMIT 10"

# Cross-art translations
relate --snapshot-format markdown --markdown-body-properties text \
  --database vault \
  "MATCH (a:Movement)-[:TRANSLATES_TO]->(b:Movement) RETURN a.title, b.title ORDER BY a.title"

# Jab → … → Rear Naked Choke
relate --snapshot-format markdown --markdown-body-properties text \
  --database vault \
  "MATCH p = SHORTEST 1 (j:Movement {key:'jab'})-[:BECOMES|SETS_UP|BUILDS_ON*1..10]->(r:Movement {key:'rear-naked-choke'}) RETURN [n IN nodes(p) | n.title] AS line"

# How arts relate through translations
relate --snapshot-format markdown --markdown-body-properties text \
  --database vault \
  "MATCH (a1:Art)<-[:IN_ART]-(m1)-[:TRANSLATES_TO]-(m2)-[:IN_ART]->(a2:Art) WHERE a1.key < a2.key RETURN a1.title, a2.title, count(*) AS shared ORDER BY shared DESC"

# Skill network by shared mechanic
relate --snapshot-format markdown --markdown-body-properties text \
  --database vault \
  "MATCH (a:Movement)-[:SHARES_MECHANIC]->(b:Movement) WHERE a.mechanic = b.mechanic AND a.key < b.key RETURN a.mechanic, a.title, b.title ORDER BY a.mechanic"

# Cross-art combos: their name for your move already chains somewhere yours does not
# 60 proposals. Example: Chassé looks like Teep, and Teep becomes Uchi Mata.
relate --snapshot-format markdown --markdown-body-properties text \
  --database vault \
  "MATCH (mine:Movement)-[:TRANSLATES_TO]->(look:Movement)-[:SETS_UP|BECOMES]->(next:Movement) WHERE next.key <> mine.key AND NOT (mine)-[:SETS_UP|INVITES|BECOMES]->(next) AND mine.mechanic <> next.mechanic MATCH (mine)-[:OPENS_FROM]->(src:Position) WITH mine, look, next, collect(DISTINCT src.title) AS from_pos RETURN mine.title AS yours, look.title AS looks_like, next.title AS then_do, from_pos ORDER BY yours, then_do LIMIT 12"

# Reversals from a position, and the other art's move that flips control the same way
# 32 rows. Example: Osoto from standing lands side control; Rasteira and Outside Trip do that job too.
relate --snapshot-format markdown --markdown-body-properties text \
  --database vault \
  "MATCH (src:Position)<-[:OPENS_FROM]-(m:Movement)-[:LEADS_TO]->(dst:Position) WHERE src.control IN ['advantage-bottom','contested','defensive','neutral'] AND dst.control = 'advantage-top' AND src.key <> dst.key AND m.role IN ['sweep','escape','takedown'] MATCH (m)-[:TRANSLATES_TO]-(look:Movement) WHERE look.key <> m.key AND look.role IN ['sweep','escape','takedown'] WITH src, m, collect(DISTINCT dst.title) AS lands, collect(DISTINCT look.title) AS also_works_as RETURN src.title AS from_pos, m.title AS reversal, lands, also_works_as ORDER BY from_pos, reversal LIMIT 12"

# Unarmed ↔ armed cognates (jab/lunge/stick-jab, grab/bind/hubud)
relate --snapshot-format markdown --markdown-body-properties text \
  --database vault \
  "MATCH (u:Art {armed:false})<-[:IN_ART]-(m1)-[:TRANSLATES_TO]-(m2)-[:IN_ART]->(w:Art {armed:true}) RETURN DISTINCT u.title AS unarmed, m1.title AS movement, m2.title AS armed_cognate, w.title AS armed_art LIMIT 15"
```

Saved copies live in [`queries/demo.cypher`](queries/demo.cypher).

## Seeded graph (verified)

| Label | Count |
| --- | ---: |
| Art | 17 (14 unarmed, 3 armed) |
| Range | 4 (incl. weapon) |
| Position | 22 (6 fundamental) |
| Movement | 75 |
| Relationships | 1103 typed edges |

Verified drill line: **Jab → Collar Tie → Snap Down → Take the Back → Rear Naked Choke**.

## Skills used (agent lane)

| Skill | Role in this build |
| --- | --- |
| `relate` (relatedb.ai skill install) | CLI dialect, native markdown codec, agent rules |
| `neo4j-modeling-skill` | Use-case-first model; no generic `RELATED_TO`; typed verbs |
| `neo4j-ontology-skill` | `combat-flow.ontology.yaml` against Graph Spec 1.1.0 |
| `neo4j-cypher-skill` | `SHORTEST`, variable-length morph paths, art bridges |
| `neo4j-getting-started-skill` | Zero-to-query path for judges |
| `neo4j-import-skill` | Optional CSV reload path (see `queries/import-notes.md`) |

```bash
relate skill install --agent cursor
npx skills add neo4j/agent-skills@neo4j-modeling-skill -g -y
npx skills add neo4j/agent-skills@neo4j-cypher-skill -g -y
npx skills add neo4j/agent-skills@neo4j-ontology-skill -g -y
npx skills add neo4j/agent-skills@neo4j-getting-started-skill -g -y
npx skills add neo4j/agent-skills@neo4j-import-skill -g -y
```

## Scope honesty

This is a **textbook schematic**, not an encyclopedia of every art. The ontology tags any art `armed: true|false`; the seed covers 13 unarmed + 3 armed systems with real cognates (jab ↔ oi-zuki ↔ lunge ↔ stick-jab; collar-tie ↔ plum ↔ blade bind ↔ hubud). Add more rows in `build_vault.py` — empty Art stubs are refused on purpose. Sibling Vault Lens remains the reading-vault Act; Combat Flow is the *body* Act of the same Relate thesis.
