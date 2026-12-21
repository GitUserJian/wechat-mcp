WeChat MCP provides local chat search and analysis through MCP and an HTTP API.

- No single verify command. Run `pytest -q`, `uvx ruff check src tests` and `python -m build` for the wheel and sdist.
- Run `pytest -q tests/test_sanitization.py` for privacy and GPL header checks. Use synthetic identifiers and temporary homes for tests.
- Keep account data, decrypted databases, credentials and machine-specific paths out of fixtures and logs.
