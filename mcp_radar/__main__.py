"""python -m mcp_radar [--listar]"""
import asyncio
import sys


def main():
    from .servidor import servidor
    if "--listar" in sys.argv:
        async def listar():
            from mcp.client import Client
            async with Client(servidor) as c:
                r = await c.list_tools()
                for t in r.tools:
                    print(f"{t.name}: {t.description[:110]}")
                p = await c.list_prompts()
                for q in p.prompts:
                    print(f"[prompt] {q.name}: {q.description}")
        asyncio.run(listar())
        return
    servidor.run("stdio")


if __name__ == "__main__":
    main()
