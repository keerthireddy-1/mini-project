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
import random
from datetime import datetime, timedelta

from database import get_conn, init_db, count

random.seed(42)

NUM_USERS = 120
NUM_POSTS = 40          # half fake, half real
NUM_INFLUENCERS = 8

FIRST = ["Aarav", "Diya", "Rohan", "Ananya", "Karthik", "Meera",
         "Vikram", "Sneha", "Arjun", "Priya", "Rahul", "Kavya"]
LAST = ["Sharma", "Reddy", "Nair", "Iyer", "Gupta", "Patel",
        "Singh", "Rao", "Das", "Menon", "Joshi", "Kumar"]


def reset_tables():
    conn = get_conn()
    conn.executescript("""
        DROP TABLE IF EXISTS shares;
        DROP TABLE IF EXISTS contents;
        DROP TABLE IF EXISTS users;
    """)
    conn.commit()
    conn.close()

    init_db()

    conn = get_conn()
    columns = [row[1] for row in conn.execute(
        "PRAGMA table_info(shares)"
    ).fetchall()]

    if "depth" not in columns:
        conn.execute("ALTER TABLE shares ADD COLUMN depth INTEGER")

    conn.commit()
    conn.close()


def simulate_cascade(post_id, is_fake, user_ids, influencers, start_time):
    """Spread one post through the network. Fake posts spread wider, deeper and faster."""
    origin = random.choice(user_ids)
    reached = {origin}
    max_depth = 4 if is_fake else 3
    mean_delay_hours = 1.5 if is_fake else 6.0

    rows = []
    frontier = [(origin, 0, start_time)]
    while frontier:
        user, depth, t = frontier.pop(0)
        if depth >= max_depth:
            continue

        n_targets = random.randint(1, 4) if is_fake else random.randint(0, 3)
        if user in influencers:
            n_targets += 2
        if depth == 0:
            n_targets = max(n_targets, 1)

        candidates = [u for u in user_ids if u not in reached]
        random.shuffle(candidates)
        for target in candidates[:n_targets]:
            delay = random.expovariate(1.0 / mean_delay_hours)
            shared_at = t + timedelta(hours=delay)
            rows.append(
                (user, target, post_id,
                 shared_at.isoformat(timespec="seconds"), depth + 1)
            )
            reached.add(target)
            frontier.append((target, depth + 1, shared_at))
    return origin, rows


def main():
    reset_tables()

    # users
    combos = [f"{f} {l}" for f in FIRST for l in LAST]
    names = random.sample(combos, NUM_USERS)
    users = [(i + 1, name) for i, name in enumerate(names)]
    user_ids = [u[0] for u in users]
    influencers = set(random.sample(user_ids, NUM_INFLUENCERS))

    conn = get_conn()
    conn.executemany("INSERT INTO users (id, name) VALUES (?, ?)", users)

    # posts + cascades
    base = datetime(2026, 11, 1, 8, 0, 0)
    total_shares = 0
    for post_id in range(1, NUM_POSTS + 1):
        is_fake = post_id % 2 == 1
        label = "fake" if is_fake else "real"
        start = base + timedelta(hours=random.randint(0, 24 * 20))

        origin, share_rows = simulate_cascade(
            post_id, is_fake, user_ids, influencers, start
        )
        conn.execute(
            "INSERT INTO contents (id, title, label, origin_user, created_at) "
            "VALUES (?, ?, ?, ?, ?)",
            (post_id, f"Post #{post_id} ({label})", label, origin,
             start.isoformat(timespec="seconds")),
        )
        conn.executemany(
            "INSERT INTO shares (source_user, target_user, content_id, shared_at, depth) "
            "VALUES (?, ?, ?, ?, ?)",
            share_rows,
        )
        total_shares += len(share_rows)

    conn.commit()
    conn.close()

    print(f"Users: {count('users')}  Posts: {count('contents')}  Shares: {count('shares')}")


if __name__ == "__main__":
    main()