import random
from collections import defaultdict
from datetime import datetime

from database import get_conn, get_users, get_shares
from generate_sharing_data import simulate_cascade
from propagation_analysis import analyze


def create_article_cascade(title, label):
    """Simulate how this article would spread and save it. label = 'fake' or 'real'."""
    users = get_users()
    user_ids = [u["id"] for u in users]

    # the users who already share the most act as influencers
    sent = defaultdict(int)
    for s in get_shares():
        sent[s["source_user"]] += 1
    influencers = set(sorted(user_ids, key=lambda u: sent[u], reverse=True)[:8])

    conn = get_conn()
    row = conn.execute("SELECT COALESCE(MAX(id), 0) + 1 FROM contents").fetchone()
    cid = row[0]
    start = datetime.now().replace(microsecond=0)

    origin, rows = simulate_cascade(cid, label == "fake", user_ids, influencers, start)
    conn.execute(
        "INSERT INTO contents (id, title, label, origin_user, created_at) VALUES (?, ?, ?, ?, ?)",
        (cid, title[:120], label, origin, start.isoformat(timespec="seconds")),
    )
    conn.executemany(
        "INSERT INTO shares (source_user, target_user, content_id, shared_at, depth) "
        "VALUES (?, ?, ?, ?, ?)",
        rows,
    )
    conn.commit()
    conn.close()
    return cid


def analyze_post(cid):
    """Propagation details for one article: metrics, graph, depth levels, timeline."""
    overall = analyze()
    post = next((p for p in overall["posts"] if p["id"] == cid), None)
    if post is None:
        return None

    names = {u["id"]: u["name"] for u in get_users()}
    conn = get_conn()
    content = conn.execute(
        "SELECT origin_user, created_at FROM contents WHERE id = ?", (cid,)
    ).fetchone()
    shares = conn.execute(
        "SELECT source_user, target_user, shared_at, depth FROM shares WHERE content_id = ?",
        (cid,),
    ).fetchall()
    conn.close()

    if content is None:
        return None

    start = datetime.fromisoformat(content["created_at"])
    node_depth = {content["origin_user"]: 0}
    edges, depth_counts = [], defaultdict(int)
    timeline = [0] * 25  # buckets for hours 0..24

    for s in shares:
        node_depth[s["target_user"]] = s["depth"]
        depth_counts[s["depth"]] += 1
        edges.append({"from": s["source_user"], "to": s["target_user"], "depth": s["depth"]})
        hours = (datetime.fromisoformat(s["shared_at"]) - start).total_seconds() / 3600
        bucket = max(0, min(int(hours), 24))  # clamp to 0..24 so it can never go out of range
        timeline[bucket] += 1

    running, cumulative = 0, []
    for v in timeline:
        running += v
        cumulative.append(running)

    nodes = [
        {"id": uid, "name": names.get(uid, "Unknown"), "depth": d}
        for uid, d in node_depth.items()
    ]
    return {
        "post": post,
        "nodes": nodes,
        "edges": edges,
        "depth_counts": {str(k): v for k, v in sorted(depth_counts.items())},
        "timeline": cumulative,
        "summary": overall["summary"],
    }