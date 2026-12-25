# Copyright (C) 2026 chatvault-mcp contributors
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License, version 3 or later.

"""These optional stdio tools cannot activate rules, change a policy or reveal private payloads."""

from __future__ import annotations

import asyncio
import sqlite3
from functools import wraps

from mcp.server.fastmcp import FastMCP

from chatvault_mcp.companion.profile import ConnectionProblem
from chatvault_mcp.desk.api import READ, reads
from chatvault_mcp.desk.service import Desk, envelope
from chatvault_mcp.mcp.metadata import tool_annotation_for
from chatvault_mcp.privacy_scope import PrivacyMetadataError


def readonly(desk, method):
    @wraps(method)
    async def call(**args):
        try:
            result = await asyncio.to_thread(method, **args)
            result.pop("preview", None)
        except ConnectionProblem as exc:
            result = {"state": "unavailable", "code": exc.code}
        except (
            ValueError,
            OSError,
            sqlite3.Error,
            LookupError,
            TypeError,
            OverflowError,
            PrivacyMetadataError,
            RecursionError,
        ):
            result = {"state": "unavailable", "code": "desktop_unavailable"}
        return envelope(desk, result)

    return call


def install_desktop(server: FastMCP, desk: Desk) -> None:
    for name, method in reads(desk).items():
        tool_name = "wechat_desktop_" + name
        server.add_tool(
            readonly(desk, method),
            name=tool_name,
            description=READ[name],
            annotations=tool_annotation_for(tool_name),
        )
