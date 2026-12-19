"""Local opt-in memory, explicit graph links and measured evaluation records."""
from __future__ import annotations
import json
import math
import os
import sqlite3
from pathlib import Path

DEFAULT_DB = Path.home()/".omega"/"memory.sqlite3"
MAX_NOTE = 64000

class MemoryError(ValueError):
    pass

class Memory:
    def __init__(self, path):
        path = Path(path).expanduser()
        if path.is_symlink():
            raise MemoryError("Database symlinks are not supported")
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        if not path.exists():
            try:
                fd = os.open(path, os.O_CREAT|os.O_EXCL|os.O_WRONLY, 0o600)
                os.close(fd)
            except FileExistsError:
                pass
        self.conn = sqlite3.connect(path, timeout=10)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys=ON")
        self.conn.executescript("""
        CREATE TABLE IF NOT EXISTS notes(id INTEGER PRIMARY KEY, title TEXT NOT NULL, body TEXT NOT NULL,
           source TEXT NOT NULL, created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS edges(src INTEGER REFERENCES notes(id) ON DELETE CASCADE,
           dst INTEGER REFERENCES notes(id) ON DELETE CASCADE, relation TEXT NOT NULL,
           PRIMARY KEY(src,dst,relation));
        CREATE TABLE IF NOT EXISTS evaluations(id INTEGER PRIMARY KEY, suite TEXT NOT NULL,
           role TEXT NOT NULL, target TEXT NOT NULL, score REAL NOT NULL CHECK(score BETWEEN 0 AND 1),
           latency_ms INTEGER NOT NULL CHECK(latency_ms >= 0), evidence TEXT NOT NULL,
           created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
        """)
    def __enter__(self): return self
    def __exit__(self,*args): self.conn.close()
    def put(self,title,body,source="user"):
        if not title.strip() or not body.strip() or len(title)>200 or len(source)>300 or len(body.encode("utf-8"))>MAX_NOTE:
            raise MemoryError("Invalid or oversized note")
        with self.conn:
            return self.conn.execute("INSERT INTO notes(title,body,source) VALUES(?,?,?)",(title,body,source)).lastrowid
    def search(self,query,limit=10):
        if not query.strip() or len(query)>200 or not 1<=limit<=50:
            raise MemoryError("Invalid query or limit")
        rows=self.conn.execute("SELECT id,title,substr(body,1,3000) AS excerpt,source,created FROM notes WHERE instr(lower(title),lower(?))>0 OR instr(lower(body),lower(?))>0 ORDER BY id DESC LIMIT ?",(query,query,limit))
        return [dict(x) for x in rows]
    def get(self,ident):
        row=self.conn.execute("SELECT * FROM notes WHERE id=?",(ident,)).fetchone()
        if row is None: raise MemoryError("Note not found")
        return dict(row)
    def delete(self,ident):
        with self.conn:
            return self.conn.execute("DELETE FROM notes WHERE id=?",(ident,)).rowcount>0
    def link(self,src,dst,relation):
        if src==dst or not relation.strip() or len(relation)>100:
            raise MemoryError("Invalid graph edge")
        self.get(src);self.get(dst)
        with self.conn:
            self.conn.execute("INSERT OR IGNORE INTO edges VALUES(?,?,?)",(src,dst,relation))
    def graph(self):
        return {"nodes":[dict(x) for x in self.conn.execute("SELECT id,title FROM notes ORDER BY id")],
                "edges":[dict(x) for x in self.conn.execute("SELECT * FROM edges ORDER BY src,dst,relation")]}
    def export(self,destination):
        dest=Path(destination)
        dest.mkdir(mode=0o700)
        for note in self.conn.execute("SELECT * FROM notes ORDER BY id"):
            text=f"# {note['title']}\n\n{note['body']}\n\nSource: {note['source']}\n"
            # References use stable numeric filenames, never user-controlled paths.
            for edge in self.conn.execute("SELECT dst,relation FROM edges WHERE src=? ORDER BY dst",(note["id"],)):
                text+=f"\n- {edge['relation']}: [[note-{edge['dst']}]]"
            fd=os.open(dest/f"note-{note['id']}.md",os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
            with os.fdopen(fd,"w",encoding="utf-8") as f:f.write(text+"\n")
        return len(list(dest.iterdir()))
    def record(self,suite,role,target,score,latency,evidence):
        if any(not isinstance(x,str) or not x.strip() or len(x)>500 for x in (suite,role,target,evidence)) or not math.isfinite(score) or not 0<=score<=1 or latency<0:
            raise MemoryError("Invalid evaluation")
        with self.conn:
            self.conn.execute("INSERT INTO evaluations(suite,role,target,score,latency_ms,evidence) VALUES(?,?,?,?,?,?)",(suite,role,target,score,latency,evidence))
    def rank(self,suite,role,min_samples=3):
        if not 1<=min_samples<=1000: raise MemoryError("Invalid minimum sample count")
        rows=self.conn.execute("""SELECT target,count(*) samples,avg(score) mean_score,avg(latency_ms) mean_latency_ms
           FROM evaluations WHERE suite=? AND role=? GROUP BY target HAVING count(*)>=?
           ORDER BY mean_score DESC,mean_latency_ms ASC,target ASC""",(suite,role,min_samples))
        return [dict(x) for x in rows]
