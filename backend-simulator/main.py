"""AuraGrid server: one process, one link. Serves the dashboard, the live feed, the node socket and OpenADR."""
import asyncio
import contextlib
import hmac
import json
import logging
import os
import time

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles

from auragrid import sites
from auragrid.engine import Engine
from auragrid.openadr_link import LEVELS, Link
from auragrid.store import Store

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("auragrid")
NODE_KEY = os.environ.get("NODE_KEY", "")            # the ESP32 sends this
OPERATOR_KEY = os.environ.get("OPERATOR_KEY", "")    # you type this to move real hardware
IDLE_RESET_S = 900
HERE = os.path.dirname(os.path.abspath(__file__))
DIST = os.environ.get("DASHBOARD_DIR", os.path.join(HERE, "..", "dashboard", "dist"))


def same(a, b):
    return bool(b) and hmac.compare_digest(str(a).encode(), b.encode())


class Hub:
    def __init__(h):
        h.store = Store(os.environ.get("DATA_DIR", os.path.join(HERE, "data")))
        saved = h.store.site()
        h.engine = Engine(sites.clean(saved) if saved else None)
        h.home = saved
        h.link = Link(h.engine, int(os.environ.get("VTN_PORT", "8091")))
        h.viewers, h.operators, h.node = set(), set(), None
        h.idle, h.dirty, h.logged, h.last_event = 0.0, False, 0.0, None

    async def run(h):
        last = time.monotonic()
        while True:
            await asyncio.sleep(max(0.05, 1 - (time.monotonic() - last)))
            now = time.monotonic()
            real, last = min(now - last, 3), now
            try:
                h.idle = 0 if h.viewers else h.idle + real
                if h.idle > IDLE_RESET_S and h.dirty:      # the next visitor starts clean
                    h.engine.load(sites.clean(h.home) if h.home else sites.template("office"), 10.75)
                    h.engine.speed, h.dirty = 1, False
                h.engine.tick(real)
                if h.engine.last_event is not h.last_event:
                    h.last_event = h.engine.last_event
                    h.store.event(h.engine.snapshot()["last"])
                if h.viewers:
                    await h.broadcast()
                await h.command_node()
            except Exception:
                log.exception("tick failed")

    async def broadcast(h):
        text = json.dumps(h.engine.snapshot(), separators=(",", ":"))

        async def one(ws):
            try:
                await asyncio.wait_for(ws.send_text(text), 3)
            except Exception:
                h.viewers.discard(ws)
        await asyncio.gather(*(one(w) for w in list(h.viewers)))

    async def command_node(h):
        """Limits only. The node keeps its own control and ignores these once `ttl_s` runs out."""
        e = h.engine
        if not h.node:
            return
        shed = e.shed if e.hw_armed and e.event else 0.0
        msg = dict(type="limits", ttl_s=10, fan_scale=round(1 - .2 * shed, 3), led_cut=round(15 * shed, 1),
                   debounce_s=e.site["debounce_s"], led_occupied=e.site["led_occupied"], led_vacant=e.site["led_vacant"],
                   co2_target=e.site["co2_target"], cap=next((z.cap for z in e.zones if z.cfg["node"]), 10))
        with contextlib.suppress(Exception):
            await h.node.send_text(json.dumps(msg))


hub: Hub


@contextlib.asynccontextmanager
async def life(app):
    global hub
    hub = Hub()
    await hub.link.start()
    task = asyncio.create_task(hub.run())
    yield
    task.cancel()
    await hub.link.stop()


app = FastAPI(lifespan=life, docs_url=None, redoc_url=None, openapi_url=None)


@app.get("/healthz")
def health():
    return {"ok": True, "openadr": hub.link.ready}


@app.get("/export.csv")
def export():
    return PlainTextResponse(hub.engine.csv(), media_type="text/csv", headers={"Content-Disposition": "attachment; filename=auragrid.csv"})


@app.websocket("/ws")
async def viewer(ws: WebSocket):
    await ws.accept()
    hub.viewers.add(ws)
    try:
        await ws.send_text(json.dumps(hub.engine.snapshot()))
        while True:
            raw = await ws.receive_text()
            if len(raw) > 40000:
                continue
            try:
                c = json.loads(raw)
            except ValueError:
                continue
            if not isinstance(c, dict):
                continue
            err, k = None, c.get("cmd")
            if k == "ping":
                continue
            if k == "unlock":
                await asyncio.sleep(.5)                     # slows guessing
                ok = same(c.get("key", ""), OPERATOR_KEY)
                if ok:
                    hub.operators.add(ws)
                await ws.send_text(json.dumps({"operator": ok, "error": None if ok else "That passcode is not right."}))
                continue
            if k == "arm":
                if ws in hub.operators:
                    hub.engine.hw_armed = bool(c.get("value"))
                else:
                    err = "Unlock the hardware first."
            elif k == "event" and hub.link.ready:
                try:
                    level = {v: a for a, v in LEVELS.items()}[int(c["target"])]
                    hub.link.send(level, min(240.0, max(1.0, float(c["minutes"]))))
                except (KeyError, ValueError, TypeError):
                    err = "Pick a 5, 10 or 15% cut."
            else:
                err = hub.engine.command(c)
                if not err and k in ("site", "template") and ws in hub.operators:
                    hub.home = hub.engine.site               # visitors' edits are temporary, yours are kept
                    hub.store.save_site(hub.home)
            hub.dirty = True
            if err:
                await ws.send_text(json.dumps({"error": err}))
            else:
                await ws.send_text(json.dumps(hub.engine.snapshot()))
    except WebSocketDisconnect:
        pass
    finally:
        hub.viewers.discard(ws)
        hub.operators.discard(ws)


@app.websocket("/ws/node")
async def node(ws: WebSocket):
    if not same(ws.query_params.get("key", ""), NODE_KEY):
        await ws.close(code=4401)
        return
    await ws.accept()
    hub.node = ws
    log.info("node connected")
    try:
        while True:
            try:
                p = json.loads(await ws.receive_text())
                n = p["headcount"]
                assert isinstance(n, int) and not isinstance(n, bool)
            except (ValueError, KeyError, TypeError, AssertionError):
                continue
            if "late_s" in p:                                # saved while the node was offline: history only
                hub.store.node(p)
                continue
            hub.engine.hw_update(p)
            if time.time() - hub.logged > 10:
                hub.logged = time.time()
                hub.store.node(p)
    except WebSocketDisconnect:
        pass
    finally:
        if hub.node is ws:
            hub.node = None


if os.path.isdir(DIST):
    app.mount("/assets", StaticFiles(directory=os.path.join(DIST, "assets")), name="assets")

    @app.get("/")
    def index():
        return FileResponse(os.path.join(DIST, "index.html"), headers={"Cache-Control": "no-cache"})
else:
    @app.get("/")
    def missing():
        return JSONResponse({"note": "Build the dashboard first: cd dashboard && npm ci && npm run build"})
