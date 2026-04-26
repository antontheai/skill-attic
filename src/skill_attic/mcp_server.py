"""Generic MCP server for skill-attic.

Exposes three tools to any MCP-compatible agent:
- ``skill_attic_search``  — search skills by query / tag
- ``skill_attic_inject``  — emit prompt-ready or JSON skill context
- ``skill_attic_log``     — record a skill usage event

Run with:
    python -m skill_attic.mcp_server [--agent NAME]

Or via uvx / pipx after install:
    uvx skill-attic-mcp [--agent NAME]
"""

from __future__ import annotations

import asyncio
import json
import os
from typing import Any

try:
    import mcp.types as types
    from mcp.server import Server
    from mcp.server.stdio import stdio_server

    _MCP_AVAILABLE = True
except ImportError:
    _MCP_AVAILABLE = False


# ---------------------------------------------------------------------------
# Lazy imports from skill_attic to avoid circular-import at module level
# ---------------------------------------------------------------------------


def _get_context(agent_name: str) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    """Return (index, scores) for the agent, or (None, None)."""
    from skill_attic.core import read_index, read_scores

    return read_index(agent_name), read_scores(agent_name)


# ---------------------------------------------------------------------------
# Tool implementations (sync, wrapped async for MCP)
# ---------------------------------------------------------------------------


def _do_search(
    agent: str,
    query: str = "",
    tags: str = "",
    include_cold: bool = False,
) -> str:
    """Run search and return JSON results."""
    from skill_attic.cli import _search_skills
    from skill_attic.core import read_index

    index = read_index(agent)
    if index is None:
        return json.dumps({"error": "index.json not found — run skill-attic scan first"})

    tag_list = [t.strip() for t in tags.split(",")] if tags.strip() else []
    results = _search_skills(index, query, tag_list, include_cold)

    return json.dumps(
        {
            "count": len(results),
            "results": [
                {
                    "name": sk.get("name", ""),
                    "description": sk.get("description", ""),
                    "tags": sk.get("tags", []),
                }
                for sk in results
            ],
        },
        indent=2,
    )


def _do_inject(
    agent: str,
    fmt: str = "json",
    max_tokens: int = 1500,
) -> str:
    """Run inject and return output."""
    from skill_attic.cli import _format_json, _format_prompt
    from skill_attic.core import read_index, read_scores

    index = read_index(agent)
    if index is None:
        return json.dumps({"error": "index.json not found — run skill-attic scan first"})

    scores = read_scores(agent)

    if fmt == "prompt":
        return _format_prompt(index, scores, max_tokens)
    return _format_json(index, scores, max_tokens)


def _do_log(
    agent: str,
    skill_name: str,
    event: str = "load",
    session: str = "",
) -> str:
    """Log a skill usage event."""
    from skill_attic.core import log_event

    log_event(agent, skill_name, event=event, session=session or None)  # type: ignore[arg-type]
    return json.dumps({"ok": True, "skill": skill_name, "event": event})


# ---------------------------------------------------------------------------
# MCP server definition
# ---------------------------------------------------------------------------


def build_server(agent_name: str) -> Server:
    """Build and return a configured MCP Server instance."""
    if not _MCP_AVAILABLE:
        raise RuntimeError(
            "mcp package not installed. Install with: pip install 'skill-attic[mcp]'"
        )

    app = Server("skill-attic")

    @app.list_tools()
    async def list_tools() -> list[types.Tool]:
        return [
            types.Tool(
                name="skill_attic_search",
                description=(
                    "Search skill-attic for skills by keyword, description, or tag. "
                    "Returns matching skills with name, description, and tags."
                ),
                inputSchema={
                    "type": "object",
                    "properties": {
                        "query": {
                            "type": "string",
                            "description": "Text to search in skill name/description/tags.",
                            "default": "",
                        },
                        "tags": {
                            "type": "string",
                            "description": "Comma-separated list of tags to filter by.",
                            "default": "",
                        },
                        "include_cold": {
                            "type": "boolean",
                            "description": "Include cold-tier (rarely used) skills.",
                            "default": False,
                        },
                    },
                },
            ),
            types.Tool(
                name="skill_attic_inject",
                description=(
                    "Get the current hot/warm skills context for injection into a system prompt. "
                    "Use format='json' for structured output or format='prompt' for human-readable."
                ),
                inputSchema={
                    "type": "object",
                    "properties": {
                        "format": {
                            "type": "string",
                            "enum": ["json", "prompt"],
                            "description": "Output format.",
                            "default": "json",
                        },
                        "max_tokens": {
                            "type": "integer",
                            "description": "Token budget for the output.",
                            "default": 1500,
                        },
                    },
                },
            ),
            types.Tool(
                name="skill_attic_log",
                description=(
                    "Record that a skill was used. Call this when an agent loads or uses a skill "
                    "to keep skill-attic rankings up to date."
                ),
                inputSchema={
                    "type": "object",
                    "properties": {
                        "skill_name": {
                            "type": "string",
                            "description": "Name of the skill that was used.",
                        },
                        "event": {
                            "type": "string",
                            "enum": ["load", "inject", "error", "disable"],
                            "description": "Event type.",
                            "default": "load",
                        },
                        "session": {
                            "type": "string",
                            "description": "Optional session identifier.",
                            "default": "",
                        },
                    },
                    "required": ["skill_name"],
                },
            ),
        ]

    @app.call_tool()
    async def call_tool(
        name: str,
        arguments: dict[str, Any],
    ) -> list[types.TextContent]:
        if name == "skill_attic_search":
            text = _do_search(
                agent=agent_name,
                query=arguments.get("query", ""),
                tags=arguments.get("tags", ""),
                include_cold=arguments.get("include_cold", False),
            )
        elif name == "skill_attic_inject":
            text = _do_inject(
                agent=agent_name,
                fmt=arguments.get("format", "json"),
                max_tokens=int(arguments.get("max_tokens", 1500)),
            )
        elif name == "skill_attic_log":
            text = _do_log(
                agent=agent_name,
                skill_name=arguments["skill_name"],
                event=arguments.get("event", "load"),
                session=arguments.get("session", ""),
            )
        else:
            text = json.dumps({"error": f"Unknown tool: {name}"})

        return [types.TextContent(type="text", text=text)]

    return app


# ---------------------------------------------------------------------------
# Entrypoint
# ---------------------------------------------------------------------------


async def _main(agent_name: str) -> None:
    app = build_server(agent_name)
    async with stdio_server() as (read_stream, write_stream):
        await app.run(read_stream, write_stream, app.create_initialization_options())


def main() -> None:
    """CLI entrypoint: ``python -m skill_attic.mcp_server``."""
    import argparse

    parser = argparse.ArgumentParser(description="skill-attic MCP server")
    parser.add_argument(
        "--agent",
        default=os.environ.get("SKILL_ATTIC_AGENT", ""),
        help="Agent name (default: SKILL_ATTIC_AGENT env or hostname)",
    )
    args = parser.parse_args()

    from skill_attic.core import get_agent_name

    agent = get_agent_name(args.agent or None)
    asyncio.run(_main(agent))


if __name__ == "__main__":
    main()
