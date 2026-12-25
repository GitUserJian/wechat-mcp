# wechat-mcp Plugin

One-command plugin bundle for Claude Code and Antigravity.

## Install

- **Claude Code (in-session)**:
  ```text
  /plugin marketplace add Popcornnnnnnnn/wechat-mcp
  /plugin install wechat-mcp@wechat-mcp
  ```
- **Claude Code (CLI)**:
  ```bash
  claude plugin install wechat-mcp --marketplace Popcornnnnnnnn/wechat-mcp
  ```
- **Antigravity (from a local clone)**:
  ```bash
  agy plugin install ./plugins/wechat-mcp
  ```

## What This Plugin Installs

- **MCP server (`wechat`)**: Runs `uvx --from popcornnn-wechat-mcp wechat-mcp mcp --transport stdio --core-only` (38 local-first WeChat 4.x core tools).
- **Agent skills**:
  - `wechat-mcp-setup`: Read-only environment probe and interactive onboarding guide.
  - `wechat-mcp`: Daily workflows for search, timelines, dossiers, Favorites, Moments, exports, and privacy redaction.

## Prerequisites

- **macOS Full Disk Access**: Grant Full Disk Access to your terminal or IDE in **System Settings > Privacy & Security** so `wechat-mcp` can read local WeChat storage.
- **`uv` / `uvx`**: Required to launch `popcornnn-wechat-mcp` on demand via `uvx`.
- **SQLCipher 4 keys**: Run `wechat-mcp doctor` or follow the `wechat-mcp-setup` skill to bootstrap local keys.

## Documentation

See the [main README](https://github.com/Popcornnnnnnnn/wechat-mcp#readme) for full capabilities, platform support, privacy controls, and CLI reference.
