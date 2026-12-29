"""Building templates, room defaults and validation of anything a visitor can edit."""
import json

# lighting W/m2, plug load W/m2, hourly occupancy fraction (24 values), style of use
_WORK = [0]*8 + [.25, .7, .85, .85, .75, .5, .8, .85, .8, .7, .45, .15, .05, 0, 0, 0]
_LOBBY = [0]*8 + [.5, .6, .4, .35, .4, .4, .35, .35, .35, .5, .5, .2, .1, 0, 0, 0]
_LUNCH = [0]*8 + [.2, .3, .35, .3, .5, .9, .5, .2, .4, .35, .1, .05, 0, 0, 0, 0]
_SLEEP = [.9]*6 + [.7, .4, .1, 0, 0, 0, 0, .1, .2, .1, 0, 0, .1, .2, .3, .5, .8, .9]
_LIVE = [0]*6 + [.2, .4, .5, .4, .3, .3, .4, .5, .4, .3, .4, .5, .7, .8, .8, .7, .3, .1]
_COOK = [0]*6 + [.5, .7, .5, .2, .1, .4, .6, .3, .1, 0, .2, .2, .5, .7, .5, .1, 0, 0]
TYPES = {
    "office":    dict(label="Open office", lpd=8, eq=10, prof=_WORK, block=False),
    "meeting":   dict(label="Meeting room", lpd=9, eq=5, prof=_WORK, block=True),
    "training":  dict(label="Training room", lpd=9, eq=5, prof=_WORK, block=True),
    "reception": dict(label="Reception", lpd=8, eq=4, prof=_LOBBY, block=False),
    "pantry":    dict(label="Pantry", lpd=7, eq=14, prof=_LUNCH, block=False),
    "cabin":     dict(label="Cabin", lpd=8, eq=8, prof=_WORK, block=True),
    "retail":    dict(label="Retail floor", lpd=12, eq=4, prof=_LOBBY, block=False),
    "bedroom":   dict(label="Bedroom", lpd=5, eq=2, prof=_SLEEP, block=False),
    "living":    dict(label="Living room", lpd=6, eq=5, prof=_LIVE, block=False),
    "kitchen":   dict(label="Kitchen", lpd=6, eq=12, prof=_COOK, block=False),
}


def _z(id, name, type, x, y, w, h, cap, node=False, **k):
    a = w * h
    return dict(id=id, name=name, type=type, x=x, y=y, w=w, h=h, cap=cap, node=node,
                ac_kw=k.get("ac_kw", round(max(1.5, a * .11 + cap * .13), 1)),
                fans=k.get("fans", max(1, round(a / 14))))


_COMMON = dict(climate="composite", co2_target=1000, debounce_s=10, led_occupied=85, led_vacant=10,
               base_setpoint=24.0)
TEMPLATES = {
    "office": dict(_COMMON, template="office", name="Office floor", kind="commercial", w=26, h=16, tariff=9.0,
                   open=8, close=20, weekend=False, zones=[
        _z("Z1", "Open office", "office", 0, 0, 14, 9, 26),
        _z("Z2", "Training room", "training", 15.5, 0, 10.5, 7, 24),
        _z("Z3", "Conference room", "meeting", 0, 10.5, 7, 5.5, 12, node=True),
        _z("Z4", "Meeting room", "meeting", 7, 10.5, 5, 5.5, 8),
        _z("Z5", "Pantry", "pantry", 12, 10.5, 5.5, 5.5, 12),
        _z("Z6", "Reception", "reception", 17.5, 8.5, 8.5, 7.5, 10)]),
    "retail": dict(_COMMON, template="retail", name="Retail store", kind="commercial", w=22, h=14, tariff=9.5,
                   open=10, close=21, weekend=True, zones=[
        _z("Z1", "Sales floor", "retail", 0, 0, 14, 9.5, 36),
        _z("Z2", "Checkout", "reception", 0, 9.5, 9, 4.5, 10, node=True),
        _z("Z3", "Fitting area", "retail", 15.5, 0, 6.5, 6, 8),
        _z("Z4", "Staff room", "pantry", 15.5, 7.5, 6.5, 6.5, 8)]),
    # the flat from the team's own floor plan, nodes E1 to E5
    "home": dict(_COMMON, template="home", name="Two-bedroom home", kind="home", w=9.5, h=8.4, tariff=7.0,
                 open=6, close=24, weekend=True, zones=[
        _z("E1", "Bedroom 1", "bedroom", 0, 0, 3.6, 3, 2, fans=1),
        _z("E2", "Bedroom 2", "bedroom", 0, 4.9, 3.6, 3.5, 2, fans=1),
        _z("E3", "Kitchen", "kitchen", 5.3, 0, 4.2, 2.5, 3, fans=1),
        _z("E5", "Dining", "living", 5.3, 2.5, 4.2, 2.4, 4, fans=1),
        _z("E4", "Living room", "living", 5.3, 4.9, 4.2, 3.5, 6, node=True, fans=1)]),
}
CLIMATES = {  # peak-summer design day: mean C, half swing, moisture g/kg, solar 0..1
    "warm-humid": dict(label="Warm-humid", city="Chennai", mean=32.5, amp=4.0, w=20.5, solar=.8),
    "composite":  dict(label="Composite", city="Delhi", mean=34.5, amp=6.0, w=14.0, solar=.95),
    "hot-dry":    dict(label="Hot-dry", city="Jodhpur", mean=36.0, amp=7.0, w=9.5, solar=1.0),
}


def template(name):
    return json.loads(json.dumps(TEMPLATES.get(name, TEMPLATES["office"])))      # a fresh copy


def clean(raw):
    """Clamp a site sent by a browser. Unknown keys are dropped, so nothing unexpected is stored."""
    def num(v, lo, hi, d):
        try:
            v = float(v)
        except (TypeError, ValueError):
            return d
        return min(hi, max(lo, v)) if v == v else d
    raw = raw if isinstance(raw, dict) else {}
    base = template(raw.get("template") if isinstance(raw.get("template"), str) else "office")
    s = dict(base)
    s["name"] = str(raw.get("name", base["name"]))[:40].strip() or base["name"]
    for k, lo, hi in (("w", 6, 60), ("h", 5, 40), ("tariff", 1, 40), ("open", 0, 23), ("close", 1, 24),
                      ("co2_target", 700, 1500), ("debounce_s", 2, 60), ("led_occupied", 40, 100),
                      ("led_vacant", 0, 40), ("base_setpoint", 18, 28)):
        s[k] = num(raw.get(k), lo, hi, base[k])
    s["close"] = max(s["close"], s["open"] + 1)
    s["weekend"] = bool(raw.get("weekend", base["weekend"]))
    s["climate"] = raw.get("climate") if raw.get("climate") in CLIMATES else "composite"
    zones, seen, node = [], set(), False
    for i, z in enumerate((raw.get("zones") if isinstance(raw.get("zones"), list) else [])[:12]):
        if not isinstance(z, dict):
            continue
        zid = str(z.get("id", ""))[:6]
        if not zid or zid in seen:
            zid = next(f"Z{n}" for n in range(1, 40) if f"Z{n}" not in seen)
        seen.add(zid)
        w, h = num(z.get("w"), 2, s["w"], 4), num(z.get("h"), 2, s["h"], 4)
        t = z.get("type") if z.get("type") in TYPES else "office"
        q = dict(id=zid, name=str(z.get("name", ""))[:28].strip() or f"Room {i+1}", type=t, w=w, h=h,
                 x=num(z.get("x"), 0, s["w"] - w, 0), y=num(z.get("y"), 0, s["h"] - h, 0),
                 cap=int(num(z.get("cap"), 1, 200, 4)), ac_kw=num(z.get("ac_kw"), .5, 80, 3.5),
                 fans=int(num(z.get("fans"), 0, 40, 1)), node=bool(z.get("node")) and not node)
        node = node or q["node"]
        zones.append(q)
    s["zones"] = zones or base["zones"]
    return s
