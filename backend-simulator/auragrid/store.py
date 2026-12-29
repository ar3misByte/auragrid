"""Small SQLite log for real-node readings and finished grid events, plus the saved building set-up."""
import json
import os
import sqlite3
import time


class Store:
    def __init__(s, folder):
        os.makedirs(folder, exist_ok=True)
        s.db = sqlite3.connect(os.path.join(folder, "auragrid.db"))
        s.db.executescript("""
          create table if not exists node(ts real, body text);
          create table if not exists event(ts real, target real, cut real, saved real, minutes real);
          create table if not exists kv(k text primary key, v text);""")

    def node(s, body):
        s.db.execute("insert into node values(?,?)", (time.time(), json.dumps(body)))
        s.db.execute("delete from node where ts < ?", (time.time() - 14 * 86400,))
        s.db.commit()

    def event(s, e):
        s.db.execute("insert into event values(?,?,?,?,?)", (time.time(), e["target"], e["cut"], e["saved"], e["minutes"]))
        s.db.commit()

    def save_site(s, site):
        s.db.execute("replace into kv values('site',?)", (json.dumps(site),))
        s.db.commit()

    def site(s):
        r = s.db.execute("select v from kv where k='site'").fetchone()
        return json.loads(r[0]) if r else None
