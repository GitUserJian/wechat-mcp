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

"""Backward-compatible import shim aliasing ``wechat_mcp`` to ``chatvault_mcp``."""
from __future__ import annotations

import importlib
from importlib.abc import Loader, MetaPathFinder
from importlib.machinery import ModuleSpec
import importlib.util
import sys
from types import ModuleType
from typing import Any

import chatvault_mcp as _target

__all__ = getattr(_target, "__all__", ["__version__"])
__version__ = _target.__version__
__path__ = list(getattr(_target, "__path__", []))


class _AliasLoader(Loader):
    """Loader that resolves ``wechat_mcp.*`` imports to ``chatvault_mcp.*``."""

    def __init__(self, target_name: str, target_spec: ModuleSpec) -> None:
        self._target_name = target_name
        self._target_spec = target_spec

    def create_module(self, spec: ModuleSpec) -> ModuleType:
        module = importlib.import_module(self._target_name)
        sys.modules[spec.name] = module
        return module

    def exec_module(self, module: ModuleType) -> None:
        return None

    def get_code(self, fullname: str) -> Any:
        loader = self._target_spec.loader
        if loader is not None and hasattr(loader, "get_code"):
            return loader.get_code(self._target_name)
        return None

    def get_source(self, fullname: str) -> Any:
        loader = self._target_spec.loader
        if loader is not None and hasattr(loader, "get_source"):
            return loader.get_source(self._target_name)
        return None


class _WeChatMcpAliasFinder(MetaPathFinder):
    """Meta-path finder forwarding ``wechat_mcp.*`` submodule lookups to ``chatvault_mcp.*``."""

    _OLD_PREFIX = "wechat_mcp."
    _NEW_PREFIX = "chatvault_mcp."

    def find_spec(
        self,
        fullname: str,
        path: Any = None,
        target: ModuleType | None = None,
    ) -> ModuleSpec | None:
        if not fullname.startswith(self._OLD_PREFIX):
            return None
        target_name = self._NEW_PREFIX + fullname[len(self._OLD_PREFIX) :]
        target_spec = importlib.util.find_spec(target_name)
        if target_spec is None:
            return None
        is_pkg = target_spec.submodule_search_locations is not None
        spec = ModuleSpec(
            fullname,
            _AliasLoader(target_name, target_spec),
            origin=target_spec.origin,
            is_package=is_pkg,
        )
        if is_pkg and target_spec.submodule_search_locations is not None:
            spec.submodule_search_locations = list(target_spec.submodule_search_locations)
        return spec


if not any(isinstance(finder, _WeChatMcpAliasFinder) for finder in sys.meta_path):
    sys.meta_path.insert(0, _WeChatMcpAliasFinder())


def __getattr__(name: str) -> Any:
    try:
        return getattr(_target, name)
    except AttributeError:
        try:
            module = importlib.import_module(f"wechat_mcp.{name}")
        except ModuleNotFoundError as exc:
            if exc.name in {f"wechat_mcp.{name}", f"chatvault_mcp.{name}"}:
                raise AttributeError(f"module 'wechat_mcp' has no attribute {name!r}") from exc
            raise
        setattr(sys.modules[__name__], name, module)
        return module


def __dir__() -> list[str]:
    return sorted(set(globals()) | set(dir(_target)))
