"""Pinned upstream directory inventory (unreviewed entries are not installed)."""
REPOSITORY="openclaw/openclaw"
REVISION="780a73a176d218c1420311693e9e8f4def8c571a"
DIRECTORIES=["1password","apple-notes","apple-reminders","bear-notes","blogwatcher","blucli","camsnap","clawhub","coding-agent","control-ui","create-blobster","create-template","creative-project","diagram-maker","eightctl","gemini","gh-issues","gifgrep","github","gog","goplaces","healthcheck","himalaya","mcporter","meme-maker","model-usage","nano-pdf","node-connect","node-inspect-debugger","notion","obsidian","openai-whisper-api","openai-whisper","openhue","oracle","ordercli","peekaboo","python-debugpy","sag","sherpa-onnx-tts","skill-creator","songsee","sonoscli","spike","spotify-player","summarize","things-mac","tmux","trello","visualize","weather","xurl"]

def inventory():
    from .active_skills import registry
    verified={row["name"]:row for row in registry() if row["repo"]==REPOSITORY}
    return {"repository":REPOSITORY,"revision":REVISION,"skills":[{"name":name,"status":"bundled" if verified.get(name,{}).get("bundled") else "pinned-local-adaptation" if name in verified else "directory-only; source not yet adapted"} for name in DIRECTORIES]}
