"""CLI with machine-readable reports and explicit nonzero failure codes."""
import argparse
import json
import sys
from pathlib import Path

from .core import SkillError, export, inspect, resolve, snapshot, verify


def main(argv=None):
    parser = argparse.ArgumentParser(prog="omega-skills")
    parser.add_argument("command", choices=["audit", "lock", "verify", "export"])
    parser.add_argument("root", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--lock", type=Path)
    args = parser.parse_args(argv)
    try:
        skills = inspect(args.root)
        order = resolve(skills)
        if args.command == "audit":
            print(json.dumps({"order": order, "warnings": {
                name: list(skills[name].warnings) for name in order
            }}, indent=2))
        elif args.command == "lock":
            print(json.dumps(snapshot(skills), indent=2))
        elif args.command == "verify":
            if not args.lock:
                raise SkillError("--lock is required")
            if not verify(skills, json.loads(args.lock.read_text(encoding="utf-8"))):
                raise SkillError("Snapshot does not match")
            print("Snapshot matches")
        else:
            if not args.output:
                raise SkillError("--output is required")
            export(skills, args.output)
            print(f"Exported {len(skills)} skill(s) without executing them")
        return 0
    except (SkillError, OSError, json.JSONDecodeError) as exc:
        print(f"omega-skills: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
