# Real-time sync

Real-time sync watches Weixin `db_storage` directories through macOS `kqueue` vnode events (with cross-platform filesystem/atomic-write helpers in `platform/fs.py`), decrypts changed SQLCipher 4 shards atomically into `decrypted/`, writes aggregate-only sync counts to `--status-file`, and exposes managed `LaunchAgent` inspection through the `ServiceManager` seam (`daemon`).

## Sub-features

- `sync-watch-initial` runs an initial core sync cycle on startup and writes an `ok (CLI exit 0)` status file.
- `sync-watch-kqueue` runs with `--fallback-interval 10.0` so an encrypted source DB update is genuinely detected via `kqueue` debounce (logging `"incremental:"` in `sync-watch.log`) rather than masked by short fallback polling, and updates the decrypted shard automatically.
- `sync-second-view` surfaces the newly decrypted message in both `chatvault-mcp find` and REST `GET /api/chats/{username}/messages` after `POST /api/sync`.
- `daemon-readonly` renders a valid LaunchAgent plist with `daemon install --print-only` and reads `wechat.core.daemon-status.v1` via `daemon status --status-file <sandbox> --plist-dir <sandbox> --json` through the `ServiceManager` seam without touching `~/Library/LaunchAgents`.

## How to get to it (user POV)

- Run `chatvault-mcp sync --watch --core-only --debounce-ms 300 --status-file <path>` in a terminal.
- Run `chatvault-mcp sync` for a one-shot WAL checkpoint and decrypt pass.
- Call `POST /api/sync` with a Bearer token on the REST service (`:8300`) to trigger a refresh.
- Run `chatvault-mcp daemon status --json` or `chatvault-mcp daemon install --print-only` to inspect background LaunchAgent configuration.

## Driving it with verify_chatvault_mcp.py

Preconditions:

- Isolated stack is launched via `verify_chatvault_mcp.py launch --run-id "$RUN_ID"`.
- `verify_chatvault_mcp.py doctor --run-id "$RUN_ID"` returns exit code `0`.

- **End-to-end kqueue incremental sync.** Start a foreground `sync --watch --core-only --debounce-ms 100 --fallback-interval 10.0` against the sandbox's encrypted SQLCipher 4 `db_storage/`, append a newly encrypted message row to `message/message_0.db`, verify `kqueue` logs `"incremental:"`, decrypts the shard, and updates `--status-file`, confirm visibility in `chatvault-mcp find` and REST `GET /api/chats/wxid_bob/messages`, and inspect `daemon` CLI read-only against sandbox `--status-file` and `--plist-dir` paths. Run `.venv/bin/python .agents/skills/verify-chatvault-mcp/scripts/verify_chatvault_mcp.py drive --run-id "$RUN_ID" --feature realtime-sync`. Exit code `0` and `/tmp/verify-chatvault-mcp-evidence/$RUN_ID/realtime-sync.json` report `"passed": true`, `"initial_status_ok": true`, `"incremental_cli_find_visible": true`, `"kqueue_incremental_logged": true`, `"rest_messages_visible": true`, `"daemon_print_only_ok": true`, and `"daemon_status_schema": "wechat.core.daemon-status.v1"`.
- **Read-only live daemon status.** Check the host's LaunchAgent state without modifying `~/Library/LaunchAgents`. Run `CHATVAULT_MCP_NO_UPDATE_CHECK=1 .venv/bin/chatvault-mcp daemon status --json`. Exit code `0` and JSON contains `"schema": "wechat.core.daemon-status.v1"` plus `loaded`, `plist_exists`, and aggregate `last_sync` counts.

## Gotchas

- `is_stale()` compares `mtime_ns` between source DB/WAL and decrypted output; rapid sub-millisecond writes on APFS can share a timestamp unless `mtime_ns` advances.
- Running `chatvault-mcp daemon install` without `--print-only` writes and bootstraps a real plist in `~/Library/LaunchAgents`. Verification must stick to `--print-only` and `daemon status` (passing sandbox `--status-file` and `--plist-dir` in isolated runs).
- `daemon.py` routes platform operations through `ServiceManager` (`LaunchdServiceManager` on macOS, `UnsupportedServiceManager` elsewhere) while `platform/fs.py` handles atomic cross-platform file writes and permissions.
- Never run `chatvault-mcp sync --watch` against the real `~/.local/share/chatvault-mcp/decrypted` directory during verification while another sync process or live `:8300` server is active.
- `sync --watch` writes only aggregate counts (`Total`, `Synced`, `Up-to-date`, `Skipped`, `Failed`) to `--status-file`; it intentionally omits paths and `wxid` values.
