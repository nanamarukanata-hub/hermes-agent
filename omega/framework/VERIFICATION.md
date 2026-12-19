# Zenith Agent 0.9.0 — verification (2026-12-19)

## Baseline and scope

Recovered the prior local 0.8.0 source snapshot. GitHub main had no
`omega/framework` directory. This is the first publication of that recovered
framework; historical tools and bundled skill licenses/provenance are retained.
Existing Hermes root files and workflows are not modified.

## Offline results

- Baseline: 113 tests, passed.
- Revised: 122 tests, passed (Python 3.12, Linux).
- New regression tests: responsive dashboard, ANSI opt-out, JSON and slash
  routing, console input, cache mutation/invalidation, pinned resource locks,
  all bundled source sections, multibyte context, latest tool-batch IDs and
  fair serialized budget.
- Wheel built from source with setuptools; isolated venv smoke checks from
  /tmp: version, JSON doctor, dashboard, /ultrarebiw preview, installed catalogs.
- PATH detection is not authentication. No native providers or paid APIs called.
- No model quality or actual model token savings measured.

## Local performance (same machine/interpreter, offline)

Median wall clock in milliseconds across 12 fresh subprocesses per version.
Includes interpreter startup. Not a user-device benchmark.

| Case | 0.8.0 | 0.9.0 | reduction |
|---|---:|---:|---:|
| --version | 101.10 | 49.48 | 51.1% |
| doctor | 82.51 | 52.01 | 37.0% |
| skills inventory --summary | 92.82 | 90.63 | 2.4% |
| 150 paired catalog lookup/resource-lock checks, one process | 678.64 | 21.73 | 96.8% |

The last row is a single repeated-workload measurement (about 31.2x faster),
not a cold-start result. Cache validates catalog path/mtime/size and returns
copies; it is not a security boundary against intentionally modified metadata.

## Limits and next checks

Source inventory and hashes do not establish complete vendor feature parity,
redistribution rights for local-only entries, or execution safety. Native
provider authentication and actual tool behavior, free-tier quota, model
quality and billed token savings remain blocked by unavailable credentials
or runtime. Full-screen TUI, Windows-native runtime verification and visual
contrast in specific user terminal themes were not tested. Upstream MCP
dependencies may emit a nonfatal pydantic-settings forward reference warning.

Rollback: uninstall the package or revert this Zenith commit; Hermes source
and workflows remain unchanged. Do not delete local private session journals.
