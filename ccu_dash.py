#!/usr/bin/env python3
"""
ccu_dash.py - Browser bench dashboard for the Gen 5 BMW iX CCU
(supports --variant ccu01 [default, Panasonic 11 kW] and --variant ccu02 [Delta 22/11 kW]).

Default port: 8767 (non-conflicting with reme_dash 8765 and obc2_dash 8766).
"""

import argparse
import csv
import io
import json
import os
import signal
import sys
import threading
import time
import webbrowser
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import ccu_bench as cb  # noqa: E402

DEFAULT_PORT = 8767
RING_LIMIT = 20000
RECORD_LIMIT = 200000
STATIC_DIR = os.path.join(HERE, "dash_static")


class CcuDashApp:
    """Server state behind the HTTP API and live CAN controller."""

    def __init__(self, args):
        self.args = args
        self.source = "demo" if args.demo else "live"
        self.lock = threading.Lock()
        self.t0 = time.monotonic()

        self.armed = False
        self.bus_error = ""
        self.recording = False
        self.ring = deque(maxlen=RING_LIMIT)
        self.record_rows = []
        self.events = deque(maxlen=40)

        self.state = cb.BenchState(
            variant=args.variant,
            allow_dcdc=False,
            allow_obc=False,
            allow_ccs=False,
            enable_hv32=False,
            p01_variant=args.p01_variant,
        )
        self.status = cb.CcuStatus()
        self.ctrl = None
        self.last_dtcs = []
        self._start_controller(transmit=False)

    def log_event(self, text):
        ts = time.strftime("%H:%M:%S")
        with self.lock:
            self.events.append("[%s] %s" % (ts, text))

    def _on_frame(self, ts, bus_name, direction, can_id, data):
        row = (ts - self.t0, bus_name, direction, can_id, bytes(data))
        with self.lock:
            self.ring.append(row)
            if self.recording and len(self.record_rows) < RECORD_LIMIT:
                self.record_rows.append(row)

    def _start_controller(self, transmit):
        if self.ctrl is not None:
            self.ctrl.safe_shutdown(disable_cycles=3 if self.armed else 0)
            self.ctrl = None
        self.bus_error = ""
        try:
            mock = (self.source == "demo")
            ae_bus = cb.open_can_bus(
                self.args.ae_can, cb.BUS_AE, is_fd=True, mock=mock,
                listen_only=(not transmit), variant=self.state.variant,
            )
            sec_bus = None
            if not self.args.no_sec_can:
                sec_bus = cb.open_can_bus(
                    self.args.sec_can, cb.BUS_SEC, is_fd=False, mock=mock,
                    listen_only=(not transmit), variant=self.state.variant,
                )
            self.ctrl = cb.CcuBenchController(
                ae_bus=ae_bus, sec_bus=sec_bus, state=self.state, status=self.status,
                transmit_enabled=transmit, mock=mock, on_frame=self._on_frame,
            )
            self.ctrl.start()
            self.armed = bool(transmit)
        except Exception as exc:
            self.bus_error = str(exc)
            self.armed = False
            self.log_event("Bus open error: %s" % exc)

    def arm_tx(self, on):
        want = bool(on)
        if want == self.armed:
            return
        if not want:
            self.state.safe_disable()
            self.state.set_ccs(active=False)
            self.log_event("Disarming TX (safe disable sent)")
        else:
            self.state.safe_disable()
            self.log_event("TX armed: sending 0x510 CanNm wake every 200 ms on AE_CAN_FD")
        self._start_controller(transmit=want)

    def estop(self):
        self.state.safe_disable()
        with self.state.lock:
            self.state.allow_dcdc = False
            self.state.allow_obc = False
            self.state.allow_ccs = False
            self.state.ccs_tx_on = False
        self.log_event("E-STOP: LV DC-DC off, OBC standby, CCS BMS stopped (0 A)")

    def run_uds_id(self):
        if self.ctrl is None or self.ctrl.ae_bus is None:
            raise RuntimeError("AE_CAN_FD bus is not open")
        if not self.armed:
            self.arm_tx(True)
            time.sleep(0.25)
        self.log_event("Running Step 1 UDS identity & DTC query (0x6F1 -> 0x63A)")
        res = self.ctrl.query_uds_identity(timeout=1.5)
        self.log_event("UDS query complete (%d items)" % len(res))
        return res

    def run_uds_sweep(self):
        if self.ctrl is None or self.ctrl.ae_bus is None:
            raise RuntimeError("AE_CAN_FD bus is not open")
        if not self.armed:
            self.arm_tx(True)
            time.sleep(0.25)
        self.log_event("Running bench DID sweep (%d DIDs)" % len(cb.UDS_SWEEP_DIDS))
        res = self.ctrl.query_uds_sweep(timeout=0.5)
        dtcs = self.ctrl.query_uds_dtcs()
        self.last_dtcs = dtcs or []
        self.log_event("DID sweep complete; %d active DTCs" % len(self.last_dtcs))
        return res, self.last_dtcs

    # --- Diagnostics panel -------------------------------------------------
    def _diag_ready(self):
        """Make sure the AE bus is open and transmit is armed before a UDS request."""
        if self.ctrl is None or self.ctrl.ae_bus is None:
            raise RuntimeError("AE_CAN_FD bus is not open")
        if not self.armed:
            self.arm_tx(True)
            time.sleep(0.25)

    def diag_identify(self):
        """Read the ECU identity DIDs and return a list of tidy rows."""
        self._diag_ready()
        rows = [self.ctrl.read_did(d) for d in cb.DIAG_IDENTITY_DIDS]
        self.log_event("Diagnostics: ECU identify (%d DIDs)" % len(rows))
        return rows

    def diag_read_dtcs(self):
        """Read active DTCs (19 02 FF) with group labels and status flags."""
        self._diag_ready()
        dtcs = self.ctrl.query_uds_dtcs()
        if dtcs is None:
            raise RuntimeError("No reply to DTC read (19 02 FF)")
        self.last_dtcs = dtcs
        self.log_event("Diagnostics: %d active DTCs" % len(dtcs))
        return dtcs

    def diag_clear_dtcs(self):
        """Clear all DTCs (14 FF FF FF), then read them again."""
        self._diag_ready()
        ok, msg = self.ctrl.clear_dtcs()
        self.log_event("Diagnostics: clear DTCs -> %s" % msg)
        dtcs = self.ctrl.query_uds_dtcs() or []
        self.last_dtcs = dtcs
        return ok, msg, dtcs

    def diag_sweep(self):
        """Run the bench DID sweep as structured rows, plus a DTC read."""
        self._diag_ready()
        rows = [self.ctrl.read_did(d, timeout=0.5) for d in cb.UDS_SWEEP_DIDS]
        dtcs = self.ctrl.query_uds_dtcs() or []
        self.last_dtcs = dtcs
        self.log_event("Diagnostics: bench sweep %d DIDs, %d DTCs" % (len(rows), len(dtcs)))
        return rows, dtcs

    def diag_read_did(self, text):
        """Read one DID typed by the user as hex (ValueError if not valid hex)."""
        did = cb.parse_hex_did(text)
        self._diag_ready()
        return self.ctrl.read_did(did)

    def bus_status(self):
        now = time.monotonic()
        res = {}
        with self.status.lock:
            items = list(self.status.frames.items())
        for bus in (cb.BUS_AE, cb.BUS_SEC):
            last = None
            count = 0
            for (b, _cid), f in items:
                if b == bus:
                    count += f["count"]
                    last = f["t"] if last is None else max(last, f["t"])
            age = None if last is None else round(now - last, 1)
            res[bus] = dict(rx=count, age=age, live=(age is not None and age < 3.0))
        return res

    def snapshot(self):
        now = time.monotonic()
        vp = self.state.profile
        cand_ae = set(vp["candidate_ae_tx"])
        cand_sec = set(vp["candidate_sec_tx"])
        with self.state.lock:
            cmd = dict(
                allow_dcdc=self.state.allow_dcdc,
                allow_obc=self.state.allow_obc,
                allow_ccs=self.state.allow_ccs,
                enable_hv32=self.state.enable_hv32,
                p01_variant=self.state.p01_variant,
                dcdc_tx_on=self.state.dcdc_tx_on,
                dcdc_vset_v=round(self.state.dcdc_vset_v, 2),
                dcdc_enable_mode=self.state.dcdc_enable_mode,
                obc_tx_on=self.state.obc_tx_on,
                obc_ac_limit_a=round(self.state.obc_ac_limit_a, 1),
                obc_ac_sna=self.state.obc_ac_sna,
                obc_2e2_mode=self.state.obc_2e2_mode,
                obc_2e2_limit0=round(self.state.obc_2e2_limit0, 1),
                obc_2e2_limit1=round(self.state.obc_2e2_limit1, 1),
                obc_2e2_limit2=round(self.state.obc_2e2_limit2, 1),
                obc_2e2_pct=self.state.obc_2e2_pct,
                ccs_tx_on=self.state.ccs_tx_on,
                ccs_pack_v=round(self.state.ccs_pack_v, 1),
                ccs_pack_i_a=round(self.state.ccs_pack_i_a, 1),
                ccs_i_lim_a=round(self.state.ccs_i_lim_a, 1),
                ccs_soc_pct=round(self.state.ccs_soc_pct, 1),
                ccs_temp_c=round(self.state.ccs_temp_c, 1),
            )
        with self.status.lock:
            rx_frames = []
            for (bus, cid), f in sorted(self.status.frames.items()):
                is_cand = (cid in cand_ae) if bus == cb.BUS_AE else (cid in cand_sec)
                rx_frames.append(dict(
                    bus=bus,
                    id_hex="0x%03X" % cid,
                    dlc=len(f["data"]),
                    count=f["count"],
                    age=round(now - f["t"], 1),
                    data_hex=cb.hexstr(f["data"]),
                    candidate=is_cand,
                ))
            changes = [
                dict(
                    age=round(now - t, 1),
                    bus=bus,
                    id_hex="0x%03X" % cid,
                    changed=chg,
                    new_hex=new_h,
                )
                for (t, bus, cid, chg, _old_h, new_h) in self.status.byte_changes[-20:]
            ]
            uds = dict(self.status.uds_results)
            nm_53a = self.status.nm_53a
            alive_5ba = self.status.alive_5ba
            tx_08a = self.status.tx_08a
            tx_32b = self.status.tx_32b

        return dict(
            source=self.source,
            armed=self.armed,
            mode_label=("DEMO" if self.source == "demo" else ("TX ARMED" if self.armed else "LISTEN-ONLY")),
            variant=dict(
                key=vp["key"],
                name=vp["name"],
                manufacturer=vp["manufacturer"],
                model_match=vp["model_match"],
                swfl=vp["swfl"],
                dcdc_enable_bit=vp["dcdc_enable_bit"],
                default_p01_variant=vp["default_p01_variant"],
            ),
            awake=self.status.is_awake(now=now),
            ae_can=self.args.ae_can,
            sec_can=(None if self.args.no_sec_can else self.args.sec_can),
            buses=self.bus_status(),
            bus_error=self.bus_error,
            recording=self.recording,
            recorded_frames=len(self.record_rows),
            cmd=cmd,
            limits=dict(
                dcdc_v=[vp["dcdc_vset_min_v"], vp["dcdc_vset_max_v"]],
                dcdc_max_a=vp["dcdc_max_a"],
                obc_rated_kw=vp["obc_rated_kw"],
                obc_ac_a=[vp["obc_ac_min_a"], vp["obc_ac_1ph_max_a"]],
                obc_ac_3ph_max_a=vp["obc_ac_3ph_max_a"],
                obc_ac_mode2_a=vp["obc_ac_mode2_a"],
                hv_dc_v=[vp["hv_dc_min_v"], vp["hv_dc_max_v"]],
                hv_dc_max_a=vp["hv_dc_max_a"],
                ccs_max_v=vp["ccs_max_v"],
                ccs_cont_a=vp["ccs_cont_a"],
                ccs_max_a=vp["ccs_max_a"],
                ccs_max_kw=vp["ccs_max_kw"],
                obc_limit=[cb.OBC_2E2_LIMIT_MIN, cb.OBC_2E2_LIMIT_MAX],
                obc_pct=[cb.OBC_2E2_PCT_MIN, cb.OBC_2E2_PCT_MAX],
            ),
            nm_53a=nm_53a,
            alive_5ba=alive_5ba,
            tx_08a=tx_08a,
            tx_32b=tx_32b,
            uds=uds,
            dtcs=list(self.last_dtcs),
            rx_frames=rx_frames,
            byte_changes=changes,
            events=list(self.events),
        )

    def export_csv(self):
        with self.lock:
            rows = list(self.record_rows) if self.record_rows else list(self.ring)
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(["time_s", "bus", "direction", "id_hex", "dlc", "data_hex"])
        for t, bus, direction, cid, data in rows:
            w.writerow(["%.6f" % t, bus, direction, "%03X" % cid, len(data), cb.hexstr(data)])
        return buf.getvalue()

    def shutdown(self):
        if self.ctrl is not None:
            self.ctrl.safe_shutdown(disable_cycles=5 if self.armed else 0)
            self.ctrl = None


def make_handler(app):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):
            return

        def _send_json(self, code, obj):
            raw = json.dumps(obj).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def _send_file(self, path, ctype):
            try:
                with open(path, "rb") as fp:
                    raw = fp.read()
            except OSError:
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def _read_json(self):
            n = int(self.headers.get("Content-Length", "0") or "0")
            if n <= 0:
                return {}
            return json.loads(self.rfile.read(n).decode("utf-8"))

        def do_GET(self):
            path = urlparse(self.path).path
            if path == "/" or path == "/index.html":
                return self._send_file(os.path.join(STATIC_DIR, "index.html"), "text/html; charset=utf-8")
            if path == "/style.css":
                return self._send_file(os.path.join(STATIC_DIR, "style.css"), "text/css; charset=utf-8")
            if path == "/app.js":
                return self._send_file(os.path.join(STATIC_DIR, "app.js"), "application/javascript; charset=utf-8")
            if path == "/api/state":
                return self._send_json(200, app.snapshot())
            if path == "/api/export.csv":
                csv_text = app.export_csv().encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/csv; charset=utf-8")
                self.send_header("Content-Disposition", "attachment; filename=ix_ccu_bench_log.csv")
                self.send_header("Content-Length", str(len(csv_text)))
                self.end_headers()
                self.wfile.write(csv_text)
                return
            self.send_error(404)

        def do_POST(self):
            path = urlparse(self.path).path
            try:
                body = self._read_json()
                if path == "/api/arm":
                    app.arm_tx(bool(body.get("armed", False)))
                    return self._send_json(200, app.snapshot())
                if path == "/api/estop":
                    app.estop()
                    return self._send_json(200, app.snapshot())
                if path == "/api/uds-id":
                    res = app.run_uds_id()
                    return self._send_json(200, dict(ok=True, uds=res, state=app.snapshot()))
                if path == "/api/uds-sweep":
                    res, dtcs = app.run_uds_sweep()
                    return self._send_json(200, dict(ok=True, uds=res, dtcs=dtcs, state=app.snapshot()))
                # Diagnostics panel endpoints
                if path == "/api/diag/identify":
                    return self._send_json(200, dict(ok=True, rows=app.diag_identify()))
                if path == "/api/diag/dtc-read":
                    return self._send_json(200, dict(ok=True, dtcs=app.diag_read_dtcs()))
                if path == "/api/diag/dtc-clear":
                    # The browser must send confirm=true; protects against stray clicks/requests
                    if body.get("confirm") is not True:
                        return self._send_json(400, dict(ok=False, error="Clear DTCs needs confirm=true"))
                    ok, msg, dtcs = app.diag_clear_dtcs()
                    return self._send_json(200, dict(ok=ok, message=msg, dtcs=dtcs))
                if path == "/api/diag/sweep":
                    rows, dtcs = app.diag_sweep()
                    return self._send_json(200, dict(ok=True, rows=rows, dtcs=dtcs,
                                                     variant=app.state.profile["name"],
                                                     time=time.strftime("%Y-%m-%d %H:%M:%S")))
                if path == "/api/diag/did":
                    try:
                        row = app.diag_read_did(body.get("did", ""))
                    except ValueError as e:
                        return self._send_json(400, dict(ok=False, error=str(e)))
                    return self._send_json(200, dict(ok=True, row=row))
                if path == "/api/unlock":
                    with app.state.lock:
                        if "allow_dcdc" in body:
                            app.state.allow_dcdc = bool(body["allow_dcdc"])
                            if not app.state.allow_dcdc:
                                app.state.dcdc_enable_mode = cb.DCDC_ENABLE_OFF
                        if "allow_obc" in body:
                            app.state.allow_obc = bool(body["allow_obc"])
                            if not app.state.allow_obc:
                                app.state.obc_ac_sna = True
                                app.state.obc_2e2_mode = cb.OBC_2E2_MODE_INIT
                        if "allow_ccs" in body:
                            app.state.allow_ccs = bool(body["allow_ccs"])
                            if not app.state.allow_ccs:
                                app.state.ccs_i_lim_a = 0.0
                                app.state.ccs_tx_on = False
                        if "enable_hv32" in body:
                            app.state.enable_hv32 = bool(body["enable_hv32"])
                    app.log_event("Updated safety unlocks")
                    return self._send_json(200, app.snapshot())
                if path == "/api/dcdc":
                    app.state.set_dcdc(
                        vset_v=body.get("vset_v"),
                        enable_mode=body.get("enable_mode"),
                        tx_on=body.get("tx_on"),
                    )
                    app.log_event("Updated LV DC-DC (0x3EB): %.2f V, mode=%d" % (
                        app.state.dcdc_vset_v, app.state.dcdc_enable_mode
                    ))
                    return self._send_json(200, app.snapshot())
                if path == "/api/obc":
                    app.state.set_obc(
                        ac_limit_a=body.get("ac_limit_a"),
                        mode=body.get("mode"),
                        limit0=body.get("limit0"),
                        limit1=body.get("limit1"),
                        limit2=body.get("limit2"),
                        pct=body.get("pct"),
                        active=body.get("active"),
                        tx_on=body.get("tx_on"),
                    )
                    app.log_event("Updated OBC (0x128/0x2E2): %.1f A, mode=0x%X, pct=%d%%" % (
                        app.state.obc_ac_limit_a, app.state.obc_2e2_mode, app.state.obc_2e2_pct
                    ))
                    return self._send_json(200, app.snapshot())
                if path == "/api/ccs":
                    app.state.set_ccs(
                        pack_v=body.get("pack_v"),
                        pack_i_a=body.get("pack_i_a"),
                        i_lim_a=body.get("i_lim_a"),
                        soc_pct=body.get("soc_pct"),
                        temp_c=body.get("temp_c"),
                        active=body.get("active"),
                    )
                    app.log_event("Updated CCS BMS (0x091/0AA/13A/146): %.1f V, I_lim=%.1f A, SoC=%.1f%%, active=%s" % (
                        app.state.ccs_pack_v, app.state.ccs_i_lim_a, app.state.ccs_soc_pct, app.state.ccs_tx_on
                    ))
                    return self._send_json(200, app.snapshot())
                if path == "/api/record":
                    want = bool(body.get("recording", False))
                    with app.lock:
                        if want and not app.recording:
                            app.record_rows.clear()
                        app.recording = want
                    app.log_event("Recording %s" % ("STARTED" if want else "STOPPED"))
                    return self._send_json(200, app.snapshot())
                return self._send_json(404, dict(error="unknown endpoint"))
            except (ValueError, PermissionError, RuntimeError) as exc:
                return self._send_json(400, dict(error=str(exc)))
            except Exception as exc:
                return self._send_json(500, dict(error=str(exc)))

    return Handler


def build_parser():
    p = argparse.ArgumentParser(description="BMW iX CCU bench web dashboard (ccu01 default / ccu02)")
    p.add_argument("--variant", choices=list(cb.VARIANT_PROFILES.keys()), default=cb.DEFAULT_VARIANT,
                   help="CCU variant profile (default: ccu01 Panasonic 11 kW; or ccu02 Delta 22/11 kW)")
    p.add_argument("--demo", action="store_true", help="Run with simulated mock CCU (no CAN hardware)")
    p.add_argument("--ae-can", default="can0", help="SocketCAN interface for AE_CAN_FD (default: can0)")
    p.add_argument("--sec-can", default="can1", help="SocketCAN interface for SEC_CAN Classic (default: can1)")
    p.add_argument("--no-sec-can", action="store_true", help="Open only AE_CAN_FD")
    p.add_argument("--p01-variant", choices=list(cb.P01_VARIANTS), default=None,
                   help="Override E2E Profile 01 CRC-8 variant")
    p.add_argument("--host", default="127.0.0.1", help="Bind address (default: 127.0.0.1)")
    p.add_argument("--port", type=int, default=DEFAULT_PORT, help="Web server port (default: 8767)")
    p.add_argument("--no-browser", action="store_true", help="Do not auto-open browser")
    return p


def main(argv=None):
    args = build_parser().parse_args(argv)
    app = CcuDashApp(args)
    server = ThreadingHTTPServer((args.host, args.port), make_handler(app))
    url = "http://%s:%d/" % (args.host, args.port)
    print("BMW iX %s bench dashboard running at %s (%s)" % (
        app.state.profile["name"], url, "DEMO" if args.demo else "LIVE"
    ))

    def _sig(_s, _f):
        threading.Thread(target=server.shutdown, daemon=True).start()
    signal.signal(signal.SIGINT, _sig)
    signal.signal(signal.SIGTERM, _sig)

    if not args.no_browser:
        threading.Timer(0.4, lambda: webbrowser.open(url)).start()

    try:
        server.serve_forever()
    finally:
        server.server_close()
        app.shutdown()
    return 0


if __name__ == "__main__":
    sys.exit(main())
