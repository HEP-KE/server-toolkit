"""Tests for mcp_server_toolkit.server (needs the ``server`` extra: fastmcp)."""

from __future__ import annotations

import asyncio
import sys
import types
from collections.abc import Iterator
from typing import Any

import pytest

pytest.importorskip("fastmcp")

from mcp_server_toolkit.artifact import ArtifactResult  # noqa: E402
from mcp_server_toolkit.server import create_server  # noqa: E402


@pytest.fixture()
def square_tool_module() -> Iterator[str]:
    module = types.ModuleType("fake_server_tools")

    def square(x: float) -> ArtifactResult:
        """Square x and return it as metadata."""
        return ArtifactResult.ok("squared", value=x * x)

    module.square = square  # type: ignore[attr-defined]
    module.__all__ = ["square"]  # type: ignore[attr-defined]
    sys.modules["fake_server_tools"] = module
    yield "fake_server_tools"
    del sys.modules["fake_server_tools"]


def test_create_server_registers_and_calls_discovered_tools(
    tmp_path, square_tool_module: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("MCP_PUBLIC", raising=False)
    pyproject = tmp_path / "pyproject.toml"
    pyproject.write_text(f"[tool.mcp-server]\ntool_modules = ['{square_tool_module}']\n")

    mcp = create_server("test-server", pyproject_path=pyproject)

    async def run() -> tuple[list[str], Any]:
        names = [t.name for t in await mcp.list_tools()]
        result = await mcp.call_tool("square", {"x": 3})
        return names, result

    names, result = asyncio.run(run())
    assert names == ["square"]
    assert result.structured_content["metadata"] == {"value": 9.0}
