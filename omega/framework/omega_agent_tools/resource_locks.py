"""Verify the pinned upstream skill directory tree and local resource bytes.

Only Git metadata is distributed. No upstream executable or media is loaded as
code; no dependency installation, external request or automatic permission grant.
"""
from __future__ import annotations
import hashlib
import json
import os
import re
from functools import lru_cache
import subprocess
from pathlib import Path,PurePosixPath

ROOT=Path(__file__).with_name("resource_catalogs")
MAX_FILES=2500
MAX_TOTAL=256*1024*1024
MAX_FILE=64*1024*1024

def tree_digest(rows):
    # Git path names are UTF-8 for the pinned public source snapshots.
    rows=sorted(rows,key=lambda r:r[0])
    return hashlib.sha256(json.dumps([list(r[:4]) for r in rows],ensure_ascii=False,separators=(",",":")).encode()).hexdigest()

def _signature():
    return tuple((str(f), f.stat().st_mtime_ns, f.stat().st_size) for f in sorted(ROOT.glob("*.json")))

@lru_cache(maxsize=2)
def _cached_locks(signature):
    result={}
    for filename,_,_ in signature:
        d=json.loads(Path(filename).read_text(encoding="utf-8"))
        for path,digest,count,total,nonregular in d["rows"]:
            key=(d["repo"],d["ref"],path)
            if key in result:raise ValueError("Duplicate source resource directory lock")
            result[key]={"digest":digest,"files":count,"known_bytes":total,"nonregular":nonregular}
    return result

def locks():
    return {key:dict(value) for key,value in _cached_locks(_signature()).items()}

def directory_for(row):
    return str(PurePosixPath(row["path"]).parent)

def expected(row):
    match=_cached_locks(_signature()).get((row["repo"],row["ref"],directory_for(row)))
    if match is None:raise ValueError("No pinned resource tree for this skill")
    return dict(match)

def _git_tree(root,ref,directory):
    if not re.fullmatch(r"[0-9a-f]{40}",ref):raise ValueError("Invalid pinned ref")
    # Git only reads local objects. Do not fetch missing objects on the network.
    env={**os.environ,"GIT_NO_LAZY_FETCH":"1","GIT_TERMINAL_PROMPT":"0"}
    try:
        proc=subprocess.run(["git","-C",str(root),"ls-tree","-r","-z","--full-tree",ref,"--",directory+"/"],
                            stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,env=env,timeout=30,check=False)
    except subprocess.TimeoutExpired:raise ValueError("Local Git resource tree inspection timed out") from None
    if proc.returncode or len(proc.stdout)>4*1024*1024:raise ValueError("Resource tree unavailable; provide the pinned local Git checkout")
    records=[]
    for entry in proc.stdout.split(b"\0"):
        if not entry:continue
        meta,path=entry.split(b"\t",1)
        mode,kind,sha=meta.decode("ascii").split()
        rel=path.decode("utf-8")
        p=PurePosixPath(rel)
        if p.is_absolute() or ".." in p.parts or "\\" in rel or not rel.startswith(directory+"/"):raise ValueError("Unsafe resource path")
        records.append((rel,mode,kind,sha))
    return records

def verify(row,source):
    root=Path(source)
    if root.is_symlink() or not root.is_dir():raise ValueError("Use a reviewed local Git checkout")
    root=root.resolve()
    directory=directory_for(row);lock=expected(row)
    if lock["files"]>MAX_FILES or lock["known_bytes"]>MAX_TOTAL:raise ValueError("Resource set exceeds verification budget")
    rows=_git_tree(root,row["ref"],directory)
    if len(rows)!=lock["files"] or tree_digest(rows)!=lock["digest"]:raise ValueError("Pinned resource tree mismatch")
    total=0;verified=0;blocked=[]
    for path,mode,kind,sha in rows:
        f=root.joinpath(*PurePosixPath(path).parts)
        if kind!="blob" or mode not in ("100644","100755"):
            blocked.append({"path":path,"reason":"unsupported non-regular Git entry"});continue
        if any(p.is_symlink() for p in (f,*f.parents) if p==root or root in p.parents) or not f.is_file():
            blocked.append({"path":path,"reason":"missing or symlink"});continue
        size=f.stat().st_size
        if size>MAX_FILE or total+size>MAX_TOTAL:
            blocked.append({"path":path,"reason":"verification size limit"});continue
        h=hashlib.sha1(b"blob "+str(size).encode()+b"\0")
        with f.open("rb") as stream:
            for chunk in iter(lambda:stream.read(1024*1024),b""):h.update(chunk)
        total+=size
        if h.hexdigest()!=sha:blocked.append({"path":path,"reason":"blob hash mismatch"});continue
        verified+=1
    # Extra files are not part of the pinned tree, including untracked scripts.
    expected_paths={x[0] for x in rows}
    base=root.joinpath(*PurePosixPath(directory).parts)
    for dp,dirs,files in os.walk(base,followlinks=False):
        for name in list(dirs):
            p=Path(dp)/name
            if p.is_symlink():
                rel=p.relative_to(root).as_posix()
                if rel not in expected_paths:blocked.append({"path":rel,"reason":"unexpected symlink"})
                dirs.remove(name)
        for name in files:
            rel=(Path(dp)/name).relative_to(root).as_posix()
            if rel not in expected_paths:blocked.append({"path":rel,"reason":"unexpected local file"})
        if len(blocked)>MAX_FILES:raise ValueError("Unexpected resource entry limit")
    return {"id":row["id"],"directory":directory,"tree_verified":True,"expected_files":len(rows),
            "content_verified":verified,"bytes_read":total,"complete":verified==len(rows) and not blocked,"blocked":blocked,
            "note":"Integrity only, not dependency execution, license approval, permissions or safety certification."}
