"""Evidence-gated, versioned route policy; no autonomous source modification."""
from __future__ import annotations
import json
from pathlib import Path
from .memory import Memory

def promote(db,role,current,output,valid_agents):
    with Memory(db) as memory:rows=memory.rank("omega-advisory-v1",role,3)
    base=next((r for r in rows if r["target"]==current),None)
    best=next((r for r in rows if r["target"] in valid_agents and r["target"]!=current),None)
    if not base or not best:raise ValueError("Need three completed smoke suites each for default and candidate")
    quality=best["mean_score"]-base["mean_score"]
    if not (quality>=0.05 or (quality>=0 and best["mean_latency_ms"]<0.8*base["mean_latency_ms"])):
        raise ValueError("Candidate does not meet quality or latency improvement gate")
    data={"schema":1,"roles":{role:best["target"]},"evidence":{"baseline":base,"candidate":best,"suite":"omega-advisory-v1"}}
    with Path(output).open("x",encoding="utf-8") as f:json.dump(data,f,indent=2);f.write("\n")
    return data

def load(path,role,valid_agents,default):
    path=Path(path)
    if path.stat().st_size>64000:raise ValueError("Policy too large")
    data=json.loads(path.read_text(encoding="utf-8"))
    if data.get("schema")!=1 or not isinstance(data.get("roles"),dict):raise ValueError("Invalid policy")
    result=data["roles"].get(role,default)
    if result not in valid_agents:raise ValueError("Unknown agent in policy")
    return result
