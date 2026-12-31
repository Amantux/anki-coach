"""Ask a running server everything, as a client does. Usage: MCP_TOKEN=... try_mcp.py [http://host:port]"""
import asyncio
import json
import os
import sys

import httpx2
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

base = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8790"
token = os.environ["MCP_TOKEN"]


async def main():
    for path, headers in (("/mcp", {"Authorization": f"Bearer {token}"}), (f"/{token}/mcp", {})):
        async with httpx2.AsyncClient(headers=headers, timeout=60) as http, \
                streamable_http_client(f"{base}{path}", http_client=http) as (read, write), \
                ClientSession(read, write) as s:
            await s.initialize()
            tools = [t.name for t in (await s.list_tools()).tools]
            print("header" if headers else "address", "->", tools)
            if not headers:
                continue
            for name, args in (("deck_overview", {}), ("hsk_progress", {}), ("missing_words", {"level": 1, "limit": 3}),
                               ("weak_words", {}), ("lesson_material", {"new_words": 3}), ("find_cards", {"text": "学生"}),
                               ("check_cards", {}), ("hsk_progress", {"deck": "nope"}), ("hsk_progress", {"version": "x"})):
                r = await s.call_tool(name, args)
                print(f"\n{name} {args}\n", json.dumps(json.loads(r.content[0].text), ensure_ascii=False)[:1700])
    async with httpx2.AsyncClient() as http:
        for path, headers in (("/mcp", {}), ("/mcp", {"Authorization": "Bearer wrong"}), ("/wrong/mcp", {})):
            print(path, (await http.post(base + path, headers=headers, json={})).status_code)

asyncio.run(main())
