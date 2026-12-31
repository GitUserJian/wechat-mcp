ChatVault MCP provides local chat archive, search, and analysis for Weixin 4.x through MCP and an HTTP API.

- No single verify command. Run `pytest -q`, `uvx ruff check src tests` and `python -m build` for the wheel and sdist.
- Delegation routing (maximize parallelism; keep secrets out of delegate prompts):
  1. Most sensitive work (credentials, account data, keys, machine-specific paths, local private data, live device checks): delegate to the current Pi uncensored model `pi` / `lebrel/lebrel/deepseek-v4.1-flash-uncensored`; at most 3 concurrent uncensored subagents in this project (leave one slot for the owner's own thread).
  2. Intermediate work: Command Code DeepSeek `acpRegistry_command_code` / `deepseek/deepseek-v4.1-flash`.
  3. Least sensitive code, docs and issue work: GPT-6.3 Astra (`codex` / `gpt-6.3-astra`).
- Run `pytest -q tests/test_sanitization.py` for privacy and GPL header checks. Use synthetic identifiers and temporary homes for tests.
- Keep account data, decrypted databases, credentials and machine-specific paths out of fixtures and logs.
