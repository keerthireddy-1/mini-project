"""Generate a SIMULATED social sharing network and store it in SQLite."""
import os
import random
from datetime import datetime, timedelta

import networkx as nx
import pandas as pd

from database import get_conn, init_db, SCHEMA

SEED = 42
N_USERS = 100
N_POSTS = 60
MISLEADING_RATIO = 0.4
P_SHARE = {1: 0.30, 0: 0.20}
MEAN_DELAY_H = {1: 1.5, 0: 4.0}
MAX_HOPS = 6

FIRST = ["Aarav", "Vivaan", "Aditya", "Arjun", "Sai", "Ishaan", "Krishna", "Rohan", "Karthik", "Rahul",
         "Ananya", "Diya", "Priya", "Kavya", "Meera", "Isha", "Sneha", "Pooja", "Nisha", "Riya",
         "Harsha", "Naveen", "Suresh", "Lakshmi", "Divya", "Manoj", "Deepa", "Varun", "Tanvi", "Yash"]
LAST = ["Reddy", "Sharma", "Iyer", "Nair", "Gowda", "Rao", "Patel", "Singh", "Kumar", "Das",
        "Menon", "Joshi", "Shetty", "Naidu", "Verma", "Bhat", "Pillai", "Kapoor", "Mehta", "Hegde"]


def headline(text, limit=90):
    text = " ".join(str(text).split())
    if len(text) <= limit:
        return text
    return text[:limit].rsplit(" ", 1)[0] + "..."


def load_posts():
    base = os.path.dirname(os.path.abspath(__file__))
    path = os.path.join(base, "data", "processed.csv")
    if os.path.exists(path):
        df = pd.read_csv(path, usecols=["text", "label"])
    else:
        fake = pd.read_csv(os.path.join(base, "data", "Fake.csv"))
        true = pd.read_csv(os.path.join(base, "data", "True.csv"))
        fake["label"], true["label"] = 1, 0
        df = pd.concat([fake, true])
        df["text"] = df["title"].fillna("") + " " + df["text"].fillna("")
        df = df[["text", "label"]]
    df = df.dropna()
    n_mis = round(N_POSTS * MISLEADING_RATIO)
    mis = df[df.label == 1].sample(n_mis, random_state=SEED)
    gen = df[df.label == 0].sample(N_POSTS - n_mis, random_state=SEED)
    rows = pd.concat([mis, gen]).sample(frac=1, random_state=SEED)
    return [(headline(t), int(l)) for t, l in zip(rows.text, rows.label)]


def main():
    rng = random.Random(SEED)
    init_db()

    follow = nx.barabasi_albert_graph(N_USERS, 2, seed=SEED)
    names = set()
    while len(names) < N_USERS:
        names.add(f"{rng.choice(FIRST)} {rng.choice(LAST)}")
    names = sorted(names)
    rng.shuffle(names)
    users = [(i, names[i], follow.degree(i)) for i in range(N_USERS)]

    posts, shares = [], []
    start = datetime(2026, 11, 1, 8, 0)
    for pid, (head, label) in enumerate(load_posts()):
        author = rng.randrange(N_USERS)
        t0 = start + timedelta(hours=rng.uniform(0, 24 * 20))
        posts.append((pid, head, label, author, t0.isoformat(timespec="minutes")))

        reached = {author: (0, t0)}
        frontier = [author]
        while frontier:
            nxt = []
            for u in frontier:
                hop_u, t_u = reached[u]
                if hop_u >= MAX_HOPS:
                    continue
                for v in follow.neighbors(u):
                    if v in reached or rng.random() > P_SHARE[label]:
                        continue
                    t_v = t_u + timedelta(hours=rng.expovariate(1 / MEAN_DELAY_H[label]))
                    reached[v] = (hop_u + 1, t_v)
                    shares.append((u, v, pid, hop_u + 1, t_v.isoformat(timespec="minutes")))
                    nxt.append(v)
            frontier = nxt

    conn = get_conn()
    conn.executescript("DROP TABLE IF EXISTS shares; DROP TABLE IF EXISTS posts; DROP TABLE IF EXISTS users;")
    conn.executescript(SCHEMA)
    conn.executemany("INSERT INTO users VALUES (?,?,?)", users)
    conn.executemany("INSERT INTO posts VALUES (?,?,?,?,?)", posts)
    conn.executemany(
        "INSERT INTO shares (source_user, target_user, content_id, hop, shared_at) VALUES (?,?,?,?,?)", shares
    )
    conn.commit()
    conn.close()
    print(f"Created {len(users)} users, {len(posts)} posts, {len(shares)} shares in misinfo.db")


if __name__ == "__main__":
    main()