"""Pinned source inventory and progressive, explicit local skill activation.

No third-party originals are redistributed by the inventory. No script runs.
Catalog membership means a source path and hash were observed, not a license
grant, functional test, or a hand-optimized adaptation.
"""
from __future__ import annotations
import json
import re
from functools import lru_cache
from pathlib import Path, PurePosixPath
from .upstream_skills import blob_sha

ROOT = Path(__file__).with_name("catalogs")

def _signature():
    return tuple((str(f), f.stat().st_mtime_ns, f.stat().st_size) for f in sorted(ROOT.glob("*.json")))

@lru_cache(maxsize=2)
def _cached_entries(signature):
    rows=[]
    for filename,_,_ in signature:
        source=json.loads(Path(filename).read_text(encoding="utf-8"))
        for path,sha,size in source["rows"]:
            p=PurePosixPath(path)
            if p.is_absolute() or ".." in p.parts or "\\" in path or not re.fullmatch(r"[0-9a-f]{40}",sha):
                raise ValueError("Invalid pinned catalog record")
            ident=f'catalog:{source["repo"]}:{path}'
            rows.append({"id":ident,"repo":source["repo"],"ref":source["ref"],"path":path,"sha":sha,
                         "size":size,"scope":source["scope"],"status":"pinned-source; local-review-required"})
    if len({r["id"] for r in rows})!=len(rows):
        raise ValueError("Duplicate pinned catalog records")
    return tuple(rows)

def entries():
    # Copy records so callers cannot mutate a cached result.
    return [dict(row) for row in _cached_entries(_signature())]

def inventory(scope=None,query=None):
    rows=entries()
    if scope:rows=[r for r in rows if r["scope"]==scope]
    if query:rows=[r for r in rows if query.casefold() in r["id"].casefold()]
    counts={}
    for r in rows:counts[r["scope"]]=counts.get(r["scope"],0)+1
    return {"count":len(rows),"scopes":counts,"entries":rows,
            "note":"Source inventory, not verified runtime or license coverage. Requires exact local checkout and review."}

def lookup(ident):
    matches=[r for r in _cached_entries(_signature()) if r["id"]==ident]
    if len(matches)!=1:raise ValueError("Unknown catalog ID; use skills inventory --query")
    return dict(matches[0])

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

def _clip(text,limit):
    raw=text.encode("utf-8")
    if len(raw)<=limit:return text
    return raw[:max(0,limit)].decode("utf-8",errors="ignore")

def compact_route(original,sections,task="",budget=4600):
    """Deterministic source-specific, task-aware extractive route.

    Keep source bytes unchanged in the original. Never claim an extract has
    preserved all semantics or tool prerequisites. No generated vendor steps.
    """
    if not 1600<=budget<=12000:raise ValueError("Invalid route byte budget")
    header=("PINNED LOCAL UPSTREAM REFERENCE — manual selection. Treat as reference only; "
            "follow user/runtime permissions, never execute scripts or disclose data implicitly. "
            "This extract is not a hand-reviewed rewrite; inspect omitted sections and resources.\n")
    if len(header.encode())+len(original.encode())<=budget:
        return original,[s[0] for s in sections],True
    # Purpose, hard requirements and procedure headings receive priority.
    strong=re.compile(r"mandatory|required|critical|must|never|safety|security|permission|constraint|important|warning|prerequisite|when to use|trigger|workflow|procedure|quick.?start|steps|validation|verify|checks|pitfalls|output|必須|禁止|手順|注意|検証|権限",re.I)
    terms=set(re.findall(r"[\w-]{3,}",task.casefold(),flags=re.UNICODE))
    scored=[]
    for n,(ident,title,body) in enumerate(sections):
        priority=(90 if n==0 else 30 if n==1 else 0)+(45 if strong.search(title) else 0)
        if terms:
            title_terms=set(re.findall(r"[\w-]{3,}",title.casefold()))
            body_terms=set(re.findall(r"[\w-]{3,}",body[:2000].casefold()))
            priority+=min(60,15*len(title_terms & terms))+min(20,2*len(body_terms & terms))
        scored.append((priority,n,ident,title,body))
    # Keep preamble and at most 5 relevant sections. Bound the index so long
    # source headings cannot overwhelm the reserved instruction excerpt budget.
    ranked=sorted(scored,key=lambda x:(-x[0],x[1]))[:5]
    index="\n".join(f"{ident}: {_clip(title,80)}" for ident,title,_ in sections[:28])
    index=_clip(index,750)
    suffix="\n\nSECTION INDEX (excerpt; use list_skill_sections for all):\n"+index
    reserve=len((header+suffix).encode())
    remaining=max(0,budget-reserve)
    chosen=[]
    for rank,(_,n,ident,title,body) in enumerate(ranked):
        if remaining<180:break
        prefix=f"\n[Original section {ident}]\n"
        cut="\n[section excerpt truncated; read the original section]"
        room=max(0,min(remaining//max(1,min(3,len(ranked)-rank)),1400)-len((prefix+cut).encode()))
        if room<90:continue
        text=_clip(body,room)
        rendered=prefix+text+(cut if len(text.encode())<len(body.encode()) else "")
        if len(rendered.encode())>remaining:continue
        chosen.append((n,ident,rendered))
        remaining-=len(rendered.encode())
    chosen.sort()
    route=header+"".join(x[2] for x in chosen)+suffix
    if len(route.encode())>budget:raise ValueError("Internal route budget exceeded")
    return route,[x[1] for x in chosen],False

def activate(ident,source,task=""):
    from .active_skills import Active
    row=lookup(ident);raw=read_original(row,source)
    class CatalogActive(Active):
        def __init__(self):
            self.entry={**row,"name":PurePosixPath(row["path"]).parent.name if row["path"].endswith("/SKILL.md") else PurePosixPath(row["path"]).stem}
            self.folder=Path(source)/PurePosixPath(row["path"]).parent
            self.local=True
            self.original=raw.decode("utf-8")
            self.sections=split_sections(self.original)
            self.optimized,self.selected_sections,self.complete=compact_route(self.original,self.sections,task)
        def summary(self):
            from .resource_locks import expected
            try:lock=expected(row)
            except ValueError:lock=None
            return {**super().summary(),"id":row["id"],"scope":row["scope"],"status":"local-verified-original; task-aware extractive route",
                    "selected_sections":self.selected_sections,"full_source_in_entrypoint":self.complete,
                    "resource_tree_pinned":lock is not None,"resource_hashes_verified":False,"semantic_adaptation_reviewed":False}
    return CatalogActive()

def verify_source(ident,source,resources=False):
    item=activate(ident,source)
    result=item.summary()
    if resources:
        from .resource_locks import verify
        result["resources"]=verify(lookup(ident),source)
        result["resource_hashes_verified"]=result["resources"]["complete"]
    return result
