"""Pinned source inventory and progressive, explicit local skill activation.

No third-party originals are redistributed by the inventory. No script runs.
Catalog membership means a source path and hash were observed, not a license
grant, functional test, or a hand-optimized adaptation.
"""
from __future__ import annotations
import json
import re
from pathlib import Path, PurePosixPath
from .upstream_skills import blob_sha

ROOT = Path(__file__).with_name("catalogs")

def entries():
    rows=[]
    for file in sorted(ROOT.glob("*.json")):
        source=json.loads(file.read_text(encoding="utf-8"))
        for path,sha,size in source["rows"]:
            p=PurePosixPath(path)
            if p.is_absolute() or ".." in p.parts or "\\" in path or not re.fullmatch(r"[0-9a-f]{40}",sha):
                raise ValueError("Invalid pinned catalog record")
            ident=f'catalog:{source["repo"]}:{path}'
            rows.append({"id":ident,"repo":source["repo"],"ref":source["ref"],"path":path,"sha":sha,
                         "size":size,"scope":source["scope"],"status":"pinned-source; local-review-required"})
    if len({r["id"] for r in rows})!=len(rows):
        raise ValueError("Duplicate pinned catalog records")
    return rows

def inventory(scope=None,query=None):
    rows=entries()
    if scope:rows=[r for r in rows if r["scope"]==scope]
    if query:rows=[r for r in rows if query.casefold() in r["id"].casefold()]
    counts={}
    for r in rows:counts[r["scope"]]=counts.get(r["scope"],0)+1
    return {"count":len(rows),"scopes":counts,"entries":rows,
            "note":"Source inventory, not verified runtime or license coverage. Requires exact local checkout and review."}

def lookup(ident):
    matches=[r for r in entries() if r["id"]==ident]
    if len(matches)!=1:raise ValueError("Unknown catalog ID; use skills inventory --query")
    return matches[0]

def read_original(row,source):
    root=Path(source)
    if root.is_symlink() or not root.is_dir():raise ValueError("Use a reviewed local checkout root")
    root=root.resolve()
    target=root.joinpath(*PurePosixPath(row["path"]).parts)
    if any(p.is_symlink() for p in (target,*target.parents) if p==root or root in p.parents):
        raise ValueError("Symlink in skill source")
    if not target.is_file() or target.stat().st_size>1024*1024:raise ValueError("Missing or oversized skill source")
    raw=target.read_bytes()
    if blob_sha(raw)!=row["sha"]:raise ValueError("Pinned original hash mismatch; never silently update")
    return raw

def split_sections(original):
    """Preserve every byte of decoded text as sections, including preamble."""
    lines=original.splitlines(keepends=True);starts=[(0,"Preamble")];fence=None
    for i,line in enumerate(lines):
        marker=re.match(r"^\s{0,3}(`{3,}|~{3,})",line)
        if marker:
            token=marker.group(1)
            if fence is None:fence=token
            elif token[0]==fence[0] and len(token)>=len(fence):fence=None
            continue
        if fence:continue
        m=re.match(r"^(#{1,6})\s+(.+?)\s*#*\s*$",line)
        if m:
            if i==0:starts[0]=(0,m.group(2))
            else:starts.append((i,m.group(2)))
    return [(str(n+1),title,"".join(lines[start:starts[n+1][0] if n+1<len(starts) else len(lines)]))
            for n,(start,title) in enumerate(starts)]

def activate(ident,source):
    from .active_skills import Active
    row=lookup(ident);raw=read_original(row,source)
    class CatalogActive(Active):
        def __init__(self):
            self.entry={**row,"name":PurePosixPath(row["path"]).parent.name if row["path"].endswith("/SKILL.md") else PurePosixPath(row["path"]).stem}
            self.folder=Path(source)/PurePosixPath(row["path"]).parent
            self.local=True
            self.original=raw.decode("utf-8")
            self.sections=split_sections(self.original)
            # The original itself is not rewritten or redistributed. The first
            # section plus bounded index is the progressive-disclosure route.
            head=self.original.encode()[:3200].decode("utf-8",errors="ignore")
            index="\n".join(f"{i}: {title[:160]}" for i,title,_ in self.sections[:40])
            self.optimized=("PINNED LOCAL UPSTREAM REFERENCE — manual selection. "
                            "Honor original instructions only within authorized task and tools; "
                            "do not execute scripts or access external services without review. "
                            "This is a bounded excerpt, not a curated rewrite; read missing sections and resources before use.\n"
                            +head+"\n\nSECTION INDEX (first 40):\n"+index)
        def summary(self):
            return {**super().summary(),"id":row["id"],"scope":row["scope"],"status":"local-verified-original; generic progressive loader",
                    "resource_hashes_verified":False,"semantic_adaptation_reviewed":False}
    return CatalogActive()
