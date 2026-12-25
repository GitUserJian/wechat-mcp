<!-- mcp-name: io.github.Popcornnnnnnnn/wechat-mcp -->
# wechat-mcp

[![License: GPL-3.0](https://img.shields.io/badge/License-GPL--3.0-blue.svg)](https://www.gnu.org/licenses/gpl-3.0)
[![Python: >=3.10](https://img.shields.io/badge/python-3.10%2B-blue)](https://www.python.org/)
[![Platform: macOS | Windows Phase 1](https://img.shields.io/badge/platform-macOS%20%7C%20Windows%20Phase%201-lightgrey)](#platform-and-version-matrix)
[![FastMCP: 48/38 Tools](https://img.shields.io/badge/FastMCP-48%20%2F%2038%20Tools-success)](docs/TOOLS.md)
[![LINUX DO](https://img.shields.io/badge/Community-LINUX%20DO-1c1c1e)](https://linux.do/)

**English** | [简体中文](README_CN.md)

Local-first WeChat 4.x MCP server, pure-Python SQLCipher 4 decryptor, hybrid search engine, REST API (`:8300`), and guarded send bridge (`GPL-3.0-or-later`). Full support targets macOS (WeChat 4.0, 4.1, and 4.2); Windows Phase 1 covers BYOK decryption, queries, MCP, REST, `demo`, and iLink outbound.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/architecture-en-dark.svg">
  <img alt="wechat-mcp architecture" src="docs/assets/architecture-en-light.svg">
</picture>

## Setup with your AI agent

Paste this prompt into Claude Code, Codex, Cursor, or Antigravity to inspect your Mac read-only and pick your install path interactively:

```text
Follow https://raw.githubusercontent.com/Popcornnnnnnnn/wechat-mcp/main/skills/wechat-mcp-setup/SKILL.md to inspect my Mac read-only and guide me step by step through setting up wechat-mcp with clear plain-language choices before making any changes.
```

Install the bundled agent skills (`wechat-mcp-setup` and `wechat-mcp`) with `npx skills add Popcornnnnnnnn/wechat-mcp`, or install the full plugin (MCP server + skills):
- Claude Code: `claude plugin install wechat-mcp --marketplace Popcornnnnnnnn/wechat-mcp`
- Antigravity (local clone): `agy plugin install ./plugins/wechat-mcp`

## What is supported

### Live-verified capabilities

| Area | Supported today | Requirements and limits |
| --- | --- | --- |
| **Chats, contacts, Moments, Favorites** | Multi-shard chats, contacts, group members, Favorites (`favorite.db`), Moments (`sns.db` + ISAAC-64 cache export), cross-session `timeline`, pre-meeting `dossier`, `open-loops` | Needs Full Disk Access on macOS and SQLCipher 4 keys in `keys.json` |
| **Anti-recall** | Dual-signal archival (`wechat-mcp recall`, `wechat_core_recalls`, `/api/recalls`) plus automatic in-place restoration at the original chronological position in message reads, context, timeline, and exports (`include_recalls=True`, `--no-include-recalls` to disable) | Requires `wechat-mcp recall` running before messages are revoked; restores inside `wechat-mcp` surfaces only, never modifies WeChat |
| **Key extraction (`keys`)** | 4.0/4.1 Mach VM live scan (`--method vm`), 4.2+ non-sudo LLDB RW memory scan (`-m lldb`, no restart), APFS Shadow Bootstrap (`--shadow-bootstrap`), BYOK (`--import`, `--discover-external`, `--passphrase-file`), offline V2 `.dat` image key derivation (`--image-keys-only`), Page 1 HMAC checks, Keychain salt-rotation auto-heal | File access and developer settings do not confirm debugger access. If blocked, keep macOS protections enabled. Use `import-zip` and `wechat_core_imported_search` for exported conversations only. |
| **Sync, search, and exports** | Continuous `kqueue` incremental sync (`sync --watch`), macOS LaunchAgent (`daemon`), MCP pre-query auto-sync, SQLite FTS5 + loopback Ollama/OpenAI vector RRF hybrid search, read-only watch triggers, zero-SIP merge-forward ZIP import (`import-zip`), HTML reports (`report`), private Obsidian/HTML/CSV/JSONL export (`export`) | Local-only loopback embeddings; `kqueue` falls back to polling on Windows |
| **Media, OCR, and STT** | Plain/XOR/V1/V2 `.dat` images, Apple Vision OCR, native MCP `ImageContent` (`return_image=True`), SILK v3 (`pilk`) and `OPUS_RAW_V1` (`libopus`) to WAV, local Whisper/custom STT, PDFKit/OOXML document text extraction, local `.mp4` video export | Local cached media only; no remote download from Tencent servers; videos are not auto-indexed |
| **MCP and REST** | 48 FastMCP tools (or 38 with `--core-only`), native MCP Resources and Prompts, SSE push (`:8301`), bearer-authenticated REST API (`:8300`) | Unified fail-closed `privacy_scope` (`excluded_contacts`, `excluded_groups`, `excluded_tags`, `--redact`); REST returns HTTP `503` if privacy metadata is unreadable |
| **Multi-account (dual WeChat)** | Concurrent isolated sync, LaunchAgent daemons, 38-tool MCP servers (`wechat` + `wechat-b`), inode-pinned `companion session-counts`, storage overlap checks (`maintenance isolation`), and dual zero-focus iLink send/receive | Live-verified on macOS WeChat 4.2.1. See [Multi-account isolation](#multi-account-isolation) |
| **Outbound send (off by default)** | 4.2+ default: official 1:1 iLink Bot (`setup --outbound --outbound-mode ilink`) + draft staging (`send --stage`) via [wechat-send-bridge](https://github.com/Popcornnnnnnnn/wechat-send-bridge) (`v0.3.0+`). 4.0/4.1: desktop `wxsend`. Allowlist-only, quotas, circuit breaker, `send-queue` approval, and P1 idempotent operation receipts (`operation_get`, `reconcile`) | Disabled until configured. Groups and XML blocked. `wxsend` is blocked on 4.2 by window-sharing restrictions. Uncertain (`submitted`/`unknown`) sends never auto-replay |

### Platform and version matrix

| Capability | macOS 4.0 | macOS 4.1 | macOS 4.2 | Windows Phase 1 |
| --- | --- | --- | --- | --- |
| Decrypt, query, MCP, REST, `demo` | Supported | Supported | Supported | Supported (CI-tested) |
| Live key extraction (`vm` / `lldb` / `shadow`) | Supported | Supported | LLDB / Shadow | BYOK import only (Phase 2 planned) |
| Offline V2 `.dat` image keys (`kvcomm`) | V1 fixed key | Supported | Supported | BYOK / manual override |
| Moments (`sns.db` + cache export) | If present | Verified (4.1.12) | Verified (4.2.1) | Read `sns.db` if present |
| Real-time sync (`kqueue` / LaunchAgent) | Supported | Supported | Supported | Polling fallback (no LaunchAgent) |
| Apple Vision OCR / `pilk` SILK extra | Supported | Supported | Supported | No Vision OCR; no default `pilk` wheel |
| Outbound send | `wxsend` / iLink | `wxsend` / iLink | iLink + `--stage` | iLink bridge |

### Optional modules (offline and synthetic verified)

- **Swift Companion and Streamable HTTP (`:8302/mcp`)**: Per-account read-only connection profiles (9 base tools plus opt-in message, media, social, and desktop catalogs), explicit local registrations, scoped event cursors, and bearer token rotation. See [docs/COMPANION.md](docs/COMPANION.md).
- **Swift Desktop Workspace (`wechat-desk`)**: Bilingual (ZH/EN) macOS app for up to 8 profiles with reply rule testing, recall/payment/roster views, local alerts, and maintenance checks. Write rehearsals use synthetic data only. See [docs/DESKTOP.md](docs/DESKTOP.md).
- **Maintenance CLI (`wechat-mcp maintenance`)**: Account-free startup diagnostics, storage isolation checks, release checks, and reviewed cache cleanup. See [docs/MAINTENANCE.md](docs/MAINTENANCE.md).

### Explicitly not supported

- **No client patching or forced dual-launch (`SYS07`)**: `wechat-mcp` never modifies WeChat binaries or launches a second WeChat client.
- **No native WeChat window recall interception (`REC07`)**: `wechat-mcp` never injects dylibs or hooks WeChat's UI; recalls are restored in `wechat-mcp` MCP reads, REST API, timeline, and exports instead.
- **No arbitrary friend or group background send**: Official iLink Bot covers 1:1 bot chat and owner commands only.
- **No native quote-reply or remote media download**: `wechat_core_reply_quote` and `wechat_core_download_original` return `NotImplementedError`.
- **No cloud upload or telemetry**: All keys, decrypted snapshots, indexes, and exports stay local at `0600`/`0700`.

## Multi-account isolation

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/multi-account-en-dark.svg">
  <img alt="wechat-mcp dual-account and multi-account isolation" src="docs/assets/multi-account-en-light.svg">
</picture>

- **Full runtime separation**: Run separate config, `keys.json`, decrypted snapshot directory, LaunchAgent daemon, named MCP server (`wechat`, `wechat-b`), and optional iLink Bot bridge per running WeChat account.
- **Fail-closed verification**: `wechat-mcp maintenance isolation` blocks overlapping storage paths, and `wechat-mcp companion session-counts` pins source device/inode identities and rejects crossed snapshots with `snapshot_mismatch`.
- **Zero GUI focus stealing**: Background sync uses `kqueue`, key extraction on 4.2+ uses non-sudo LLDB RW memory scanning, and dual-account sending uses official iLink Bots without UI clicks.

<details>
<summary><strong>Manual install, quick-start commands, and minimal MCP config</strong></summary>

### Prerequisites and install

1. Grant **Full Disk Access** to your terminal or IDE in **System Settings > Privacy & Security** so it can read `~/Library/Containers/com.tencent.xinWeChat/Data/Documents/xwechat_files/`.
2. Enable LLDB developer attachment if using live key extraction:
   ```bash
   sudo DevToolsSecurity -enable
   sudo dscl . append /Groups/_developer GroupMembership "$(whoami)"
   ```
3. Install with Homebrew (recommended on macOS), `uv`, or `pip`:
   ```bash
   brew install Popcornnnnnnnn/tap/wechat-mcp
   # or fast wheel install via uv / pip:
   uv tool install popcornnn-wechat-mcp
   pip install popcornnn-wechat-mcp
   # or sandbox trial with zero setup:
   uvx popcornnn-wechat-mcp mcp --demo
   ```
   Update anytime with `wechat-mcp upgrade`. Set `WECHAT_MCP_NO_UPDATE_CHECK=1` to disable daily interactive update checks.

### Core CLI commands

```bash
wechat-mcp doctor                                        # check permissions, SIP/LLDB, Page 1 HMAC keys, and bridge health
wechat-mcp setup --interactive                           # guided onboarding + --verify + optional iLink bridge
wechat-mcp setup --client claude-desktop --write         # write MCP config for Claude Desktop / Cursor / Codex / Antigravity
wechat-mcp keys -m lldb -o ~/.config/wechat-mcp/keys.json # 4.2+ non-sudo LLDB RW scan (or -m vm on 4.1, --shadow-bootstrap, --import)
wechat-mcp keys --image-keys-only                        # offline V2 .dat image key derivation
wechat-mcp sync --watch --core-only                      # continuous kqueue incremental sync
wechat-mcp recall --interval 2.0                         # dual-signal anti-recall monitor and local archive
wechat-mcp daemon install                                # install KeepAlive macOS LaunchAgent
wechat-mcp index --chats --images --files --embed        # build FTS5 + loopback vector index
wechat-mcp find "reimbursement" --semantic               # hybrid RRF lexical + semantic search
wechat-mcp dossier "Alice"                               # offline pre-meeting contact dossier
wechat-mcp open-loops --days 14                          # unanswered DMs, @mentions, and open commitments
wechat-mcp timeline --limit 50 --redact                  # cross-session timeline with PII redaction
wechat-mcp import-zip ./wechat-export.zip --json         # zero-SIP merge-forward ZIP import
wechat-mcp report daily --days 7 --redact -o digest.html # interactive offline HTML report
wechat-mcp export obsidian --session wxid_alice -o vault # private Obsidian Markdown export (0600/0700)
wechat-mcp send filehelper "Draft note" --stage          # 4.2+ default: stage draft without pressing Send
wechat-mcp companion session-counts --config source.json # inode-pinned read-only session totals
wechat-mcp maintenance diagnose                          # account-free startup and package check
wechat-mcp maintenance isolation a.json b.json --strict  # verify disjoint multi-account storage paths
wechat-mcp mcp --transport stdio --core-only             # FastMCP stdio server (38 core tools; omit --core-only for 48)
wechat-mcp serve --mode all --port 8300 --mcp-port 8301  # REST API (:8300) + FastMCP SSE (:8301)
```

### Minimal MCP client config

```json
{
  "mcpServers": {
    "wechat": { "command": "wechat-mcp", "args": ["mcp", "--transport", "stdio", "--core-only"] }
  }
}
```

For REST bearer tokens, environment variables, and per-client snippets, see [docs/CONFIG.md](docs/CONFIG.md).

</details>

## Documentation router

| Topic | Guide |
| --- | --- |
| All 48/38 FastMCP tools, Resources, Prompts, SSE, REST endpoints | [docs/TOOLS.md](docs/TOOLS.md) |
| Configuration, env vars, privacy scope, REST auth, client configs, FAQ | [docs/CONFIG.md](docs/CONFIG.md) |
| Outbound send, iLink, guardrails, `send-queue`, P1 operation receipts, queue migration | [docs/REPLY.md](docs/REPLY.md) |
| Multi-account profiles, Swift Companion, `session-counts`, Streamable HTTP | [docs/COMPANION.md](docs/COMPANION.md) |
| Optional bilingual macOS Desktop Workspace (`wechat-desk`) | [docs/DESKTOP.md](docs/DESKTOP.md) |
| Contacts, groups, Moments ZIP export, and synthetic social rehearsals | [docs/SOCIAL.md](docs/SOCIAL.md) |
| Scoped media search, resumable export jobs, and acquisition limits | [docs/MEDIA_JOBS.md](docs/MEDIA_JOBS.md) |
| Targeted message queries and offline action rehearsal | [docs/MESSAGE_ACTIONS.md](docs/MESSAGE_ACTIONS.md) |
| Maintenance CLI, storage isolation checks, cache cleanup, offline build kit | [docs/MAINTENANCE.md](docs/MAINTENANCE.md) |
| Capability roadmap (P0 to P7), multi-account boundaries, and live evidence log | [docs/ROADMAP.md](docs/ROADMAP.md) · [docs/PROGRESS.md](docs/PROGRESS.md) |
| Agent skill workflows (`npx skills add Popcornnnnnnnn/wechat-mcp`) | [skills/wechat-mcp/SKILL.md](skills/wechat-mcp/SKILL.md) |

Licensed under [GPL-3.0-or-later](LICENSE). Community: [LINUX DO](https://linux.do/).
