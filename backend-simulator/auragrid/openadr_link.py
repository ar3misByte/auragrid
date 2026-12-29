"""Mock utility (VTN) and building gateway (VEN), talking real OpenADR 2.0b over local HTTP.

The dashboard asks the utility to publish an event. The gateway only learns of it by polling,
decides to opt in, and hands the cut to the engine. If either side cannot start, the engine
still accepts events directly and the dashboard says so.
"""
import asyncio
import logging
from datetime import datetime, timedelta, timezone

log = logging.getLogger("auragrid.openadr")
LEVELS = {1: 5, 2: 10, 3: 15}        # OpenADR SIMPLE signal level -> requested cut in percent


class Link:
    def __init__(s, engine, port=8091):
        s.e, s.port, s.ready = engine, port, False
        s.server = s.client = None
        s.speed_at_send = 1

    async def start(s):
        try:
            from openleadr import OpenADRClient, OpenADRServer
            from openleadr import enums
            s.enums = enums
            s.server = OpenADRServer(vtn_id="mock-utility", http_host="127.0.0.1", http_port=s.port,
                                     requested_poll_freq=timedelta(seconds=2))
            s.server.add_handler("on_create_party_registration", s._register)
            s.server.add_handler("on_register_report", s._register_report)
            await s.server.run_async()
            s.client = OpenADRClient(ven_name="auragrid-gateway", vtn_url=f"http://127.0.0.1:{s.port}/OpenADR2/Simple/2.0b")
            s.client.add_handler("on_event", s._on_event)
            s.client.add_report(callback=s._kw, report_name="TELEMETRY_USAGE", report_specifier_id="auragrid-power",
                                resource_id="building", measurement="powerReal", unit="W", scale="none",
                                sampling_rate=timedelta(seconds=10))
            await s.client.run()
            s.ready = True
            s.e.adr_mode = "OpenADR 2.0b"
            s.e.adr("in", "oadrCreatedPartyRegistration", "Gateway registered with the utility")
        except Exception as ex:
            log.warning("OpenADR did not start, using direct events: %s", ex)
            s.e.adr_mode = "Direct"

    async def stop(s):
        for x in (s.client, s.server):
            try:
                if x:
                    await x.stop()
            except Exception:
                pass

    async def _register(s, info):
        return ("ven-auragrid", "reg-auragrid") if info.get("ven_name") == "auragrid-gateway" else False

    async def _register_report(s, ven_id, resource_id, measurement, unit, scale, min_sampling_interval, max_sampling_interval):
        return s._on_report, max(min_sampling_interval, timedelta(seconds=10))

    async def _on_report(s, data):
        if s.e.event and data:
            s.e.adr("out", "oadrUpdateReport", f"Reported {data[-1][1] / 1000:.2f} kW")

    async def _kw(s):
        return round(s.e.kw("aura") * 1000)

    def send(s, level, minutes):
        """Publish an event. Simulated time may run faster than the clock on the wall."""
        s.speed_at_send = s.e.speed
        s.minutes = minutes
        wall = timedelta(seconds=max(5, minutes * 60 / s.speed_at_send))
        s.server.add_event(ven_id="ven-auragrid", signal_name="SIMPLE", signal_type="level",
                           intervals=[{"dtstart": datetime.now(timezone.utc), "duration": wall, "signal_payload": float(level)}],
                           callback=s._answered, target={"resource_id": "building"})
        s.e.adr("out", "oadrDistributeEvent", f"Utility asks for level {level}, {LEVELS[level]}% for {minutes:g} min")

    async def _answered(s, ven_id, event_id, opt_type):
        s.e.adr("in", "oadrCreatedEvent", "Gateway opted in" if opt_type == "optIn" else "Gateway opted out")

    async def _on_event(s, event):
        try:
            level = int(float(event["event_signals"][0]["intervals"][0]["signal_payload"]))
            status = event["event_descriptor"].get("event_status")
        except (KeyError, IndexError, TypeError, ValueError):
            return "optOut"
        if level not in LEVELS or status in ("completed", "cancelled"):
            return "optOut"
        s.e.start_event(LEVELS[level], s.minutes, "OpenADR 2.0b")
        return "optIn"
