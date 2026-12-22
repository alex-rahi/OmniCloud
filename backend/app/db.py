import os, sqlite3
from pathlib import Path
from contextlib import contextmanager

SCHEMA = [
"CREATE TABLE IF NOT EXISTS users (id TEXT PRIMARY KEY, email TEXT UNIQUE NOT NULL, password TEXT NOT NULL, role TEXT NOT NULL)",
"CREATE TABLE IF NOT EXISTS sessions (token TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id), expires INTEGER NOT NULL)",
"CREATE TABLE IF NOT EXISTS items (id TEXT PRIMARY KEY, kind TEXT NOT NULL, title TEXT NOT NULL, body TEXT NOT NULL, status TEXT NOT NULL, owner TEXT NOT NULL REFERENCES users(id))",
"CREATE TABLE IF NOT EXISTS audit (id TEXT PRIMARY KEY, actor TEXT NOT NULL, action TEXT NOT NULL, target TEXT NOT NULL, at TEXT NOT NULL)"
]
class Database:
    def __init__(self,root):
        self.url=os.getenv("DATABASE_URL","")
        self.path=Path(root)/"workspace.db"
        self.path.parent.mkdir(parents=True,exist_ok=True)
    @contextmanager
    def connection(self):
        if self.url:
            import psycopg
            from psycopg.rows import dict_row
            c=psycopg.connect(self.url,row_factory=dict_row)
        else:
            c=sqlite3.connect(self.path)
            c.row_factory=sqlite3.Row
            c.execute("PRAGMA foreign_keys=ON")
        try:
            yield c
            c.commit()
        except:
            c.rollback()
            raise
        finally: c.close()
    def sql(self,q):
        return q.replace("?","%s") if self.url else q
    def execute(self,q,args=()):
        with self.connection() as c: c.execute(self.sql(q),args)
    def query(self,q,args=()):
        with self.connection() as c: return [dict(x) for x in c.execute(self.sql(q),args).fetchall()]
    def init(self):
        with self.connection() as c:
            for q in SCHEMA: c.execute(q)
