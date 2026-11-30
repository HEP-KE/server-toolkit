# mcp-server-toolkit

[![CI](https://github.com/nesar-ai-assistant/mcp-server-toolkit/actions/workflows/ci.yml/badge.svg)](https://github.com/nesar-ai-assistant/mcp-server-toolkit/actions/workflows/ci.yml)
`tutorial`  ·  library, part of the [HEP-KE MCP server library](https://hep-ke.github.io/hep-mcp-servers/)

Shared scaffolding for building MCP ("Model Context Protocol") servers
around scientific Python code, extracted from the pattern Nesar
converged on in [`HEP-KE/spectra-mcp-server`](https://github.com/HEP-KE/spectra-mcp-server)
(`dispatch` branch).

**Core idea:** the science code stays in usual Python. The MCP wrapper
only publishes it. Tool functions are plain, type-hinted, docstring'd
Python callables that are independently importable and testable —
`mcp_server_toolkit` turns a `tools/` package into a running MCP server
with almost no boilerplate.

## Install

```bash
pip install mcp-server-toolkit            # core: ArtifactResult, discovery, cli
pip install "mcp-server-toolkit[server]"  # + fastmcp, for actually running a server
```

## What's in the box

| Module | Purpose |
|---|---|
| `mcp_server_toolkit.artifact.ArtifactResult` | Uniform `(status, files, message, metadata)` return contract for every tool. Arrays/plots travel as file paths, never through agent context. |
| `mcp_server_toolkit.discovery.discover_tool_modules` | Reads `[tool.mcp-server].tool_modules` from `pyproject.toml`, imports each module, and collects every name in its `__all__` as a tool function. |
| `mcp_server_toolkit.cli.build_arg_parser` / `parse_server_args` | Standard `--transport {stdio,streamable-http} --host --port` CLI shared across servers. |
| `mcp_server_toolkit.publish.publish_outputs` | Decorator that rewrites local `OUTPUT_ROOT`-relative file paths in a tool's result to `ARTIFACT_URL` URLs, for hosted/tunnel deployments. No-op when those env vars aren't set. |
| `mcp_server_toolkit.server.create_server` / `run_server` | ~70-line generic `FastMCP` wrapper: discovers tools, registers them, runs the chosen transport. Requires the `[server]` extra. |

## Quickstart

A server following this pattern looks like:

```
my-server/
  tools/
    __init__.py          # from .science import compute_thing; __all__ = ["compute_thing"]
    science.py            # plain Python, NO mcp imports
  mcp_server/
    __main__.py
  pyproject.toml          # [tool.mcp-server] tool_modules = ["tools"]
```

`tools/science.py`:

```python
from typing import Annotated
from pydantic import Field
from mcp_server_toolkit import ArtifactResult

def compute_thing(
    x: Annotated[float, Field(description="Input value")],
) -> ArtifactResult:
    """Compute a thing from x and return it as structured metadata."""
    return ArtifactResult.ok(message=f"computed {x ** 2}", value=x ** 2)
```

`pyproject.toml`:

```toml
[tool.mcp-server]
tool_modules = ["tools"]
```

`mcp_server/__main__.py`:

```python
from mcp_server_toolkit.cli import parse_server_args
from mcp_server_toolkit.server import run_server

if __name__ == "__main__":
    args = parse_server_args()
    run_server("my-server", transport=args.transport, host=args.host, port=args.port)
```

Run it:

```bash
python -m mcp_server --transport stdio
```

Because `tools/science.py` has no MCP imports, it's testable as plain
Python with no server running:

```python
from tools.science import compute_thing

def test_compute_thing():
    result = compute_thing(3.0)
    assert result.is_ok()
    assert result.metadata["value"] == 9.0
```

## Design principles (from the reference architecture)

1. `ArtifactResult` is the uniform return contract.
2. Arrays move between tools as file paths, never through agent context.
3. `__all__` in tool modules gates what becomes an MCP tool.
4. Type hints + `Annotated[..., Field(...)]` + docstrings generate the
   full tool schema — no separate schema file to maintain.
5. Tools are testable as plain Python; no server needs to be running.
6. `publish_outputs` handles the local-path → hosted-URL translation
   for cloud/tunnel deployments (`OUTPUT_ROOT` / `ARTIFACT_URL`).
7. `MCP_PUBLIC=1` disables DNS rebinding (Host/Origin) protection for tunnel serving
   (`run_server` passes `host_origin_protection=False` to fastmcp; if you call
   `mcp.run(...)` yourself, add `**server.http_run_kwargs()`).
8. Stale ports from suspended dev processes are auto-cleared.
9. Heavy scientific dependencies should be imported lazily, inside the
   function that needs them — not at module scope — so that
   `discover_tool_modules` and test collection stay fast and don't
   require every heavy dependency to be installed just to list tools.

## Relation to the HEP-KE MCP server standard

The servers in the HEP-KE MCP server library follow one standard
(`_standard/STANDARD.md` in the MCPs_servers library). The standard does
**not** depend on this package: every server carries verbatim copies of the
generic files from `_standard/template/` (`mcp_server/server.py`,
`mcp_server/cli.py`, `tools/common.py`, `tools/meta/`, the contract and smoke
tests, CI). This toolkit packages an earlier, pip-installable version of the
same ideas. Use the
[science-mcp-server-starter](https://github.com/HEP-KE/science-mcp-server-starter)
to start a server that follows the standard; use this library when you want
the building blocks as a dependency instead of copied files.

| standard piece (template file) | toolkit equivalent | how they differ |
|---|---|---|
| `ArtifactResult` + `ok()` (`tools/common.py`) | `artifact.ArtifactResult`, `ArtifactResult.ok/error/partial` | Standard: `status` is always `"success"`, all four fields required, `ok(message, files, **metadata)` is a module function that also accepts `Path`s; failures are raised as exceptions (FastMCP returns them as tool errors). Toolkit: `status` is `"ok"`, `"error"` or `"partial"`, fields default to empty, `files` must already be strings, and failures are returned as `ArtifactResult.error(...)`. Results are not interchangeable: a client checking `status == "success"` will reject toolkit results. |
| tool discovery (`configured_tool_module_names` / `load_tool_modules` in `mcp_server/server.py`) | `discovery.read_tool_modules` / `discover_tool_modules` | Same `[tool.mcp-server].tool_modules` + `__all__` convention. Standard finds `pyproject.toml` by walking up from the wrapper and raises if a module has no `__all__`; toolkit reads `pyproject.toml` relative to the working directory, silently skips modules without `__all__`, and lets a later module overwrite a duplicate tool name (the standard's contract test forbids duplicates). Standard also reads `name`, `skill_prefix`, `port`, `hpc`, `tags`, `instructions_file` from the same table; toolkit reads only `tool_modules`. |
| CLI (`mcp_server/cli.py`) | `cli.build_arg_parser` / `parse_server_args` | Same `--transport {stdio,streamable-http} --host --port` flags. Standard's default port is `[tool.mcp-server].port`; toolkit's is fixed at 8000. Standard frees a stale port only from processes whose command line contains `mcp_server`, with SIGKILL (a Ctrl+Z-suspended process ignores SIGTERM); toolkit's `server.clear_stale_port` sends SIGTERM to *any* process on the port. |
| hosted outputs (`publish_outputs` in `mcp_server/server.py`) | `publish.publish_outputs` | Standard: env vars `MCP_OUTPUT_ROOT` / `MCP_ARTIFACT_URL`, applied automatically to every tool, confines the `output_dir` argument under the root (remaps anything else), keeps local paths in `files` and appends "View: <url>" to `message`, and tells the agent in the server instructions. Toolkit: env vars `OUTPUT_ROOT` / `ARTIFACT_URL`, opt-in decorator, no `output_dir` confinement, replaces the paths in `files` by URLs, also handles plain dict results. |
| generic server (`create_server` / `run_server` in `mcp_server/server.py`) | `server.create_server` / `run_server` | Standard builds on the official SDK (`mcp[cli]>=1.27,<2`, `mcp.server.fastmcp`); toolkit on the separate `fastmcp` package (`[server]` extra, `fastmcp>=4.1.8,<5`). `MCP_PUBLIC`: standard disables DNS-rebinding protection through `TransportSecuritySettings` when the server is built (any non-empty value); toolkit requires `MCP_PUBLIC=1` and applies it when `run_server` starts the HTTP transport (`host_origin_protection=False`). |
| not in the toolkit | - | Server-side skills (`tools/meta`: `list_<p>_skills`, `load_<p>_skill`, skills served as MCP prompts), `instructions_file`, heavy-tool serialization and progress heartbeats (`fn.weight`), `@data_kind` and the data registry, optional HPC dispatch (`mcp_server/dispatch.py`, `DISPATCH_KERNELS`), the contract and live smoke tests, `run_server.sh` / `.mcp.json`, and the per-server `uv.lock` environment. |

The design principles below are the same in both. CI here mirrors the
standard's `test` and `build` jobs (no live-server smoke test: this repo is a
library).

## Development and tests

```bash
uv sync --extra dev --extra server     # this repo's own .venv from uv.lock
uv run ruff check .
uv run mypy src
uv run pytest
uv build
```

## Status

Early, actively used internally to standardize new MCP servers across
Nesar's cosmology / particle-physics / ML tooling (BBN, sterile
neutrinos, dark-matter direct detection, weak lensing, hydro
emulators). Contributions and issues welcome.

## License

MIT — see [LICENSE](LICENSE).
