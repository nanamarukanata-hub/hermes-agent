"""Local session checkpoints and hash-checked reversible workspace edits."""
from __future__ import annotations
import json
import hashlib
from pathlib import Path
from .independent import Workspace, AgentError, sha

LIMIT=8*1024*1024

def _load(path):
    path=Path(path)
    if path.is_symlink() or not path.is_file() or path.stat().st_size>LIMIT:
        raise AgentError("Missing or unsafe session file")
    doc=json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(doc,dict):raise AgentError("Invalid session document")
    return doc

def _new_json(path,value):
    path=Path(path)
    import os
    data=json.dumps(value,ensure_ascii=False,indent=2).encode()
    if len(data)>LIMIT:raise AgentError("Checkpoint too large")
    with os.fdopen(os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600),"wb") as stream:stream.write(data)

def _journal(session):
    folder=Path(session)
    if folder.is_symlink() or not folder.is_dir():raise AgentError("Not a real session directory")
    path=folder/"session.json"
    data=_load(path)
    if not isinstance(data.get("history"),list) or not isinstance(data.get("changes"),list):raise AgentError("Not an agent journal")
    return folder,data,hashlib.sha256(path.read_bytes()).hexdigest()

def list_sessions(root):
    root=Path(root)
    if root.is_symlink() or not root.is_dir():raise AgentError("Not a session directory")
    rows=[]
    for child in sorted(root.iterdir()):
        if len(rows)>=200:break
        if child.is_symlink() or not child.is_dir() or not (child/"session.json").is_file():continue
        try:
            _,doc,_=_journal(child);report=doc.get("report",{})
            rows.append({"directory":str(child),"status":report.get("status"),"events":len(report.get("events",[])),"changed_files":len(doc["changes"])})
        except (ValueError,OSError,TypeError):continue
    return rows

def context_report(session):
    _,doc,digest=_journal(session)
    hist=doc["history"]
    return {"journal_sha256":digest,"messages":len(hist),
            "history_utf8_bytes":len(json.dumps(hist,ensure_ascii=False).encode()),
            "reported_usage":doc.get("report",{}).get("usage"),
            "note":"History bytes are not tokenizer counts; usage is provider-reported when available."}

def fork(session,destination,budget=8000):
    _,doc,digest=_journal(session)
    if type(budget) is not int or not 512<=budget<=20000:raise AgentError("Budget must be 512–20000 bytes")
    target=Path(destination)
    if target.exists() or target.is_symlink():raise AgentError("Fork destination must be new")
    # Deterministic bounded recap; no hidden model call. User/assistant only, no tool results.
    recent=[];used=0
    for m in reversed(doc["history"]):
        if not isinstance(m,dict) or m.get("role") not in {"user","assistant"} or not isinstance(m.get("content"),str):continue
        remaining=budget-used
        if remaining<80:break
        body=m["content"].encode()
        excerpt=body[:max(0,remaining-64)].decode("utf-8",errors="ignore")
        recent.append({"role":m["role"],"excerpt":excerpt,"truncated":len(excerpt.encode())<len(body)})
        used+=len(excerpt.encode())+64
    recent.reverse()
    recap=json.dumps(recent,ensure_ascii=False)
    report={"status":"checkpoint","reply":recap[:12000],"changes":[],
            "events":[],"source_journal_sha256":digest,
            "note":"Conversation excerpt only; no filesystem state copied and no edits inherited."}
    target.mkdir(mode=0o700)
    _new_json(target/"session.json",{"report":report,"root":doc.get("root"),"history":recent_as_history(recent),"changes":[]})
    return {"destination":str(target),"source_sha256":digest,"excerpt_messages":len(recent),"bytes":len(recap.encode())}

def recent_as_history(recent):
    return [{"role":m["role"],"content":m["excerpt"]} for m in recent]

def _records(doc):
    rows={}
    for c in doc["changes"]:
        name=c["path"]
        if name not in rows:rows[name]={"path":name,"before":c["original"]}
        rows[name]["after_sha256"]=c["after_sha256"]
    return list(rows.values())

def _current(work,path):
    p=work.path(path,existing=False)
    if not p.exists():return None
    return work.read(path)["text"]

def _match(a,b):
    return (a is None and b is None) or (isinstance(a,str) and isinstance(b,str) and sha(a)==sha(b))

def _set(work,path,previous,wanted):
    if not _match(_current(work,path),previous):raise AgentError("Workspace changed during operation")
    if wanted is None:
        if previous is not None:work.path(path).unlink()
    else:work.write(path,wanted,None if previous is None else sha(previous))

def _switch(work,rows,forward):
    before,after=("before","after") if forward else ("after","before")
    for r in rows:
        if not _match(_current(work,r["path"]),r[before]):raise AgentError("Workspace changed since journal state; no files modified")
    done=[]
    try:
        for r in rows:
            _set(work,r["path"],r[before],r[after]);done.append(r)
    except (OSError,ValueError):
        # Best effort compensation; do not overwrite concurrent changes.
        for r in reversed(done):
            try:_set(Workspace(work.root,True),r["path"],r[after],r[before])
            except (OSError,ValueError):pass
        raise

def undo(session,apply=False):
    folder,doc,digest=_journal(session)
    snap=folder/"undo-snapshot.json"
    marker=folder/"redo-complete.json"
    if snap.exists() or snap.is_symlink() or marker.exists():raise AgentError("This session already has an undo snapshot")
    work=Workspace(doc["root"],True);rows=_records(doc)
    for r in rows:
        now=_current(work,r["path"])
        if now is None or sha(now)!=r["after_sha256"]:raise AgentError("Workspace changed after session; undo refused")
        r["after"]=now
    if apply:
        # Record all forward data before any file mutation.
        _new_json(snap,{"schema":1,"journal_sha256":digest,"rows":rows})
        _switch(work,rows,False)
    return {"applied":apply,"files":[r["path"] for r in rows],"redo_available":bool(apply)}

def redo(session,apply=False):
    folder,doc,digest=_journal(session)
    snap=_load(folder/"undo-snapshot.json")
    if snap.get("schema")!=1 or snap.get("journal_sha256")!=digest:raise AgentError("Undo journal does not match")
    marker=folder/"redo-complete.json"
    if marker.exists() or marker.is_symlink():raise AgentError("Redo already applied")
    rows=snap["rows"];expected=_records(doc)
    if len(rows)!=len(expected):raise AgentError("Undo snapshot changed")
    for a,b in zip(rows,expected):
        if a["path"]!=b["path"] or a["before"]!=b["before"] or sha(a["after"])!=b["after_sha256"]:raise AgentError("Undo snapshot integrity mismatch")
    work=Workspace(doc["root"],True)
    for r in rows:
        if not _match(_current(work,r["path"]),r["before"]):raise AgentError("Workspace changed after undo; redo refused")
    if apply:
        _switch(work,rows,True)
        _new_json(marker,{"journal_sha256":digest,"files":[r["path"] for r in rows]})
    return {"applied":apply,"files":[r["path"] for r in rows]}

def export_session(session,output,confirm=False):
    if not confirm:raise AgentError("Explicit --confirm-private-export required")
    _,data,digest=_journal(session)
    # No file content/backups are exported; assistant and user messages can contain private material.
    history=recent_as_history([{"role":m["role"],"excerpt":m["content"]} for m in data["history"] if isinstance(m,dict) and m.get("role") in {"user","assistant"} and isinstance(m.get("content"),str)])
    _new_json(output,{"source_journal_sha256":digest,"history":history,"private":True})
    return {"output":str(output),"messages":len(history)}


def side_context(session,budget=8000):
    _,doc,_=_journal(session)
    result=[]
    for m in reversed(doc["history"]):
        if not isinstance(m,dict) or m.get("role") not in {"assistant","user"} or not isinstance(m.get("content"),str):continue
        excerpt=m["content"].encode()[:max(0,budget-256)].decode("utf-8",errors="ignore")
        proposed=[{"role":m["role"],"excerpt":excerpt}]+result
        while len(json.dumps(proposed,ensure_ascii=False).encode())>budget and excerpt:
            excerpt=excerpt[:max(0,len(excerpt)//2)]
            proposed=[{"role":m["role"],"excerpt":excerpt}]+result
        if not excerpt or len(json.dumps(proposed,ensure_ascii=False).encode())>budget:break
        result=proposed
        if budget-len(json.dumps(result,ensure_ascii=False).encode())<256:break
    return result
