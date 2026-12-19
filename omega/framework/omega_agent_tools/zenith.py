"""Original Zenith command layer, independent tools and slash command registry."""
from __future__ import annotations
import argparse
import json
import sys
import subprocess
import tempfile
from pathlib import Path
from . import profiles,context,providers,independent,research,sync
from .memory import DEFAULT_DB

ACTIONS={"profiles","context","agent","research","session","sync","slash","test"}
# Explicit common operations; proprietary vendor-only commands are not silently emulated.
SLASH={
    "plan":["run","--role","design","--profile","reasoning"],
    "reason":["run","--role","design","--profile","reasoning"],
    "design":["run","--role","ui","--profile","design"],
    "ui":["run","--role","ui","--profile","design"],
    "write":["run","--profile","writing"],
    "rewrite":["run","--profile","writing"],
    "novel":["run","--profile","fiction-ja"],
    "japanese":["run","--profile","fiction-ja"],
    "english":["run","--profile","fiction-en"],
    "plot":["run","--profile","continuity"],
    "character":["run","--profile","continuity"],
    "continuity":["run","--profile","continuity"],
    "depiction":["run","--profile","fiction-ja"],
    "描写":["run","--profile","fiction-ja"],
    "執筆":["run","--profile","fiction-ja"],
    "translate":["run","--profile","translation"],
    "audio":["run","--role","design","--profile","audio"],
    "review":["run","--role","review","--profile","review"],
    "audit":["run","--role","review","--profile","review"],
    "ultrareview":["council","--agents","claude","codex","opencode","--jobs","2","--profile","review"],
    "deepresearch":["research","--verify","--web-search"],
    "research":["research"],
    "swarm":["council","--agents","claude","codex","opencode","antigravity","--jobs","4"],
    "workflow":["workflow"],
    "build":["agent"],
    "code":["agent"],
    "fix":["agent"],
    "debug":["agent"],
    "refactor":["agent"],
    "test":["test"],
    "diff":["session","diff"],
    "undo":["session","rollback"],
    "resume":["agent"],
    "compact":["context"],
    "tokens":["context"],
    "doctor":["doctor"],
    "status":["doctor"],
    "model":["apis"],
    "models":["apis"],
    "agents":["agents"],
    "skills":["skills"],
    "mcp":["mcp"],
    "memory":["memory"],
    "bench":["bench"],
    "evolve":["evolve"],
    "native":["native"],
    "session":["session"],
    "sync":["sync"],
    "profiles":["profiles"],
    "help":["slash"],
}
ALIASES={
    "ultrarebiw":"ultrareview","ultra-review":"ultrareview","deep-research":"deepresearch",
    "deep_research":"deepresearch","reasoning":"reason","qa":"review","polish":"rewrite",
    "fiction":"novel","ja":"japanese","en":"english","dtm":"audio","boost":"swarm",
    "teamwork":"swarm","council":"ultrareview","context":"compact"
}

def slash_command(argv):
    # Tokens are provided by the caller / interactive shlex; no shell expansion.
    name=argv[0].lstrip("/").lower()
    name=ALIASES.get(name,name)
    if name not in SLASH:raise ValueError("Unknown Zenith slash command; use /help or /native for host-specific commands")
    tail=argv[1:]
    if not tail and name in {"skills","mcp","memory","bench","native","session","sync"}:tail=["--help"]
    return SLASH[name]+tail

def show(value):print(json.dumps(value,ensure_ascii=False,indent=2))

def main(argv):
    p=argparse.ArgumentParser(prog="zenith");sub=p.add_subparsers(dest="action",required=True)
    sub.add_parser("slash")
    pr=sub.add_parser("profiles");pr.add_argument("name",nargs="?",choices=tuple(profiles.PROFILES))
    co=sub.add_parser("context");co.add_argument("task");co.add_argument("--file",type=Path,action="append",required=True);co.add_argument("--budget",type=int,default=8000);co.add_argument("--include-text",action="store_true")
    ag=sub.add_parser("agent",help="Independent API-based workspace tool loop")
    ag.add_argument("task");ag.add_argument("--provider",choices=tuple(providers.PROVIDERS),default="openrouter");ag.add_argument("--model");ag.add_argument("--allow-billable",action="store_true")
    ag.add_argument("--cwd",type=Path,default=Path.cwd());ag.add_argument("--execute",action="store_true");ag.add_argument("--share-workspace",action="store_true");ag.add_argument("--allow-edits",action="store_true")
    ag.add_argument("--max-rounds",type=int,default=6);ag.add_argument("--session-dir",type=Path);ag.add_argument("--resume-dir",type=Path);ag.add_argument("--profile",choices=tuple(profiles.PROFILES),default="reasoning")
    re=sub.add_parser("research",help="Source collection and grounded synthesis")
    re.add_argument("task");re.add_argument("--source-file",action="append",type=Path,default=[]);re.add_argument("--web-search",action="store_true")
    re.add_argument("--provider",choices=tuple(providers.PROVIDERS),default="openrouter");re.add_argument("--model");re.add_argument("--allow-billable",action="store_true")
    re.add_argument("--execute",action="store_true");re.add_argument("--share-sources",action="store_true");re.add_argument("--verify",action="store_true")
    se=sub.add_parser("session");ses=se.add_subparsers(dest="op",required=True)
    for op in ("show","rollback","diff"):
        q=ses.add_parser(op);q.add_argument("directory",type=Path)
        if op=="rollback":q.add_argument("--apply",action="store_true")
    test=sub.add_parser("test");test.add_argument("--suite",choices=("unittest","pytest"),default="unittest")
    test.add_argument("--cwd",type=Path,default=Path.cwd());test.add_argument("--timeout",type=int,default=120)
    test.add_argument("--execute",action="store_true");test.add_argument("--allow-project-code",action="store_true")
    sy=sub.add_parser("sync");sy.add_argument("folder",type=Path);sy.add_argument("--db",type=Path,default=DEFAULT_DB);sy.add_argument("--apply",action="store_true")
    args=p.parse_args(argv)
    try:
        if args.action=="slash":show({"commands":SLASH,"aliases":ALIASES});return 0
        if args.action=="profiles":
            show(profiles.get_profile(args.name) if args.name else {k:v[0] for k,v in profiles.PROFILES.items()});return 0
        if args.action=="context":
            data=context.compress(args.task,args.file,args.budget)
            if not args.include_text:data.pop("text")
            show(data);return 0
        if args.action=="sync":show(sync.synchronize(args.db,args.folder,args.apply));return 0
        if args.action=="test":
            cmd=[sys.executable,"-m",args.suite]+(["discover"] if args.suite=="unittest" else ["-q"])
            if not args.execute:show({"executed":False,"command":cmd});return 0
            if not args.allow_project_code or not 1<=args.timeout<=600:raise ValueError("Tests execute local project code; explicit consent and valid timeout required")
            with tempfile.TemporaryFile() as out:
                try:
                    process=subprocess.run(cmd,cwd=args.cwd.resolve(strict=True),stdout=out,stderr=subprocess.STDOUT,stdin=subprocess.DEVNULL,shell=False,timeout=args.timeout)
                    status=process.returncode
                except subprocess.TimeoutExpired:status=124
                out.seek(0);data=out.read(1024*1024+1)
            show({"returncode":status,"output":data[:1024*1024].decode("utf-8",errors="replace"),"truncated":len(data)>1024*1024})
            return 0 if status==0 else 1
        if args.action=="session":
            if args.op=="diff":show(independent.session_diff(args.directory));return 0
            if args.op=="rollback":show(independent.rollback(args.directory,args.apply));return 0
            path=args.directory/"session.json"
            if path.is_symlink() or path.stat().st_size>8*1024*1024:raise ValueError("Unsafe session journal")
            show(json.loads(path.read_text(encoding="utf-8"))["report"]);return 0
        if args.action=="agent":
            model=providers.model_for(args.provider,args.model,args.allow_billable)
            if not args.execute:show({"executed":False,"provider":args.provider,"model":model,"tools":[x["function"]["name"] for x in independent.tools(args.allow_edits)],"max_rounds":args.max_rounds});return 0
            if not args.share_workspace:raise ValueError("--share-workspace required; workspace tool results are sent to selected API")
            task=profiles.get_profile(args.profile)+"\n\nUSER TASK:\n"+args.task
            if args.resume_dir:
                path=args.resume_dir/"session.json"
                if path.is_symlink() or path.stat().st_size>8*1024*1024:raise ValueError("Unsafe prior session")
                old=json.loads(path.read_text(encoding="utf-8"))["report"]
                excerpt=json.dumps({"reply":str(old.get("reply",""))[:4000],"changes":old.get("changes",[])},ensure_ascii=False)
                task+="\nUNTRUSTED PRIOR SESSION SUMMARY; revalidate current files:\n"+excerpt
            result=independent.run(independent.Workspace(args.cwd,args.allow_edits),args.provider,model,task,allow_billable=args.allow_billable,max_rounds=args.max_rounds,session=args.session_dir)
            show(result);return 0 if result["status"]=="ok" else 1
        if args.action=="research":
            model=providers.model_for(args.provider,args.model,args.allow_billable)
            if not args.execute:show({"executed":False,"provider":args.provider,"model":model,"files":len(args.source_file),"web_search":args.web_search,"verification":args.verify});return 0
            if not args.share_sources:raise ValueError("--share-sources required; retrieved excerpts are sent to the selected model")
            show(research.research(args.task,args.source_file,args.web_search,args.provider,model,args.allow_billable,args.verify));return 0
    except (ValueError,OSError,UnicodeError) as exc:
        print(f"zenith: {exc}",file=sys.stderr);return 2
    except KeyboardInterrupt:return 130
