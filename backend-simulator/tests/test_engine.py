import json, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import pytest
from auragrid import sites
from auragrid.engine import Engine


@pytest.fixture(scope="module")
def fresh():
    return Engine()


def run(e, secs):
    for _ in range(secs):
        e.tick()


@pytest.mark.parametrize("name", list(sites.TEMPLATES))
def test_every_template_runs_and_is_valid_json(name):
    e = Engine(sites.template(name))
    s = json.loads(json.dumps(e.snapshot(), allow_nan=False))
    assert len(s["zones"]) == len(sites.TEMPLATES[name]["zones"])
    assert 0 < s["kw"][1] < s["kw"][0]
    for z in s["zones"]:
        assert 18 < z["t"] < 36 and 0 <= z["fan"] <= 100


def test_motor_waits_but_light_does_not(fresh):
    e = Engine()
    z = e.zones[2]
    z.override = 0
    run(e, 40)
    assert z.n == 0 and z.aura.fan == 0
    z.override = 1
    while z.n == 0:
        e.tick()
    assert z.aura.led == e.site["led_occupied"]
    run(e, 7)
    assert z.aura.fan == 0
    run(e, 6)
    assert z.aura.fan > 0


def test_short_visit_never_starts_the_fan():
    e = Engine()
    z = e.zones[2]
    z.override = 0
    run(e, 40)
    z.n, z.override = 1, 1
    run(e, 4)
    z.n, z.override = 0, 0
    for _ in range(20):
        e.tick()
        assert z.aura.fan == 0


@pytest.mark.parametrize("target", [5, 10])
def test_event_reaches_its_target_and_stays_comfortable(target):
    e = Engine()
    e.speed = 60
    e.command(dict(cmd="event", target=target, minutes=60))
    hi = e.comfort()[2]
    since = {z.id: 99 for z in e.zones}
    for _ in range(45):
        e.tick()
        for z in e.zones:                      # rooms in use for 20 minutes or more
            since[z.id] = since[z.id] + 1 if z.aura.nc else 0
            assert since[z.id] < 20 or z.aura.T < hi + .3
    free, now = e.event["now"]
    assert abs(100 * (1 - now / free) - target) < 2.5
    run(e, 20)
    assert e.event is None and e.last_event["free_kwh"] > e.last_event["act_kwh"]


def test_fresh_air_never_below_code_during_event():
    e = Engine()
    e.start_event(15, 30)
    for _ in range(120):
        e.tick()
        for z in e.zones:
            if z.aura.nc:
                assert z.aura.vent >= 2.5 * z.aura.nc + z.v_code - 1e-6


@pytest.mark.parametrize("kind", ["leak", "cop", "damper", "fan"])
def test_fault_is_found_named_and_fixed(kind):
    e = Engine()
    e.inject(kind, "Z1")
    run(e, 6)
    f = [f for f in e.faults if f["zone"] == "Z1"]
    assert [x["kind"] for x in f] == [kind]
    assert f[0]["rs"] == pytest.approx(f[0]["kwh"] * e.site["tariff"], abs=.1) and f[0]["rs"] > 0
    e.fix(f[0]["id"])
    run(e, 6)
    assert not [f for f in e.faults if f["zone"] == "Z1"]
    assert [f["rs"] for f in e.faults] == sorted((f["rs"] for f in e.faults), reverse=True)


def test_real_node_takes_over_and_hands_back():
    e = Engine()
    e.hw_update(dict(headcount=5, temp_c=27.5, rh_pct=60, co2_ppm=900, fan_pct=70, led_pct=85))
    e.tick()
    z = next(z for z in e.snapshot()["zones"] if z["src"] == "hardware")
    assert (z["n"], z["t"], z["fan"], z["co2"]) == (5, 27.5, 70, 900)
    run(e, 12)
    assert all(z["src"] == "simulated" for z in e.snapshot()["zones"])


@pytest.mark.parametrize("bad", [None, [], {}, {"zones": "x"}, {"zones": [{"w": "nan", "cap": 1e99, "id": "Z1"}, {"id": "Z1"}], "w": float("inf"), "climate": 3},
                                 {"template": ["x"], "open": 24, "close": 1}])
def test_bad_input_cannot_break_the_engine(bad):
    e = Engine()
    e.command(dict(cmd="site", value=bad))
    e.command(dict(cmd="time", value=float("nan")))
    e.command(dict(cmd="people", zone="nope", value=3))
    e.command(dict(cmd=bad))
    e.tick()
    json.dumps(e.snapshot(), allow_nan=False)


def test_day_rolls_over_at_top_speed():
    e = Engine()
    e.speed = 300
    run(e, 400)
    assert len(e.days) == 30 and e.snapshot()["today"][0] >= 0
