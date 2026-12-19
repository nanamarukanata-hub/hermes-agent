# OMEGA Agent Tools (0.2.0)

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

# PENTARCH agent CLI (0.2.0)

The same package now provides the `omega` command, a dispatcher for locally installed
and independently authenticated agent CLIs. No model weights, proprietary binaries,
subscription limits, or upstream runtime source are modified.

| Host | Command | Inspect mode |
| --- | --- | --- |
| Claude Code | `claude -p` | plan, restricted built-in tools, MCP disabled where host policy permits |
| Codex | `codex exec` | read-only sandbox |
| OpenCode | `opencode run` | built-in plan agent, standalone session |
| Antigravity | `agy -p` | plan mode, requests native sandbox where supported |
| Hermes Agent | `hermes chat --oneshot` | advisory prompt only; explicitly acknowledge native permissions |

## Commands

```bash
# Read-only discovery and routing plan; no agent launch
omega doctor
omega agents
omega run --agent claude --role design "Design a robust JUCE plugin"
omega workflow "Implement and review a JUCE plugin"

# Execute only after reviewing trusted workspace, account costs and host settings
omega run --agent claude --role design --execute --claude-budget 2 "Design a JUCE plugin"
omega council --agents claude codex opencode --execute --allow-cross-provider "Review this repository"
omega workflow --execute --allow-edits --allow-cross-provider --share-results "Fix the failing unit tests"

# Use all five agents for independent advisory responses (no shared outputs)
omega council --agents claude codex opencode antigravity hermes --execute --allow-cross-provider --allow-hermes-native "Evaluate the architecture"
```

Separate the variable-length `--agents` list from the positional task with another
option (as in the examples), use `--`, or use `--task-file path`. Each provider may require its own login, model configuration and
billing. `doctor` checks only PATH availability; it does not validate authentication,
versions, subscriptions or server health. Run in a trusted checkout. Windows native
executables and WSL are supported by design, but .cmd/.bat shims are deliberately
rejected on Windows to avoid implicit shell parsing; this release is tested on Linux.

Workflow defaults: Claude Code designs, Codex implements, OpenCode reviews.
Change the roles with `--designer`, `--builder`, and `--reviewer`. The latter two
must differ. Council gathers independent reviews sequentially and does not automatically
choose a winner. Different CLIs can still use the same underlying model.
Workflow hands off only a bounded excerpt of the preceding response as untrusted
reference text, preserving the original task. It stops on provider failure; no
automatic retry, fallback, push, publishing, or deployment is implemented.

Each agent invocation has a 600-second default timeout (`--timeout` changes it).
Claude Code and Hermes also have a 12-turn limit. Optional `--claude-budget` delegates
an estimated per-stage USD cap to Claude Code; it is not a billing guarantee and no
universal monetary cap is implemented. A stage can issue multiple API requests.
No agent is launched without `--execute`. Multiple agent CLIs require explicit consent
because they may route to different providers. Workflow output forwarding and editing
also require separate explicit flags.

## Trust and data handling

- The CLI uses argument arrays, never a shell or model-generated executable commands.
- Host settings, hooks, plugins, model permissions and provider-side behavior still apply.
  The inspect modes are not an independent OS sandbox. Hermes has no enforced read-only
  adapter here. Some hosts may write session/plan files or start helper processes.
  Review native configuration and use an isolated VM/container for untrusted code.
- Child processes inherit the local environment. Do not run with unrelated secrets in
  environment variables; do not include secrets in prompts (argv may be visible locally).
  Providers may keep their own session history. The tool does not impersonate a user,
  harvest credentials, pool accounts or bypass rate limits.
- Output is JSON to stdout, including agent responses and stderr. Redirect only to
  a private path if needed. Optional `--output-dir` writes a new local report directory
  (private POSIX permissions); native Windows ACLs depend on local policy. Raw outputs
  are not scrubbed for secrets and should not be committed or uploaded.
- Temporary child output is spooled to disk; only the first MiB of each stream is read.
  Truncated stdout is a failure, not forwarded. Timeouts kill the local process group
  on POSIX, but detached processes or remote gateway tasks (and Windows descendants)
  may continue. Review provider sessions before retrying.
- No live provider account calls were made in development; fake-process tests cover
  command argv, routing, consent, error envelopes, timeouts, reports and handoffs.

## Official references (checked 2026-12-19)

- Claude Code: https://code.claude.com/docs/en/cli-reference and https://code.claude.com/docs/en/headless
- Codex: https://developers.openai.com/codex/noninteractive
- OpenCode: https://opencode.ai/docs/cli/commands and https://opencode.ai/docs/agents/
- Antigravity: https://antigravity.google/docs/cli/reference/
- Hermes Agent: https://hermesagent.com/docs/reference/cli-commands

## Rollback

Use the v0.1 commit if you only want Skills tooling, or uninstall the package:
`python -m pip uninstall omega-agent-tools`. OMEGA does not install or alter the five
provider CLIs themselves. Existing Hermes workflows are unaffected.
