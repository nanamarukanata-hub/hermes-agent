"""Offline, read-only review of skill trees; no third-party code execution."""
from __future__ import annotations
import hashlib
import os
from pathlib import Path
from .core import _parse, _read_files, _valid_name, SkillError

CATALOGS = {
    "openclaw": "https://github.com/openclaw/openclaw/tree/main/skills",
    "gemini": "https://github.com/google-gemini/demolab",
    "claude": "https://github.com/anthropics/skills",
    "codex": "https://github.com/openai/skills",
    "opencode": "https://opencode.ai/docs/skills/",
    "antigravity": "https://antigravity.google/docs/skills/",
    "hermes": "https://hermesagent.com/docs/user-guide/features/skills",
}

def audit(roots):
    rows=[]
    for root in map(Path,roots):
        if not root.is_dir() or root.is_symlink():
            raise ValueError(f"Not a real skill root: {root}")
        for parent,dirs,files in os.walk(root,followlinks=False):
            dirs[:]=sorted(d for d in dirs if d not in {".git","node_modules","__pycache__"} and not (Path(parent)/d).is_symlink())
            if "SKILL.md" not in files: continue
            if len(rows)>=2000: raise ValueError("Skill discovery limit exceeded")
            folder=Path(parent);row={"path":str(folder),"status":"review-required","findings":[]}
            dirs[:]=[] # skill resource directories are not separate skills
            try:
                bundle,warnings=_read_files(folder)
                meta=_parse(bundle["SKILL.md"]);name=meta.get("name")
                row.update(name=name if isinstance(name,str) else None,files=len(bundle))
                if not _valid_name(name) or folder.name!=name: row["findings"].append("Normalize name to portable directory convention")
                desc=meta.get("description")
                if not isinstance(desc,str) or not desc.strip() or len(desc)>1024: row["findings"].append("Improve description and invocation criteria")
                if not any(x.upper().startswith(("LICENSE","COPYING")) for x in bundle): row["findings"].append("Verify per-skill and upstream license")
                row["findings"].extend(warnings)
                digest=hashlib.sha256()
                for rel,data in bundle.items():
                    digest.update(rel.encode()+b"\0"+hashlib.sha256(data).digest())
                row["sha256"]=digest.hexdigest()
                row["findings"].append("Review source provenance, permissions, expected outputs and task-based tests")
            except (SkillError,OSError,KeyError) as e:
                row["status"]="blocked";row["findings"].append(str(e))
            rows.append(row)
    byname={};byhash={}
    for row in rows:
        if row.get("sha256"):
            byhash.setdefault(row["sha256"],[]).append(row["path"])
        if row.get("name"):
            byname.setdefault(row["name"],[]).append(row)
    conflicts={name:[r["path"] for r in group] for name,group in byname.items() if len(group)>1 and len({r.get("sha256") for r in group})>1}
    duplicates=[paths for paths in byhash.values() if len(paths)>1]
    return {"skills":rows,"name_conflicts":conflicts,"exact_duplicates":duplicates,
            "policy":"Never auto-select or auto-install competing versions; use task-based evidence and license review."}


def improvement_plan(roots,output):
    """Write one review proposal per skill without rewriting upstream content."""
    report=audit(roots)
    dest=Path(output);dest.mkdir(mode=0o700)
    import json
    for i,row in enumerate(report["skills"],1):
        checklist={
            "source_path":row["path"],"source_digest":row.get("sha256"),
            "status":row["status"],"findings":row["findings"],
            "proposed_changes":[
                "State when the skill should and should not be activated.",
                "Specify inputs, outputs, explicit permissions and failure handling.",
                "Move optional detail to references and keep the main instructions concise.",
                "Add at least one representative success case and one failure case with expected evidence.",
                "Compare same-name variants on identical cases; select only after provenance and license review."
            ] if row["status"]!="blocked" else ["Resolve blocked files and inspect manually before any change."],
            "acceptance":["No unreviewed script executed","License preserved","Original digest recorded",
                          "Regression tests pass","Human approval before replacing an installed skill"],
        }
        (dest/f"review-{i:04d}.json").write_text(json.dumps(checklist,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    (dest/"index.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    return {"proposals":len(report["skills"]),"directory":str(dest),"source_files_modified":0,
            "automatic_installation":False}
