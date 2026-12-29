# AuraGrid

Headcount-led control for cooling, fans, lights and fresh air. One ESP32 node per room, one server, one web console. Built for commercial floors, with a home layout included.

![Architecture](docs/architecture.png)

| Folder | What is inside |
|---|---|
| `firmware/` | ESP32 code (PlatformIO, Arduino). Room logic is in `include/control.h` and is tested on a computer. |
| `backend-simulator/` | FastAPI server, building simulator, OpenADR 2.0b utility and gateway, fault engine |
| `dashboard/` | React console |
| `docs/` | [Parts and prices](docs/BOM.md), [wiring](docs/WIRING.md), architecture as SVG, PNG and PDF |

## Run it on a laptop

```bash
cd dashboard && npm ci && npm run build && cd ../backend-simulator
pip install -r requirements.txt
NODE_KEY=dev OPERATOR_KEY=dev uvicorn main:app --host 0.0.0.0 --port 8000
```

Open http://localhost:8000. No board? `NODE_KEY=dev python tools/fake_node.py` pretends to be one (`pip install websockets`).

## Put it on Render

1. Push this repository to GitHub.
2. In Render choose **New > Blueprint** and pick it. `render.yaml` does the rest.
3. Under **Environment**, copy `NODE_KEY` for the board and `OPERATOR_KEY` for yourself.

The free plan sleeps after 15 quiet minutes and forgets saved set-ups when it does. Switch to a paid plan for judging. For set-ups that survive restarts, add a disk and point `DATA_DIR` at it.

## Flash the node

```bash
cd firmware && cp include/secrets.example.h include/secrets.h   # then fill it in
pio run -t upload && pio device monitor
```

Pick the parts you fitted at the top of `include/config.h`. In the monitor, `t` runs a self-test, `b` sweeps the fan and prints measured watts, `+` and `-` fake a person.

## Tests

```bash
cd backend-simulator && pip install pytest && python -m pytest -q
cd ../firmware && g++ -std=c++17 -Iinclude test/native/test_control.cpp -o t && ./t
```

## How savings are worked out

Every room is simulated twice with the same weather and the same people. "Usual" cools to a fixed setpoint and runs fans and lights fully during opening hours. "AuraGrid" follows headcount. The difference is the saving, and nothing is adjusted to reach a target. With the default office in a composite climate, 30 days give about 21% less cooling energy, 34% less lighting and 30% less cooling and fans together.

These are model results, not measurements. They depend most on the "usual running" assumptions in **Setup**, so set those to match the building you are claiming for. Faults are simulated too: the bench node has no compressor.

## Who can do what

Anyone with the link can use the demo controls on simulated rooms. Only someone with `OPERATOR_KEY` can let grid events reach the real fan and lights, or save a set-up. The server resets itself 15 minutes after the last visitor leaves. The node treats server messages as advice: it clamps them, drops them after 10 seconds, and never cuts fresh air for a grid event.
