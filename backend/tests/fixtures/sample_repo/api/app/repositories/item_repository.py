import sqlite3

DB = "shop.db"


def fetch_all():
    with sqlite3.connect(DB) as conn:
        return conn.execute("select id, name from items").fetchall()


def insert(name):
    with sqlite3.connect(DB) as conn:
        cur = conn.execute("insert into items(name) values (?)", (name,))
        return {"id": cur.lastrowid, "name": name}
