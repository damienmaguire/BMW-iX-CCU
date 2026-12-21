"""
Unit tests for ccu_bench.py (Gen 5 BMW iX CCU_01_EV & CCU_02_EV bench tool).

Cross-checks all control, CCS BMS, and CCU TX frames directly against BOTH
of Ian's DBCs (read-only):
  * /workspace/ian_ix_ccu_01/bmw_ix_ccu01.dbc (repo copy of Ian's DBC, strict=True)
  * /workspace/ian_ix_ccu/bmw_ix_ccu02.dbc    (CCU_02_EV Delta 22/11 kW)
"""
import os
import sys
import time

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import ccu_bench as cb  # noqa: E402

DBC_01 = os.path.join(HERE, "dbc", "bmw_ix_ccu01.dbc")
DBC_02 = os.path.join(HERE, "dbc", "bmw_ix_ccu02.dbc")
cantools = pytest.importorskip("cantools")


@pytest.fixture(scope="module")
def db01():
    if not os.path.exists(DBC_01):
        pytest.skip("CCU01 DBC not present")
    return cantools.database.load_file(DBC_01, strict=True)


@pytest.fixture(scope="module")
def db02():
    if not os.path.exists(DBC_02):
        pytest.skip("CCU02 DBC not present")
    return cantools.database.load_file(DBC_02, strict=False)


# ---------------------------------------------------------------------------
# 1. Variant Profile Defaults & Limits
# ---------------------------------------------------------------------------

def test_default_variant_is_ccu01_panasonic():
    assert cb.DEFAULT_VARIANT == "ccu01"
    vp = cb.get_variant()
    assert vp["key"] == "ccu01"
    assert "Panasonic" in vp["manufacturer"]
    assert vp["dcdc_vset_min_v"] == pytest.approx(11.50)
    assert vp["dcdc_vset_max_v"] == pytest.approx(15.50)
    assert vp["dcdc_max_a"] == pytest.approx(254.0)
    assert vp["obc_rated_kw"] == pytest.approx(11.0)
    assert vp["obc_ac_min_a"] == pytest.approx(4.0)
    assert vp["ccs_max_v"] == pytest.approx(500.0)
    assert vp["ccs_cont_a"] == pytest.approx(400.0)
    assert vp["ccs_max_kw"] == pytest.approx(250.0)
    assert vp["dcdc_enable_bit"] == 18
    assert vp["default_p01_variant"] == cb.P01_VARIANT_NIBBLE


# ---------------------------------------------------------------------------
# 2. E2E Profile 01 & Profile 05 + Alive Counters
# ---------------------------------------------------------------------------

def test_crc16_ccitt_false_standard_vector():
    assert cb.crc16_ccitt_false(b"123456789") == 0x29B1


@pytest.mark.parametrize("p01_variant", cb.P01_VARIANTS)
def test_e2e_p01_all_variants_detect_corruption(p01_variant):
    frame = bytearray(cb.encode_3eb(vset_v=14.50, enable_mode=1, alive=5, p01_variant=p01_variant))
    assert cb.e2e_p01_ok(cb.DID_3EB, frame, variant=p01_variant)
    assert not cb.e2e_p01_ok(cb.DID_128_SUB32, frame, variant=p01_variant)
    frame[4] ^= 0x01
    assert not cb.e2e_p01_ok(cb.DID_3EB, frame, variant=p01_variant)


def test_e2e_p05_detects_corruption_and_wrong_data_id():
    frame = bytearray(cb.encode_2e2(mode=1, limit0=5000, limit1=10000, limit2=2500, pct=80, alive=42))
    assert cb.e2e_p05_ok(cb.DID_2E2, frame)
    assert not cb.e2e_p05_ok(cb.DID_091, frame)
    frame[5] ^= 0x02
    assert not cb.e2e_p05_ok(cb.DID_2E2, frame)


def test_alive_counters():
    c1 = cb.AliveCounterP01()
    seq = [c1.next() for _ in range(32)]
    assert seq[:16] == list(range(15)) + [0]
    assert 15 not in seq
    c5 = cb.AliveCounterP05(start=254)
    assert [c5.next() for _ in range(4)] == [254, 255, 0, 1]


# ---------------------------------------------------------------------------
# 3. CCU_01_EV (Panasonic) Strict DBC Cross-Checks (29 KB Expanded DBC)
# ---------------------------------------------------------------------------

def test_ccu01_encode_3eb_128_2e2_match_dbc(db01):
    raw3 = cb.encode_3eb(vset_v=14.50, enable_mode=2, alive=7, mode0=1, flag2=5, stat_3b=3, param_13b=123, variant="ccu01")
    s3 = db01.get_message_by_frame_id(cb.ID_DCDC_CTRL).decode(raw3, decode_choices=False)
    assert s3["CRC_3EB"] == raw3[0]
    assert s3["ALIV_3EB"] == 7
    assert s3["E2E_DID_NIB_3EB"] == 0xE
    assert s3["DCDC_EN_MODE"] == 2
    assert s3["DCDC_VSET_1"] == pytest.approx(14.50, abs=0.01)
    assert s3["DCDC_VSET_2"] == pytest.approx(14.50, abs=0.01)

    raw128 = cb.encode_128_ac_limit(ac_limit_a=16.0, alive=9, sna=False, variant="ccu01")
    s128 = db01.get_message_by_frame_id(cb.ID_OBC_AC_LIM).decode(raw128, decode_choices=False)
    assert s128["OBC_CRC_128"] == raw128[32]
    assert s128["OBC_DID_NIB_128"] == 0x6
    assert s128["OBC_IAC_LIM"] == pytest.approx(16.0, abs=0.1)

    raw2e2 = cb.encode_2e2(mode=2, limit0=2500.0, limit1=7500.0, limit2=10000.0, pct=64, alive=123)
    s2e2 = db01.get_message_by_frame_id(cb.ID_OBC_CTRL).decode(raw2e2, decode_choices=False)
    assert s2e2["OBC_MODE_4B"] == 2
    assert s2e2["OBC_LIM_1"] == pytest.approx(2500.0, abs=0.1)
    assert s2e2["OBC_PCT_6B"] == 64


@pytest.mark.parametrize("cid,did,dlc,suffix", [
    (cb.ID_HV32_091, cb.DID_091, 48, "091"),
    (cb.ID_HV32_0AA, cb.DID_0AA, 64, "0AA"),
])
def test_ccu01_ccs_bms_091_0aa_match_dbc(db01, cid, did, dlc, suffix):
    raw = cb.encode_bms_091_0aa(data_id=did, dlc=dlc, pack_v=372.5, pack_i_a=-45.2, i_lim_a=125.0, alive=33)
    assert len(raw) == dlc
    dec = cb.decode_bms_091_0aa(raw, data_id=did)
    assert dec["crc_ok"]
    assert dec["pack_v"] == pytest.approx(372.5, abs=0.1)
    assert dec["pack_i_a"] == pytest.approx(-45.2, abs=0.1)
    assert dec["i_lim_a"] == pytest.approx(125.0, abs=0.1)

    sig = db01.get_message_by_frame_id(cid).decode(raw, decode_choices=False)
    assert sig["ALIV_" + suffix] == 33
    assert sig["U_HV_BATT_0P5V_" + suffix] == pytest.approx(372.5, abs=0.1)
    assert sig["I_HV_BATT_0P1A_" + suffix] == pytest.approx(-45.2, abs=0.1)
    assert sig["BMS_S16_B6_" + suffix] == 0
    for idx in range(1, 8):
        assert sig["I_LIM_12B_%d_%s" % (idx, suffix)] == pytest.approx(125.0, abs=0.5)


@pytest.mark.parametrize("cid,did,suffix", [
    (cb.ID_HV32_13A, cb.DID_13A, "13A"),
    (cb.ID_HV32_146, cb.DID_146, "146"),
])
def test_ccu01_ccs_bms_13a_146_match_dbc(db01, cid, did, suffix):
    raw = cb.encode_bms_13a_146(data_id=did, soc_pct=62.5, temp_c=27.0, energy_wh=42500.0, cap_or_res=1850, alive=19)
    assert len(raw) == 32
    dec = cb.decode_bms_13a_146(raw, data_id=did)
    assert dec["crc_ok"]
    assert dec["soc_hires_pct"] == pytest.approx(62.5, abs=0.1)
    assert dec["soc_pct"] == pytest.approx(62.5, abs=0.1)
    assert dec["temp_c"] == [27, 27, 27, 27]
    assert dec["energy_wh"] == 42500

    sig = db01.get_message_by_frame_id(cid).decode(raw, decode_choices=False)
    assert sig["ALIV_" + suffix] == 19
    assert sig["SOC_HIRES_PCT_" + suffix] == pytest.approx(62.5, abs=0.1)
    assert sig["SOC_PCT_0P5_" + suffix] == pytest.approx(62.5, abs=0.1)
    assert sig["BMS_ENERGY_50_" + suffix] == 42500
    assert sig["BMS_CAP_OR_RES_" + suffix] == 1850
    for idx in range(1, 5):
        assert sig["TEMP_BATT_%d_%s" % (idx, suffix)] == 27


def test_ccu01_decode_tx_08a_and_32b_match_dbc(db01):
    # Encode 0x08A using cantools DBC, compute valid P05 CRC, and verify decode_tx_08a
    m08a = db01.get_message_by_frame_id(cb.ID_TX_08A)
    raw08a = bytearray(m08a.encode({
        "CRC_P05_08A": 0, "ALIV_08A": 12, "CCU_U8_B3_08A": 7,
        "CCU_STAT_B4LO_08A": 2, "CCU_STAT_B4HI_08A": 41, "CCU_U8_B5_08A": 99,
        "CCU_U10_B6_08A": 512, "CCU_U10_B7_08A": 777, "CCU_U12_B8_08A": 1234,
        "CCU_U12_B10_08A": 2345, "CCU_STAT_B11HI_08A": 9,
    }))
    crc = cb.e2e_p05_crc16(cb.DID_TX_08A, raw08a, e2e_len=12)
    raw08a[0], raw08a[1] = crc & 0xFF, (crc >> 8) & 0xFF
    d08a = cb.decode_tx_08a(bytes(raw08a))
    assert d08a["crc_ok"] and d08a["alive"] == 12 and d08a["u8_b3"] == 7
    assert d08a["stat_b4lo"] == 2 and d08a["stat_b4hi"] == 41 and d08a["u10_b6"] == 512
    assert d08a["u12_b8"] == 1234 and d08a["u12_b10"] == 2345 and d08a["stat_b11hi"] == 9

    # Encode 0x32B with physical values via the updated DBC, then check decode_tx_32b scaling
    m32b = db01.get_message_by_frame_id(cb.ID_TX_32B)
    raw32b = bytearray(m32b.encode({
        "CRC_P05_32B": 0, "ALIV_32B": 44,
        "CCU_I_0P5A_1_32B": 12.5, "CCU_I_0P5A_2_32B": -20.0, "CCU_I_0P5A_3_32B": 0.0,
        "CCU_I_0P5A_4_32B": 250.5, "CCU_I_0P5A_5_32B": -1023.0, "CCU_I_0P5A_6_32B": 1.0,
        "CCU_U_0P5V_1_32B": 365.5, "CCU_U_0P5V_2_32B": 14.0,
        "CCU_STAT_B12LO_32B": 3, "CCU_STAT_B12HI_32B": 11,
        "CCU_U12_B14_32B": 800, "CCU_U16_B16_32B": 12345, "CCU_U16_B18_32B": 54321,
        "CCU_U12_B21_32B": 1000, "CCU_STAT_B23LO_32B": 5, "CCU_STAT_B23HI_32B": 14,
    }, strict=False))
    crc2 = cb.e2e_p05_crc16(cb.DID_TX_32B, raw32b, e2e_len=24)
    raw32b[0], raw32b[1] = crc2 & 0xFF, (crc2 >> 8) & 0xFF
    d32b = cb.decode_tx_32b(bytes(raw32b))
    assert d32b["crc_ok"] and d32b["alive"] == 44
    assert d32b["i1_a"] == pytest.approx(12.5)
    assert d32b["i2_a"] == pytest.approx(-20.0)
    assert d32b["i3_a"] == pytest.approx(0.0)
    assert d32b["i4_a"] == pytest.approx(250.5)
    assert d32b["i5_a"] == pytest.approx(-1023.0)
    assert d32b["i6_a"] == pytest.approx(1.0)
    assert d32b["u1_v"] == pytest.approx(365.5) and d32b["u2_v"] == pytest.approx(14.0)
    assert d32b["u16_b16"] == 12345 and d32b["stat_b23hi"] == 14 and d32b["flags"] == {}
    # Round-trip back through cantools to confirm identical physical values
    sig = m32b.decode(bytes(raw32b), decode_choices=False)
    assert sig["CCU_I_0P5A_4_32B"] == pytest.approx(d32b["i4_a"])
    assert sig["CCU_U_0P5V_1_32B"] == pytest.approx(d32b["u1_v"])


def test_tx_32b_invalid_markers():
    buf = bytearray(24)
    for bpos, raw in ((24, 0xFFD), (36, 0xFFE), (48, 0xFFF)):
        cb.set_bits(buf, bpos, 12, raw)
    cb.set_bits(buf, 72, 12, 0xFFF)
    d = cb.decode_tx_32b(bytes(buf))
    assert d["i1_a"] is None and d["i2_a"] is None and d["i3_a"] is None
    assert d["flags"] == {"i1_a": "init", "i2_a": "error", "i3_a": "invalid"}
    assert d["u1_v"] is None


@pytest.mark.parametrize("code,group", [
    (0x224050, "CCU OBC / LV DC-DC / charge port / HVIL / NTC"),
    (0x2240D2, "CCU OBC / LV DC-DC / charge port / HVIL / NTC"),
    (0x023A85, "CCU internal / communication"),
    (0xD79012, "CAN / E2E / SecOC timeout / network"),
    (0xBA0123, "CAN / E2E / SecOC timeout / network"),
    (0xCE1001, "CAN / E2E / SecOC timeout / network"),
    (0xE4D0FF, "CAN / E2E / SecOC timeout / network"),
    (0x801234, "CAN / E2E / SecOC timeout / network"),
    (0x031ABC, "BMW SP21 CCU group 0x031xxx"),
    (0x123456, "unclassified"),
])
def test_classify_dtc(code, group):
    assert cb.classify_dtc(code) == group


def test_parse_dtc_response_and_format():
    payload = bytes([0x59, 0x02, 0xFF, 0x22, 0x40, 0x50, 0x09, 0xD7, 0x90, 0x12, 0x08])
    dtcs = cb.parse_dtc_response(payload)
    assert [d["code"] for d in dtcs] == ["0x224050", "0xD79012"]
    assert dtcs[0]["status"] == 0x09 and "HVIL" in dtcs[0]["group"]
    assert "SecOC" in cb.format_uds_response(payload)


def test_uds_sweep_list_covers_key_dids():
    for did in (0xF186, 0xF18A, 0xF18B, 0xF18C, 0xF190, 0xF150, 0x401E, 0x401F,
                0xA8D0, 0xA8D4, 0xE407, 0xE4EF, 0xE50E, 0xE5E5, 0xE680, 0xE686):
        assert did in cb.UDS_SWEEP_DIDS


@pytest.mark.parametrize("variant", ["ccu01", "ccu02"])
def test_mock_uds_sweep_and_dtcs(variant):
    ae = cb.MockCanBus(cb.BUS_AE, simulate_ccu=True, variant=variant)
    st = cb.BenchState(variant=variant)
    ctrl = cb.CcuBenchController(ae, None, st, transmit_enabled=True, mock=True)
    ctrl.start()
    try:
        time.sleep(0.25)
        res = ctrl.query_uds_sweep(timeout=0.5)
        assert len(res) == len(cb.UDS_SWEEP_DIDS)
        assert not any("NO REPLY" in v for v in res.values())
        dtcs = ctrl.query_uds_dtcs()
        assert [d["code"] for d in dtcs] == ["0x224050", "0xD79012"]
        t = ctrl.status.tx_32b
        assert t["crc_ok"] and t["i1_a"] == pytest.approx(10.0) and t["u1_v"] == pytest.approx(365.0)
        assert t["i6_a"] is None and t["flags"] == {"i6_a": "init"}
    finally:
        ctrl.safe_shutdown(disable_cycles=0)


def test_cli_uds_sweep_mock(capsys):
    assert cb.main(["--uds-sweep", "--mock", "--no-sec-can"]) == 0
    out = capsys.readouterr().out
    assert "22 F190" in out and "0x224050" in out and "HVIL" in out

# ---------------------------------------------------------------------------
# 4. CCU_02_EV (Delta) DBC Cross-Check
# ---------------------------------------------------------------------------

def test_ccu02_encode_3eb_and_128_match_dbc(db02):
    raw = cb.encode_3eb(vset_v=14.50, enable_mode=2, alive=7, mode0=1, flag1=3, flag2=5, param_13b=123, variant="ccu02")
    msg = db02.get_message_by_frame_id(cb.ID_DCDC_CTRL)
    assert msg.decode(raw, decode_choices=False)["DCDC_EnableMode"] == 2
    assert msg.decode(raw)["DCDC_EnableMode"] == "En2"
    raw128 = cb.encode_128_ac_limit(ac_limit_a=24.5, alive=4, variant="ccu02")
    assert db02.get_message_by_frame_id(cb.ID_OBC_AC_LIM).decode(raw128)["OBC_AC_CurrLim_A"] == pytest.approx(24.5, abs=0.1)


# ---------------------------------------------------------------------------
# 5. Safety Interlocks & Mock Dual-Bus Controller (DCDC + OBC + CCS + TX)
# ---------------------------------------------------------------------------

def test_safety_interlocks_block_dcdc_obc_and_ccs():
    st = cb.BenchState(allow_dcdc=False, allow_obc=False, allow_ccs=False)
    with pytest.raises(PermissionError):
        st.set_dcdc(vset_v=14.5, enable_mode=1)
    with pytest.raises(PermissionError):
        st.set_obc(ac_limit_a=16.0, active=True)
    with pytest.raises(PermissionError):
        st.set_ccs(pack_v=365.0, i_lim_a=50.0, active=True)


@pytest.mark.parametrize("variant,expected_swfl,expected_091_dlc", [
    ("ccu01", "SWFL_0000CDEC_MOCK", 48),
    ("ccu02", "SWFL_0000A060_MOCK", 32),
])
def test_mock_controller_dcdc_obc_ccs_and_tx_decoding(variant, expected_swfl, expected_091_dlc):
    ae = cb.MockCanBus(cb.BUS_AE, simulate_ccu=True, variant=variant)
    sec = cb.MockCanBus(cb.BUS_SEC, simulate_ccu=True, variant=variant)
    st = cb.BenchState(variant=variant, allow_dcdc=True, allow_obc=True, allow_ccs=True)
    ctrl = cb.CcuBenchController(ae, sec, st, transmit_enabled=True, mock=True)
    ctrl.start()
    try:
        time.sleep(0.25)
        assert ctrl.status.is_awake()
        assert ctrl.status.tx_08a is not None and ctrl.status.tx_08a["crc_ok"]
        assert ctrl.status.tx_32b is not None and ctrl.status.tx_32b["crc_ok"]

        uds = ctrl.query_uds_identity(timeout=1.0)
        assert any(expected_swfl in v for v in uds.values())

        st.set_dcdc(vset_v=14.5, enable_mode=1, tx_on=True)
        st.set_obc(ac_limit_a=16.0, mode=1, active=True, tx_on=True)
        st.set_ccs(pack_v=370.0, i_lim_a=80.0, soc_pct=55.0, temp_c=24.0, active=True)
        time.sleep(0.15)

        ae_091 = [m for m in ae.sent if m.arbitration_id == cb.ID_HV32_091]
        assert len(ae_091) >= 1 and len(ae_091[-1].data) == expected_091_dlc
        assert cb.decode_bms_091_0aa(ae_091[-1].data, cb.DID_091)["i_lim_a"] == pytest.approx(80.0, abs=0.5)
    finally:
        ctrl.safe_shutdown(disable_cycles=3)

    # Safe shutdown must taper CCS current limit to 0.0 A and disable LV DC-DC & OBC
    last_091 = [m for m in ae.sent if m.arbitration_id == cb.ID_HV32_091][-1]
    assert cb.decode_bms_091_0aa(last_091.data, cb.DID_091)["i_lim_a"] == pytest.approx(0.0, abs=0.5)
    last_3eb = [m for m in sec.sent if m.arbitration_id == cb.ID_DCDC_CTRL][-1]
    assert cb.decode_3eb(last_3eb.data, variant=variant)["enable_mode"] == 0
    assert ae.closed and sec.closed
