import os
from collections import Counter
from neo4j import GraphDatabase

from database import get_users, get_shares

URI = os.getenv("NEO4J_URI", "bolt://localhost:7687")
USER = os.getenv("NEO4J_USER", "neo4j")
PASSWORD = os.getenv("NEO4J_PASSWORD", "password")


def _driver():
    driver = GraphDatabase.driver(URI, auth=(USER, PASSWORD))
    driver.verify_connectivity()
    return driver


def load_into_neo4j():
    """Copy users and sharing relationships from the SQL database into Neo4j."""
    users = [{"id": u["id"], "name": u["name"]} for u in get_users()]
    edges = [{"source": s["source_user"], "target": s["target_user"]} for s in get_shares()]
    try:
        driver = _driver()
    except Exception as e:
        print("Neo4j not reachable, skipping load:", e)
        return False

    with driver.session() as s:
        s.run("MATCH (n:User) DETACH DELETE n")
        s.run("CREATE CONSTRAINT user_id IF NOT EXISTS FOR (u:User) REQUIRE u.id IS UNIQUE")
        s.run("UNWIND $users AS u CREATE (:User {id: u.id, name: u.name})", users=users)
        s.run(
            """
            UNWIND $edges AS e
            MATCH (a:User {id: e.source}), (b:User {id: e.target})
            CREATE (a)-[:SHARED_WITH]->(b)
            """,
            edges=edges,
        )
    driver.close()
    print(f"Loaded {len(users)} users and {len(edges)} relationships into Neo4j")
    return True


def get_graph():
    """Read the graph from Neo4j; fall back to the SQL database if Neo4j is down."""
    try:
        driver = _driver()
        with driver.session() as s:
            nodes = [r.data() for r in s.run("MATCH (u:User) RETURN u.id AS id, u.name AS name")]
            edges = [
                r.data()
                for r in s.run(
                    "MATCH (a:User)-[:SHARED_WITH]->(b:User) RETURN a.id AS source, b.id AS target"
                )
            ]
        driver.close()
        source = "Neo4j"
    except Exception:
        nodes = [{"id": u["id"], "name": u["name"]} for u in get_users()]
        edges = [{"source": s["source_user"], "target": s["target_user"]} for s in get_shares()]
        source = "SQL database (Neo4j not running)"

    degree = Counter()
    out_degree = Counter()
    for e in edges:
        degree[e["source"]] += 1
        degree[e["target"]] += 1
        out_degree[e["source"]] += 1

    for n in nodes:
        d = degree[n["id"]]
        n["degree"] = d
        n["level"] = "high" if d >= 8 else "medium" if d >= 4 else "low"

    names = {n["id"]: n["name"] for n in nodes}
    top_spreaders = [
        {"name": names[uid], "shares": c, "connections": degree[uid]}
        for uid, c in out_degree.most_common(5)
    ]
    return {"nodes": nodes, "edges": edges, "source": source, "top_spreaders": top_spreaders}