# Copyright (C) 2026 chatvault-mcp contributors
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program.  If not, see <https://www.gnu.org/licenses/>.
"""Verify ordinary CLI startup does not eagerly load process-memory key extractors."""

from __future__ import annotations

import os
from pathlib import Path
import subprocess
import sys

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def test_default_cli_import_keeps_process_extractors_lazy() -> None:
    """Assert ordinary CLI import does not load process-memory key extraction modules."""
    code = (
        "import sys, chatvault_mcp.cli\n"
        "extractors = ('chatvault_mcp.crypto.lldb_keys', 'chatvault_mcp.crypto.vm_scan', "
        "'chatvault_mcp.crypto.windows_scan', 'chatvault_mcp.crypto.linux_scan', "
        "'chatvault_mcp.crypto.passphrase_keys', 'chatvault_mcp.platform.macos.shadow_bootstrap')\n"
        "loaded = [m for m in extractors if m in sys.modules]\n"
        "assert not loaded, loaded\n"
    )
    env = os.environ.copy()
    src_path = str(PROJECT_ROOT / "src")
    env["PYTHONPATH"] = src_path if not env.get("PYTHONPATH") else src_path + os.pathsep + env["PYTHONPATH"]
    result = subprocess.run(
        [sys.executable, "-c", code], cwd=PROJECT_ROOT, capture_output=True, text=True, timeout=30, env=env
    )
    assert result.returncode == 0, result.stderr or result.stdout
