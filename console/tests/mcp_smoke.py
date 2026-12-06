"""Protocol smoke against a running console with the opt-in demo already registered."""

import asyncio
import json
import os
from pathlib import Path
import sys

import httpx
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.client.streamable_http import streamable_http_client


async def verify(rx, tx):
    async with ClientSession(rx, tx) as client:
        await client.initialize()
        tools = {t.name for t in (await client.list_tools()).tools}
        assert tools == {
            "list_targets",
            "inspect_target",
            "diagnose_target",
            "plan_optimization",
        }
        for name, args, check in [
            (
                "list_targets",
                {},
                lambda data: any(
                    r["target"]["id"] == "demo-gpu" for r in data["targets"]
                ),
            ),
            (
                "inspect_target",
                {"target_id": "demo-gpu"},
                lambda data: data["latest"]["cores"] == 32,
            ),
            (
                "diagnose_target",
                {"target_id": "demo-gpu"},
                lambda data: data["recipe"] == "kv-precision",
            ),
            (
                "plan_optimization",
                {"recipe": "kv-precision"},
                lambda data: data["candidate"]["profile"] == "fp8-kv",
            ),
        ]:
            result = await client.call_tool(name, args)
            assert not result.isError
            assert check(json.loads(result.content[0].text)), name


async def main():
    root = Path(__file__).resolve().parents[2]
    url = os.getenv("INFERENCE_OPTIMIZER_CONSOLE_URL", "http://127.0.0.1:8787")
    token = os.getenv("INFERENCE_OPTIMIZER_MCP_TOKEN") or os.getenv("INFERENCE_OPTIMIZER_ADMIN_TOKEN")
    headers = {"Authorization": "Bearer " + token} if token else {}
    async with httpx.AsyncClient(trust_env=False, headers=headers) as http:
        async with streamable_http_client(url + "/mcp", http_client=http) as (
            rx,
            tx,
            _,
        ):
            await verify(rx, tx)
    args = StdioServerParameters(
        command=sys.executable,
        args=["-m", "console.mcp_tools"],
        env={
            "PYTHONPATH": str(root),
            "INFERENCE_OPTIMIZER_CONSOLE_URL": url,
            "INFERENCE_OPTIMIZER_ADMIN_TOKEN": os.getenv("INFERENCE_OPTIMIZER_ADMIN_TOKEN", ""),
        },
    )
    async with stdio_client(args) as (rx, tx):
        await verify(rx, tx)
    print("MCP tools verified via Streamable HTTP and stdio")


if __name__ == "__main__":
    asyncio.run(main())
