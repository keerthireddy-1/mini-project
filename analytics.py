from collections import Counter, defaultdict
from datetime import datetime

import networkx as nx


def _t(s):
    return datetime.fromisoformat(s)


def build_graph(shares, label_filter=None, post_labels=None):
    G = nx.DiGraph()
    for s in shares:
        if label_filter is not None and post_labels[s["content_id"]] != label_filter:
            continue
        a, b = s["source_user"], s["target_user"]
        if G.has_edge(a, b):
            G[a][b]["weight"] += 1
        else:
            G.add_edge(a, b, weight=1)
    return G


def cascades(data):
    by_post = defaultdict(list)
    for s in data["shares"]:
        by_post[s["content_id"]].append(s)
    out = []
    for p in data["posts"]:
        sh = by_post.get(p["id"], [])
        reached = {p["author_id"]} | {s["target_user"] for s in sh}
        t0 = _t(p["created_at"])
        hours = [(_t(s["shared_at"]) - t0).total_seconds() / 3600 for s in sh]
        out.append({
            "id": p["id"], "headline": p["headline"], "label": p["label"],
            "author_id": p["author_id"], "reach": len(reached),
            "depth": max((s["hop"] for s in sh), default=0),
            "shares": len(sh),
            "hours_to_peak": round(max(hours), 1) if hours else 0,
        })
    return out


def growth_curve(data, step=2, horizon=24):
    posts = {p["id"]: p for p in data["posts"]}
    n_by_label = Counter(p["label"] for p in data["posts"])
    buckets = {0: [0] * (horizon // step + 1), 1: [0] * (horizon // step + 1)}
    for s in data["shares"]:
        p = posts[s["content_id"]]
        h = (_t(s["shared_at"]) - _t(p["created_at"])).total_seconds() / 3600
        for i in range(horizon // step + 1):
            if h <= i * step:
                buckets[p["label"]][i] += 1
    labels = [f"{i * step}h" for i in range(horizon // step + 1)]
    return {
        "labels": labels,
        "misleading": [round(v / max(n_by_label[1], 1), 2) for v in buckets[1]],
        "genuine": [round(v / max(n_by_label[0], 1), 2) for v in buckets[0]],
    }


def influence(data):
    labels = {p["id"]: p["label"] for p in data["posts"]}
    G = build_graph(data["shares"])
    for u in data["users"]:
        G.add_node(u["id"])

    pagerank = nx.pagerank(G, weight="weight")
    inv = nx.DiGraph((a, b, {"d": 1.0 / w["weight"]}) for a, b, w in G.edges(data=True))
    inv.add_nodes_from(G.nodes)
    between = nx.betweenness_centrality(inv, weight="d")

    mis_out = Counter()
    for s in data["shares"]:
        if labels[s["content_id"]] == 1:
            mis_out[s["source_user"]] += 1

    ranked = sorted(pagerank, key=pagerank.get, reverse=True)
    n = len(ranked)
    role = {}
    for i, uid in enumerate(ranked):
        role[uid] = "Super-spreader" if i < max(3, round(n * 0.05)) else "Influencer" if i < round(n * 0.20) else "Regular"

    rows = []
    for u in data["users"]:
        uid = u["id"]
        rows.append({
            "id": uid, "name": u["name"], "followers": u["followers"],
            "pagerank": round(pagerank[uid], 5),
            "betweenness": round(between.get(uid, 0), 4),
            "shares_sent": G.out_degree(uid, weight="weight"),
            "shares_received": G.in_degree(uid, weight="weight"),
            "misleading_shares": mis_out[uid],
            "role": role[uid],
        })
    rows.sort(key=lambda r: r["pagerank"], reverse=True)

    und = G.to_undirected()
    comms = list(nx.community.greedy_modularity_communities(und, weight="weight")) if und.number_of_edges() else []
    comm_of = {}
    for i, c in enumerate(sorted(comms, key=len, reverse=True)):
        for uid in c:
            comm_of[uid] = i + 1
    for r in rows:
        r["community"] = comm_of.get(r["id"], 0)
    return rows, len(comms)


def summary(data):
    rows, n_comm = influence(data)
    cas = cascades(data)
    by = defaultdict(list)
    for c in cas:
        by[c["label"]].append(c)

    def avg(lst, key):
        return round(sum(c[key] for c in lst) / len(lst), 1) if lst else 0

    return {
        "source": data["source"],
        "kpis": {
            "users": len(data["users"]), "posts": len(data["posts"]), "shares": len(data["shares"]),
            "communities": n_comm,
            "misleading_posts": len(by[1]),
        },
        "influencers": rows,
        "top_influencers": rows[:8],
        "top_misinfo_spreaders": sorted(rows, key=lambda r: r["misleading_shares"], reverse=True)[:5],
        "cascade_compare": {
            "labels": ["Average reach (users)", "Average depth (hops)"],
            "misleading": [avg(by[1], "reach"), avg(by[1], "depth")],
            "genuine": [avg(by[0], "reach"), avg(by[0], "depth")],
        },
        "growth": growth_curve(data),
        "top_posts": sorted(cas, key=lambda c: c["reach"], reverse=True)[:6],
        "posts": sorted(cas, key=lambda c: c["id"]),
    }


def network(data, post_id=None, label=None, min_weight=1, max_edges=260, roles=None):
    users = {u["id"]: u for u in data["users"]}
    labels = {p["id"]: p["label"] for p in data["posts"]}
    roles = roles or {r["id"]: r for r in influence(data)[0]}

    if post_id is not None:
        post = next(p for p in data["posts"] if p["id"] == post_id)
        sh = [s for s in data["shares"] if s["content_id"] == post_id]
        level = {post["author_id"]: 0}
        for s in sh:
            level[s["target_user"]] = s["hop"]
        nodes = []
        for uid, hop in level.items():
            r = roles[uid]
            nodes.append({"id": uid, "label": users[uid]["name"], "level": hop, "role": r["role"],
                          "pagerank": r["pagerank"], "origin": uid == post["author_id"],
                          "title": f'{users[uid]["name"]} | hop {hop} | {r["role"]}'})
        edges = [{"from": s["source_user"], "to": s["target_user"], "weight": 1, "hop": s["hop"]} for s in sh]
        return {"mode": "cascade", "post": {"id": post["id"], "headline": post["headline"], "label": post["label"]},
                "nodes": nodes, "edges": edges}

    lf = None if label in (None, "all") else (1 if label == "misleading" else 0)
    G = build_graph(data["shares"], lf, labels)
    edges = [(a, b, d["weight"]) for a, b, d in G.edges(data=True) if d["weight"] >= min_weight]
    edges.sort(key=lambda e: e[2], reverse=True)
    total = len(edges)
    edges = edges[:max_edges]
    used = {a for a, _, _ in edges} | {b for _, b, _ in edges}
    nodes = []
    for uid in used:
        r = roles[uid]
        nodes.append({"id": uid, "label": users[uid]["name"], "role": r["role"], "pagerank": r["pagerank"],
                      "community": r["community"],
                      "title": f'{users[uid]["name"]} | PageRank {r["pagerank"]} | sent {r["shares_sent"]} shares | {r["role"]}'})
    return {"mode": "overview", "nodes": nodes, "total_edges": total, "shown_edges": len(edges),
            "edges": [{"from": a, "to": b, "weight": w} for a, b, w in edges]}