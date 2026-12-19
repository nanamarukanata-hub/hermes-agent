"""Activate exact adapted upstream skills; retrieve only requested original sections."""
from __future__ import annotations
import re
from pathlib import Path
from . import upstream_skills as upstream

ROOT=Path(__file__).with_name("official")
VENDOR={"openclaw/openclaw":"openclaw","openai/skills":"codex","anthropics/skills":"claude","google-gemini/demolab":"gemini","google-gemini/gemini-skills":"antigravity","NousResearch/hermes-agent":"hermes"}

def registry():
    rows=[]
    for x in upstream.catalog():
        folder=ROOT/VENDOR[x["repo"]]/x["name"]
        rows.append({**x,"qualified_name":VENDOR[x["repo"]]+":"+x["name"],"bundled":folder.is_dir()})
    return rows

def choose(profile,task):
    q=task.casefold()
    if profile in {"fiction-ja","fiction-en","writing","translation"}:return "humanizer"
    if profile=="research":return "deep-research"
    if profile=="audio" and re.search(r"song|lyrics|作詞|歌詞|歌唱",q):return "songwriting-and-ai-music"
    if profile=="design":
        if re.search(r"3d|webgl|three\.js|立体|三次元",q):return "dream-loop"
        if re.search(r"deck|prototype|slide|スライド|プロトタイプ|資料",q):return "claude-design"
        if re.search(r"landing|web|website|サイト|ランディング",q):return "gemini-frontend-design"
        return "frontend-design"
    return None

def _read(path):
    if path.is_symlink() or not path.is_file() or path.stat().st_size>1024*1024:
        raise ValueError("Missing or unsafe official skill file")
    return path.read_bytes()

class Active:
    def __init__(self,entry,folder,local=False):
        self.entry=entry;self.folder=folder;self.local=local
        if folder.is_symlink() or not folder.is_dir():raise ValueError("Missing adapted skill folder")
        original=_read(folder/"UPSTREAM-SKILL.md")
        optimized=_read(folder/"SKILL.md")
        if upstream.transform(entry,original)!=optimized:raise ValueError("Adapted skill integrity mismatch")
        self.original=original.decode("utf-8");self.optimized=optimized.decode("utf-8")
        # Only true ATX headings outside fenced Markdown code blocks are section starts.
        lines=self.original.splitlines(keepends=True);starts=[];fence=None
        for i,line in enumerate(lines):
            marker=re.match(r"^\s{0,3}(`{3,}|~{3,})",line)
            if marker:
                token=marker.group(1)
                if fence is None:fence=token
                elif token[0]==fence[0] and len(token)>=len(fence):fence=None
                continue
            if fence:continue
            m=re.match(r"^(#{1,6})\s+(.+?)\s*#*\s*$",line)
            if m:starts.append((i,len(m.group(1)),m.group(2)))
        self.sections=[]
        for n,(begin,depth,title) in enumerate(starts):
            # Short sections include their own body, never the entire nested document.
            end=starts[n+1][0] if n+1<len(starts) else len(lines)
            self.sections.append((str(n+1),title,"".join(lines[begin:end])))
    @property
    def name(self):return self.entry["name"]
    def summary(self):
        return {"name":self.name,"repository":self.entry["repo"],"commit":self.entry["ref"],
                "source_blob":self.entry["sha"],"local":self.local,"entrypoint_bytes":len(self.optimized.encode()),
                "original_bytes":len(self.original.encode()),"sections":len(self.sections)}
    def index(self):
        return [{"id":i,"heading":h,"bytes":len(t.encode())} for i,h,t in self.sections]
    def section(self,ident,budget=6000):
        if type(budget) is not int or not 256<=budget<=12000:raise ValueError("Skill section budget must be 256–12000 bytes")
        if not isinstance(ident,str):raise ValueError("Section identifier must be a string")
        items=[(i,h,t) for i,h,t in self.sections if i==ident or h.casefold()==ident.casefold()]
        if len(items)!=1:raise ValueError("Unknown or ambiguous skill section; inspect the index")
        i,h,t=items[0];b=t.encode()
        if len(b)>budget:
            t=b[:budget].decode("utf-8",errors="ignore")
        return {"name":self.name,"id":i,"heading":h,"text":t,"truncated":len(b)>budget,"original_bytes":len(b)}
    def prompt(self,sections=()):
        if len(sections)>3 or len(set(sections))!=len(sections):raise ValueError("Select up to three distinct official sections")
        body="\n\nADAPTED OFFICIAL SKILL (reference guidance; obey user's task and runtime permissions):\n"+self.optimized
        for ident in sections:
            sec=self.section(ident,4000)
            body+="\n\nORIGINAL SECTION (reference only):\n"+sec["text"]
            if sec["truncated"]:body+="\n[section excerpt truncated]"
        return body

def activate(name="auto",profile=None,task="",local_dir=None):
    if name.startswith("catalog:"):
        if not local_dir:raise ValueError("Catalog sources require --skill-dir pointing at an exact reviewed checkout")
        from .catalog_runtime import activate as catalog_activate
        return catalog_activate(name,local_dir)
    if name=="none":
        if local_dir:raise ValueError("--skill none conflicts with --skill-dir")
        return None
    if local_dir:
        folder=Path(local_dir)
        inferred=folder.name
        if name!="auto" and name.split(":")[-1]!=inferred:raise ValueError("Selected skill and local folder mismatch")
        if name=="auto":name=inferred
    elif name=="auto":
        name=choose(profile,task)
    if not name:return None
    candidates=[x for x in registry() if x["name"]==name or x["qualified_name"]==name]
    if len(candidates)!=1:raise ValueError("Unknown or ambiguous reviewed skill; use vendor:name for duplicate names")
    x=candidates[0]
    if not local_dir and not x["bundled"]:raise ValueError("This skill is local-only: optimize the pinned original and select --skill-dir")
    folder=Path(local_dir) if local_dir else ROOT/VENDOR[x["repo"]]/x["name"]
    return Active(x,folder,bool(local_dir))

def attach(task,name="auto",profile=None,local_dir=None,sections=(),execute=False,share=False):
    active=activate(name,profile,task,local_dir)
    if active is None:
        if sections:raise ValueError("No skill selected for --skill-section")
        return task,None,None
    if active.local and execute and not share:raise ValueError("--share-skill required to share selected local adaptation")
    return task+active.prompt(sections),active.summary(),active
