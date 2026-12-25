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
"""Drift-guard tests for Claude Code and Antigravity plugin manifests and mirrored skills."""

from __future__ import annotations

import json
from pathlib import Path
import re

PROJECT_ROOT = Path(__file__).resolve().parent.parent
PYPROJECT_PATH = PROJECT_ROOT / "pyproject.toml"
MARKETPLACE_PATH = PROJECT_ROOT / ".claude-plugin" / "marketplace.json"
PLUGIN_DIR = PROJECT_ROOT / "plugins" / "chatvault-mcp"
CLAUDE_PLUGIN_PATH = PLUGIN_DIR / ".claude-plugin" / "plugin.json"
AGY_PLUGIN_PATH = PLUGIN_DIR / "plugin.json"
MCP_CONFIG_PATH = PLUGIN_DIR / "mcp_config.json"
SOURCE_SKILLS_DIR = PROJECT_ROOT / "skills"
PLUGIN_SKILLS_DIR = PLUGIN_DIR / "skills"


def _load_pyproject_project() -> dict[str, str]:
    """Read key [project] metadata from pyproject.toml across Python 3.10+."""
    raw = PYPROJECT_PATH.read_text(encoding="utf-8")
    try:
        import tomllib

        data = tomllib.loads(raw)
        project = data["project"]
        return {
            "name": project["name"],
            "version": project["version"],
            "license": project["license"]["text"],
            "repository": project["urls"]["Repository"],
        }
    except ModuleNotFoundError:
        name = re.search(r'^name\s*=\s*"([^"]+)"', raw, re.MULTILINE)
        version = re.search(r'^version\s*=\s*"([^"]+)"', raw, re.MULTILINE)
        license_text = re.search(r'^license\s*=\s*\{\s*text\s*=\s*"([^"]+)"\s*\}', raw, re.MULTILINE)
        repository = re.search(r'^Repository\s*=\s*"([^"]+)"', raw, re.MULTILINE)
        assert name and version and license_text and repository
        return {
            "name": name.group(1),
            "version": version.group(1),
            "license": license_text.group(1),
            "repository": repository.group(1),
        }


def _load_json(path: Path) -> dict:
    assert path.is_file(), f"Missing manifest file: {path.relative_to(PROJECT_ROOT)}"
    return json.loads(path.read_text(encoding="utf-8"))


def test_plugin_manifests_version_and_license_parity():
    """Assert marketplace and plugin manifests stay in lockstep with pyproject.toml."""
    project = _load_pyproject_project()
    expected_version = project["version"]
    expected_license = "GPL-3.0-or-later"
    expected_repo = project["repository"]

    assert project["license"] == expected_license

    marketplace = _load_json(MARKETPLACE_PATH)
    claude_plugin = _load_json(CLAUDE_PLUGIN_PATH)
    agy_plugin = _load_json(AGY_PLUGIN_PATH)

    assert marketplace["name"] == "chatvault-mcp"
    assert marketplace["metadata"]["version"] == expected_version

    plugins = marketplace["plugins"]
    assert isinstance(plugins, list) and len(plugins) == 1
    entry = plugins[0]
    assert entry["name"] == "chatvault-mcp"
    assert entry["source"] == "./plugins/chatvault-mcp"
    assert entry["version"] == expected_version
    assert entry["license"] == expected_license
    assert entry["repository"] == expected_repo
    assert entry["homepage"] == expected_repo

    for label, manifest in (("claude", claude_plugin), ("agy", agy_plugin)):
        assert manifest["name"] == "chatvault-mcp", f"{label} plugin name mismatch"
        assert manifest["version"] == expected_version, f"{label} plugin version mismatch"
        assert manifest["license"] == expected_license, f"{label} plugin license mismatch"
        assert manifest["repository"] == expected_repo, f"{label} plugin repository mismatch"
        assert manifest["homepage"] == expected_repo, f"{label} plugin homepage mismatch"

    assert claude_plugin["mcpServers"] == "./mcp_config.json"


def test_plugin_mcp_config_matches_expected_uvx_command():
    """Assert plugin mcp_config.json defines the expected stdio uvx server."""
    project = _load_pyproject_project()
    cfg = _load_json(MCP_CONFIG_PATH)

    assert "mcpServers" in cfg
    assert set(cfg["mcpServers"].keys()) == {"wechat"}
    server = cfg["mcpServers"]["wechat"]
    assert server["command"] == "uvx"
    assert server["args"] == [
        "--from",
        project["name"],
        "chatvault-mcp",
        "mcp",
        "--transport",
        "stdio",
        "--core-only",
    ]


def test_plugin_skills_byte_for_byte_parity_with_root_skills():
    """Assert plugins/chatvault-mcp/skills mirrors skills/ byte-for-byte with no extra files."""
    assert SOURCE_SKILLS_DIR.is_dir(), "Root skills/ directory missing"
    assert PLUGIN_SKILLS_DIR.is_dir(), "Plugin skills/ directory missing"

    source_files = sorted(
        p.relative_to(SOURCE_SKILLS_DIR) for p in SOURCE_SKILLS_DIR.rglob("*") if p.is_file()
    )
    plugin_files = sorted(
        p.relative_to(PLUGIN_SKILLS_DIR) for p in PLUGIN_SKILLS_DIR.rglob("*") if p.is_file()
    )

    assert source_files, "Expected at least one file in skills/"
    assert plugin_files == source_files, (
        f"Plugin skills file list drifted from root skills/: "
        f"missing={sorted(set(source_files) - set(plugin_files))}, "
        f"extra={sorted(set(plugin_files) - set(source_files))}"
    )

    mismatched = []
    for rel in source_files:
        if (SOURCE_SKILLS_DIR / rel).read_bytes() != (PLUGIN_SKILLS_DIR / rel).read_bytes():
            mismatched.append(str(rel))

    assert not mismatched, f"Plugin skills content drifted from root skills/: {mismatched}"
