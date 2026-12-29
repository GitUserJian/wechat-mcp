# Copyright (C) 2026 chatvault-mcp contributors
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License, version 3 or later.

"""Assemble a local-only demo from the checked offline kit and its clean wheel environment."""

from __future__ import annotations

import plistlib
import shutil
import sys
from pathlib import Path

from tools.kit_contents import NATIVE, check

APP = "ChatVault Demo.app"
ENTRY = "ChatVaultDemo"
LAUNCHER = """#!/bin/sh
set -eu
umask 077
cd -P "${0%/*}/../Resources"
exec /usr/bin/env -i PATH=/usr/bin:/bin LANG=en_US.UTF-8 \\
    CHATVAULT_MCP_NO_UPDATE_CHECK=1 WECHAT_MCP_NO_UPDATE_CHECK=1 \\
    ./bin/python3.13 -IB -m tools.demo_runtime "$@"
"""


def assemble(work: Path, source: Path, version: str) -> Path:
    app = work / APP
    contents = app / "Contents"
    binaries = contents / "MacOS"
    for folder in (app, contents, binaries):
        folder.mkdir(mode=0o700)
    for name in NATIVE:
        shutil.copy(work / "verified" / name, binaries / name)
    (contents / "Info.plist").write_bytes(
        plistlib.dumps(
            {
                "CFBundleExecutable": ENTRY,
                "CFBundleIdentifier": "com.wechat-mcp.desktop-demo",
                "CFBundleName": "ChatVault Demo",
                "CFBundlePackageType": "APPL",
                "CFBundleShortVersionString": version,
                "CFBundleVersion": version,
                "LSMinimumSystemVersion": "13.0",
                "LSUIElement": True,
            }
        )
    )

    # uv's standalone macOS interpreter is relocatable. A venv's interpreter
    # symlink, pyvenv.cfg and console script shebangs point back to the host.
    runtime = contents / "Resources"
    (runtime / "bin").mkdir(parents=True)
    shutil.copy(Path(sys.executable).resolve(), runtime / "bin/python3.13")
    lib = Path("lib/python3.13")
    stdlib = runtime / lib
    site = stdlib / "site-packages"
    for src, dest, omit in (
        (Path(sys.base_prefix) / lib, stdlib, ("site-packages", "config-*", "ensurepip", "tkinter", "_tkinter*")),
        (work / "venv" / lib / "site-packages", site, ("*.pth", "_virtualenv.py", "direct_url.json", "uv_cache.json")),
    ):
        shutil.copytree(src, dest, symlinks=True, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", *omit))
        check(not any(p.is_symlink() for p in dest.rglob("*")), "Unexpected runtime symlink")
    # uv embeds its installation directory in CPython's generated sysconfig.
    for config in stdlib.glob("_sysconfigdata_*.py"):
        config.write_text(
            config.read_text().replace(sys.base_prefix, "@BUNDLE@")
            + "\nimport sys\nfor key, value in build_time_vars.items():\n"
            "    if isinstance(value, str):\n"
            "        build_time_vars[key] = value.replace('@BUNDLE@', sys.base_prefix)\n"
        )
    (site / "tools").mkdir()
    for filename in ("__init__.py", "demo_runtime.py", "kit_contents.py", "kit_runtime.py"):
        shutil.copy(source / "tools" / filename, site / "tools" / filename)
    entry = binaries / ENTRY
    entry.write_text(LAUNCHER)
    entry.chmod(0o700)
    return entry
