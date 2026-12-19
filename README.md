# ZENITH Agent

**A cross-platform multi-agent CLI and Skills framework for PROJECT OMEGA.**

ZENITH Agent helps you work with locally installed AI agents, inspect and
adapt Skills, organize tasks, and independently verify results from a single
terminal interface. Execution is explicit; preview and offline inspection are
available without model credentials.

## Quick start

Requires Python 3.10 or newer. Install from source:

```sh
git clone https://github.com/nanamarukanata-hub/zenith-agent.git
cd zenith-agent
python -m pip install "./omega/framework[mcp]"
zenith --version
zenith tui
```

## Command center

| Command | Purpose |
| --- | --- |
| `zenith tui` | Full-screen keyboard-driven command navigator |
| `zenith dashboard` | Local agent and API configuration status |
| `zenith console` | Interactive command palette |
| `zenith compat commands --summary` | Curated command interoperability inventory |
| `zenith /ultrareview "Review the repository"` | Preview an independent review |
| `zenith /deepresearch "Research the topic"` | Preview a research workflow |

The v0.10.0 toolkit contains six native-agent adapters and an inventory of
380 curated command entries. Similar local operations are not guaranteed
to match every native feature or command option.

## Documentation

- [Installation and CLI reference](omega/framework/README.md)
- [Terminal design](omega/framework/TERMINAL-DESIGN.md)
- [Cross-platform CI](omega/framework/CI.md) — Windows, Linux and macOS; x64 and ARM64
- [Live CI results](https://github.com/nanamarukanata-hub/zenith-agent/actions/workflows/zenith-ci.yml)
- [Verification record](omega/framework/VERIFICATION.md)
- [Changelog](omega/framework/CHANGELOG.md)

## License

See [LICENSE](LICENSE) and the [framework license](omega/framework/LICENSE).
Existing copyright notices and upstream licenses are retained in the source tree.
