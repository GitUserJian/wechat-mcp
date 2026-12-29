ChatVault MCP provides local chat archive, search, and analysis for Weixin 4.x through MCP and an HTTP API.

- No single verify command. Run `pytest -q`, `uvx ruff check src tests` and `python -m build` for the wheel and sdist.
- Delegation default: non-sensitive code, docs and issue work goes to GPT-6.3 Astra (`codex` / `gpt-6.3-astra`) via subagents; sensitive work (credentials, account data, keys, machine-specific paths, local private data) stays with the current Pi agent. Keep secrets out of delegate prompts.
- Run `pytest -q tests/test_sanitization.py` for privacy and GPL header checks. Use synthetic identifiers and temporary homes for tests.
- Keep account data, decrypted databases, credentials and machine-specific paths out of fixtures and logs.
