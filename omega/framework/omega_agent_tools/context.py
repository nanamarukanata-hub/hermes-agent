"""Deterministic extractive context reduction: no model requests."""
from __future__ import annotations
import hashlib
import re
from pathlib import Path

MAX_FILE=262144
MAX_FILES=20
MAX_TOTAL=2*1024*1024
SECRET=re.compile(r"-----BEGIN (?:[A-Z ]+ )?PRIVATE KEY-----|\b(?:ghp_|github_pat_|sk-ant-|sk-or-v1-)[A-Za-z0-9_-]{12,}")
DENIED={".env",".netrc",".npmrc","id_rsa","id_ed25519","credentials","secrets"}

def load_text(path):
    path=Path(path)
    if path.is_symlink() or not path.is_file() or path.stat().st_size>MAX_FILE:
        raise ValueError(f"Unsupported context file: {path.name}")
    if path.name.lower() in DENIED or path.name.startswith(".env.") or path.suffix.lower() in {".pem",".key",".p12",".pfx"}:
        raise ValueError("Sensitive context filename rejected")
    text=path.read_text(encoding="utf-8")
    if SECRET.search(text):raise ValueError("Possible credential rejected; content withheld")
    return text

def words(text):
    result=set(re.findall(r"[a-z0-9_]{2,}",text.lower()))
    for span in re.findall(r"[\u3040-\u30ff\u3400-\u9fff]+",text):
        result.update(span[i:i+2] for i in range(len(span)-1))
    return result

def _chunks(text):
    lines=text.splitlines()
    # Bounded line chunks; excessively long lines split without inventing characters.
    for start in range(0,len(lines),12):
        raw="\n".join(lines[start:start+12]).encode("utf-8")
        offset=0
        while offset<len(raw):
            piece=raw[offset:offset+2048].decode("utf-8",errors="ignore")
            if not piece:break
            offset+=len(piece.encode("utf-8"))
            if piece.strip():yield start+1,min(start+12,len(lines)),piece

def compress(task,paths,budget=8000):
    if not 512<=budget<=16000 or not 1<=len(paths)<=MAX_FILES:raise ValueError("Context limits: 1..20 files, 512..16000 bytes")
    terms=words(task);seen=set();candidates=[];total=0
    for ident,path in enumerate(paths,1):
        text=load_text(path);total+=len(text.encode("utf-8"))
        if total>MAX_TOTAL:raise ValueError("Combined context too large")
        for first,last,piece in _chunks(text):
            digest=hashlib.sha256(piece.encode()).hexdigest()
            if digest in seen:continue
            seen.add(digest)
            hit=len(terms&words(piece))
            candidates.append((hit,ident,first,last,Path(path).name,piece))
    if not total:raise ValueError("Empty context")
    used=0;selected=[]
    # Prefer matched passages, then first chunks as deterministic fallback.
    for score,i,start,end,name,piece in sorted(candidates,key=lambda c:(-c[0],c[1],c[2])):
        safe_name=re.sub(r"[\x00-\x1f\x7f\[\]]", "?", name)
        header=f"[S{i} {safe_name} L{start}-{end}]\n"
        block=header+piece+"\n"
        remain=budget-used
        if remain<len(header.encode())+64:continue
        raw=block.encode("utf-8")
        if len(raw)>remain:
            block=raw[:remain].decode("utf-8",errors="ignore")
        selected.append(block);used+=len(block.encode("utf-8"))
        if budget-used<64:break
    packed="".join(selected)
    return {"text":packed,"original_bytes":total,"selected_bytes":used,
            "byte_reduction_pct":round(100*(1-used/total),2),"unique_chunks":len(candidates),"selected_chunks":len(selected),
            "note":"UTF-8 byte reduction, not a measured provider token count; original task retained separately."}
