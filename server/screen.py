"""Anki's screen inside Home Assistant, for the add-on: noVNC, only for Home Assistant's ingress.

Home Assistant has checked who it is before it passes a request on, so there is no password here.
Other add-ons share the network and must not get in: only the ingress address is served.
"""
import asyncio
import contextlib
import os

import uvicorn
from starlette.applications import Starlette
from starlette.responses import HTMLResponse
from starlette.routing import Mount, Route, WebSocketRoute
from starlette.staticfiles import StaticFiles
from starlette.websockets import WebSocketDisconnect

INGRESS = "172.30.32.2"
# In the browser, so that the address stays relative to where ingress puts it.
PAGE = """<!doctype html><title>Anki</title>
<script>location.replace("vnc.html?autoconnect=1&reconnect=1&resize=scale&path=websockify")</script>"""


class OnlyIngress:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] == "lifespan" or (scope.get("client") or [""])[0] == INGRESS:
            return await self.app(scope, receive, send)
        if scope["type"] == "websocket":
            await receive()
            return await send({"type": "websocket.close", "code": 1008})
        await send({"type": "http.response.start", "status": 403, "headers": []})
        await send({"type": "http.response.body", "body": b"Only through Home Assistant.\n"})


async def index(request):
    return HTMLResponse(PAGE)


async def screen(ws):
    try:
        reader, writer = await asyncio.open_connection("127.0.0.1", 5900)
    except OSError:
        return await ws.close(1013)
    await ws.accept("binary" if "binary" in ws.scope["subprotocols"] else None)

    async def out():
        while data := await reader.read(65536):
            await ws.send_bytes(data)

    async def back():
        while True:
            writer.write(await ws.receive_bytes())
            await writer.drain()

    both = [asyncio.create_task(out()), asyncio.create_task(back())]
    try:
        done, _ = await asyncio.wait(both, return_when=asyncio.FIRST_COMPLETED)
        for task in done:
            with contextlib.suppress(WebSocketDisconnect, OSError, RuntimeError, KeyError):
                task.result()
    finally:
        for task in both:
            task.cancel()
        writer.close()
        with contextlib.suppress(RuntimeError):
            await ws.close()


def app(files="/usr/share/novnc"):
    return OnlyIngress(Starlette(routes=[
        Route("/", index), WebSocketRoute("/websockify", screen), Mount("/", StaticFiles(directory=files))]))


if __name__ == "__main__":
    # No proxy headers: the address must be the real one.
    uvicorn.run(app(), host="0.0.0.0", port=int(os.environ.get("SCREEN_PORT", "8099")), access_log=False,
                proxy_headers=False)
