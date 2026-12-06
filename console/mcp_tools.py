"""The same tools on remote Streamable HTTP and Claude Desktop stdio."""

import os
import httpx
from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from mcp.types import ToolAnnotations


def make_mcp(reader):
    hosts = [
        "localhost:*",
        "127.0.0.1:*",
        "[::1]:*",
        *filter(None, os.getenv("INFERENCE_OPTIMIZER_MCP_HOSTS", "").split(",")),
    ]
    server = FastMCP(
        "Inference-Optimizer",
        stateless_http=True,
        json_response=True,
        transport_security=TransportSecuritySettings(
            allowed_hosts=hosts,
            allowed_origins=[f"{s}://{h}" for s in ("http", "https") for h in hosts],
        ),
    )
    read = ToolAnnotations(readOnlyHint=True, destructiveHint=False)

    @server.tool(annotations=read)
    async def list_targets() -> dict:
        """List registered inference servers and model API endpoints with last sampled status."""
        return await reader("inventory", None, None)

    @server.tool(annotations=read)
    async def inspect_target(target_id: str) -> dict:
        """Inspect model inventory, history, host resources and gateway usage for one target."""
        return await reader("detail", target_id, None)

    @server.tool(annotations=read)
    async def diagnose_target(target_id: str, model: str = "") -> dict:
        """Diagnose a monitored target and suggest a workload-specific inference optimization."""
        return await reader("diagnose", target_id, model or None)

    @server.tool(annotations=read)
    async def plan_optimization(recipe: str) -> dict:
        """Return a Inference-Optimizer experiment plan with the reference and candidate configurations."""
        return await reader("plan", recipe, None)

    return server


if __name__ == "__main__":

    async def remote(op, key, model):
        base = os.getenv("INFERENCE_OPTIMIZER_CONSOLE_URL", "http://127.0.0.1:8787")
        token = os.getenv("INFERENCE_OPTIMIZER_ADMIN_TOKEN")
        headers = {"Authorization": f"Bearer {token}"} if token else {}
        from urllib.parse import quote

        route = {
            "inventory": "/api/inventory",
            "detail": "/api/targets/",
            "diagnose": "/api/diagnosis/",
            "plan": "/api/plans/",
        }[op]
        async with httpx.AsyncClient(trust_env=False) as c:
            r = await c.get(
                base + route + (quote(key, safe="") if key else ""),
                params={"model": model} if model else {},
                headers=headers,
            )
            r.raise_for_status()
            return r.json()

    make_mcp(remote).run(transport="stdio")
