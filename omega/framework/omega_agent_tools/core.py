"""Validate untrusted bundles without executing their contents."""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import tempfile
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

import yaml

NAME = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*\Z")
MAX_FILE = 1024 * 1024
MAX_TOTAL = 16 * MAX_FILE
MAX_FILES = 1000
ALLOWED = {".md", ".txt", ".json", ".yaml", ".yml", ".csv", ".toml",
           ".py", ".sh", ".js", ".ts", ".ps1", ".rst", ".xml"}
EXECUTABLE = {".py", ".sh", ".js", ".ts", ".ps1"}
SECRET = re.compile(rb"-----BEGIN (?:[A-Z ]+ )?PRIVATE KEY-----|\b(?:ghp_|github_pat_|sk-ant-)[A-Za-z0-9_-]{16,}")


class SkillError(ValueError):
    """Invalid, unsafe, or inconsistent skill bundle."""


@dataclass(frozen=True)
class Skill:
    name: str
    description: str
    dependencies: tuple[str, ...]
    files: dict[str, bytes]
    warnings: tuple[str, ...]


def _valid_name(name: object) -> bool:
    return isinstance(name, str) and len(name) <= 64 and bool(NAME.fullmatch(name))


def _read_files(folder: Path) -> tuple[dict[str, bytes], tuple[str, ...]]:
    files, warnings = {}, []
    total = 0
    for directory, dirs, names in os.walk(folder, followlinks=False):
        for entry in sorted(dirs + names):
            path = Path(directory) / entry
            rel = path.relative_to(folder).as_posix()
            if path.is_symlink() or entry.startswith("."):
                raise SkillError(f"Hidden or symbolic-link entry rejected: {rel}")
            if path.is_dir():
                continue
            if not path.is_file() or path.suffix.lower() not in ALLOWED:
                raise SkillError(f"Unsupported resource: {rel}")
            if path.stat().st_size > MAX_FILE or len(files) >= MAX_FILES:
                raise SkillError(f"Bundle limit exceeded: {rel}")
            data = path.read_bytes()
            total += len(data)
            if len(data) > MAX_FILE or total > MAX_TOTAL:
                raise SkillError("Bundle byte limit exceeded")
            if SECRET.search(data):
                raise SkillError(f"Possible embedded credential in {rel}; content withheld")
            if path.suffix.lower() in EXECUTABLE:
                warnings.append(f"Script requires manual review: {rel}")
            files[rel] = data
    return dict(sorted(files.items())), tuple(sorted(warnings))


class _FrontMatterLoader(yaml.SafeLoader):
    """Disallow alias expansion and duplicate or non-string mapping keys."""


def _mapping(loader, node):
    result = {}
    for key_node, value_node in node.value:
        key = loader.construct_object(key_node)
        if not isinstance(key, str) or key in result:
            raise SkillError("Duplicate or invalid YAML mapping key")
        result[key] = loader.construct_object(value_node)
    return result


_FrontMatterLoader.add_constructor("tag:yaml.org,2002:map", _mapping)


def _parse(data: bytes) -> dict:
    try:
        lines = data.decode("utf-8").splitlines()
        if not lines or lines[0] != "---":
            raise SkillError("SKILL.md must begin with YAML front matter")
        end = lines.index("---", 1)
        raw = "\n".join(lines[1:end])
        if len(raw) > 32768:
            raise SkillError("Front matter exceeds 32 KiB")
        for token in yaml.scan(raw):
            if isinstance(token, (yaml.tokens.AliasToken, yaml.tokens.AnchorToken)):
                raise SkillError("YAML aliases and anchors are not permitted")
        value = yaml.load(raw, Loader=_FrontMatterLoader)
        if not isinstance(value, dict):
            raise SkillError("Front matter must be a mapping")
        return value
    except (UnicodeError, yaml.YAMLError, ValueError, RecursionError) as exc:
        if isinstance(exc, SkillError):
            raise
        raise SkillError("Malformed SKILL.md front matter") from exc


def inspect(root: str | Path) -> dict[str, Skill]:
    """Read immediate skill folders. A skill's directory must match its name."""
    root = Path(root)
    if root.is_symlink() or not root.is_dir():
        raise SkillError("Skill root must be a real directory")
    skills = {}
    for folder in sorted(root.iterdir()):
        if folder.is_symlink():
            raise SkillError(f"Symbolic-link entry rejected: {folder.name}")
        if folder.name.startswith(".") or not folder.is_dir():
            continue
        if not (folder / "SKILL.md").exists():
            continue
        files, warnings = _read_files(folder)
        meta = _parse(files["SKILL.md"])
        name, description = meta.get("name"), meta.get("description")
        if not _valid_name(name) or name != folder.name:
            raise SkillError(f"Invalid name or directory mismatch: {folder.name}")
        if not isinstance(description, str) or not description.strip() or len(description) > 1024:
            raise SkillError(f"Invalid description: {name}")
        custom = meta.get("metadata", {})
        if not isinstance(custom, dict):
            raise SkillError(f"Invalid metadata: {name}")
        raw = custom.get("omega-depends", "")
        if not isinstance(raw, str):
            raise SkillError("metadata.omega-depends must be a comma-separated string")
        deps = tuple(x.strip() for x in raw.split(",") if x.strip())
        if any(not _valid_name(x) for x in deps) or len(deps) != len(set(deps)):
            raise SkillError(f"Invalid dependencies: {name}")
        skills[name] = Skill(name, description, deps, files, warnings)
    if not skills:
        raise SkillError("No skill directories found")
    return skills


def resolve(skills: dict[str, Skill]) -> list[str]:
    """Return deterministic dependency-first order; reject cycles or missing names."""
    result, visiting, done = [], set(), set()

    def visit(name: str):
        if name in visiting:
            raise SkillError(f"Dependency cycle at {name}")
        if name in done:
            return
        if name not in skills:
            raise SkillError(f"Missing dependency: {name}")
        visiting.add(name)
        for dep in sorted(skills[name].dependencies):
            visit(dep)
        visiting.remove(name)
        done.add(name)
        result.append(name)

    try:
        for name in sorted(skills):
            visit(name)
    except RecursionError as exc:
        raise SkillError("Dependency nesting too deep") from exc
    return result


def snapshot(skills: dict[str, Skill]) -> dict:
    """Hash every accepted resource; hashes are integrity checks, not signatures."""
    return {"schema": 1, "order": resolve(skills), "skills": {
        name: {"dependencies": list(skill.dependencies), "files": {
            rel: hashlib.sha256(content).hexdigest() for rel, content in skill.files.items()
        }} for name, skill in sorted(skills.items())
    }}


def verify(skills: dict[str, Skill], lock: dict) -> bool:
    return snapshot(skills) == lock


def export(skills: dict[str, Skill], destination: str | Path) -> None:
    """Write to a new directory only, with no execution or live installation."""
    lock = snapshot(skills)
    dest = Path(destination)
    if dest.exists() or dest.is_symlink():
        raise SkillError("Destination already exists; choose a new versioned directory")
    if not dest.parent.is_dir():
        raise SkillError("Destination parent must exist")
    staged = Path(tempfile.mkdtemp(prefix=".omega-stage-", dir=dest.parent))
    try:
        for name in lock["order"]:
            if not _valid_name(name):
                raise SkillError("Invalid export skill name")
            for rel, data in skills[name].files.items():
                pure = PurePosixPath(rel)
                if (pure.is_absolute() or not pure.parts or "\\" in rel or
                        any(part in {".", ".."} or ":" in part for part in pure.parts)):
                    raise SkillError("Invalid export resource path")
                target = staged / name / rel
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(data)
        (staged / "omega.lock.json").write_text(json.dumps(lock, indent=2) + "\n", encoding="utf-8")
        # Exclusive creation prevents clobbering even if destination appeared during staging.
        dest.mkdir()
        try:
            for child in staged.iterdir():
                child.rename(dest / child.name)
        except Exception:
            shutil.rmtree(dest)
            raise
    finally:
        shutil.rmtree(staged, ignore_errors=True)
