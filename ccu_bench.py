#!/usr/bin/env python3
"""
ccu_bench.py - PC bench-test tool for the Gen 5 BMW iX Combined Charging Unit
supporting both confirmed I020 variants via --variant:

  * ccu01 (DEFAULT) - CCU_01_EV, Panasonic 11 kW (swfl_0000cdec / swfk_000097c9)
                      DIRECT MATCH for Damien's physical unit:
                      BMW Model CCU110G-02, 6144 5A5CA28, 15.5V 254A, 200-470V 42A.
  * ccu02           - CCU_02_EV, Delta Energy Systems 22 kW / 11 kW
                      (swfl_0000a060 / swfk_0000a063..a06a).

DUAL-BUS ARCHITECTURE (TWO CAN INTERFACES REQUIRED FOR LV DC-DC) [C]
--------------------------------------------------------------------
1. AE_CAN_FD  (Primary vehicle bus: CAN-FD + BRS REQUIRED) [C]
   - Timing:   500 kbit/s nominal (81.25% SP), 2.000 Mbit/s data (60.0% SP, TDC).
   - Carries:  Network Management (0x510 wake -> 0x53A / 0x5BA),
               UDS diagnostics (0x6F1 -> 0x63A, 64 B CAN-FD, diag addr 0x3A),
               OBC plain control frames (0x128 bytes 32..39, 0x2E2),
               CCS / BMS plain E2E P05 frames (0x091, 0x0AA, 0x13A, 0x146),
               and CCU TX status frames (including E2E P05 0x08A and 0x32B).

2. SEC_CAN    (Secondary Classic CAN, 500 kbit/s) [C]/[H]
   - Carries:  0x3EB (8 B, plain E2E Profile 01 DataID 0x0E7A) - LV DC-DC
               voltage setpoint and enable command [C].
   - NOTE:     0x3EB is NOT accepted on AE_CAN_FD [C].

WHERE THE NUMBERS COME FROM
---------------------------
Every CAN ID, DLC, E2E DataID, bit position, scaling factor, and limit comes
from Ian's reverse-engineering packages (read-only):
  * /workspace/ian_ix_ccu_01/ (CCU_01_EV Panasonic 11 kW: README, SPEC, LIMITS,
                               PHYSICAL_SIGNALS, CCS_ANALYSIS, bmw_ix_ccu01.dbc)
  * /workspace/ian_ix_ccu/    (CCU_02_EV Delta 22/11 kW:  README, SPEC, LIMITS,
                               bmw_ix_ccu02.dbc)

Confidence labels (same as Ian's notes):
    [C] confirmed in disassembled/decompiled firmware or matched calibration
    [I] inferred from firmware architecture or standard BMW/IEC conventions
    [H] hypothesis requiring verification
    [U] / [X] open item requiring live bench verification
    [BENCH] conservative choice made by this tool for bench safety

SAFETY
------
* Default mode is LISTEN ONLY. Nothing is transmitted unless you explicitly
  pass --wake, --uds-id, or --interactive.
* Transmit modes always start in SAFE STANDBY (0x3EB EnableMode=0, 0x2E2 Mode=0xD,
  0x128 AC limit=0xFF SNA, CCS BMS streaming OFF / 0 A limit).
* Enabling LV DC-DC requires --allow-dcdc.
* Enabling OBC AC commands requires --allow-obc.
* Enabling CCS BMS/SME emulation (0x091/0x0AA/0x13A/0x146) requires --allow-ccs.
  Note: The CCU does NOT physically drive external HV DC fast-charge contactors;
  your conversion VCU/BMS must drive them directly [C].
* Ctrl-C / quit / --duration always sends safe disable frames (tapers CCS
  current limit to 0 A, disables LV DC-DC, returns OBC to standby) before closing.
* Mains AC and HV DC (200-500 V) are lethal. Connect and bleed liquid cooling
  before sustained power tests [I].
"""

import argparse
import csv
import os
import signal
import sys
import threading
import time
from collections import OrderedDict

# ---------------------------------------------------------------------------
# 1. Bus Names, Shared CAN IDs, and E2E DataIDs [C]
# ---------------------------------------------------------------------------

BUS_AE = "AE_CAN_FD"   # Primary CAN-FD + BRS 500k / 2.0M [C]
BUS_SEC = "SEC_CAN"    # Secondary Classic CAN 500k [C]/[H]

# Diagnostic & Network Management IDs on AE_CAN_FD [C]
ID_NM_WAKE = 0x510        # Host -> CCU CanNm wake/keep-alive (8 B CAN-FD, 200 ms) [C]
ID_NM_CCU_TX = 0x53A      # CCU -> Host CanNm Tx (node 0x3A) [C]
ID_ALIVE_CCU_TX = 0x5BA   # CCU -> Host alive / network status (0x580 + 0x3A) [C]
ID_UDS_REQ = 0x6F1        # Host -> CCU UDS CAN-FD (64 B, Byte 0 = 0x3A) [C]
ID_UDS_RESP = 0x63A       # CCU -> Host UDS CAN-FD (64 B, Byte 0 = 0xF1) [C]

CCU_DIAG_ADDR = 0x3A      # Extended ISO-TP target address [C]
TESTER_ADDR = 0xF1        # Extended ISO-TP tester address [C]

# Plain (non-SecOC) power-stage control CAN IDs (identical on CCU_01 and CCU_02) [C]
ID_DCDC_CTRL = 0x3EB      # SEC_CAN Classic 8 B, E2E P01 DataID 0x0E7A [C]
ID_OBC_AC_LIM = 0x128     # AE_CAN_FD 64 B, plain sub-PDU bytes 32..39, E2E P01 DataID 0x0630 [C]
ID_OBC_CTRL = 0x2E2       # AE_CAN_FD 16 B, E2E P05 DataID 0x0023 [C]

# Plain E2E P05 BMS/SME -> CCU HV & CCS frames on AE_CAN_FD [C]
ID_HV32_091 = 0x091       # Pack V/I & 7x current limits (48 B on ccu01, 32 B on ccu02) [C]
ID_HV32_0AA = 0x0AA       # Redundant copy of 0x091 (64 B on ccu01, 32 B on ccu02) [C]
ID_HV32_13A = 0x13A       # Pack SoC, 4x temps, energy, cap/res (32 B) [C]
ID_HV32_146 = 0x146       # Redundant copy of 0x13A (32 B) [C]

# Newly confirmed E2E P05 CCU -> BMS/Host TX status frames on AE_CAN_FD [C]
ID_TX_08A = 0x08A         # 12 B, E2E P05 DataID 0x0076 (11 bit-exact fields) [C]
ID_TX_32B = 0x32B         # 24 B, E2E P05 DataID 0x0026 (18 bit-exact fields) [C]

# Confirmed E2E DataIDs [C]
DID_3EB = 0x0E7A
DID_128_SUB32 = 0x0630
DID_2E2 = 0x0023
DID_091 = 0x0027
DID_0AA = 0x0028
DID_13A = 0x0019
DID_146 = 0x001A
DID_TX_08A = 0x0076
DID_TX_32B = 0x0026

# E2E Profile 01 CRC-8 variants
P01_VARIANT_NIBBLE = "p01-nibble"  # AUTOSAR DataIDMode=3 (DataIDNibbleOffset=12) [C on ccu01]
P01_VARIANT_AUTOSAR = "autosar"    # AUTOSAR DataIDMode=0 (P01A: DataID_Lo, DataID_Hi) [C on ccu02]
P01_VARIANT_SAE_HL = "sae-hl"      # Alternate SAE J1850 init=0xFF xorout=0xFF over [DataID_Hi, DataID_Lo]
P01_VARIANTS = (P01_VARIANT_NIBBLE, P01_VARIANT_AUTOSAR, P01_VARIANT_SAE_HL)

# ---------------------------------------------------------------------------
# 2. Variant Profile Table (extensible for future CCU variants) [C]/[O]
# ---------------------------------------------------------------------------

DEFAULT_VARIANT = "ccu01"

VARIANT_PROFILES = OrderedDict([
    ("ccu01", dict(
        key="ccu01",
        name="CCU_01_EV (Panasonic 11 kW)",
        manufacturer="Panasonic Automotive Systems Europe GmbH",
        model_match="CCU110G-02 / 6144 5A5CA28",
        swfl="swfl_0000cdec / swfk_000097c9",
        dbc_path="/workspace/ian_ix_ccu_01/bmw_ix_ccu01.dbc",
        default_p01_variant=P01_VARIANT_NIBBLE,
        dcdc_enable_bit=18,
        dcdc_vset_min_v=11.50,
        dcdc_vset_max_v=15.50,
        dcdc_vset_default_v=14.50,
        dcdc_max_a=254.0,
        obc_rated_kw=11.0,
        obc_ac_min_a=4.0,
        obc_ac_3ph_max_a=16.0,
        obc_ac_1ph_max_a=32.0,
        obc_ac_mode2_a=13.0,
        obc_ac_default_a=16.0,
        hv_dc_min_v=200.0,
        hv_dc_max_v=470.0,
        hv_dc_max_a=42.0,
        # Calibrated CCS DC fast-charge limits (swfk_000097c9 @0x015953D8..EC) [C]
        ccs_max_v=500.0,
        ccs_max_a=500.0,
        ccs_cont_a=400.0,
        ccs_max_kw=250.0,
        ccs_nom_pack_v=365.0,
        hv32_dlcs={ID_HV32_091: 48, ID_HV32_0AA: 64, ID_HV32_13A: 32, ID_HV32_146: 32},
        candidate_ae_tx=(0x085, 0x08A, 0x08D, 0x0A5, 0x0A6, 0x125, 0x19A, 0x2FD, 0x32B, 0x4AA, 0x4AB),
        candidate_sec_tx=(0x086, 0x15E, 0x167, 0x1F4, 0x1F7, 0x1FA, 0x1FD, 0x1FF),
        mock_swfl=b"SWFL_0000CDEC_MOCK",
        mock_supplier=b"PANASONIC_CCU01_MOCK",
        mock_version=b"079_040_001",
    )),
    ("ccu02", dict(
        key="ccu02",
        name="CCU_02_EV (Delta 22 kW / 11 kW)",
        manufacturer="Delta Energy Systems",
        model_match="CCU220G-01",
        swfl="swfl_0000a060 / swfk_0000a063..a06a",
        dbc_path="/workspace/ian_ix_ccu/bmw_ix_ccu02.dbc",
        default_p01_variant=P01_VARIANT_AUTOSAR,
        dcdc_enable_bit=48,
        dcdc_vset_min_v=11.00,
        dcdc_vset_max_v=15.50,
        dcdc_vset_default_v=14.50,
        dcdc_max_a=247.0,
        obc_rated_kw=22.0,
        obc_ac_min_a=16.0,
        obc_ac_3ph_max_a=32.0,
        obc_ac_1ph_max_a=32.0,
        obc_ac_mode2_a=13.0,
        obc_ac_default_a=16.0,
        hv_dc_min_v=200.0,
        hv_dc_max_v=470.0,
        hv_dc_max_a=42.0,
        ccs_max_v=500.0,
        ccs_max_a=500.0,
        ccs_cont_a=400.0,
        ccs_max_kw=250.0,
        ccs_nom_pack_v=365.0,
        hv32_dlcs={ID_HV32_091: 32, ID_HV32_0AA: 32, ID_HV32_13A: 32, ID_HV32_146: 32},
        candidate_ae_tx=(0x085, 0x08A, 0x08D, 0x0A5, 0x0A6, 0x125, 0x19A, 0x2FD, 0x32B, 0x4AA),
        candidate_sec_tx=(0x1F4, 0x1F5, 0x1FC, 0x1FD, 0x1FF),
        mock_swfl=b"SWFL_0000A060_MOCK",
        mock_supplier=b"DELTA_CCU02_MOCK",
        mock_version=b"079_210_061",
    )),
])


def get_variant(key=DEFAULT_VARIANT):
    k = str(key).strip().lower()
    if k not in VARIANT_PROFILES:
        raise ValueError("unknown CCU variant %r (choose from %s)" % (key, ", ".join(VARIANT_PROFILES)))
    return VARIANT_PROFILES[k]


def tx_frame_schedule(variant=DEFAULT_VARIANT):
    vp = get_variant(variant)
    dlcs = vp["hv32_dlcs"]
    return OrderedDict([
        (ID_NM_WAKE,    dict(bus=BUS_AE,  dlc=8,                fd=True,  brs=True,  period=0.200, role="nm")),
        (ID_DCDC_CTRL,  dict(bus=BUS_SEC, dlc=8,                fd=False, brs=False, period=0.020, role="dcdc")),
        (ID_OBC_AC_LIM, dict(bus=BUS_AE,  dlc=64,               fd=True,  brs=True,  period=0.100, role="obc")),
        (ID_OBC_CTRL,   dict(bus=BUS_AE,  dlc=16,               fd=True,  brs=True,  period=0.100, role="obc")),
        (ID_HV32_091,   dict(bus=BUS_AE,  dlc=dlcs[ID_HV32_091], fd=True, brs=True,  period=0.100, role="ccs")),
        (ID_HV32_0AA,   dict(bus=BUS_AE,  dlc=dlcs[ID_HV32_0AA], fd=True, brs=True,  period=0.100, role="ccs")),
        (ID_HV32_13A,   dict(bus=BUS_AE,  dlc=dlcs[ID_HV32_13A], fd=True, brs=True,  period=0.100, role="ccs")),
        (ID_HV32_146,   dict(bus=BUS_AE,  dlc=dlcs[ID_HV32_146], fd=True, brs=True,  period=0.100, role="ccs")),
    ])


# Shared constants
DCDC_VSET_MIN_V = VARIANT_PROFILES[DEFAULT_VARIANT]["dcdc_vset_min_v"]
DCDC_VSET_MAX_V = VARIANT_PROFILES[DEFAULT_VARIANT]["dcdc_vset_max_v"]
DCDC_VSET_DEFAULT_V = 14.50
DCDC_VSET_RAW_VALID_MAX = 2900
DCDC_ENABLE_OFF = 0
DCDC_ENABLE_MODES = (1, 2, 3)
DCDC_ENABLE_SNA = 7

OBC_AC_MIN_A = VARIANT_PROFILES[DEFAULT_VARIANT]["obc_ac_min_a"]
OBC_AC_MAX_22KW_A = 32.0
OBC_AC_DEFAULT_A = 16.0
OBC_AC_SNA = 0xFF

OBC_2E2_MODE_INIT = 0xD
OBC_2E2_MODE_SNA = (0xE, 0xF)
OBC_2E2_MODE_DEFAULT = 1
OBC_2E2_LIMIT_MIN = 0.0
OBC_2E2_LIMIT_MAX = 10000.0
OBC_2E2_PCT_MIN = 0
OBC_2E2_PCT_MAX = 100

# Conservative bench CCS BMS emulation defaults [C]/[BENCH]
CCS_DEFAULT_PACK_V = 365.0     # Nominal iX 400 V pack voltage [C]
CCS_DEFAULT_PACK_I_A = 0.0     # Idle pack current [BENCH]
CCS_DEFAULT_I_LIM_A = 50.0     # Safe bench DC current limit (up to 400 A DYN / 500 A max) [BENCH]
CCS_DEFAULT_SOC_PCT = 50.0     # Mid-pack SoC [BENCH]
CCS_DEFAULT_TEMP_C = 25.0      # Room temperature [BENCH]

# IEC 61851-1 PP resistance bands [C]
PP_RESISTANCE_BANDS = (
    (75, 150, 63, "63 A cable (100 Ohm nominal)"),
    (150, 330, 32, "32 A cable (220 Ohm nominal)"),
    (330, 1000, 16, "16 A cable (680 Ohm nominal)"),
    (1000, 2700, 13, "13 A cable (1500 Ohm nominal)"),
)

UDS_VERIFY_DIDS = OrderedDict([
    (0xF101, "SVK / active SWFL identification"),
    (0xF18A, "System supplier identifier"),
    (0xF195, "System supplier ECU software version"),
])


def pp_ohm_to_amps(ohms):
    for lo, hi, amps, _ in PP_RESISTANCE_BANDS:
        if lo <= ohms < hi:
            return amps
    return 0


def cp_duty_to_amps(duty_pct):
    """IEC 61851-1 CP duty -> available AC current (3-7% = HLC/CCS PLC mode) [C]."""
    if 8.0 <= duty_pct < 10.0:
        return 6.0
    if 10.0 <= duty_pct <= 85.0:
        return round(0.6 * duty_pct, 2)
    if 85.0 < duty_pct < 96.0:
        return round((duty_pct - 64.0) * 2.5, 2)
    if 96.0 <= duty_pct <= 97.0:
        return 80.0
    return 0.0


# ---------------------------------------------------------------------------
# 3. AUTOSAR E2E Profile 01 (CRC-8) & Profile 05 (CRC-16) [C]
# ---------------------------------------------------------------------------

CRC8_POLY = 0x1D
CRC16_POLY = 0x1021


def _crc8_raw(byte_seq, init=0x00, xorout=0x00):
    crc = init & 0xFF
    for b in byte_seq:
        crc ^= b & 0xFF
        for _ in range(8):
            if crc & 0x80:
                crc = ((crc << 1) ^ CRC8_POLY) & 0xFF
            else:
                crc = (crc << 1) & 0xFF
    return (crc ^ xorout) & 0xFF


def e2e_p01_crc8(data_id, payload, variant=P01_VARIANT_NIBBLE):
    did_lo = data_id & 0xFF
    did_hi = (data_id >> 8) & 0xFF
    body = list(payload[1:])
    if variant == P01_VARIANT_NIBBLE:
        return _crc8_raw([did_lo, 0x00] + body, init=0x00, xorout=0x00)
    if variant == P01_VARIANT_AUTOSAR:
        return _crc8_raw([did_lo, did_hi] + body, init=0x00, xorout=0x00)
    if variant == P01_VARIANT_SAE_HL:
        return _crc8_raw([did_hi, did_lo] + body, init=0xFF, xorout=0xFF)
    raise ValueError("unknown P01 variant %r" % (variant,))


def e2e_p01_ok(data_id, payload, variant=P01_VARIANT_NIBBLE):
    return len(payload) >= 2 and payload[0] == e2e_p01_crc8(data_id, payload, variant=variant)


def crc16_ccitt_false(byte_seq):
    crc = 0xFFFF
    for b in byte_seq:
        crc ^= (b & 0xFF) << 8
        for _ in range(8):
            if crc & 0x8000:
                crc = ((crc << 1) ^ CRC16_POLY) & 0xFFFF
            else:
                crc = (crc << 1) & 0xFFFF
    return crc & 0xFFFF


def e2e_p05_crc16(data_id, payload, e2e_len=None):
    window = payload if e2e_len is None else payload[:e2e_len]
    did_lo = data_id & 0xFF
    did_hi = (data_id >> 8) & 0xFF
    return crc16_ccitt_false(list(window[2:]) + [did_lo, did_hi])


def e2e_p05_ok(data_id, payload, e2e_len=None):
    if len(payload) < 3:
        return False
    stored = payload[0] | (payload[1] << 8)
    return stored == e2e_p05_crc16(data_id, payload, e2e_len=e2e_len)


class AliveCounterP01:
    """E2E Profile 01 alive counter: 0..14, never 15. [C]"""
    def __init__(self, start=0):
        self.value = start % 15
    def next(self):
        v = self.value
        self.value = (self.value + 1) % 15
        return v


class AliveCounterP05:
    """E2E Profile 05 alive counter: 0..255. [C]"""
    def __init__(self, start=0):
        self.value = start & 0xFF
    def next(self):
        v = self.value
        self.value = (self.value + 1) & 0xFF
        return v


# ---------------------------------------------------------------------------
# 4. Little-endian ("Intel", DBC @1) Bit Helpers
# ---------------------------------------------------------------------------

def get_bits(data, start, length):
    value = int.from_bytes(bytes(data), "little")
    return (value >> start) & ((1 << length) - 1)


def set_bits(data, start, length, value):
    mask = (1 << length) - 1
    if value < 0 or value > mask:
        raise ValueError("value %r does not fit in %d bits" % (value, length))
    whole = int.from_bytes(bytes(data), "little")
    whole &= ~(mask << start)
    whole |= value << start
    data[:] = whole.to_bytes(len(data), "little")


def hexstr(data):
    return " ".join("%02X" % b for b in data)


def clamp(val, lo, hi):
    return max(lo, min(hi, val))


# ---------------------------------------------------------------------------
# 5. Frame Encoders (Host / BMS -> CCU) [C]
# ---------------------------------------------------------------------------

def encode_nm_510(src_node_id=0x10, cbv=0x00, user_data=bytes(6)):
    buf = bytearray(8)
    buf[0] = src_node_id & 0xFF
    buf[1] = cbv & 0xFF
    ud = bytes(user_data)[:6]
    buf[2:2 + len(ud)] = ud
    return bytes(buf)


def encode_3eb(vset_v=DCDC_VSET_DEFAULT_V, enable_mode=DCDC_ENABLE_OFF, alive=0,
               vset1_v=None, mode0=0, flag1=0, flag2=0, stat_3b=0, param_13b=0,
               variant=DEFAULT_VARIANT, p01_variant=None):
    vp = get_variant(variant)
    p01 = vp["default_p01_variant"] if p01_variant is None else p01_variant
    v0 = clamp(float(vset_v), vp["dcdc_vset_min_v"], vp["dcdc_vset_max_v"])
    v1 = v0 if vset1_v is None else clamp(float(vset1_v), vp["dcdc_vset_min_v"], vp["dcdc_vset_max_v"])
    raw0 = int(round(v0 * 100.0))
    raw1 = int(round(v1 * 100.0))
    if raw0 > DCDC_VSET_RAW_VALID_MAX or raw1 > DCDC_VSET_RAW_VALID_MAX:
        raise ValueError("0x3EB raw voltage exceeds valid limit 2900")
    if enable_mode not in (0, 1, 2, 3, 7):
        raise ValueError("0x3EB EnableMode must be 0, 1, 2, 3, or 7 (SNA)")

    buf = bytearray(8)
    set_bits(buf, 8, 4, alive % 15)
    if p01 == P01_VARIANT_NIBBLE:
        set_bits(buf, 12, 4, (DID_3EB >> 8) & 0x0F)
    set_bits(buf, 16, 2, mode0 & 0x3)
    if vp["dcdc_enable_bit"] == 18:
        set_bits(buf, 18, 3, enable_mode & 0x7)
        set_bits(buf, 48, 3, stat_3b & 0x7)
    else:
        set_bits(buf, 18, 3, flag1 & 0x7)
        set_bits(buf, 48, 3, enable_mode & 0x7)
    set_bits(buf, 21, 3, flag2 & 0x7)
    set_bits(buf, 24, 12, raw0)
    set_bits(buf, 36, 12, raw1)
    set_bits(buf, 51, 13, param_13b & 0x1FFF)
    buf[0] = e2e_p01_crc8(DID_3EB, buf, variant=p01)
    return bytes(buf)


def encode_128_ac_limit(ac_limit_a=OBC_AC_DEFAULT_A, alive=0, sna=False,
                        variant=DEFAULT_VARIANT, p01_variant=None):
    vp = get_variant(variant)
    p01 = vp["default_p01_variant"] if p01_variant is None else p01_variant
    frame = bytearray(64)
    sub = bytearray(8)
    set_bits(sub, 8, 4, alive % 15)
    if p01 == P01_VARIANT_NIBBLE:
        set_bits(sub, 12, 4, (DID_128_SUB32 >> 8) & 0x0F)
    if sna:
        raw = OBC_AC_SNA
    else:
        clamped = clamp(float(ac_limit_a), vp["obc_ac_min_a"], vp["obc_ac_1ph_max_a"])
        raw = int(round(clamped / 0.5))
    sub[7] = raw & 0xFF
    sub[0] = e2e_p01_crc8(DID_128_SUB32, sub, variant=p01)
    frame[32:40] = sub
    return bytes(frame)


def encode_2e2(mode=OBC_2E2_MODE_INIT, limit0=0.0, limit1=0.0, limit2=0.0,
               pct=0, alive=0):
    buf = bytearray(16)
    set_bits(buf, 16, 8, alive & 0xFF)
    set_bits(buf, 24, 4, mode & 0xF)
    r0 = int(round(clamp(float(limit0), OBC_2E2_LIMIT_MIN, OBC_2E2_LIMIT_MAX) / 2.5))
    r1 = int(round(clamp(float(limit1), OBC_2E2_LIMIT_MIN, OBC_2E2_LIMIT_MAX) / 2.5))
    r2 = int(round(clamp(float(limit2), OBC_2E2_LIMIT_MIN, OBC_2E2_LIMIT_MAX) / 2.5))
    rp = int(round(clamp(float(pct), OBC_2E2_PCT_MIN, OBC_2E2_PCT_MAX) / 2.0))
    set_bits(buf, 28, 12, min(r0, 4000))
    set_bits(buf, 40, 12, min(r1, 4000))
    set_bits(buf, 56, 12, min(r2, 4000))
    set_bits(buf, 72, 6, min(rp, 50))
    crc = e2e_p05_crc16(DID_2E2, buf)
    buf[0] = crc & 0xFF
    buf[1] = (crc >> 8) & 0xFF
    return bytes(buf)


def encode_bms_091_0aa(data_id=DID_091, dlc=48, pack_v=CCS_DEFAULT_PACK_V,
                       pack_i_a=CCS_DEFAULT_PACK_I_A, i_lim_a=0.0, alive=0):
    """
    Build BMS -> CCU 0x091 (48 B, DataID 0x0027) or redundant 0x0AA (64 B,
    DataID 0x0028) on AE_CAN_FD with exact decompiled signals [C]:
      * I_HV_BATT_0P1A  @ 24|16 (0.1 A/LSB, offset -1400, -1400..+3000 A)
      * U_HV_BATT_0P5V  @ 84|12 (0.5 V/LSB, 0..1000 V, clamped to 0..500 V)
      * I_LIM_12B_1..7  @ 40, 128, 140, 152, 164, 176, 192 (12b, 0.5 A/LSB, offset -1023)
      * BMS_S16_B6/B8/B14 @ 52, 68, 112 (16b, offset -32768 -> 0x8000 = 0)
    Protected by E2E Profile 05 over the first 32 bytes (256-bit window) [C].
    """
    buf = bytearray(max(32, int(dlc)))
    set_bits(buf, 16, 8, alive & 0xFF)

    i_raw = int(round((clamp(float(pack_i_a), -1400.0, 3000.0) + 1400.0) / 0.1))
    set_bits(buf, 24, 16, clamp(i_raw, 0, 44000))

    u_raw = int(round(clamp(float(pack_v), 0.0, 500.0) / 0.5))
    set_bits(buf, 84, 12, clamp(u_raw, 0, 2000))

    # Signed 16-bit offset -32768 fields initialized to physical 0 (raw 0x8000)
    for bpos in (52, 68, 112):
        set_bits(buf, bpos, 16, 0x8000)

    # 7x 12-bit current limit slots (0.5 A/LSB, offset -1023, valid 0x2E..0xFCE)
    lim_clamped = clamp(float(i_lim_a), -1000.0, 500.0)
    lim_raw = clamp(int(round((lim_clamped + 1023.0) / 0.5)), 0x2E, 0xFCE)
    for bpos in (40, 128, 140, 152, 164, 176, 192):
        set_bits(buf, bpos, 12, lim_raw)

    crc = e2e_p05_crc16(data_id, buf, e2e_len=32)
    buf[0] = crc & 0xFF
    buf[1] = (crc >> 8) & 0xFF
    return bytes(buf)


def encode_bms_13a_146(data_id=DID_13A, soc_pct=CCS_DEFAULT_SOC_PCT,
                       temp_c=CCS_DEFAULT_TEMP_C, energy_wh=50000.0,
                       cap_or_res=2000, alive=0):
    """
    Build BMS -> CCU 0x13A (32 B, DataID 0x0019) or redundant 0x146 (32 B,
    DataID 0x001A) on AE_CAN_FD with exact decompiled signals [C]:
      * BMS_CAP_OR_RES  @ 88|12  (0..4000)
      * TEMP_BATT_1..4  @ 104, 192, 200, 208 (8b, 1 degC/LSB, offset -48)
      * BMS_ENERGY_50   @ 128|10 (50/LSB, 0..51000)
      * SOC_HIRES_PCT   @ 160|10 (0.1 %/LSB, 0..100 %)
      * SOC_PCT_0P5     @ 216|8  (0.5 %/LSB, 0..100 %)
    Protected by E2E Profile 05 (32-byte window) [C].
    """
    buf = bytearray(32)
    set_bits(buf, 16, 8, alive & 0xFF)

    set_bits(buf, 88, 12, clamp(int(cap_or_res), 0, 4000))
    t_raw = clamp(int(round(float(temp_c) + 48.0)), 0, 252)
    for bpos in (104, 192, 200, 208):
        set_bits(buf, bpos, 8, t_raw)

    e_raw = clamp(int(round(clamp(float(energy_wh), 0.0, 51000.0) / 50.0)), 0, 1020)
    set_bits(buf, 128, 10, e_raw)

    soc = clamp(float(soc_pct), 0.0, 100.0)
    set_bits(buf, 160, 10, clamp(int(round(soc / 0.1)), 0, 1000))
    set_bits(buf, 216, 8, clamp(int(round(soc / 0.5)), 0, 200))

    crc = e2e_p05_crc16(data_id, buf, e2e_len=32)
    buf[0] = crc & 0xFF
    buf[1] = (crc >> 8) & 0xFF
    return bytes(buf)


def encode_hv32_p05(data_id, alive=0, dlc=32, payload_override=None):
    """Generic P05 encoder (kept for backward compatibility & raw overrides)."""
    buf = bytearray(max(32, int(dlc)))
    if payload_override:
        ov = bytes(payload_override)[:len(buf)]
        buf[:len(ov)] = ov
    buf[2] = alive & 0xFF
    crc = e2e_p05_crc16(data_id, buf, e2e_len=32)
    buf[0] = crc & 0xFF
    buf[1] = (crc >> 8) & 0xFF
    return bytes(buf)


# ---------------------------------------------------------------------------
# 6. Frame Decoders (Host loopback + Newly Confirmed CCU TX 0x08A / 0x32B) [C]
# ---------------------------------------------------------------------------

def decode_nm_53a(data):
    if len(data) < 2:
        return None
    return dict(
        src_node_id=data[0],
        cbv=data[1],
        user_data=hexstr(data[2:8]) if len(data) >= 8 else hexstr(data[2:]),
    )


def decode_alive_5ba(data):
    return dict(
        raw_hex=hexstr(data),
        raw_u64=int.from_bytes(bytes(data[:8]).ljust(8, bytes(1)), "little"),
    )


def decode_3eb(data, variant=DEFAULT_VARIANT, p01_variant=None):
    if len(data) < 8:
        return None
    vp = get_variant(variant)
    p01 = vp["default_p01_variant"] if p01_variant is None else p01_variant
    raw0 = get_bits(data, 24, 12)
    raw1 = get_bits(data, 36, 12)
    en_bit = vp["dcdc_enable_bit"]
    return dict(
        crc=data[0],
        crc_ok=e2e_p01_ok(DID_3EB, data, variant=p01),
        alive=get_bits(data, 8, 4),
        did_nibble=get_bits(data, 12, 4),
        mode0=get_bits(data, 16, 2),
        flag1=get_bits(data, 18, 3),
        flag2=get_bits(data, 21, 3),
        vset0_v=round(raw0 * 0.01, 2),
        vset1_v=round(raw1 * 0.01, 2),
        enable_mode=get_bits(data, en_bit, 3),
        stat_3b=get_bits(data, 48, 3),
        param_13b=get_bits(data, 51, 13),
    )


def decode_128_sub32(data, variant=DEFAULT_VARIANT, p01_variant=None):
    if len(data) < 40:
        return None
    vp = get_variant(variant)
    p01 = vp["default_p01_variant"] if p01_variant is None else p01_variant
    sub = data[32:40]
    raw = sub[7]
    return dict(
        crc=sub[0],
        crc_ok=e2e_p01_ok(DID_128_SUB32, sub, variant=p01),
        alive=get_bits(sub, 8, 4),
        did_nibble=get_bits(sub, 12, 4),
        ac_limit_raw=raw,
        ac_limit_a=None if raw == OBC_AC_SNA else round(raw * 0.5, 1),
        is_sna=(raw == OBC_AC_SNA),
    )


def decode_2e2(data):
    if len(data) < 10:
        return None
    return dict(
        crc=data[0] | (data[1] << 8),
        crc_ok=e2e_p05_ok(DID_2E2, data),
        alive=get_bits(data, 16, 8),
        mode=get_bits(data, 24, 4),
        limit0=round(get_bits(data, 28, 12) * 2.5, 1),
        limit1=round(get_bits(data, 40, 12) * 2.5, 1),
        limit2=round(get_bits(data, 56, 12) * 2.5, 1),
        pct=get_bits(data, 72, 6) * 2,
    )


def decode_bms_091_0aa(data, data_id=DID_091):
    if len(data) < 32:
        return None
    return dict(
        crc=data[0] | (data[1] << 8),
        crc_ok=e2e_p05_ok(data_id, data, e2e_len=32),
        alive=get_bits(data, 16, 8),
        pack_i_a=round(get_bits(data, 24, 16) * 0.1 - 1400.0, 1),
        pack_v=round(get_bits(data, 84, 12) * 0.5, 1),
        i_lim_a=round(get_bits(data, 40, 12) * 0.5 - 1023.0, 1),
    )


def decode_bms_13a_146(data, data_id=DID_13A):
    if len(data) < 32:
        return None
    return dict(
        crc=data[0] | (data[1] << 8),
        crc_ok=e2e_p05_ok(data_id, data, e2e_len=32),
        alive=get_bits(data, 16, 8),
        cap_or_res=get_bits(data, 88, 12),
        temp_c=[get_bits(data, b, 8) - 48 for b in (104, 192, 200, 208)],
        energy_wh=get_bits(data, 128, 10) * 50,
        soc_hires_pct=round(get_bits(data, 160, 10) * 0.1, 1),
        soc_pct=round(get_bits(data, 216, 8) * 0.5, 1),
    )


def decode_tx_08a(data):
    """
    Decode CCU -> BMS Tx frame 0x08A (12 B, E2E P05 DataID 0x0076) [C].
    Bit layout confirmed from Pack_TxP05_1 @ 0x01162CC8; physical scaling [U].
    """
    if len(data) < 12:
        return None
    return dict(
        crc=data[0] | (data[1] << 8),
        crc_ok=e2e_p05_ok(DID_TX_08A, data, e2e_len=12),
        alive=get_bits(data, 16, 8),
        u8_b3=get_bits(data, 24, 8),
        stat_b4lo=get_bits(data, 32, 2),
        stat_b4hi=get_bits(data, 34, 6),
        u8_b5=get_bits(data, 40, 8),
        u10_b6=get_bits(data, 48, 10),
        u10_b7=get_bits(data, 58, 10),
        u12_b8=get_bits(data, 68, 12),
        u12_b10=get_bits(data, 80, 12),
        stat_b11hi=get_bits(data, 92, 4),
    )


def _scale_i_0p5a(raw):
    """12-bit current: 0.5 A/bit, offset -1023 A. 0xFFD/E/F = init/error/invalid -> None [C]."""
    if raw >= 0xFFD:
        return None
    return round(raw * 0.5 - 1023.0, 1)


def _scale_u_0p5v(raw):
    """12-bit voltage: 0.5 V/bit, offset 0 V, valid up to 0x7FE (1023 V) [C]."""
    if raw > 0x7FE:
        return None
    return round(raw * 0.5, 1)


TX_32B_FLAG_NAMES = {0xFFD: "init", 0xFFE: "error", 0xFFF: "invalid"}


def decode_tx_32b(data):
    """
    Decode CCU -> BMS Tx frame 0x32B (24 B, E2E P05 DataID 0x0026) [C].
    Physical scaling confirmed in Tx_0x32B_Builder @ 0x0134F178..0x0134F554:
      six 12-bit currents (0.5 A/bit, -1023 A offset; 0xFFD/E/F = init/error/invalid)
      two 12-bit voltages (0.5 V/bit). Remaining fields: bitfields [C], labels [U].
    """
    if len(data) < 24:
        return None
    i_pos = (("i1_a", 24), ("i2_a", 36), ("i3_a", 48), ("i4_a", 60), ("i5_a", 160), ("i6_a", 104))
    out = dict(
        crc=data[0] | (data[1] << 8),
        crc_ok=e2e_p05_ok(DID_TX_32B, data, e2e_len=24),
        alive=get_bits(data, 16, 8),
    )
    flags = {}
    for name, bpos in i_pos:
        raw = get_bits(data, bpos, 12)
        out[name] = _scale_i_0p5a(raw)
        if raw in TX_32B_FLAG_NAMES:
            flags[name] = TX_32B_FLAG_NAMES[raw]
    out["u1_v"] = _scale_u_0p5v(get_bits(data, 72, 12))
    out["u2_v"] = _scale_u_0p5v(get_bits(data, 84, 12))
    out["flags"] = flags
    out.update(
        stat_b12lo=get_bits(data, 96, 4),
        stat_b12hi=get_bits(data, 100, 4),
        u12_b14=get_bits(data, 116, 12),
        u16_b16=get_bits(data, 128, 16),
        u16_b18=get_bits(data, 144, 16),
        u12_b21=get_bits(data, 172, 12),
        stat_b23lo=get_bits(data, 184, 4),
        stat_b23hi=get_bits(data, 188, 4),
    )
    return out


# ---------------------------------------------------------------------------
# 7. UDS Extended-Addressing ISO-TP Helper (0x6F1 -> 0x63A) [C]
# ---------------------------------------------------------------------------

def build_uds_sf_request(service_payload, target_addr=CCU_DIAG_ADDR):
    p = bytes(service_payload)
    buf = bytearray(64)
    buf[0] = target_addr & 0xFF
    if len(p) <= 6:
        buf[1] = len(p) & 0x0F
        buf[2:2 + len(p)] = p
    elif len(p) <= 61:
        buf[1] = 0x00
        buf[2] = len(p) & 0xFF
        buf[3:3 + len(p)] = p
    else:
        raise ValueError("UDS SF payload too long (%d bytes)" % len(p))
    return bytes(buf)


def build_uds_flow_control(target_addr=CCU_DIAG_ADDR, block_size=0, st_min=0):
    buf = bytearray(8)
    buf[0] = target_addr & 0xFF
    buf[1] = 0x30
    buf[2] = block_size & 0xFF
    buf[3] = st_min & 0xFF
    return bytes(buf)


class UdsReassembler:
    def __init__(self, tester_addr=TESTER_ADDR):
        self.tester_addr = tester_addr
        self.reset()

    def reset(self):
        self._buf = bytearray()
        self._expected = 0
        self._next_sn = 1

    def feed(self, frame):
        if len(frame) < 2 or frame[0] != self.tester_addr:
            return None, False
        pci = frame[1]
        ftype = (pci >> 4) & 0x0F

        if ftype == 0x0:
            sf_len = pci & 0x0F
            if sf_len == 0 and len(frame) >= 3:
                sf_len = frame[2]
                payload = bytes(frame[3:3 + sf_len])
            else:
                payload = bytes(frame[2:2 + sf_len])
            self.reset()
            return payload, False

        if ftype == 0x1:
            if len(frame) < 4:
                return None, False
            ff_len = ((pci & 0x0F) << 8) | frame[2]
            if ff_len == 0 and len(frame) >= 7:
                ff_len = int.from_bytes(frame[3:7], "big")
                chunk = frame[7:]
            else:
                chunk = frame[3:]
            self._buf = bytearray(chunk[:ff_len])
            self._expected = ff_len
            self._next_sn = 1
            if len(self._buf) >= self._expected:
                out = bytes(self._buf[:self._expected])
                self.reset()
                return out, False
            return None, True

        if ftype == 0x2 and self._expected > 0:
            sn = pci & 0x0F
            if sn != (self._next_sn & 0x0F):
                self.reset()
                return None, False
            self._next_sn = (self._next_sn + 1) & 0x0F
            rem = self._expected - len(self._buf)
            self._buf.extend(frame[2:2 + rem])
            if len(self._buf) >= self._expected:
                out = bytes(self._buf[:self._expected])
                self.reset()
                return out, False
            return None, False

        return None, False


# BMW SP21 CCU DTC prefix classes from CCU01_UDS_AND_TELEMETRY.md (Dem table @ 0x010998F8) [C]
DTC_PREFIX_CLASSES = (
    (0xFFF000, 0x224000, "CCU OBC / LV DC-DC / charge port / HVIL / NTC"),
    (0xFFFF00, 0x023A00, "CCU internal / communication"),
    (0xFFF000, 0xD79000, "CAN / E2E / SecOC timeout / network"),
    (0xFFF000, 0xBA0000, "CAN / E2E / SecOC timeout / network"),
    (0xFFF000, 0xCE1000, "CAN / E2E / SecOC timeout / network"),
    (0xFFF000, 0xE4D000, "CAN / E2E / SecOC timeout / network"),
    (0xFFF000, 0x801000, "CAN / E2E / SecOC timeout / network"),
    (0xFFF000, 0x030000, "BMW SP21 CCU group 0x030xxx"),
    (0xFFF000, 0x031000, "BMW SP21 CCU group 0x031xxx"),
    (0xFFF000, 0x032000, "BMW SP21 CCU group 0x032xxx"),
    (0xFFF000, 0x038000, "BMW SP21 CCU group 0x038xxx"),
    (0xFFF000, 0x039000, "BMW SP21 CCU group 0x039xxx"),
    (0xFFF000, 0x03F000, "BMW SP21 CCU group 0x03Fxxx"),
)


def classify_dtc(code):
    """Return a plain-English group label for a 3-byte BMW DTC code."""
    for mask, prefix, label in DTC_PREFIX_CLASSES:
        if (code & mask) == prefix:
            return label
    return "unclassified"


def parse_dtc_response(payload):
    """Parse a 59 02 response into a list of dicts (code, status, group)."""
    out = []
    if not payload or len(payload) < 3 or payload[0] != 0x59:
        return out
    body = payload[3:]
    for i in range(0, len(body) - 3, 4):
        code = (body[i] << 16) | (body[i + 1] << 8) | body[i + 2]
        st = body[i + 3]
        out.append(dict(code="0x%06X" % code, status=st, group=classify_dtc(code), flags=dtc_status_flags(st)))
    return out


# Compact bench DID sweep from CCU01_UDS_AND_TELEMETRY.md (lengths [C], labels mostly [U])
UDS_SWEEP_DIDS = OrderedDict(
    [(0xF186, "Active diagnostic session"), (0xF18A, "System supplier ID"),
     (0xF18B, "ECU manufacturing date"), (0xF18C, "ECU serial number"),
     (0xF190, "VIN"), (0xF150, "BMW hardware / SVK ID"),
     (0x401E, "Supply voltage KL30 & status"), (0x401F, "Supply voltage KL15 & status")]
    + [(d, "CCU/OBC/DC-DC compact live reading [U]") for d in range(0xA8D0, 0xA8D5)]
    + [(d, "Power-stage / HVIL / CP/PP / NTC / lock scalar [U]") for d in
       (0xE407, 0xE408, 0xE409, 0xE40A, 0xE40B, 0xE4C5, 0xE4C6, 0xE4D5, 0xE4EE, 0xE4EF)]
    + [(d, "Charge port / lock / NTC / OBC / LV DC-DC scalar [U]") for d in
       (0xE50E, 0xE528, 0xE532, 0xE536, 0xE537, 0xE538, 0xE539, 0xE53A, 0xE53B, 0xE53C,
        0xE563, 0xE570, 0xE5AD, 0xE5AE, 0xE5AF, 0xE5B0, 0xE5B1, 0xE5B2, 0xE5B3,
        0xE5D1, 0xE5D2, 0xE5D3, 0xE5D4, 0xE5D5, 0xE5E3, 0xE5E4, 0xE5E5)]
    + [(d, "16-bit live sensor / analog channel [U]") for d in range(0xE680, 0xE687)]
)


# ----------------------------------------------------------------------------
# Diagnostics helpers used by the dashboard Diagnostics panel (plain-English output)
# ----------------------------------------------------------------------------
# Standard ISO 14229 DTC status byte bits, lowest bit first.
DTC_STATUS_BITS = (
    (0x01, "test failed"),
    (0x02, "failed this cycle"),
    (0x04, "pending"),
    (0x08, "confirmed"),
    (0x10, "not completed since clear"),
    (0x20, "failed since clear"),
    (0x40, "not completed this cycle"),
    (0x80, "warning lamp requested"),
)

# Common ISO 14229 negative response codes, so a refusal reads in plain English.
UDS_NRC_NAMES = {
    0x10: "general reject", 0x11: "service not supported", 0x12: "sub-function not supported",
    0x13: "wrong message length", 0x22: "conditions not correct", 0x31: "request out of range (DID not supported)",
    0x33: "security access denied", 0x72: "general programming failure", 0x78: "response pending",
    0x7E: "sub-function not supported in this session", 0x7F: "service not supported in this session",
}

# ECU identity DIDs read by the Diagnostics panel's "Identify ECU" button.
DIAG_IDENTITY_DIDS = (0xF186, 0xF18A, 0xF18B, 0xF18C, 0xF190, 0xF150)


def dtc_status_flags(status):
    """Turn a DTC status byte into a list of plain-English flags."""
    return [name for bit, name in DTC_STATUS_BITS if status & bit]


def did_label(did):
    """Known label for a DID from Ian's lists, or an empty string."""
    return UDS_SWEEP_DIDS.get(did) or UDS_VERIFY_DIDS.get(did) or ""


def parse_hex_did(text):
    """Accept 'F186', '0xF186' or 'f1 86'. Returns an int 0..0xFFFF or raises ValueError."""
    t = str(text).strip().lower().replace(" ", "")
    if t.startswith("0x"):
        t = t[2:]
    if not t or len(t) > 4 or any(c not in "0123456789abcdef" for c in t):
        raise ValueError("DID must be 1-4 hex digits, e.g. F186")
    return int(t, 16)


def describe_did_response(did, resp):
    """Structured result for one 22 read: raw hex, printable ASCII, label, any refusal reason."""
    out = dict(did="%04X" % did, label=did_label(did), ok=False, hex="", ascii="", error="")
    if resp is None:
        out["error"] = "no reply (timeout)"
    elif len(resp) >= 3 and resp[0] == 0x7F:
        out["error"] = "refused: NRC 0x%02X %s" % (resp[2], UDS_NRC_NAMES.get(resp[2], ""))
    elif len(resp) >= 3 and resp[0] == 0x62:
        data = resp[3:]
        out["ok"] = True
        out["hex"] = " ".join("%02X" % b for b in data)
        printable = "".join(chr(b) if 32 <= b < 127 else "." for b in data)
        # Only show ASCII when most of the bytes are printable text
        if data and sum(32 <= b < 127 for b in data) >= max(2, len(data) * 0.6):
            out["ascii"] = printable
    else:
        out["error"] = "unexpected reply: " + " ".join("%02X" % b for b in resp)
    return out


def format_uds_response(payload):
    if not payload:
        return "(empty)"
    sid = payload[0]
    if sid == 0x7F and len(payload) >= 3:
        return "NRC 0x%02X for service 0x%02X" % (payload[2], payload[1])
    if sid == 0x62 and len(payload) >= 3:
        did = (payload[1] << 8) | payload[2]
        val = payload[3:]
        ascii_part = "".join(chr(b) if 32 <= b < 127 else "." for b in val)
        return "DID 0x%04X: %s  |  ASCII: %s" % (did, hexstr(val), ascii_part)
    if sid == 0x59 and len(payload) >= 3:
        body = payload[3:]
        dtcs = []
        for i in range(0, len(body) - 3, 4):
            code = (body[i] << 16) | (body[i + 1] << 8) | body[i + 2]
            st = body[i + 3]
            dtcs.append("0x%06X(st=0x%02X, %s)" % (code, st, classify_dtc(code)))
        return "DTCs (%d): %s" % (len(dtcs), ", ".join(dtcs) if dtcs else "none")
    return "SID 0x%02X: %s" % (sid, hexstr(payload[1:]))


# ---------------------------------------------------------------------------
# 8. Live Status & Byte-Change Tracker
# ---------------------------------------------------------------------------

class CcuStatus:
    def __init__(self):
        self.lock = threading.Lock()
        self.frames = {}
        self.byte_changes = []
        self.nm_53a = None
        self.alive_5ba = None
        self.tx_08a = None
        self.tx_32b = None
        self.uds_results = OrderedDict()

    def update(self, bus, can_id, data, now=None):
        now = time.monotonic() if now is None else now
        raw = bytes(data)
        with self.lock:
            key = (bus, can_id)
            prev = self.frames.get(key)
            if prev is not None and prev["data"] != raw:
                old = prev["data"]
                changed = [i for i in range(max(len(old), len(raw)))
                           if (old[i] if i < len(old) else None) != (raw[i] if i < len(raw) else None)]
                self.byte_changes.append((now, bus, can_id, changed, hexstr(old), hexstr(raw)))
                if len(self.byte_changes) > 60:
                    self.byte_changes = self.byte_changes[-60:]
            self.frames[key] = dict(
                data=raw,
                count=1 if prev is None else prev["count"] + 1,
                t=now,
                first_t=now if prev is None else prev["first_t"],
            )
            if bus == BUS_AE and can_id == ID_NM_CCU_TX:
                self.nm_53a = decode_nm_53a(raw)
            elif bus == BUS_AE and can_id == ID_ALIVE_CCU_TX:
                self.alive_5ba = decode_alive_5ba(raw)
            elif bus == BUS_AE and can_id == ID_TX_08A:
                self.tx_08a = decode_tx_08a(raw)
            elif bus == BUS_AE and can_id == ID_TX_32B:
                self.tx_32b = decode_tx_32b(raw)

    def is_awake(self, max_age_s=2.0, now=None):
        now = time.monotonic() if now is None else now
        with self.lock:
            for cid in (ID_NM_CCU_TX, ID_ALIVE_CCU_TX):
                f = self.frames.get((BUS_AE, cid))
                if f is not None and (now - f["t"]) <= max_age_s:
                    return True
        return False


# ---------------------------------------------------------------------------
# 9. Variant-Aware Command State (Safe Defaults + Interlocks)
# ---------------------------------------------------------------------------

class BenchState:
    def __init__(self, variant=DEFAULT_VARIANT, allow_dcdc=False, allow_obc=False,
                 allow_ccs=False, enable_hv32=False, p01_variant=None):
        self.lock = threading.Lock()
        self.variant = get_variant(variant)["key"]
        self.profile = get_variant(self.variant)
        self.allow_dcdc = bool(allow_dcdc)
        self.allow_obc = bool(allow_obc)
        self.allow_ccs = bool(allow_ccs)
        self.enable_hv32 = bool(enable_hv32)
        self.p01_variant = self.profile["default_p01_variant"] if p01_variant is None else p01_variant

        self.nm_on = True
        self.nm_src_node = 0x10

        self.dcdc_tx_on = False
        self.dcdc_vset_v = self.profile["dcdc_vset_default_v"]
        self.dcdc_enable_mode = DCDC_ENABLE_OFF

        self.obc_tx_on = False
        self.obc_ac_limit_a = self.profile["obc_ac_default_a"]
        self.obc_ac_sna = True
        self.obc_2e2_mode = OBC_2E2_MODE_INIT
        self.obc_2e2_limit0 = 0.0
        self.obc_2e2_limit1 = 0.0
        self.obc_2e2_limit2 = 0.0
        self.obc_2e2_pct = 0

        # CCS BMS/SME emulation state (0x091/0x0AA + 0x13A/0x146) - starts OFF
        self.ccs_tx_on = False
        self.ccs_pack_v = self.profile["ccs_nom_pack_v"]
        self.ccs_pack_i_a = CCS_DEFAULT_PACK_I_A
        self.ccs_i_lim_a = 0.0
        self.ccs_soc_pct = CCS_DEFAULT_SOC_PCT
        self.ccs_temp_c = CCS_DEFAULT_TEMP_C

        self.ctr_3eb = AliveCounterP01()
        self.ctr_128 = AliveCounterP01()
        self.ctr_2e2 = AliveCounterP05()
        self.ctr_hv32 = {
            ID_HV32_091: AliveCounterP05(),
            ID_HV32_0AA: AliveCounterP05(),
            ID_HV32_13A: AliveCounterP05(),
            ID_HV32_146: AliveCounterP05(),
        }

    def set_dcdc(self, vset_v=None, enable_mode=None, tx_on=None):
        with self.lock:
            if vset_v is not None:
                self.dcdc_vset_v = clamp(
                    float(vset_v), self.profile["dcdc_vset_min_v"], self.profile["dcdc_vset_max_v"]
                )
            if enable_mode is not None:
                m = int(enable_mode)
                if m not in (0, 1, 2, 3):
                    raise ValueError("LV DC-DC EnableMode must be 0 (off) or 1..3 (enable)")
                if m != 0 and not self.allow_dcdc:
                    raise PermissionError("LV DC-DC enable blocked: pass --allow-dcdc (or unlock in UI)")
                self.dcdc_enable_mode = m
                if m != 0:
                    self.dcdc_tx_on = True
            if tx_on is not None:
                self.dcdc_tx_on = bool(tx_on)

    def set_obc(self, ac_limit_a=None, mode=None, limit0=None, limit1=None,
                limit2=None, pct=None, active=None, tx_on=None):
        with self.lock:
            if ac_limit_a is not None:
                self.obc_ac_limit_a = clamp(
                    float(ac_limit_a), self.profile["obc_ac_min_a"], self.profile["obc_ac_1ph_max_a"]
                )
            if mode is not None:
                m = int(mode)
                if not (0 <= m <= 0xF):
                    raise ValueError("0x2E2 mode must be 0..15")
                if m not in (OBC_2E2_MODE_INIT, 0xE, 0xF) and not self.allow_obc:
                    raise PermissionError("OBC active mode blocked: pass --allow-obc (or unlock in UI)")
                self.obc_2e2_mode = m
            if limit0 is not None:
                self.obc_2e2_limit0 = clamp(float(limit0), OBC_2E2_LIMIT_MIN, OBC_2E2_LIMIT_MAX)
            if limit1 is not None:
                self.obc_2e2_limit1 = clamp(float(limit1), OBC_2E2_LIMIT_MIN, OBC_2E2_LIMIT_MAX)
            if limit2 is not None:
                self.obc_2e2_limit2 = clamp(float(limit2), OBC_2E2_LIMIT_MIN, OBC_2E2_LIMIT_MAX)
            if pct is not None:
                self.obc_2e2_pct = int(round(clamp(float(pct), OBC_2E2_PCT_MIN, OBC_2E2_PCT_MAX)))
            if active is True:
                if not self.allow_obc:
                    raise PermissionError("OBC enable blocked: pass --allow-obc (or unlock in UI)")
                self.obc_tx_on = True
                self.obc_ac_sna = False
                if self.obc_2e2_mode in (OBC_2E2_MODE_INIT, 0xE, 0xF):
                    self.obc_2e2_mode = OBC_2E2_MODE_DEFAULT
                if self.obc_2e2_limit0 == 0.0:
                    self.obc_2e2_limit0 = OBC_2E2_LIMIT_MAX
                if self.obc_2e2_limit1 == 0.0:
                    self.obc_2e2_limit1 = OBC_2E2_LIMIT_MAX
                if self.obc_2e2_limit2 == 0.0:
                    self.obc_2e2_limit2 = OBC_2E2_LIMIT_MAX
                if self.obc_2e2_pct == 0:
                    self.obc_2e2_pct = OBC_2E2_PCT_MAX
            elif active is False:
                self.obc_ac_sna = True
                self.obc_2e2_mode = OBC_2E2_MODE_INIT
                self.obc_2e2_limit0 = 0.0
                self.obc_2e2_limit1 = 0.0
                self.obc_2e2_limit2 = 0.0
                self.obc_2e2_pct = 0
            if tx_on is not None:
                self.obc_tx_on = bool(tx_on)

    def set_ccs(self, pack_v=None, pack_i_a=None, i_lim_a=None, soc_pct=None,
                temp_c=None, active=None):
        with self.lock:
            if pack_v is not None:
                self.ccs_pack_v = clamp(float(pack_v), 0.0, self.profile["ccs_max_v"])
            if pack_i_a is not None:
                self.ccs_pack_i_a = clamp(float(pack_i_a), -1400.0, self.profile["ccs_max_a"])
            if i_lim_a is not None:
                self.ccs_i_lim_a = clamp(float(i_lim_a), 0.0, self.profile["ccs_cont_a"])
            if soc_pct is not None:
                self.ccs_soc_pct = clamp(float(soc_pct), 0.0, 100.0)
            if temp_c is not None:
                self.ccs_temp_c = clamp(float(temp_c), -48.0, 204.0)
            if active is True:
                if not self.allow_ccs:
                    raise PermissionError("CCS BMS emulation blocked: pass --allow-ccs (or unlock in UI)")
                self.ccs_tx_on = True
                if self.ccs_i_lim_a <= 0.0:
                    self.ccs_i_lim_a = CCS_DEFAULT_I_LIM_A
            elif active is False:
                self.ccs_i_lim_a = 0.0
                self.ccs_tx_on = False

    def safe_disable(self):
        with self.lock:
            self.dcdc_enable_mode = DCDC_ENABLE_OFF
            self.obc_ac_sna = True
            self.obc_2e2_mode = OBC_2E2_MODE_INIT
            self.obc_2e2_limit0 = 0.0
            self.obc_2e2_limit1 = 0.0
            self.obc_2e2_limit2 = 0.0
            self.obc_2e2_pct = 0
            # Taper CCS BMS current limit to 0 A immediately
            self.ccs_i_lim_a = 0.0

    def build_frame(self, can_id):
        with self.lock:
            if can_id == ID_NM_WAKE:
                return encode_nm_510(src_node_id=self.nm_src_node) if self.nm_on else None
            if can_id == ID_DCDC_CTRL:
                if not self.dcdc_tx_on:
                    return None
                return encode_3eb(
                    vset_v=self.dcdc_vset_v,
                    enable_mode=self.dcdc_enable_mode,
                    alive=self.ctr_3eb.next(),
                    variant=self.variant,
                    p01_variant=self.p01_variant,
                )
            if can_id == ID_OBC_AC_LIM:
                if not (self.obc_tx_on or self.ccs_tx_on):
                    return None
                return encode_128_ac_limit(
                    ac_limit_a=self.obc_ac_limit_a,
                    alive=self.ctr_128.next(),
                    sna=self.obc_ac_sna,
                    variant=self.variant,
                    p01_variant=self.p01_variant,
                )
            if can_id == ID_OBC_CTRL:
                if not (self.obc_tx_on or self.ccs_tx_on):
                    return None
                return encode_2e2(
                    mode=self.obc_2e2_mode,
                    limit0=self.obc_2e2_limit0,
                    limit1=self.obc_2e2_limit1,
                    limit2=self.obc_2e2_limit2,
                    pct=self.obc_2e2_pct,
                    alive=self.ctr_2e2.next(),
                )
            if can_id in (ID_HV32_091, ID_HV32_0AA):
                if not (self.ccs_tx_on or (self.obc_tx_on and self.enable_hv32)):
                    return None
                did = DID_091 if can_id == ID_HV32_091 else DID_0AA
                dlc = self.profile["hv32_dlcs"][can_id]
                return encode_bms_091_0aa(
                    data_id=did, dlc=dlc,
                    pack_v=self.ccs_pack_v,
                    pack_i_a=self.ccs_pack_i_a,
                    i_lim_a=self.ccs_i_lim_a if self.ccs_tx_on else 0.0,
                    alive=self.ctr_hv32[can_id].next(),
                )
            if can_id in (ID_HV32_13A, ID_HV32_146):
                if not (self.ccs_tx_on or (self.obc_tx_on and self.enable_hv32)):
                    return None
                did = DID_13A if can_id == ID_HV32_13A else DID_146
                return encode_bms_13a_146(
                    data_id=did,
                    soc_pct=self.ccs_soc_pct,
                    temp_c=self.ccs_temp_c,
                    alive=self.ctr_hv32[can_id].next(),
                )
            return None


# ---------------------------------------------------------------------------
# 10. CAN Bus Abstraction (SocketCAN + Mock/Dry-Run Bus)
# ---------------------------------------------------------------------------

class SimpleMsg:
    def __init__(self, arbitration_id, data, is_fd=False, bitrate_switch=False,
                 is_extended_id=False, timestamp=None):
        self.arbitration_id = int(arbitration_id)
        self.data = bytes(data)
        self.dlc = len(self.data)
        self.is_fd = bool(is_fd)
        self.bitrate_switch = bool(bitrate_switch)
        self.is_extended_id = bool(is_extended_id)
        self.timestamp = time.monotonic() if timestamp is None else timestamp


class MockCanBus:
    def __init__(self, name, simulate_ccu=True, variant=DEFAULT_VARIANT):
        self.name = name
        self.simulate_ccu = simulate_ccu
        self.variant = get_variant(variant)["key"]
        self.profile = get_variant(self.variant)
        self.sent = []
        self._rx_queue = []
        self._lock = threading.Lock()
        self.closed = False
        self._sim_dcdc_enabled = False
        self._sim_tx_ctr = AliveCounterP05()

    def send(self, msg):
        if self.closed:
            raise RuntimeError("MockCanBus %s is closed" % self.name)
        m = SimpleMsg(
            msg.arbitration_id, msg.data,
            is_fd=getattr(msg, "is_fd", False),
            bitrate_switch=getattr(msg, "bitrate_switch", False),
            is_extended_id=getattr(msg, "is_extended_id", False),
        )
        with self._lock:
            self.sent.append(m)
            if self.simulate_ccu:
                self._handle_simulated_ccu(m)

    def _build_mock_tx_08a(self, alive):
        buf = bytearray(12)
        set_bits(buf, 16, 8, alive)
        set_bits(buf, 24, 8, 1 if self._sim_dcdc_enabled else 0)
        set_bits(buf, 32, 2, 1)
        crc = e2e_p05_crc16(DID_TX_08A, buf, e2e_len=12)
        buf[0], buf[1] = crc & 0xFF, (crc >> 8) & 0xFF
        return bytes(buf)

    def _build_mock_tx_32b(self, alive):
        buf = bytearray(24)
        set_bits(buf, 16, 8, alive)
        set_bits(buf, 24, 12, int((10.0 + 1023.0) / 0.5))   # i1 = +10.0 A
        for bpos in (36, 48, 60, 160):
            set_bits(buf, bpos, 12, 2046)                    # 0.0 A
        set_bits(buf, 104, 12, 0xFFD)                        # i6 = init
        set_bits(buf, 72, 12, 730)                           # u1 = 365.0 V
        set_bits(buf, 84, 12, 0)
        set_bits(buf, 128, 16, 2400 if self._sim_dcdc_enabled else 0)
        crc = e2e_p05_crc16(DID_TX_32B, buf, e2e_len=24)
        buf[0], buf[1] = crc & 0xFF, (crc >> 8) & 0xFF
        return bytes(buf)

    def _handle_simulated_ccu(self, m):
        if self.name == BUS_AE and m.arbitration_id == ID_NM_WAKE:
            aliv = self._sim_tx_ctr.next()
            self._rx_queue.append(SimpleMsg(ID_NM_CCU_TX, bytes([CCU_DIAG_ADDR, 0x00, 0x01, 0x00, 0x00, 0x00, 0x00, 0x00]), is_fd=True, bitrate_switch=True))
            self._rx_queue.append(SimpleMsg(ID_ALIVE_CCU_TX, bytes([0x3A, 0x01, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00]), is_fd=True, bitrate_switch=True))
            self._rx_queue.append(SimpleMsg(ID_TX_08A, self._build_mock_tx_08a(aliv), is_fd=True, bitrate_switch=True))
            self._rx_queue.append(SimpleMsg(ID_TX_32B, self._build_mock_tx_32b(aliv), is_fd=True, bitrate_switch=True))

        elif self.name == BUS_AE and m.arbitration_id == ID_UDS_REQ and len(m.data) >= 5:
            if m.data[0] == CCU_DIAG_ADDR:
                pci = m.data[1]
                sf_len = pci & 0x0F
                req = m.data[2:2 + sf_len] if sf_len > 0 else m.data[3:3 + m.data[2]]
                resp = None
                if len(req) >= 3 and req[0] == 0x22:
                    did = (req[1] << 8) | req[2]
                    mock_dids = {
                        # Sample identity answers so the GUI can be previewed without hardware
                        0xF186: bytes([0x01]),                      # default session
                        0xF18B: bytes([0x22, 0x06, 0x14]),          # build date 2022-06-14 (BCD)
                        0xF18C: b"MOCK0012345",                    # serial number
                        0xF190: b"WBYMOCK0000000001",              # 17-character sample VIN
                        0xF150: bytes([0x0A, 0x1B, 0x2C]),          # hardware ID
                        0x401E: bytes([0x00, 0x7D, 0x01]),          # KL30 sample
                        0xF101: self.profile["mock_swfl"],
                        0xF18A: self.profile["mock_supplier"],
                        0xF195: self.profile["mock_version"],
                    }
                    if did in mock_dids:
                        resp = bytes([0x62, req[1], req[2]]) + mock_dids[did]
                    elif did in UDS_SWEEP_DIDS:
                        resp = bytes([0x62, req[1], req[2], (did >> 8) & 0xFF, did & 0xFF])
                    else:
                        resp = bytes([0x7F, 0x22, 0x31])
                elif len(req) >= 2 and req[0] == 0x19 and req[1] == 0x02:
                    # Two sample faults until a mock "Clear DTCs" empties the list
                    if getattr(self, "_mock_dtcs_cleared", False):
                        resp = bytes([0x59, 0x02, 0xFF])
                    else:
                        resp = bytes([0x59, 0x02, 0xFF,
                                      0x22, 0x40, 0x50, 0x09,
                                      0xD7, 0x90, 0x12, 0x08])
                elif len(req) >= 4 and req[0] == 0x14:
                    # Clear all DTCs (14 FF FF FF): positive reply 0x54
                    self._mock_dtcs_cleared = True
                    resp = bytes([0x54])
                if resp is not None:
                    self._rx_queue.append(SimpleMsg(
                        ID_UDS_RESP,
                        build_uds_sf_request(resp, target_addr=TESTER_ADDR),
                        is_fd=True, bitrate_switch=True,
                    ))

        elif self.name == BUS_SEC and m.arbitration_id == ID_DCDC_CTRL and len(m.data) >= 8:
            dec = decode_3eb(m.data, variant=self.variant)
            if dec:
                self._sim_dcdc_enabled = dec["enable_mode"] in DCDC_ENABLE_MODES

    def recv(self, timeout=0.05):
        deadline = time.monotonic() + max(0.0, timeout)
        while True:
            with self._lock:
                if self._rx_queue:
                    return self._rx_queue.pop(0)
            if time.monotonic() >= deadline:
                return None
            time.sleep(min(0.005, max(0.0, deadline - time.monotonic())))

    def shutdown(self):
        self.closed = True


def open_can_bus(channel, bus_name, is_fd, mock=False, listen_only=False, variant=DEFAULT_VARIANT):
    if mock:
        return MockCanBus(bus_name, simulate_ccu=True, variant=variant)
    try:
        import can  # type: ignore
    except ImportError as exc:
        raise RuntimeError(
            "python-can is required for live SocketCAN (install with 'pip install python-can', "
            "or use --mock for hardware-free testing)"
        ) from exc
    kwargs = dict(interface="socketcan", channel=channel, fd=bool(is_fd))
    if listen_only:
        kwargs["receive_own_messages"] = False
    return can.Bus(**kwargs)


def make_can_msg(can_id, data, is_fd=False, bitrate_switch=False, mock=False):
    if mock:
        return SimpleMsg(can_id, data, is_fd=is_fd, bitrate_switch=bitrate_switch)
    import can  # type: ignore
    return can.Message(
        arbitration_id=can_id,
        data=bytes(data),
        is_extended_id=(can_id > 0x7FF),
        is_fd=bool(is_fd),
        bitrate_switch=bool(bitrate_switch) if is_fd else False,
    )


# ---------------------------------------------------------------------------
# 11. Bench Controller (Dual-Bus TX/RX Loop + UDS Query + Safe Shutdown)
# ---------------------------------------------------------------------------

class CcuBenchController:
    def __init__(self, ae_bus, sec_bus, state, status=None, transmit_enabled=False,
                 mock=False, on_frame=None):
        self.ae_bus = ae_bus
        self.sec_bus = sec_bus
        self.state = state
        self.status = status if status is not None else CcuStatus()
        self.transmit_enabled = bool(transmit_enabled)
        self.mock = bool(mock)
        self.on_frame = on_frame
        self.tx_schedule = tx_frame_schedule(state.variant)

        self._stop = threading.Event()
        self._threads = []
        self._uds_lock = threading.Lock()
        self._uds_reasm = UdsReassembler()
        self._uds_reply = None
        self._uds_event = threading.Event()

    def start(self):
        self._stop.clear()
        if self.ae_bus is not None:
            t = threading.Thread(target=self._rx_loop, args=(BUS_AE, self.ae_bus), daemon=True)
            t.start()
            self._threads.append(t)
        if self.sec_bus is not None:
            t = threading.Thread(target=self._rx_loop, args=(BUS_SEC, self.sec_bus), daemon=True)
            t.start()
            self._threads.append(t)
        if self.transmit_enabled:
            t = threading.Thread(target=self._tx_loop, daemon=True)
            t.start()
            self._threads.append(t)

    def _emit(self, bus_name, direction, can_id, data):
        if self.on_frame:
            try:
                self.on_frame(time.monotonic(), bus_name, direction, can_id, bytes(data))
            except Exception:
                pass

    def _rx_loop(self, bus_name, bus):
        while not self._stop.is_set():
            try:
                msg = bus.recv(timeout=0.05)
            except Exception:
                if self._stop.is_set():
                    break
                time.sleep(0.05)
                continue
            if msg is None:
                continue
            data = bytes(msg.data)
            self.status.update(bus_name, msg.arbitration_id, data)
            self._emit(bus_name, "RX", msg.arbitration_id, data)

            if bus_name == BUS_AE and msg.arbitration_id == ID_UDS_RESP:
                payload, need_fc = self._uds_reasm.feed(data)
                if need_fc and self.ae_bus is not None:
                    self._send_raw(BUS_AE, ID_UDS_REQ, build_uds_flow_control(), is_fd=True, brs=True)
                if payload is not None:
                    self._uds_reply = payload
                    self._uds_event.set()

    def _send_raw(self, bus_name, can_id, data, is_fd=False, brs=False):
        bus = self.ae_bus if bus_name == BUS_AE else self.sec_bus
        if bus is None:
            return False
        msg = make_can_msg(can_id, data, is_fd=is_fd, bitrate_switch=brs, mock=self.mock)
        bus.send(msg)
        self._emit(bus_name, "TX", can_id, data)
        return True

    def _tx_loop(self):
        next_due = {cid: 0.0 for cid in self.tx_schedule}
        while not self._stop.is_set():
            now = time.monotonic()
            for cid, spec in self.tx_schedule.items():
                if now >= next_due[cid]:
                    payload = self.state.build_frame(cid)
                    if payload is not None:
                        try:
                            self._send_raw(spec["bus"], cid, payload, is_fd=spec["fd"], brs=spec["brs"])
                        except Exception:
                            pass
                    next_due[cid] = now + spec["period"]
            time.sleep(0.005)

    def send_uds_request(self, service_payload, timeout=1.5):
        if self.ae_bus is None:
            raise RuntimeError("AE_CAN_FD bus is not open")
        with self._uds_lock:
            self._uds_reasm.reset()
            self._uds_reply = None
            self._uds_event.clear()
            self._send_raw(BUS_AE, ID_UDS_REQ, build_uds_sf_request(service_payload), is_fd=True, brs=True)
            if self._uds_event.wait(timeout=timeout):
                return self._uds_reply
            return None

    def query_uds_identity(self, timeout=1.5):
        results = OrderedDict()
        for did, label in UDS_VERIFY_DIDS.items():
            req = bytes([0x22, (did >> 8) & 0xFF, did & 0xFF])
            resp = self.send_uds_request(req, timeout=timeout)
            results["22 %04X (%s)" % (did, label)] = (
                "NO REPLY (timeout)" if resp is None else format_uds_response(resp)
            )
        dtc_resp = self.send_uds_request(bytes([0x19, 0x02, 0xFF]), timeout=timeout)
        results["19 02 FF (Active DTCs)"] = (
            "NO REPLY (timeout)" if dtc_resp is None else format_uds_response(dtc_resp)
        )
        with self.status.lock:
            self.status.uds_results = results
        return results

    def query_uds_dtcs(self, timeout=1.5):
        """Read active DTCs (19 02 FF) and label each by prefix group."""
        resp = self.send_uds_request(bytes([0x19, 0x02, 0xFF]), timeout=timeout)
        return None if resp is None else parse_dtc_response(resp)

    def read_did(self, did, timeout=1.0):
        """Read one DID (22 HI LO) and return a structured, plain-English result."""
        resp = self.send_uds_request(bytes([0x22, (did >> 8) & 0xFF, did & 0xFF]), timeout=timeout)
        return describe_did_response(did, resp)

    def clear_dtcs(self, timeout=2.0):
        """Clear all DTCs (14 FF FF FF). Returns (ok, message)."""
        resp = self.send_uds_request(bytes([0x14, 0xFF, 0xFF, 0xFF]), timeout=timeout)
        if resp is None:
            return False, "no reply (timeout)"
        if resp[0] == 0x54:
            return True, "DTCs cleared"
        if resp[0] == 0x7F and len(resp) >= 3:
            return False, "refused: NRC 0x%02X %s" % (resp[2], UDS_NRC_NAMES.get(resp[2], ""))
        return False, "unexpected reply: " + " ".join("%02X" % b for b in resp)

    def query_uds_sweep(self, timeout=0.5):
        """Read each bench DID in UDS_SWEEP_DIDS (22 HI LO); returns ordered results."""
        results = OrderedDict()
        for did, label in UDS_SWEEP_DIDS.items():
            req = bytes([0x22, (did >> 8) & 0xFF, did & 0xFF])
            resp = self.send_uds_request(req, timeout=timeout)
            results["22 %04X (%s)" % (did, label)] = (
                "NO REPLY (timeout)" if resp is None else format_uds_response(resp)
            )
        with self.status.lock:
            self.status.uds_results = results
        return results

    def safe_shutdown(self, disable_cycles=5):
        self.state.safe_disable()
        if self.transmit_enabled:
            for _ in range(disable_cycles):
                for cid in (ID_DCDC_CTRL, ID_OBC_CTRL, ID_OBC_AC_LIM, ID_HV32_091, ID_HV32_0AA):
                    spec = self.tx_schedule[cid]
                    payload = self.state.build_frame(cid)
                    if payload is not None:
                        try:
                            self._send_raw(spec["bus"], cid, payload, is_fd=spec["fd"], brs=spec["brs"])
                        except Exception:
                            pass
                time.sleep(0.025)
        with self.state.lock:
            self.state.ccs_tx_on = False
        self._stop.set()
        for t in self._threads:
            t.join(timeout=1.0)
        self._threads.clear()
        for bus in (self.ae_bus, self.sec_bus):
            if bus is not None:
                try:
                    bus.shutdown()
                except Exception:
                    pass


# ---------------------------------------------------------------------------
# 12. CLI & Interactive Bench Shell
# ---------------------------------------------------------------------------

def build_parser():
    p = argparse.ArgumentParser(
        description="Gen 5 BMW iX CCU bench tool (default: ccu01 Panasonic 11 kW, LISTEN-ONLY).",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--listen", action="store_true", help="Listen only, transmit nothing (default)")
    mode.add_argument("--wake", action="store_true", help="Send 0x510 CanNm wake every 200 ms on AE_CAN_FD")
    mode.add_argument("--uds-id", action="store_true", help="Wake (0x510) + Step 1 UDS identity/DTC check (0x6F1->0x63A)")
    mode.add_argument("--uds-sweep", action="store_true", help="Wake (0x510) + read the compact bench DID list and DTCs")
    mode.add_argument("--interactive", action="store_true", help="Interactive bench shell (starts in safe standby)")

    p.add_argument("--variant", choices=list(VARIANT_PROFILES.keys()), default=DEFAULT_VARIANT,
                   help="CCU variant profile (default: ccu01 Panasonic 11 kW; or ccu02 Delta 22/11 kW)")
    p.add_argument("--ae-can", default="can0", help="SocketCAN interface for AE_CAN_FD (default: can0)")
    p.add_argument("--sec-can", default="can1", help="SocketCAN interface for SEC_CAN Classic (default: can1)")
    p.add_argument("--no-sec-can", action="store_true", help="Open only AE_CAN_FD (skip secondary Classic CAN)")
    p.add_argument("--mock", "--dry-run", dest="mock", action="store_true",
                   help="Use in-memory mock CAN buses (no hardware required)")
    p.add_argument("--allow-dcdc", action="store_true",
                   help="Unlock LV DC-DC enable (0x3EB EnableMode 1..3 on SEC_CAN)")
    p.add_argument("--allow-obc", action="store_true",
                   help="Unlock OBC AC charger active commands (0x128 / 0x2E2 on AE_CAN_FD)")
    p.add_argument("--allow-ccs", action="store_true",
                   help="Unlock CCS BMS/SME emulation frames (0x091/0x0AA/0x13A/0x146 on AE_CAN_FD)")
    p.add_argument("--enable-hv32", action="store_true",
                   help="Also send 0x091/0x0AA/0x13A/0x146 alongside OBC active mode")
    p.add_argument("--p01-variant", choices=list(P01_VARIANTS), default=None,
                   help="Override E2E Profile 01 CRC-8 variant (default: p01-nibble for ccu01, autosar for ccu02)")
    p.add_argument("--duration", type=float, default=0.0, help="Auto-stop after N seconds (0 = until Ctrl-C)")
    p.add_argument("--log-csv", default="", help="Optional CSV file path to record all RX/TX frames")
    return p


def print_status_line(status, state):
    awake = "AWAKE" if status.is_awake() else "ASLEEP"
    with state.lock:
        vkey = state.variant.upper()
        dcdc_str = "ON(m=%d,%.2fV)" % (state.dcdc_enable_mode, state.dcdc_vset_v) if state.dcdc_enable_mode else "OFF"
        obc_str = "ON(%.1fA,m=%X)" % (state.obc_ac_limit_a, state.obc_2e2_mode) if not state.obc_ac_sna else "STBY"
        ccs_str = "ON(%.0fV,%.0fA,%.0f%%)" % (state.ccs_pack_v, state.ccs_i_lim_a, state.ccs_soc_pct) if state.ccs_tx_on else "OFF"
    with status.lock:
        n_ids = len(status.frames)
        t08a = status.tx_08a
        t32b = status.tx_32b
    tx_str = ""
    if t08a:
        tx_str += " | 08A(crc=%s,aliv=%d,b3=%d)" % ("OK" if t08a["crc_ok"] else "BAD", t08a["alive"], t08a["u8_b3"])
    if t32b:
        tx_str += " | 32B(crc=%s,aliv=%d,b16=%d)" % ("OK" if t32b["crc_ok"] else "BAD", t32b["alive"], t32b["u16_b16"])
    print("[%s] %-6s | DCDC=%-14s | OBC=%-13s | CCS=%-18s | RX=%d%s" % (
        vkey, awake, dcdc_str, obc_str, ccs_str, n_ids, tx_str
    ))


def run_interactive(ctrl):
    vp = ctrl.state.profile
    help_text = """
Active variant: %s (%s)
Limits: LV DC-DC %.2f..%.2f V (%.0f A) | OBC %.0f kW (%.1f..%.1f A) | CCS %.0f V / %.0f A cont / %.0f kW
Commands:
  status                         Show CCU wake state, DCDC/OBC/CCS commands, decoded 0x08A/0x32B
  uds                            Run Step 1 UDS identity & DTC query (0x6F1 -> 0x63A)
  uds sweep                      Read the compact bench DID list (22 xx xx)
  uds dtc                        Read active DTCs (19 02 FF) with group labels
  dcdc on [volts] [mode]         Enable LV DC-DC (needs --allow-dcdc; default 14.50 V, mode 1)
  dcdc vset <volts>              Change LV DC-DC voltage setpoint
  dcdc off                       Disable LV DC-DC (0x3EB EnableMode = 0)
  obc on [ac_amps] [mode]        Enable OBC AC commands (needs --allow-obc; default 16.0 A)
  obc ac <amps>                  Set OBC AC current limit
  obc off                        Return OBC to safe standby
  ccs on [pack_v] [i_lim] [soc]  Start CCS BMS frames 0x091/0AA/13A/146 (needs --allow-ccs)
  ccs set <pack_v> <i_lim> <soc> [temp_c]  Update CCS BMS pack telemetry & limits
  ccs off                        Taper CCS current limit to 0 A and stop CCS BMS frames
  changes                        Show recent TX byte changes
  stop                           Safe stop LV DC-DC, OBC, and CCS
  quit / exit                    Safe stop and exit
""" % (
        vp["name"], vp["model_match"],
        vp["dcdc_vset_min_v"], vp["dcdc_vset_max_v"], vp["dcdc_max_a"],
        vp["obc_rated_kw"], vp["obc_ac_min_a"], vp["obc_ac_1ph_max_a"],
        vp["ccs_max_v"], vp["ccs_cont_a"], vp["ccs_max_kw"],
    )
    print(help_text.strip())
    while True:
        try:
            line = input("ccu> ").strip()
        except (EOFError, KeyboardInterrupt):
            print("")
            break
        if not line:
            continue
        parts = line.split()
        cmd = parts[0].lower()
        try:
            if cmd in ("quit", "exit", "q"):
                break
            elif cmd in ("help", "?"):
                print(help_text.strip())
            elif cmd == "status":
                print_status_line(ctrl.status, ctrl.state)
            elif cmd == "uds":
                sub = parts[1].lower() if len(parts) > 1 else ""
                if sub == "sweep":
                    for k, v in ctrl.query_uds_sweep().items():
                        print("  %-60s -> %s" % (k, v))
                elif sub == "dtc":
                    dtcs = ctrl.query_uds_dtcs()
                    if dtcs is None:
                        print("No reply to 19 02 FF")
                    elif not dtcs:
                        print("No active DTCs")
                    for d in dtcs or []:
                        print("  %s st=0x%02X  %s" % (d["code"], d["status"], d["group"]))
                else:
                    for k, v in ctrl.query_uds_identity().items():
                        print("  %-44s -> %s" % (k, v))
            elif cmd == "dcdc":
                sub = parts[1].lower() if len(parts) > 1 else ""
                if sub == "on":
                    v = float(parts[2]) if len(parts) > 2 else vp["dcdc_vset_default_v"]
                    m = int(parts[3]) if len(parts) > 3 else 1
                    ctrl.state.set_dcdc(vset_v=v, enable_mode=m, tx_on=True)
                    print("LV DC-DC enabled: %.2f V, EnableMode=%d" % (ctrl.state.dcdc_vset_v, m))
                elif sub == "vset" and len(parts) > 2:
                    ctrl.state.set_dcdc(vset_v=float(parts[2]))
                    print("LV DC-DC Vset = %.2f V" % ctrl.state.dcdc_vset_v)
                elif sub == "off":
                    ctrl.state.set_dcdc(enable_mode=0)
                    print("LV DC-DC disabled")
                else:
                    print("Usage: dcdc on [volts] [mode] | dcdc vset <volts> | dcdc off")
            elif cmd == "obc":
                sub = parts[1].lower() if len(parts) > 1 else ""
                if sub == "on":
                    amps = float(parts[2]) if len(parts) > 2 else vp["obc_ac_default_a"]
                    m = int(parts[3], 0) if len(parts) > 3 else OBC_2E2_MODE_DEFAULT
                    ctrl.state.set_obc(ac_limit_a=amps, mode=m, active=True, tx_on=True)
                    print("OBC active: %.1f A, 0x2E2 mode=0x%X" % (ctrl.state.obc_ac_limit_a, ctrl.state.obc_2e2_mode))
                elif sub == "ac" and len(parts) > 2:
                    ctrl.state.set_obc(ac_limit_a=float(parts[2]))
                    print("OBC AC current limit = %.1f A" % ctrl.state.obc_ac_limit_a)
                elif sub == "off":
                    ctrl.state.set_obc(active=False)
                    print("OBC returned to safe standby")
                else:
                    print("Usage: obc on [ac_amps] [mode] | obc ac <amps> | obc off")
            elif cmd == "ccs":
                sub = parts[1].lower() if len(parts) > 1 else ""
                if sub == "on":
                    pv = float(parts[2]) if len(parts) > 2 else vp["ccs_nom_pack_v"]
                    il = float(parts[3]) if len(parts) > 3 else CCS_DEFAULT_I_LIM_A
                    soc = float(parts[4]) if len(parts) > 4 else CCS_DEFAULT_SOC_PCT
                    ctrl.state.set_ccs(pack_v=pv, i_lim_a=il, soc_pct=soc, active=True)
                    print("CCS BMS streaming ON: %.1f V, I_lim=%.1f A, SoC=%.1f%%" % (
                        ctrl.state.ccs_pack_v, ctrl.state.ccs_i_lim_a, ctrl.state.ccs_soc_pct
                    ))
                elif sub == "set" and len(parts) >= 5:
                    t_c = float(parts[5]) if len(parts) > 5 else None
                    ctrl.state.set_ccs(pack_v=float(parts[2]), i_lim_a=float(parts[3]), soc_pct=float(parts[4]), temp_c=t_c)
                    print("CCS BMS updated: %.1f V, I_lim=%.1f A, SoC=%.1f%%, T=%.1f C" % (
                        ctrl.state.ccs_pack_v, ctrl.state.ccs_i_lim_a, ctrl.state.ccs_soc_pct, ctrl.state.ccs_temp_c
                    ))
                elif sub == "off":
                    ctrl.state.set_ccs(active=False)
                    print("CCS BMS streaming OFF (I_lim tapered to 0 A)")
                else:
                    print("Usage: ccs on [pack_v] [i_lim] [soc] | ccs set <pack_v> <i_lim> <soc> [temp_c] | ccs off")
            elif cmd == "changes":
                with ctrl.status.lock:
                    rows = list(ctrl.status.byte_changes[-15:])
                if not rows:
                    print("No byte changes recorded yet.")
                for _, bus, cid, chg, _, new_hex in rows:
                    print("  %-9s 0x%03X changed bytes %s -> %s" % (bus, cid, chg, new_hex))
            elif cmd == "stop":
                ctrl.state.safe_disable()
                ctrl.state.set_ccs(active=False)
                print("Safe stop applied (LV DC-DC off, OBC standby, CCS off).")
            else:
                print("Unknown command %r (type 'help')" % cmd)
        except Exception as exc:
            print("Error: %s" % exc)


def main(argv=None):
    args = build_parser().parse_args(argv)
    transmit = bool(args.wake or args.uds_id or args.uds_sweep or args.interactive)
    listen_only = not transmit

    csv_fp = None
    csv_writer = None
    if args.log_csv:
        csv_fp = open(args.log_csv, "w", newline="")
        csv_writer = csv.writer(csv_fp)
        csv_writer.writerow(["time_s", "bus", "direction", "id_hex", "dlc", "data_hex"])

    t0 = time.monotonic()

    def on_frame(ts, bus_name, direction, can_id, data):
        if csv_writer is not None:
            csv_writer.writerow(["%.6f" % (ts - t0), bus_name, direction, "%03X" % can_id, len(data), hexstr(data)])

    ae_bus = open_can_bus(args.ae_can, BUS_AE, is_fd=True, mock=args.mock, listen_only=listen_only, variant=args.variant)
    sec_bus = None
    if not args.no_sec_can:
        sec_bus = open_can_bus(args.sec_can, BUS_SEC, is_fd=False, mock=args.mock, listen_only=listen_only, variant=args.variant)

    state = BenchState(
        variant=args.variant,
        allow_dcdc=args.allow_dcdc,
        allow_obc=args.allow_obc,
        allow_ccs=args.allow_ccs,
        enable_hv32=args.enable_hv32,
        p01_variant=args.p01_variant,
    )
    ctrl = CcuBenchController(
        ae_bus=ae_bus, sec_bus=sec_bus, state=state,
        transmit_enabled=transmit, mock=args.mock, on_frame=on_frame,
    )

    stop_flag = threading.Event()
    def _sig(_signum, _frame):
        stop_flag.set()
    signal.signal(signal.SIGINT, _sig)
    signal.signal(signal.SIGTERM, _sig)

    ctrl.start()
    try:
        if args.uds_id:
            time.sleep(0.3)
            print("Variant: %s | CCU awake: %s" % (
                state.profile["name"], "YES" if ctrl.status.is_awake() else "NO (no 0x53A/0x5BA yet)"
            ))
            for k, v in ctrl.query_uds_identity(timeout=1.5).items():
                print("  %-44s -> %s" % (k, v))
        elif args.uds_sweep:
            time.sleep(0.3)
            print("Variant: %s | bench DID sweep (%d DIDs)" % (state.profile["name"], len(UDS_SWEEP_DIDS)))
            for k, v in ctrl.query_uds_sweep(timeout=0.5).items():
                print("  %-60s -> %s" % (k, v))
            dtcs = ctrl.query_uds_dtcs()
            print("Active DTCs: %s" % ("NO REPLY" if dtcs is None else len(dtcs)))
            for d in dtcs or []:
                print("  %s st=0x%02X  %s" % (d["code"], d["status"], d["group"]))
        elif args.interactive:
            run_interactive(ctrl)
        else:
            mode_name = "WAKE (0x510 @ 200 ms)" if args.wake else "LISTEN-ONLY"
            print("BMW iX %s bench tool [%s] (%s)" % (
                state.profile["name"], mode_name,
                "MOCK" if args.mock else "%s / %s" % (args.ae_can, args.sec_can if sec_bus else "none"),
            ))
            end_t = (time.monotonic() + args.duration) if args.duration > 0 else None
            last_print = 0.0
            while not stop_flag.is_set():
                now = time.monotonic()
                if now - last_print >= 1.0:
                    print_status_line(ctrl.status, ctrl.state)
                    last_print = now
                if end_t is not None and now >= end_t:
                    break
                time.sleep(0.05)
    finally:
        ctrl.safe_shutdown()
        if csv_fp is not None:
            csv_fp.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
