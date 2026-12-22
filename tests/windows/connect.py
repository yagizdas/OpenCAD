"""Start CADAIF from the ChatGPT settings file and use one tool, as ChatGPT does."""

import asyncio
import tomllib
from pathlib import Path

from mcp import Client, StdioServerParameters


async def main():
    config = tomllib.loads((Path.home() / ".codex/config.toml").read_text(encoding="utf-8"))
    server = config["mcp_servers"]["cadaif"]
    start = StdioServerParameters(command=server["command"], args=server["args"], env=server["env"])
    async with Client(start, read_timeout_seconds=90) as client:
        result = await client.call_tool("cad_status", {})
        if result.is_error:
            raise SystemExit(result.content[0].text)
        print("Connected", result.structured_content["workspace"])
        why = result.structured_content["live_editing"]
        print("Live editing:", why)
        if "not running" not in why:
            raise SystemExit("The test computer has no AutoCAD")


asyncio.run(main())
