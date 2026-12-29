"""Pretends to be the ESP32, to test the link without a board.
   NODE_KEY=... python tools/fake_node.py ws://localhost:8000"""
import asyncio, json, os, sys
import websockets

async def main(base):
    async with websockets.connect(f"{base}/ws/node?key={os.environ['NODE_KEY']}") as ws:
        n, i = 0, 0
        while True:
            i += 1
            if i % 12 == 0:
                n = (n + 1) % 7
            await ws.send(json.dumps(dict(headcount=n, pir=n > 0, temp_c=26 + n * .1, rh_pct=54, co2_ppm=600 + 90 * n, co2_kind="estimate",
                                          fan_pct=min(100, 35 + n * 8) if n else 0, led_pct=85 if n else 10, damper_deg=10 + 10 * n, rssi=-58, fan_w=1.1)))
            print(json.loads(await ws.recv()) if i % 10 == 1 else n, flush=True)
            await asyncio.sleep(1)
asyncio.run(main(sys.argv[1] if len(sys.argv) > 1 else "ws://localhost:8000"))
