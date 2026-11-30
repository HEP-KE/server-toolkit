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
from mcp_server_toolkit.server import create_server, http_run_kwargs, run_server  # noqa: E402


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


def _write_pyproject(tmp_path, module: str):
    pyproject = tmp_path / "pyproject.toml"
    pyproject.write_text(f"[tool.mcp-server]\ntool_modules = ['{module}']\n")
    return pyproject


def test_create_server_with_mcp_public(
    tmp_path, square_tool_module: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Regression: MCP_PUBLIC=1 used to pass an argument fastmcp rejects (TypeError)."""
    monkeypatch.setenv("MCP_PUBLIC", "1")
    pyproject = _write_pyproject(tmp_path, square_tool_module)
    mcp = create_server("public-server", pyproject_path=pyproject)

    names = asyncio.run(mcp.list_tools())
    assert [t.name for t in names] == ["square"]
    assert http_run_kwargs() == {"host_origin_protection": False}
    # the HTTP app builds with the run arguments run_server passes
    app = mcp.http_app(transport="streamable-http", **http_run_kwargs())
    assert app is not None


def test_http_run_kwargs_empty_when_not_public(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("MCP_PUBLIC", raising=False)
    assert http_run_kwargs() == {}


def test_run_server_passes_public_settings_to_fastmcp(
    tmp_path, square_tool_module: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fastmcp import FastMCP

    calls: list[dict[str, Any]] = []
    monkeypatch.setattr(FastMCP, "run", lambda self, **kw: calls.append(kw))
    monkeypatch.setattr("mcp_server_toolkit.server.clear_stale_port", lambda *a, **k: None)
    monkeypatch.setenv("MCP_PUBLIC", "1")

    run_server(
        "public-server",
        transport="streamable-http",
        host="0.0.0.0",
        port=9123,
        pyproject_path=_write_pyproject(tmp_path, square_tool_module),
    )

    assert calls == [
        {"transport": "streamable-http", "host": "0.0.0.0", "port": 9123,
         "host_origin_protection": False}
    ]
