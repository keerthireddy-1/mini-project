
from collections import defaultdict
from datetime import datetime
from statistics import mean

from database import get_users, get_contents, get_shares_detailed


def _parse(ts):
    return datetime.fromisoformat(ts)


def analyze():
    users = {u["id"]: u["name"] for u in get_users()}
    contents = {c["id"]: dict(c) for c in get_contents()}

    all_shares = [dict(s) for s in get_shares_detailed()]

    # Ignore shares whose content record does not exist.
    shares = [
        s for s in all_shares
        if s["content_id"] in contents
    ]

    by_post = defaultdict(list)

    for s in shares:
        by_post[s["content_id"]].append(s)

    posts = []

    for cid, c in contents.items():
        rows = by_post.get(cid, [])

        start = _parse(c["created_at"])

        reached = {c["origin_user"]}

        for r in rows:
            reached.add(r["target_user"])

        times = sorted(
            (_parse(r["shared_at"]) - start).total_seconds() / 3600
            for r in rows
        )

        half_time = times[len(times) // 2] if times else 0.0

        posts.append({
            "id": cid,
            "title": c["title"],
            "label": c["label"],
            "origin": users.get(c["origin_user"], "Unknown"),
            "shares": len(rows),
            "reach": len(reached),
            "max_depth": max(
                (r["depth"] for r in rows),
                default=0
            ),
            "duration_hours": round(times[-1], 1) if times else 0.0,
            "time_to_half_hours": round(half_time, 1),
        })

    # Fake vs real summary
    summary = {}

    for label in ("fake", "real"):
        group = [p for p in posts if p["label"] == label]

        if not group:
            continue

        summary[label] = {
            "posts": len(group),
            "avg_reach": round(mean(p["reach"] for p in group), 1),
            "avg_shares": round(mean(p["shares"] for p in group), 1),
            "avg_depth": round(mean(p["max_depth"] for p in group), 2),
            "avg_time_to_half_hours": round(
                mean(p["time_to_half_hours"] for p in group), 1
            ),
        }

    # Top spreaders
    spreader_counts = {
        "fake": defaultdict(int),
        "real": defaultdict(int)
    }

    for s in shares:
        content = contents.get(s["content_id"])

        if content is None:
            continue

        label = content["label"]

        if label in spreader_counts:
            spreader_counts[label][s["source_user"]] += 1

    top_spreaders = {}

    for label, counts in spreader_counts.items():
        ranked = sorted(
            counts.items(),
            key=lambda kv: kv[1],
            reverse=True
        )[:5]

        top_spreaders[label] = [
            {
                "name": users.get(uid, "Unknown"),
                "shares": n
            }
            for uid, n in ranked
        ]

    # Cascade timeline
    timeline = {
        "fake": [0] * 25,
        "real": [0] * 25
    }

    counts_per_label = {
        "fake": 0,
        "real": 0
    }

    for p in posts:
        if p["label"] in counts_per_label:
            counts_per_label[p["label"]] += 1

    for s in shares:
        content = contents.get(s["content_id"])

        if content is None:
            continue

        label = content["label"]

        if label not in timeline:
            continue

        hours = (
            _parse(s["shared_at"]) -
            _parse(content["created_at"])
        ).total_seconds() / 3600

        bucket = max(0, min(int(hours), 24))

        timeline[label][bucket] += 1

    for label in timeline:
        n = counts_per_label[label] or 1

        running = 0
        output = []

        for value in timeline[label]:
            running += value
            output.append(round(running / n, 1))

        timeline[label] = output

    return {
        "posts": posts,
        "summary": summary,
        "top_spreaders": top_spreaders,
        "timeline": timeline
    }


if __name__ == "__main__":
    result = analyze()

    print("\n=== FAKE vs REAL ===")

    for label, summary in result["summary"].items():
        print(label.upper(), summary)

    print("\n=== TOP SPREADERS (fake) ===")

    for item in result["top_spreaders"].get("fake", []):
        print(item)

    print("\n=== TOP SPREADERS (real) ===")

    for item in result["top_spreaders"].get("real", []):
        print(item)

    print("\n=== FIRST 5 POSTS ===")

    for post in result["posts"][:5]:
        print(post)
