# Zenith terminal design: Observatory

## Scope and design review

Users need to distinguish installed agents, API setup and execution permission
before invoking a model. Native provider UIs remain native. Zenith adds a
dependency-free dashboard and command palette rather than copying any vendor UI.
The previous console provided only a flat command list and prompt, with no
readiness view and no slash command discovery.

Design sources consulted: CLI Creator (composable JSON, help and exit codes),
Frontend Design (intentional hierarchy and restraint), Design Critique
(accessibility and discoverability), and the bundled Hermes Claude Design,
Anthropic Frontend Design and Gemini Frontend Design adaptations.

Palette intent: cyan #22D3EE for Zenith identity, green #34D399 for detected
availability, amber #FBBF24 for missing setup, muted slate #64748B for separators,
and user terminal foreground/background for content. Portable basic ANSI
colors are mapped by the terminal theme, so actual hex contrast is not guaranteed.
Use the terminal's monospaced font; no font embedding or images. Status is textual,
never color-only. No animations, fullscreen control codes or extra runtime deps.

    ZENITH AGENT  v0.9.0
    ----------------------------------------------------------------
    Preview by default
    Native agents / PATH             actual found or missing
    API setup / local config         key presence, not validated auth
    Commands                        Create / Investigate / Operate
    ----------------------------------------------------------------
    Auth / connectivity not tested.

The first draft would have used multiple panels and ASCII graphs. That would
waste terminal columns and imply telemetry that is not measured. The final
layout is one column, sized to available width, with semantic groups, concise
confirmation of preview mode and no false live metrics.

## Operator flow

- `zenith dashboard` shows local readiness, no network or model execution.
- `zenith dashboard --json` emits machine-readable status.
- `zenith console` opens a keyboard-driven REPL. `:status` refreshes,
  `:commands review` discovers slash commands, `:help` documents controls,
  `:quit` exits. Same orchestration and consent rules apply.
- `--plain` or NO_COLOR disables decoration, and redirected output has no ANSI.
- Existing CLI commands retain JSON outputs and exit codes.

## Verification and limits

Test 24/40/80/120-column layouts, text statuses, JSON output, NO_COLOR, Unicode
cell width, command discovery and nested-console prevention. Verify the
noninteractive shell commands from a different working directory. No actual
provider login or remote model response is implied by local PATH/key detection.
No full-screen TUI, mouse handling, or native vendor UI cloning is claimed.
