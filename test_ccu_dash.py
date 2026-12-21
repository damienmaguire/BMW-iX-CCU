"""
HTTP API tests for ccu_dash.py in --demo mode for both ccu01 (default) and ccu02,
covering UDS, LV DC-DC, OBC, CCS BMS emulation, decoded 0x08A/0x32B TX, and E-STOP.
"""
import json
import os
import sys
import threading
import time
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import ccu_dash as cd  # noqa: E402


def _make_server(extra_args):
    args = cd.build_parser().parse_args(["--demo", "--no-browser", "--port", "0"] + extra_args)
    app = cd.CcuDashApp(args)
    server = ThreadingHTTPServer(("127.0.0.1", 0), cd.make_handler(app))
    port = server.server_address[1]
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    return "http://127.0.0.1:%d" % port, app, server


def _get(url):
    with urllib.request.urlopen(url, timeout=3) as r:
        return r.status, r.read()


def _post(url, body):
    req = urllib.request.Request(
        url,
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=3) as r:
            return r.status, json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read().decode("utf-8"))


@pytest.mark.parametrize("extra_args,expected_key,expected_v_min,expected_swfl", [
    ([], "ccu01", 11.5, "SWFL_0000CDEC_MOCK"),
    (["--variant", "ccu02"], "ccu02", 11.0, "SWFL_0000A060_MOCK"),
])
def test_dash_variants_dcdc_obc_ccs_and_tx_decoding(extra_args, expected_key, expected_v_min, expected_swfl):
    base, app, server = _make_server(extra_args)
    try:
        code, html = _get(base + "/")
        assert code == 200 and b"CCS DC FAST-CHARGE" in html

        # CCS blocked before unlock
        code, err = _post(base + "/api/ccs", {"pack_v": 365, "i_lim_a": 50, "active": True})
        assert code == 400 and "blocked" in err["error"].lower()

        # Arm TX -> mock CCU emits 0x53A/0x5BA + 0x08A + 0x32B
        code, st = _post(base + "/api/arm", {"armed": True})
        assert code == 200 and st["armed"]
        time.sleep(0.25)

        code, raw = _get(base + "/api/state")
        st = json.loads(raw.decode("utf-8"))
        assert st["variant"]["key"] == expected_key
        assert st["limits"]["dcdc_v"][0] == pytest.approx(expected_v_min)
        assert st["tx_08a"] is not None and st["tx_08a"]["crc_ok"]
        assert st["tx_32b"] is not None and st["tx_32b"]["crc_ok"]

        # UDS identity
        code, uds_res = _post(base + "/api/uds-id", {})
        assert code == 200 and any(expected_swfl in v for v in uds_res["uds"].values())

        # Bench DID sweep + labelled DTCs
        code, sw = _post(base + "/api/uds-sweep", {})
        assert code == 200 and sw["ok"]
        assert any(k.startswith("22 E680") for k in sw["uds"])
        assert [d["code"] for d in sw["dtcs"]] == ["0x224050", "0xD79012"]
        assert sw["state"]["dtcs"][1]["group"].startswith("CAN / E2E")
        assert sw["state"]["tx_32b"]["u1_v"] == pytest.approx(365.0)

        # Unlock + enable DCDC, OBC, CCS
        assert _post(base + "/api/unlock", {"allow_dcdc": True, "allow_obc": True, "allow_ccs": True})[0] == 200
        assert _post(base + "/api/dcdc", {"vset_v": 14.5, "enable_mode": 1, "tx_on": True})[0] == 200
        assert _post(base + "/api/obc", {"ac_limit_a": 16.0, "mode": 1, "pct": 100, "active": True})[0] == 200
        code, st = _post(base + "/api/ccs", {"pack_v": 370, "i_lim_a": 60, "soc_pct": 55, "temp_c": 25, "active": True})
        assert code == 200 and st["cmd"]["ccs_tx_on"] and st["cmd"]["ccs_i_lim_a"] == pytest.approx(60.0)

        # E-STOP disables all three and clears unlocks
        code, st = _post(base + "/api/estop", {})
        assert code == 200
        assert st["cmd"]["dcdc_enable_mode"] == 0
        assert st["cmd"]["obc_ac_sna"]
        assert not st["cmd"]["ccs_tx_on"] and st["cmd"]["ccs_i_lim_a"] == 0.0
        assert not st["cmd"]["allow_ccs"]
    finally:
        server.shutdown()
        server.server_close()
        app.shutdown()
