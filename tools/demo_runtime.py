# Copyright (C) 2026 chatvault-mcp contributors
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License, version 3 or later.

"""Entry point for the local macOS demo. Never accept a profile or a program path."""

from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path

from tools.kit_contents import NATIVE, InvalidBuild, check
from tools.kit_runtime import frames


def session(root: Path, binaries: Path, verify: bool) -> dict:
    from chatvault_mcp import __version__
    from chatvault_mcp.companion.profile import initialize_demo
    from chatvault_mcp.desk.api import Local, connect
    from chatvault_mcp.desk.demo import preview_clip
    from chatvault_mcp.desk.store import initialize
    from chatvault_mcp.desk.window import launch
    from chatvault_mcp.maintenance.diagnostics import component
    from chatvault_mcp.social.workspace import initialize as social

    helper, desk = (binaries / name for name in NATIVE)
    for binary in (helper, desk):
        component(binary, binary.name)
    profiles = (root / "alpha", root / "bravo")
    for path in profiles:
        profile = initialize_demo(path, path.name)
        social(profile, clip=preview_clip())
        initialize(profile)
        with connect(path, helper) as access:
            check(access.synthetic, "Expected a demo profile")
            local = Local(access).desk
            check(local.examples(local.store.login)["new"] > 0, "Missing demo messages")
    folder = root / "frames" if verify else None
    result = launch(profiles, helper, desk, folder)
    check(result == {"state": "closed", "profiles": 2, "external_dispatch": False}, "Desktop did not close")
    if folder:
        result.update(state="first_launch_passed", window=frames(folder))
    return {**result, "version": __version__, "source": "synthetic"}


def main() -> None:
    if sys.argv[1:] not in ([], ["--check"]):
        raise SystemExit("Usage: ChatVaultDemo [--check]")
    try:
        runtime = Path(sys.executable).resolve().parents[1]
        check(
            Path(sys.base_prefix).resolve() == runtime and Path(__file__).resolve().is_relative_to(runtime),
            "Expected bundled Python",
        )
        with tempfile.TemporaryDirectory(prefix="chatvault-demo-") as tmp:
            root = Path(tmp).resolve()
            os.environ.update(HOME=str(root), TMPDIR=str(root))
            tempfile.tempdir = str(root)
            result = session(root, runtime.parent / "MacOS", bool(sys.argv[1:]))
    except Exception as exc:
        reason = str(exc) if isinstance(exc, InvalidBuild) else type(exc).__name__
        raise SystemExit(f"Desktop demo failed ({reason})") from None
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
