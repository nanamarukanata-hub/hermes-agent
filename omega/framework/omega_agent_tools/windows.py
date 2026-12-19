"""Safe Windows npm launcher resolution without executing .cmd/.bat shims."""
from __future__ import annotations
import json
import shutil
import subprocess
from pathlib import Path, PurePosixPath

# Documented package identity and expected executable key. Unknown shims are
# intentionally refused; no parsing or shell interpretation of batch contents.
PACKAGES={
    "codex":("@openai/codex","codex"),
    "claude":("@anthropic-ai/claude-code","claude"),
    "opencode":("@opencode/cli","opencode"),
    "openclaw":("openclaw","openclaw"),
}

def resolve_npm(agent,shim):
    if agent not in PACKAGES:raise ValueError("Unknown Windows npm shim; use a native executable or WSL")
    package,binary=PACKAGES[agent]
    prefix=Path(shim).parent
    root=(prefix/"node_modules"/Path(*package.split("/"))).resolve()
    manifest=root/"package.json"
    if not manifest.is_file() or manifest.stat().st_size>256*1024:
        raise ValueError("Known npm package manifest not found; use native executable or WSL")
    try:data=json.loads(manifest.read_text(encoding="utf-8"))
    except (ValueError,OSError) as exc:raise ValueError("Invalid npm package manifest") from exc
    if not isinstance(data,dict) or data.get("name")!=package:raise ValueError("Unexpected npm package identity")
    bins=data.get("bin")
    target=bins.get(binary) if isinstance(bins,dict) else bins if isinstance(bins,str) else None
    if not isinstance(target,str) or not target or "\\" in target or ":" in target:
        raise ValueError("Unsafe npm bin target")
    relative=PurePosixPath(target)
    if relative.is_absolute() or ".." in relative.parts:raise ValueError("Unsafe npm bin target")
    exe=(root.joinpath(*relative.parts)).resolve()
    if root not in exe.parents or not exe.is_file():raise ValueError("npm bin target missing or outside package")
    if exe.suffix.lower()==".exe":return [str(exe)]
    if exe.suffix.lower() not in (".js",".mjs",".cjs"):raise ValueError("Unsupported npm bin type")
    found=shutil.which("node.exe")
    node=Path(found) if found else prefix/"node.exe"
    if not node.is_file() or node.suffix.lower()!=".exe":raise ValueError("node.exe required for npm launcher")
    return [str(node.absolute()),str(exe)]

def check_command_size(argv,limit=32767):
    """Windows CreateProcess uses a UTF-16 command line, including quoting."""
    if len(subprocess.list2cmdline(argv).encode("utf-16-le"))//2+1>limit:
        raise ValueError("Windows command line too long after quoting; shorten the prompt")
