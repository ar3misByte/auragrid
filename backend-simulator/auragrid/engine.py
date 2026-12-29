"""AuraGrid simulator. Uses only math and json, so this same file runs on the server and, through
MicroPython, inside the shareable preview page.

Two copies of every room see the same weather and the same people:
  base  - how the building runs today: fixed schedule, fixed setpoint, fans and lights at 100%
  aura  - headcount-led control with feedforward, debounce, demand ventilation and grid shedding
During a grid event a third copy, `free`, shows what AuraGrid would have used without the event.
Savings are whatever falls out of that comparison. Nothing is tuned to reach a target.
"""
import math

from . import sites
from .sites import CLIMATES, TYPES

DAYS = 30
HISTORY_DT = 600
FAN_W = 70.0            # rated input of one ceiling fan
PERSON_W, PERSON_S = 100.0, 70.0   # total and sensible heat per person
COIL_W = 10.5           # g/kg that a running coil holds the room at
FAULTS = {
    "leak":   dict(title="Possible refrigerant leak", part="AC", unit="COP"),
    "cop":    dict(title="Dirty condenser", part="AC", unit="COP"),
    "damper": dict(title="Fresh-air damper stuck open", part="Damper", unit="Air flow, L/s"),
    "fan":    dict(title="Fan drawing extra power", part="Fan", unit="Watts"),
}
WEEK = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def clamp(v, lo, hi):
    return lo if v < lo else hi if v > hi else v


class Rng:
    """Small repeatable random source (xorshift32), identical in CPython and MicroPython."""

    def __init__(r, seed):
        h = 2166136261
        for ch in str(seed):
            h = ((h ^ ord(ch)) * 16777619) & 0xFFFFFFFF
        r.s = h or 1
        for _ in range(3):
            r.random()

    def random(r):
        s = r.s
        s ^= (s << 13) & 0xFFFFFFFF
        s ^= s >> 17
        s ^= (s << 5) & 0xFFFFFFFF
        r.s = s
        return s / 4294967296

    def uniform(r, a, b):
        return a + (b - a) * r.random()


def keep(rows, item, most):
    rows.append(item)
    if len(rows) > most:
        del rows[0]


def rh_from(t, w):
    ps = 6.112 * math.exp(17.62 * t / (243.12 + t))
    return clamp(100 * (w / 1000 * 1013.25 / (.622 + w / 1000)) / ps, 5, 99)


class State:
    __slots__ = ("T", "W", "co2", "fan", "led", "vent", "q", "ac_w", "led_w", "fan_w", "nc", "t_change", "t_seen", "pend", "tset")

    def __init__(s, T, W):
        s.T, s.W, s.co2 = T, W, 450.0
        s.fan = s.led = s.vent = s.q = s.ac_w = s.led_w = s.fan_w = 0.0
        s.nc, s.pend, s.t_change, s.t_seen, s.tset = 0, 0, -1e9, -1e9, 26.0

    @property
    def watts(s):
        return s.ac_w + s.led_w + s.fan_w

    def copy(s):
        o = State(0, 0)
        for k in State.__slots__:
            setattr(o, k, getattr(s, k))
        return o


class Zone:
    def __init__(z, cfg):
        z.cfg = cfg
        k = TYPES[cfg["type"]]
        z.id, z.name, z.cap, z.area = cfg["id"], cfg["name"], cfg["cap"], cfg["w"] * cfg["h"]
        z.C = z.area * 3 * 1.2 * 1005 * 8          # air plus furniture and surfaces, J/K
        z.kp = z.C / 1800
        z.ua = z.area * 1.6
        z.light_w, z.eq_w, z.fan_w = z.area * k["lpd"], z.area * k["eq"], cfg["fans"] * FAN_W
        z.q_max = cfg["ac_kw"] * 1000
        z.v_code = .3 * z.area                       # ASHRAE 62.1 area part, L/s
        z.v_max = max(8.0 * z.cap, 2.5 * z.cap + z.v_code)
        z.prof, z.block = k["prof"], k["block"]
        z.n, z.override = 0, None
        z.cop_f = z.cap_f = z.fan_f = 1.0
        z.stuck = False
        z.base = z.aura = z.free = None
        z.day = dict(ac=0.0, light=0.0, fan=0.0)     # mean aura kWh per day, from history


class Engine:
    def __init__(e, site=None, seed=7, hour=10.75):
        e.rng = Rng(seed)
        e.seed = seed
        e.speed = 1
        e.hw, e.hw_age, e.hw_armed = None, 1e9, False
        e.log = []
        e.adr_log = []
        e.adr_mode = "Direct"
        e.event = e.last_event = None
        e.shed = 0.0
        e.faults = []
        e.strikes = {}
        e.load(site or sites.template("office"), hour)

    # ---------- set-up and history ----------
    def load(e, site, hour=None):
        hour = hour if hour is not None else (e.t % 86400) / 3600
        e.site = site
        e.zones = [Zone(z) for z in site["zones"]]
        e.event, e.shed, e.faults, e.strikes = None, 0.0, [], {}
        e.day0 = 1                                   # Tuesday
        e.rebuild(hour)
        fz = next((z for z in e.zones if z.cfg["type"] in ("pantry", "reception") and site["kind"] == "commercial" and z.fan_w), None)
        if fz:
            fz.fan_f = 1.28                          # one small, long-standing fault to look at
        e.say("system", None, f"{site['name']} loaded")

    def rebuild(e, hour):
        """Simulate the last 30 days, then today up to `hour`."""
        t0 = e.day0 * 86400 - DAYS * 86400
        for z in e.zones:
            z.base, z.aura, z.free = State(28, 12), State(28, 12), None
            z.day = dict(ac=0.0, light=0.0, fan=0.0)
        e.days = []
        e.t = float(t0)
        e._zero_today()
        for d in range(DAYS):
            for _ in range(86400 // HISTORY_DT):
                e._advance(HISTORY_DT, live=False)
            e.days.append(e._totals())
            e._zero_today()
        work = max(1, sum(1 for d in e.days if d["base"] > 0))
        for z in e.zones:
            for k in z.day:
                z.day[k] /= work
        e.series = []
        steps = int(hour * 3600 // 300)
        for i in range(steps):
            e._advance(300, live=False, track=False)
            e.series.append(e._point())
        e.log = []

    def _zero_today(e):
        e.today = {m: dict(ac=0.0, light=0.0, fan=0.0) for m in ("base", "aura")}

    def _totals(e):
        b, a = e.today["base"], e.today["aura"]
        return dict(base=sum(b.values()), aura=sum(a.values()), b=dict(b), a=dict(a))

    def _point(e):
        return [round((e.t % 86400) / 3600, 3), round(e.kw("base"), 2), round(e.kw("aura"), 2)]

    def kw(e, m):
        return sum(getattr(z, m).watts for z in e.zones) / 1000

    # ---------- outside world ----------
    def weather(e, t=None):
        t = e.t if t is None else t
        c = CLIMATES[e.site["climate"]]
        h, d = (t % 86400) / 3600, int(t // 86400)
        drift = 1.6 * math.sin(d * 1.7) + .9 * math.sin(d * .61)
        To = c["mean"] + drift + c["amp"] * math.cos((h - 15) / 24 * 2 * math.pi)
        return To, c["w"], c["solar"] * max(0.0, math.sin((h - 6) / 12.6 * math.pi)) if 6 < h < 18.6 else 0.0

    def comfort(e):
        """IMAC, air-conditioned buildings: neutral = 0.078 x outdoor mean + 23.25, 90% band +/- 1.5 C."""
        n = .078 * CLIMATES[e.site["climate"]]["mean"] + 23.25
        return n - 1.5, n, n + 1.5

    def is_open(e, t=None):
        t = e.t if t is None else t
        wd = int(t // 86400) % 7
        h = (t % 86400) / 3600
        return (e.site["weekend"] or wd < 5) and e.site["open"] <= h < e.site["close"]

    def _plan(e, z, t):
        """How many people the schedule puts in a room. Repeatable for a given time."""
        wd, h = int(t // 86400) % 7, (t % 86400) / 3600
        if not e.site["weekend"] and wd >= 5:
            return 0
        if e.site["kind"] == "commercial" and not e.site["open"] <= h < e.site["close"]:
            return 0
        f = z.prof[int(h) % 24]
        r = Rng(f"{e.seed}{z.id}{int(t // (2700 if z.block else 1200))}")
        if z.block:
            return 0 if r.random() > f * .62 else max(1, round(z.cap * r.uniform(.3, .85)))
        return clamp(round(z.cap * f * r.uniform(.75, 1.1)), 0, z.cap)

    # ---------- one room, one step ----------
    def _step(e, z, s, mode, dt, env, shed=0.0, n=None, use_people=True, live=False):
        To, Wo, sun = env
        site, n = e.site, z.n if n is None else n
        lo, neutral, hi = e.comfort()
        opened = e.is_open()
        cop = 3.4 * clamp(1 - .018 * (To - 35), .7, 1.25)
        if mode == "base":
            on = opened
            s.nc = n
            s.led, s.fan = (100.0, 100.0) if on else (0.0, 0.0)
            s.vent = 2.5 * z.cap + z.v_code if on else 0.0
            s.tset = site["base_setpoint"]
            ff_people = n
        else:
            # headcount must hold still for the debounce time before motors move
            if n != s.pend:
                s.pend, s.t_change = n, e.t
            settled = e.t - s.t_change >= site["debounce_s"] or dt >= site["debounce_s"]
            if settled and s.nc != s.pend:
                old, s.nc = s.nc, s.pend
                if live:
                    e.say("control", z.id, f"{old} → {s.nc} people held for {site['debounce_s']:.0f} s. Fan, cooling and air follow.")
            if n > 0:
                s.t_seen = e.t
            lit = n > 0 or (e.t - s.t_seen < site["debounce_s"] and dt < site["debounce_s"])
            on = s.nc > 0 or (opened and not z.block and n > 0)
            s.led = max(site["led_vacant"], site["led_occupied"] - 15 * shed) if lit else (site["led_vacant"] if opened else 0.0)
            if on:
                s.fan = clamp(5 * round((35 + 40 * s.nc / z.cap + 14 * (s.T - neutral)) / 5), 30, 100) * (1 - .2 * shed)
            else:
                s.fan = 0.0
            code = 2.5 * s.nc + z.v_code
            ask = code + max(0.0, s.co2 - site["co2_target"] * .85) / (site["co2_target"] * .15) * 2.5 * max(1, s.nc)
            s.vent = clamp(ask if shed < .05 else code + (ask - code) * (1 - shed), code, max(code, z.v_max)) if on else (z.v_code if opened else 0.0)
            if z.stuck and opened:
                s.vent = z.v_max
            s.tset = min(neutral + 1.5 * shed, hi) if on else hi + .8     # empty rooms drift, but not far
            ff_people = s.nc if use_people else 0
        if not z.fan_w:
            s.fan = 0.0
        s.led_w = z.light_w * s.led / 100
        rel = s.fan / 100
        s.fan_w = z.fan_w * (rel ** 3 * .95 + .05 * (rel > 0)) * (z.fan_f if mode != "base" else 1.0)
        eq = z.eq_w * (.15 + .85 * min(1.0, 1.4 * n / z.cap)) if opened or n else z.eq_w * .1
        sun_w = z.area * 14 * sun
        vent_k = 1.21 * s.vent                       # W per K
        gain = n * PERSON_S + s.led_w + s.fan_w + eq + sun_w
        cooling = mode == "base" and on or mode != "base" and (on or (opened and s.T > s.tset))
        if cooling:
            ff = ff_people * PERSON_S + s.led_w + s.fan_w + z.eq_w * .5 + sun_w + (z.ua + vent_k) * (To - s.tset)
            pull = z.kp * (s.T - s.tset) * (3 if s.T - s.tset > .6 else 1)      # full effort when far off
            s.q = clamp(ff + pull, 0.0, z.q_max * z.cap_f)
        else:
            s.q = 0.0
        latent = 3.0 * s.vent * max(0.0, Wo - COIL_W) + n * (PERSON_W - PERSON_S) if s.q > 0 else 0.0
        s.ac_w = (s.q + latent) / (cop * (z.cop_f if mode != "base" else 1.0))
        # room response, solved exactly over the step so long steps stay stable
        k = z.ua + vent_k
        Tinf = To + (gain - s.q) / k
        s.T = clamp(Tinf + (s.T - Tinf) * math.exp(-k * dt / z.C), 12, 50)
        vol = z.area * 3 * 1000                      # litres
        v = max(s.vent, .05 * z.area)
        cinf = 420 + n * 5000 / v
        s.co2 = cinf + (s.co2 - cinf) * math.exp(-v * dt / vol)
        winf, tau = (COIL_W, 900) if s.q > 0 else (Wo + n * 12 / v, vol / v)
        s.W = winf + (s.W - winf) * math.exp(-dt / tau)

    def _advance(e, dt, live=True, track=True):
        env = e.weather()
        e.t += dt
        ev = e.event if e.event and e.event["status"] == "active" else None
        node = e._node()
        for z in e.zones:
            want = z.override if z.override is not None else e._plan(z, e.t)
            if z is node:
                want = int(clamp(e.hw["headcount"], 0, 500))
            before = z.n
            if live and dt <= 10 and z is not node:
                if want != z.n and e.rng.random() < clamp((.5 if z.override is not None else .06) * dt, 0, 1):
                    z.n += 1 if want > z.n else -1
            else:
                z.n = want
            if live and z.n != before and dt <= 10:
                e.say("count", z.id, f"{'Entry' if z.n > before else 'Exit'}. Headcount {before} → {z.n}.")
            e._step(z, z.base, "base", dt, env)
            shed = e.shed if (z is not node or e.hw_armed) else 0.0
            e._step(z, z.aura, "aura", dt, env, shed=shed, live=live and dt <= 10)
            if z is node:
                e._apply_node(z)
            if z.free is not None:
                e._step(z, z.free, "aura", dt, env)
            for m in ("base", "aura"):
                s, tot = getattr(z, m), e.today[m]
                f = dt / 3.6e6
                tot["ac"] += s.ac_w * f
                tot["light"] += s.led_w * f
                tot["fan"] += s.fan_w * f
                if m == "aura" and track and not live:
                    z.day["ac"] += s.ac_w * f
                    z.day["light"] += s.led_w * f
                    z.day["fan"] += s.fan_w * f
        if ev:
            f = dt / 3600
            free, now = e.kw("free"), e.kw("aura")
            ev["free_kwh"] += free * f
            ev["act_kwh"] += now * f
            for key, attr in (("Cooling", "ac_w"), ("Fans", "fan_w"), ("Lights", "led_w")):
                ev["by"][key] += sum(getattr(z.free, attr) - getattr(z.aura, attr) for z in e.zones) / 1000 * f
            ev["now"] = [round(free, 3), round(now, 3)]
            cut = 1 - now / free if free > .01 else 0
            e.shed = clamp(e.shed + (ev["target"] / 100 - cut) * 2.5 * min(1, dt / 10), 0, 1)
            if e.t >= ev["end"]:
                e._end_event("completed")
        elif e.shed > 0:
            e.shed = max(0.0, e.shed - dt / 300)

    # ---------- real node ----------
    def _node(e):
        if e.hw is None or e.hw_age > 10:
            return None
        return next((z for z in e.zones if z.cfg["node"]), None)

    def hw_update(e, p):
        e.hw, e.hw_age = p, 0.0

    def _apply_node(e, z):
        s, h = z.aura, e.hw
        for key, attr, lo, hi in (("temp_c", "T", 0, 60), ("co2_ppm", "co2", 300, 10000), ("fan_pct", "fan", 0, 100), ("led_pct", "led", 0, 100)):
            v = h.get(key)
            if isinstance(v, (int, float)) and not isinstance(v, bool) and v == v:
                setattr(s, attr, float(clamp(v, lo, hi)))

    # ---------- faults ----------
    def inject(e, kind, zid):
        z = next((z for z in e.zones if z.id == zid), None)
        if not z or kind not in FAULTS:
            return
        if kind == "leak":
            z.cop_f, z.cap_f = .71, .7
        elif kind == "cop":
            z.cop_f = .82
        elif kind == "damper":
            z.stuck = True
        elif kind == "fan":
            z.fan_f = 1.28
        e.say("fault", z.id, "Simulated fault injected. Waiting for diagnostics to notice.")

    def fix(e, fid):
        f = next((f for f in e.faults if f["id"] == fid), None)
        if not f:
            return
        z = next(z for z in e.zones if z.id == f["zone"])
        if f["kind"] in ("leak", "cop"):
            z.cop_f = z.cap_f = 1.0
        elif f["kind"] == "damper":
            z.stuck = False
        else:
            z.fan_f = 1.0
        e.faults.remove(f)
        e.say("fault", z.id, f"{FAULTS[f['kind']]['title']} marked fixed")

    def _diagnose(e):
        """Reads only what meters would show: COP, delivered cooling, air flow and fan watts."""
        for z in e.zones:
            noise = lambda: 1 + e.rng.uniform(-.015, .015)
            cop, cap = z.cop_f * noise(), z.cap_f * noise()
            found = {
                "leak": cop < .88 and cap < .88,
                "cop": cop < .88 and cap >= .88,
                "damper": z.stuck and e.is_open(),
                "fan": z.fan_f * noise() > 1.12 and z.fan_w > 0,
            }
            for kind, bad in found.items():
                key = f"{kind}-{z.id}"
                e.strikes[key] = e.strikes.get(key, 0) + 1 if bad else 0
                have = any(f["id"] == key for f in e.faults)
                if e.strikes[key] >= 3 and not have:       # three readings in a row
                    if kind in ("leak", "cop"):
                        e.faults = [f for f in e.faults if not (f["zone"] == z.id and f["kind"] in ("leak", "cop"))]
                    e.faults.append(e._fault(kind, z))
                    e.say("fault", z.id, FAULTS[kind]["title"])
        e.faults.sort(key=lambda f: -f["rs"])

    def _fault(e, kind, z):
        s = z.aura
        r = Rng(z.id + kind)
        ramp = [clamp((i - 3) / 10, 0, 1) for i in range(14)]
        if kind in ("leak", "cop"):
            good, bad = 3.4, 3.4 * z.cop_f
            kwh = z.day["ac"] * (1 / z.cop_f - 1)
            why = ("Uses normal power but delivers less cooling" if kind == "leak" else "Delivers full cooling but uses more power")
        elif kind == "damper":
            To, Wo, _ = e.weather(e.day0 * 86400 + 14 * 3600)
            good = 2.5 * z.cap * .35 + z.v_code
            bad = z.v_max
            h = e.site["close"] - e.site["open"]
            kwh = (bad - good) * (1.21 * max(0, To - 26) + 3 * max(0, Wo - COIL_W)) / 3.3 * h * .8 / 1000
            why = "Air flow stays high when the command is low"
            ramp = [0] * 9 + [1] * 5
        else:
            good = z.fan_w * .4
            bad = good * z.fan_f
            kwh = z.day["fan"] * (z.fan_f - 1)
            why = "Draws more than its learned curve at the same speed"
        trend = [round(good + (bad - good) * k * r.uniform(.96, 1.04) + good * r.uniform(-.008, .008), 2) for k in ramp]
        rs = kwh * e.site["tariff"]
        return dict(id=f"{kind}-{z.id}", kind=kind, zone=z.id, room=z.name, title=FAULTS[kind]["title"], part=FAULTS[kind]["part"],
                    unit=FAULTS[kind]["unit"], why=why, good=round(good, 2), now=trend[-1], trend=trend,
                    kwh=round(kwh, 2), rs=round(rs, 1))

    # ---------- grid events ----------
    def start_event(e, target, minutes, source="direct"):
        if e.event and e.event["status"] == "active":
            e._end_event("replaced")
        for z in e.zones:
            z.free = z.aura.copy()
        e.event = dict(status="active", target=float(clamp(target, 1, 30)), start=e.t, end=e.t + clamp(minutes, 1, 240) * 60,
                       free_kwh=0.0, act_kwh=0.0, by=dict(Cooling=0.0, Fans=0.0, Lights=0.0), now=[e.kw("aura")] * 2, source=source, trace=[])
        e.say("grid", None, f"Peak event started. Target cut {target:.0f}%.")

    def _end_event(e, status):
        ev = e.event
        ev["status"], ev["end"] = status, e.t
        for z in e.zones:
            z.free = None
        saved = ev["free_kwh"] - ev["act_kwh"]
        ev["cut"] = round(100 * saved / ev["free_kwh"], 1) if ev["free_kwh"] else 0
        e.last_event, e.event = ev, None
        e.say("grid", None, f"Event {status}. {saved:.2f} kWh avoided, {ev['cut']:.1f}% below normal.")

    def cancel_event(e):
        if e.event:
            e._end_event("cancelled")

    def adr(e, way, name, text):
        keep(e.adr_log, dict(t=e.clock(True), way=way, name=name, text=text), 30)

    # ---------- running ----------
    def tick(e, real=1.0):
        """Advance by `real` seconds of wall time."""
        e.hw_age += real
        left = real * e.speed
        sub = 1.0 if e.speed <= 1 else 5.0 if e.speed <= 60 else 30.0
        while left > 1e-6:
            dt = min(sub, left)
            slot = int(e.t // 300)
            e._advance(dt)
            left -= dt
            if int(e.t // 300) != slot:
                e.series.append(e._point())
            if e.t % 86400 < dt:
                e.days = (e.days + [e._totals()])[-DAYS:]
                e._zero_today()
                e.series, e.day0 = [], e.day0 + 1
        if e.event:
            e.event["trace"] = (e.event["trace"] + [e.event["now"]])[-240:]
        h = (e.t % 86400) / 3600
        if e.site["kind"] == "commercial" and h > min(23.5, e.site["close"] + .6) and not e.event:
            e.set_time(e.site["open"] + .5, next_day=True)
        e._diagnose()

    def set_time(e, hour, next_day=False):
        hour = clamp(float(hour), 0, 23.9)
        e.cancel_event()
        e.shed = 0.0
        if next_day:
            while True:                              # finish today, then skip closed days
                while e.t % 86400 or e.t // 86400 == e.day0:
                    e._advance(min(HISTORY_DT, 86400 - e.t % 86400), live=False, track=False)
                e.days = (e.days + [e._totals()])[-DAYS:]
                e._zero_today()
                e.day0 += 1
                if e.site["weekend"] or e.day0 % 7 < 5:
                    break
        else:
            e.t = e.day0 * 86400.0
            e._zero_today()
        e.series = []
        for _ in range(int(hour * 12)):
            e._advance(300, live=False, track=False)
            e.series.append(e._point())

    def command(e, c):
        """Everything the dashboard can ask for. Returns an error string or None."""
        try:
            k = c.get("cmd")
            if k == "speed":
                e.speed = int(c["value"]) if int(c["value"]) in (1, 10, 60, 300) else 1
            elif k == "time":
                e.set_time(c["value"])
            elif k == "climate" and c["value"] in CLIMATES:
                e.site["climate"] = c["value"]
                e.load(e.site)
            elif k == "people":
                z = next(z for z in e.zones if z.id == c["zone"])
                z.override = None if c["value"] is None else int(clamp(int(c["value"]), 0, z.cap * 2))
            elif k == "event":
                e.start_event(float(c["target"]), float(c["minutes"]))
            elif k == "event_cancel":
                e.cancel_event()
            elif k == "inject":
                e.inject(c["kind"], c["zone"])
            elif k == "fix":
                e.fix(c["id"])
            elif k == "template" and c["value"] in sites.TEMPLATES:
                e.load(sites.template(c["value"]), 10.75)
            elif k == "site":
                e.load(sites.clean(c["value"]))
            else:
                return "That action is not available."
        except (KeyError, ValueError, TypeError, StopIteration, OverflowError):
            return "That action could not be read."
        return None

    # ---------- what the dashboard sees ----------
    def clock(e, sec=False):
        s = int(e.t % 86400)
        return f"{s//3600:02d}:{s//60%60:02d}" + (f":{s%60:02d}" if sec else "")

    def say(e, kind, zone, text):
        keep(e.log, dict(t=e.clock(True), kind=kind, zone=zone, text=text), 60)

    def forecast(e, z):
        env = e.weather()
        a, b = z.aura.copy(), z.aura.copy()
        a.nc = a.pend = b.nc = b.pend = z.n
        shed = e.shed
        A, B = [round(a.T, 2)], [round(b.T, 2)]
        for i in range(1, 31):
            e._step(z, a, "aura", 60, env, shed=shed)
            e._step(z, b, "aura", 60, env, shed=shed, use_people=False)
            if i % 3 == 0:
                A.append(round(a.T, 2))
                B.append(round(b.T, 2))
        return A, B

    def snapshot(e):
        To, Wo, _ = e.weather()
        lo, neutral, hi = e.comfort()
        node = e._node()
        zs = []
        for z in e.zones:
            s = z.aura
            A, B = e.forecast(z)
            zs.append(dict(id=z.id, n=z.n, cap=z.cap, t=round(s.T, 1), rh=round(rh_from(s.T, s.W)), co2=round(s.co2),
                           fan=round(s.fan), led=round(s.led), damper=round(90 * clamp(s.vent / z.v_max, 0, 1)),
                           vent=round(s.vent), set=round(s.tset, 1), heat=round(z.n * PERSON_W),
                           w=[round(s.ac_w), round(s.led_w), round(s.fan_w)], bw=[round(z.base.ac_w), round(z.base.led_w), round(z.base.fan_w)],
                           hold=max(0, round(e.site["debounce_s"] - (e.t - s.t_change))) if s.pend != s.nc else 0,
                           auto=z.override is None, src="hardware" if z is node else "simulated", fa=A, fb=B))
            if z is node and isinstance(e.hw.get("rh_pct"), (int, float)):
                zs[-1]["rh"] = round(clamp(e.hw["rh_pct"], 0, 100))
        tot = e._totals()
        month = e.days + [tot]
        split = {k: [round(sum(d["b"][k] for d in month), 1), round(sum(d["a"][k] for d in month), 1)] for k in ("ac", "light", "fan")}
        ev = None
        if e.event:
            ev = {k: e.event[k] for k in ("status", "target", "now", "source")}
            ev.update(left=max(0, round(e.event["end"] - e.t)), total=round(e.event["end"] - e.event["start"]), saved=round(e.event["free_kwh"] - e.event["act_kwh"], 3),
                      by={k: round(v, 3) for k, v in e.event["by"].items()}, trace=e.event["trace"])
        last = None
        if e.last_event:
            L = e.last_event
            last = dict(status=L["status"], cut=L["cut"], target=L["target"], saved=round(L["free_kwh"] - L["act_kwh"], 2),
                        by={k: round(v, 3) for k, v in L["by"].items()}, minutes=round((L["end"] - L["start"]) / 60))
        hw = None
        if e.hw is not None:
            hw = dict(online=e.hw_age <= 10, age=round(e.hw_age), armed=e.hw_armed, co2_kind=str(e.hw.get("co2_kind", ""))[:12],
                      rssi=e.hw.get("rssi") if isinstance(e.hw.get("rssi"), (int, float)) else None,
                      fan_w=e.hw.get("fan_w") if isinstance(e.hw.get("fan_w"), (int, float)) else None)
        return dict(clock=e.clock(), day=WEEK[int(e.t // 86400) % 7], hour=round((e.t % 86400) / 3600, 3), speed=e.speed, open=e.is_open(),
                    site=e.site, out=dict(t=round(To, 1), rh=round(rh_from(To, Wo))), comfort=[round(lo, 1), round(neutral, 1), round(hi, 1)],
                    kw=[round(e.kw("base"), 2), round(e.kw("aura"), 2)], people=sum(z.n for z in e.zones), cap=sum(z.cap for z in e.zones),
                    today=[round(tot["base"], 2), round(tot["aura"], 2)], zones=zs, series=e.series + [e._point()],
                    days=[[round(d["base"], 1), round(d["aura"], 1)] for d in e.days], split=split,
                    event=ev, last=last, adr=list(e.adr_log), adr_mode=e.adr_mode, faults=e.faults, log=list(e.log)[-40:], hw=hw)

    def csv(e):
        rows = ["hour,baseline_kw,auragrid_kw"] + [f"{a},{b},{c}" for a, b, c in e.series]
        rows += ["", "day,baseline_kwh,auragrid_kwh"] + [f"{i-len(e.days)},{d['base']:.2f},{d['aura']:.2f}" for i, d in enumerate(e.days)]
        return "\n".join(rows) + "\n"
