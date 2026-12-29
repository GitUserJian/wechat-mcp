# Copyright (C) 2026 chatvault-mcp contributors
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License, version 3 or later.

"""Exercise the packaged launcher contract without a real account or a visible window."""

import json
import os
import plistlib
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

import pytest

from tools import demo_bundle, demo_runtime
from tools.kit_contents import NATIVE, InvalidBuild

pytestmark = pytest.mark.skipif(os.name != "posix", reason="The demo requires POSIX executables")


def test_relocated_launcher_uses_only_its_runtime_and_ignores_host_settings(tmp_path, monkeypatch):
    base = tmp_path / "interpreter"
    python = base / "bin/python3.13"
    python.parent.mkdir(parents=True)
    python.write_text('#!/bin/sh\nset -eu\ntest -z "${HOME-}${PYTHONPATH-}${SENTINEL-}"\nprintf "%s\\n" "$PWD" "$@"\n')
    python.chmod(0o700)
    monkeypatch.setattr(demo_bundle, "sys", SimpleNamespace(executable=str(python), base_prefix=str(base)))
    site = Path("lib/python3.13/site-packages")
    for parent in (base, tmp_path / "venv"):
        (parent / site).mkdir(parents=True)
    (base / site / "ambient.py").touch()
    (tmp_path / "venv" / site / "locked.py").touch()
    (tmp_path / "verified").mkdir()
    for name in NATIVE:
        (tmp_path / "verified" / name).write_bytes(b"synthetic")

    demo_bundle.assemble(tmp_path, Path(__file__).resolve().parents[2], "1.2.3")
    moved = (tmp_path / demo_bundle.APP).rename(tmp_path / "Moved demo.app") / "Contents"
    shutil.rmtree(base)
    shutil.rmtree(tmp_path / "venv")
    info = plistlib.loads((moved / "Info.plist").read_bytes())
    assert info["CFBundleShortVersionString"] == "1.2.3"
    resources = moved / "Resources"
    assert (resources / site / "locked.py").is_file() and not (resources / site / "ambient.py").exists()
    args = subprocess.check_output(
        [moved / "MacOS" / info["CFBundleExecutable"], "--check"],
        env={"HOME": str(tmp_path), "PYTHONPATH": str(tmp_path), "SENTINEL": "synthetic"},
        text=True,
    ).splitlines()
    assert args == [str(resources.resolve()), "-IB", "-m", "tools.demo_runtime", "--check"]


def test_launcher_rejects_external_inputs_before_startup(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["ChatVaultDemo", "--check", "--profile", "other"])
    with pytest.raises(SystemExit, match="Usage"):
        demo_runtime.main()


@pytest.mark.parametrize("failure", [False, True])
def test_check_uses_fresh_private_home_and_discards_even_failed_views(tmp_path, monkeypatch, capsys, failure):
    runtime = tmp_path / "Contents/Resources"
    monkeypatch.setattr(demo_runtime, "__file__", str(runtime / "tools/demo_runtime.py"))
    monkeypatch.setattr(
        demo_runtime,
        "sys",
        SimpleNamespace(
            executable=str(runtime / "bin/python3.13"), base_prefix=str(runtime), argv=["ChatVaultDemo", "--check"]
        ),
    )
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("TMPDIR", str(tmp_path))
    seen = []

    def session(root, binaries, verify):
        assert verify and binaries == tmp_path.resolve() / "Contents/MacOS"
        assert root == Path.home() == Path(tempfile.gettempdir()) and root not in seen
        assert not list(root.iterdir()) and root.stat().st_mode & 0o077 == 0
        seen.append(root)
        (root / "capture.png").touch()
        if failure:
            raise InvalidBuild("Incomplete offscreen checks")
        return {"state": "first_launch_passed"}

    monkeypatch.setattr(demo_runtime, "session", session)
    for _ in range(2):
        if failure:
            with pytest.raises(SystemExit, match="Incomplete offscreen checks"):
                demo_runtime.main()
            assert not capsys.readouterr().out
        else:
            demo_runtime.main()
            assert json.loads(capsys.readouterr().out)["state"] == "first_launch_passed"
        assert not seen[-1].exists()
        tempfile.tempdir = str(tmp_path)


def test_two_populated_demo_profiles_cannot_pass_without_rendered_views(tmp_path, binary, monkeypatch):
    from chatvault_mcp.desk.api import Local, connect

    def launch(profiles, helper, desk, folder):
        assert helper == binary and desk == binary.with_name("wechat-desk")
        assert profiles == (tmp_path / "alpha", tmp_path / "bravo")
        for path in profiles:
            with connect(path, helper) as access:
                owner = Local(access).desk
                assert access.synthetic and owner.dashboard(owner.store.login)["inbox"]
        folder.mkdir()
        (folder / "check.json").write_text('{"views":[]}')
        return {"state": "closed", "profiles": 2, "external_dispatch": False}

    monkeypatch.setattr("chatvault_mcp.maintenance.diagnostics.component", lambda *_: None)
    monkeypatch.setattr("chatvault_mcp.desk.window.launch", launch)
    with pytest.raises(InvalidBuild, match="Incomplete offscreen checks"):
        demo_runtime.session(tmp_path, binary.parent, True)
