# OMEGA Agent Tools (0.1.0)

An independently installable Python toolkit maintained in PROJECT OMEGA for offline
validation, dependency ordering and reproducible exports of Agent Skills-style bundles.
It does not require the Hermes runtime, an LLM account or API credentials.

## Install

From a checkout of this repository: `python -m pip install ./omega/framework`.
Python 3.10+ is required. This is a source install; no PyPI release is claimed.

## Use

```bash
omega-skills audit omega/skills
omega-skills lock omega/skills > reviewed-lock.json
omega-skills verify omega/skills --lock reviewed-lock.json
omega-skills export omega/skills --output omega-bundle-v1
```

Each immediate skill directory contains a UTF-8 `SKILL.md` with YAML front matter.
For optional local dependencies, set `metadata.omega-depends` to a comma-separated
string of skill names. This is an OMEGA extension, not a requirement of other runtimes.

Exports retain accepted resources and produce a SHA-256 lock file. Select a fresh
versioned directory for each export; rollback consists of selecting a previous,
verified bundle. Existing files and agent installation directories are not changed.
Review each exported bundle before importing it into any supported host manually.
Host-specific import, translation, MCP transport and runtime compatibility tests are
not implemented yet.

## Security boundaries

Scripts are never run by this toolkit. They are flagged for manual review.
Hidden entries, symlinks within discovered bundles, some likely embedded credentials,
oversized files and unsupported file extensions are rejected. This is not a malware
scanner, complete secret detector, signature verification or sandbox. Use a static
checkout in a trusted directory; concurrent hostile filesystem changes are out of scope.
Text can still contain unsafe instructions. Review every bundle before installation.

## Test

```bash
cd omega/framework
python -m unittest discover -s tests -v
```

## Contribute

Open an issue describing a reproducible problem or an adapter use case; include
a minimal sanitized fixture and expected behavior. PRs should include tests.
Do not include credentials, private agent memories or third-party code without
permission. Rollback: revert the introducing commit or remove the toolkit directory;
no changes to existing OMEGA or Hermes workflows are required.

License: MIT; existing Hermes upstream copyright and scope remain unchanged.
