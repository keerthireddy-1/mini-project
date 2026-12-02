"""Neo4j graph layer. Run:  python neo4j_graph.py"""
import os

from neo4j import GraphDatabase

import analytics
from database import get_users, get_posts, get_shares

URI = os.getenv("NEO4J_URI", "bolt://localhost:7687")
USER = os.getenv("NEO4J_USER", "neo4j")
PASSWORD = os.getenv("NEO4J_PASSWORD", "password")


def _driver():
    driver = GraphDatabase.driver(URI, auth=(USER, PASSWORD))
    driver.verify_connectivity()
    return driver


def _sql_dataset():
    return {"users": get_users(), "posts": get_posts(), "shares": get_shares()}


def load_into_neo4j():
    data = _sql_dataset()
    if not data["users"]:
        print("No sharing data found. Run: python generate_sharing_data.py")
        return False
    try:
        driver = _driver()
    except Exception as e:
        print("Neo4j not reachable:", e)
        return False

    data["source"] = "SQL"
    scores, _ = analytics.influence(data)

    users = [
        {"id": r["id"], "name": r["name"], "followers": r["followers"], "pagerank": r["pagerank"],
         "betweenness": r["betweenness"], "role": r["role"], "community": r["community"]}
        for r in scores
    ]
    posts = [
        {"id": p["id"], "headline": p["headline"], "label": p["label"],
         "verdict": "Misleading" if p["label"] == 1 else "Genuine", "created_at": p["created_at"], "author": p["author_id"]}
        for p in data["posts"]
    ]
    shares = [
        {"src": s["source_user"], "dst": s["target_user"], "post": s["content_id"], "hop": s["hop"], "at": s["shared_at"]}
        for s in data["shares"]
    ]

    with driver.session() as s:
        s.run("MATCH (n) WHERE n:User OR n:Post DETACH DELETE n")
        s.run("CREATE CONSTRAINT user_id IF NOT EXISTS FOR (u:User) REQUIRE u.id IS UNIQUE")
        s.run("CREATE CONSTRAINT post_id IF NOT EXISTS FOR (p:Post) REQUIRE p.id IS UNIQUE")
        s.run(
            "UNWIND $rows AS r CREATE (:User {id: r.id, name: r.name, followers: r.followers, "
            "pagerank: r.pagerank, betweenness: r.betweenness, role: r.role, community: r.community})",
            rows=users,
        )
        s.run(
            "UNWIND $rows AS r CREATE (:Post {id: r.id, headline: r.headline, label: r.label, "
            "verdict: r.verdict, created_at: r.created_at})",
            rows=posts,
        )
        s.run(
            "UNWIND $rows AS r MATCH (u:User {id: r.author}), (p:Post {id: r.id}) CREATE (u)-[:POSTED]->(p)",
            rows=posts,
        )
        s.run(
            "UNWIND $rows AS r MATCH (a:User {id: r.src}), (b:User {id: r.dst}) "
            "CREATE (a)-[:SHARED_WITH {post_id: r.post, hop: r.hop, at: r.at}]->(b)",
            rows=shares,
        )
        s.run(
            "UNWIND $rows AS r MATCH (u:User {id: r.dst}), (p:Post {id: r.post}) "
            "CREATE (u)-[:SHARED {hop: r.hop, at: r.at}]->(p)",
            rows=shares,
        )
    driver.close()
    print(f"Loaded {len(users)} users, {len(posts)} posts and {len(shares)} shares into Neo4j")
    return True


def _neo4j_dataset():
    driver = _driver()
    with driver.session() as s:
        users = [r.data() for r in s.run("MATCH (u:User) RETURN u.id AS id, u.name AS name, u.followers AS followers")]
        posts = [
            r.data()
            for r in s.run(
                "MATCH (a:User)-[:POSTED]->(p:Post) "
                "RETURN p.id AS id, p.headline AS headline, p.label AS label, a.id AS author_id, p.created_at AS created_at"
            )
        ]
        shares = [
            r.data()
            for r in s.run(
                "MATCH (a:User)-[r:SHARED_WITH]->(b:User) "
                "RETURN a.id AS source_user, b.id AS target_user, r.post_id AS content_id, r.hop AS hop, r.at AS shared_at"
            )
        ]
    driver.close()
    return {"users": users, "posts": posts, "shares": shares}


def get_dataset():
    """Read from Neo4j; fall back to SQLite if Neo4j is not running or has not been loaded yet."""
    try:
        data = _neo4j_dataset()
        if data["users"]:
            data["source"] = "Neo4j"
            return data
        reason = "Neo4j is empty - run python neo4j_graph.py"
    except Exception:
        reason = "Neo4j not running"
    data = _sql_dataset()
    data["source"] = f"SQLite ({reason})"
    return data


if __name__ == "__main__":
    load_into_neo4j()