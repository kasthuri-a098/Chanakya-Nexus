import sqlite3
import json
import os
from collections import deque
from engine import ChanakyaLinkEngine
from models import User, Post, Comment, DirectMessage

DB_FILE = "chanakyalink.db"
UPLOAD_DIR = "uploaded_images"
AVATAR_DIR = "profile_pics"


def init_db() -> None:
    os.makedirs(UPLOAD_DIR, exist_ok=True)
    os.makedirs(AVATAR_DIR, exist_ok=True)
    conn = sqlite3.connect(DB_FILE)
    cur = conn.cursor()
    cur.executescript("""
        CREATE TABLE IF NOT EXISTS users (
            username TEXT PRIMARY KEY,
            password_hash TEXT NOT NULL,
            salt TEXT NOT NULL,
            name TEXT NOT NULL,
            programme TEXT NOT NULL,
            year INTEGER NOT NULL,
            bio TEXT NOT NULL,
            skills_json TEXT NOT NULL,
            avatar_path TEXT NOT NULL,
            endorsements_json TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS connections (
            user_a TEXT NOT NULL,
            user_b TEXT NOT NULL,
            PRIMARY KEY (user_a, user_b)
        );
        CREATE TABLE IF NOT EXISTS pending_requests (
            receiver TEXT NOT NULL,
            sender TEXT NOT NULL,
            queue_order INTEGER NOT NULL
        );
        CREATE TABLE IF NOT EXISTS posts (
            post_id TEXT PRIMARY KEY,
            author TEXT NOT NULL,
            content TEXT NOT NULL,
            image_path TEXT NOT NULL,
            timestamp REAL NOT NULL,
            likes_json TEXT NOT NULL,
            comments_json TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS messages (
            conv_key TEXT NOT NULL,
            sender TEXT NOT NULL,
            receiver TEXT NOT NULL,
            text TEXT NOT NULL,
            timestamp REAL NOT NULL
        );
    """)
    conn.commit()
    conn.close()


def save_network(engine: ChanakyaLinkEngine) -> None:
    """Dumps in-memory data structures cleanly into SQLite."""
    init_db()
    conn = sqlite3.connect(DB_FILE)
    cur = conn.cursor()

    cur.execute("DELETE FROM users")
    cur.execute("DELETE FROM connections")
    cur.execute("DELETE FROM pending_requests")
    cur.execute("DELETE FROM posts")
    cur.execute("DELETE FROM messages")

    for u in engine.users.values():
        endorsements_ser = {sk: list(ul) for sk, ul in u.endorsements.items()}
        cur.execute(
            "INSERT INTO users VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (u.username, u.password_hash, u.salt, u.name, u.programme, u.year,
             u.bio, json.dumps(u.skills), u.avatar_path, json.dumps(endorsements_ser))
        )
        for p in u.posts:
            comments_ser = [
                {
                    "comment_id": c.comment_id, "author": c.author, "text": c.text, "timestamp": c.timestamp,
                    "replies": [
                        {"comment_id": r.comment_id, "author": r.author, "text": r.text, "timestamp": r.timestamp}
                        for r in c.replies
                    ]
                } for c in p.comments
            ]
            cur.execute(
                "INSERT INTO posts VALUES (?, ?, ?, ?, ?, ?, ?)",
                (p.post_id, p.author, p.content, p.image_path, p.timestamp,
                 json.dumps(list(p.likes)), json.dumps(comments_ser))
            )

    saved_edges = set()
    for u, friends in engine.adj_list.items():
        for f in friends:
            edge = tuple(sorted((u, f)))
            if edge not in saved_edges:
                saved_edges.add(edge)
                cur.execute("INSERT INTO connections VALUES (?, ?)", edge)

    for receiver, req_queue in engine.pending_requests.items():
        for idx, sender in enumerate(req_queue):
            cur.execute("INSERT INTO pending_requests VALUES (?, ?, ?)", (receiver, sender, idx))

    for key, msg_deque in engine.conversations.items():
        key_str = f"{key[0]}|{key[1]}"
        for m in msg_deque:
            cur.execute("INSERT INTO messages VALUES (?, ?, ?, ?, ?)",
                        (key_str, m.sender, m.receiver, m.text, m.timestamp))

    conn.commit()
    conn.close()


def load_network() -> ChanakyaLinkEngine:
    """Rebuilds in-memory Graph, Hash Maps, Trie, Inverted Index, and Queues from SQLite."""
    is_new = not os.path.exists(DB_FILE)
    init_db()
    engine = ChanakyaLinkEngine()

    if is_new:
        _seed_campus_data(engine)
        save_network(engine)
        return engine

    conn = sqlite3.connect(DB_FILE)
    cur = conn.cursor()

    for row in cur.execute("SELECT * FROM users"):
        uname, phash, salt, name, prog, yr, bio, skills_json, avatar_path, end_json = row
        endorsements = {sk: set(ul) for sk, ul in json.loads(end_json).items()}
        user = User(uname, phash, salt, name, prog, yr, bio, json.loads(skills_json), avatar_path, endorsements)
        engine.users[uname] = user
        engine.adj_list[uname] = set()
        engine.pending_requests[uname] = deque()
        engine.undo_stack[uname] = []
        engine.index_user(user)

    for u, v in cur.execute("SELECT user_a, user_b FROM connections"):
        if u in engine.adj_list and v in engine.adj_list:
            engine.adj_list[u].add(v)
            engine.adj_list[v].add(u)

    for receiver, sender, _ in cur.execute("SELECT receiver, sender, queue_order FROM pending_requests ORDER BY queue_order ASC"):
        if receiver in engine.pending_requests:
            engine.pending_requests[receiver].append(sender)

    for row in cur.execute("SELECT * FROM posts ORDER BY timestamp ASC"):
        pid, author, content, img, ts, likes_json, comments_json = row
        if author in engine.users:
            comments = []
            for c in json.loads(comments_json):
                replies = [Comment(r["comment_id"], r["author"], r["text"], r["timestamp"]) for r in c.get("replies", [])]
                comments.append(Comment(c["comment_id"], c["author"], c["text"], c["timestamp"], replies))
            engine.users[author].posts.append(Post(pid, author, content, img, ts, set(json.loads(likes_json)), comments))

    for conv_key, sender, receiver, text, ts in cur.execute("SELECT * FROM messages ORDER BY timestamp ASC"):
        u1, u2 = conv_key.split("|")
        engine.conversations.setdefault((u1, u2), deque(maxlen=100)).append(DirectMessage(sender, receiver, text, ts))

    conn.close()
    return engine


def _seed_campus_data(engine: ChanakyaLinkEngine) -> None:
    students = [
        ("sanjana", "pass123", "Sanjana MV", "B.Tech CSAI", 2, "Building AI systems, graph engines, and full-stack web apps.", ["Python", "PyTorch", "C++", "DSA"]),
        ("arjun", "pass123", "Arjun Rao", "B.Tech CSAI", 2, "Backend systems, distributed APIs, and ML pipelines.", ["Python", "Flask", "Go", "SQL"]),
        ("kavya", "pass123", "Kavya Menon", "B.Tech EVE", 3, "VLSI architecture, FPGA synthesis, and edge robotics.", ["Verilog", "ESP32", "C", "Embedded Linux"]),
        ("rohan", "pass123", "Rohan Kulkarni", "B.Tech EECS", 2, "Digital signal processing, smart grids, and sensor fusion.", ["MATLAB", "Arduino", "Python"]),
        ("ananya", "pass123", "Ananya Hegde", "B.Tech CSAI", 4, "Senior NLP researcher and open-source maintainer.", ["Python", "Transformers", "PyTorch"]),
        ("dev", "pass123", "Dev Patel", "B.Tech EVE", 2, "Custom PCB design and STM32 firmware engineering.", ["KiCad", "C++", "STM32"])
    ]
    for u, pw, name, prog, yr, bio, skills in students:
        engine.sign_up(u, pw, name, prog, yr, bio, skills)

    # Graph topology showcasing 2-hop & 3-hop Katz paths + 4-hop Bidirectional BFS:
    # sanjana -- arjun -- kavya -- rohan -- ananya
    #                \-- dev --/
    edges = [
        ("sanjana", "arjun"),
        ("arjun", "kavya"),
        ("arjun", "dev"),
        ("kavya", "rohan"),
        ("dev", "rohan"),
        ("rohan", "ananya")
    ]
    for u, v in edges:
        engine.send_request(u, v)
        engine.accept_request(v, u)

    engine.toggle_endorse_skill("arjun", "sanjana", "Python")
    engine.toggle_endorse_skill("sanjana", "arjun", "Python")
    engine.send_direct_message("arjun", "sanjana", "Hey Sanjana! Ready to demo ChanakyaLink for the DSA Mini-Project viva?")

    _, _ = engine.create_post("arjun", "Benchmarked Bidirectional BFS vs standard BFS—meeting in the middle cuts explored nodes in half!")
    p1 = engine.users["arjun"].posts[-1]
    engine.toggle_like("sanjana", "arjun", p1.post_id)
    engine.add_comment("sanjana", "arjun", p1.post_id, "Clean O(b^(d/2)) frontier intersection!")

    engine.create_post("kavya", "EVE Lab Update: Synthesized our RISC-V ALU on FPGA. Looking for a CSAI peer to build an AI compiler pass.")
    engine.create_post("rohan", "EECS Sensor Project: Streaming real-time accelerometer FFT spectra over ESP32.")