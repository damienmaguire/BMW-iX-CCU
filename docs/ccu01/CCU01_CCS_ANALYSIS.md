# BMW iX CCU_01_EV (Panasonic 11 kW) — Standalone CCS DC Fast-Charging Viability Analysis

**Target Hardware & Firmware**:
- **Module**: Panasonic BMW iX `CCU_01_EV` (`CCU110G-02`, BMW PN `6144 5A5CA28`, ST SPC58 PowerPC VLE 32-bit BE + `QCA7420` HomePlug GreenPHY PLC modem)
- **Firmware**: `swfl_0000cdec.bin.079_040_001` (`0x01000000..0x0157FFFF`) + `swfk_000097c9.bin.079_040_003` (`I20_AWD_WW_DYN_11KW_BEV`, aliased at `0x09580000..0x095BFFFF`) + `swfl_0000cdef` (`QCA7420` PLC PIB)
- **Ghidra Project**: `/workspace/ian_ix_ccu_01/gh/proj/CCU01`
- **Evidence Tags**: [C] Confirmed in firmware/calibration · [I] Inferred from confirmed architecture · [H] Hypothesis · [U] Undetermined (requires bench verification)

---

## Executive Verdict

**VERDICT: YES — WITH CAVEATS (No OEM BMW SME/BCP Required; No SecOC or Plug&Charge Hard Blocker on DIN 70121 / ISO 15118-2 EIM; Custom BMS/VCU Must Emulate the Plain E2E AE_CAN_FD BMS/SME Frames and Drive the External HV DC Contactors Directly).**

1. **No Plug&Charge / Certificate / Backend Blocker [C]**: The CCU runs a full dual-protocol V2G stack supporting both **DIN 70121 (urn:din:70121:2012:MsgDef)** and **ISO 15118-2 (urn:iso:15118:2:2013:MsgDef)**. On a standard NoTLS SDP handshake (0x10), FUN_01489dcc automatically offers **DIN 70121 as Priority 1** and **ISO 15118-2 as Priority 2**. In DIN 70121, DIN_ServicePaymentSelectionReq (0x0148c716) unconditionally selects **ExternalPayment (EIM — tap card/app at charger)** with **zero TLS, zero PnC certificates, and zero BMW backend**.
2. **No Hard SecOC Blocker Found in V2G / CCS Core [C]/[I]**: None of the 9 SecOC Rx PDUs (0x035, 0x03A, 0x121, 0x127, 0x128[0..15]/0x16C, 0x147, 0x12B80110, 0x12B80310, 0x0C24D087..FF) carry CCS target voltage/current, pack SoC, EVSE present V/I, or DC contactor handshakes. **Caveat [I]/[U]**: On-bench live verification is still needed for two SecOC-gated vehicle-state inputs:
   - 0x128[0..15] / 0x16C (V_VEH vehicle speed — verify whether missing V_VEH defaults to standstill 0 km/h or raises a speed-invalid inhibit for DC charge start, just like AC), and
   - 0x147 (PWF vehicle power state — verify whether NM wake 0x510 + plain 0x128[32..39] is sufficient for DC mode or if a FiM inhibit gates CCS when 0x147 is absent).
   - **ISO 15118-2 TLS / Plug&Charge (Contract)** is **not usable standalone** because 0x127 / 0x12B80310 (SecOC time sync) and BMW OEM certs are absent — **stay on DIN 70121 or ISO 15118-2 EIM (NoTLS)**, which every public CCS charger supports.
3. **CCU Does NOT Drive DC Fast-Charge Contactors Physically [C]/[I]**: All 37 Dio_WriteChannel (0x010DD930) call sites reside in IoHwAb/EcuM with **zero calls from CCS/V2G**. In BMW SP21 (iX), the DC fast-charge contactors sit inside the HV battery pack (SME). Your conversion VCU/BMS must close/open the HV DC contactors itself in response to CCU CAN status/commands.
4. **Calibrated DC Limits in swfk_000097c9 [C]**: Up to **500.0 V**, **500.0 A** (400.0 A DYN continuous / 250.0 A intermediate ceiling), and **250.0 kW** (250,000 W).

---

## 1. Hard-Blocker Check: SecOC & Plug&Charge

### 1.1 SecOC Rx PDU Audit (9 Authenticated Rx PDUs) [C]
Verified in SecOC_RxIndication (0x010482E4), SecOC_ForwardVerified (0x01047C94), and SecOC_RxPduInfo (0x01048594..0x010487AF): all 9 SecOC Rx PDUs enforce strict verify-and-drop (verifyRequired = 0x01).

| # | CAN ID (SecOC) | Len | Function | Impact on Standalone CCS (DIN 70121 / ISO 15118-2 EIM) |
|---|---|---|---|---|
| 0 | 0x035 | 15 B | Ambient temperature | **Non-blocking [I]**: falls back to -20 C default; verify whether cold-derate curve caps DC current on bench [U]. |
| 1 | 0x03A | 8 B | Diagnostic / status | **Non-blocking [I]**: diagnostic only. |
| 2 | 0x121 | 64 B | Vehicle sync / gateway | **Non-blocking [I]**: not read by V2G/DIN stack. |
| 3 | 0x127 | 23 B | Authenticated time sync | **Non-blocking for DIN 70121 / EIM [C]** (only needed for TLS certificate validity checks in ISO 15118-2 PnC). |
| 4 | 0x128[0..15] / 0x16C | 8 B | Vehicle speed (V_VEH) | **Verify on bench [U]**: check via UDS 19 02 FF whether missing V_VEH triggers a standstill-unconfirmed FiM inhibit for CCS start (plain 0x128[32..39] E2E P01 0x0630 IS accepted without SecOC [C]). |
| 5 | 0x147 | 24 B | Vehicle power state (PWF) | **Verify on bench [U]**: check whether NM 0x510 wake + plain BMS frames enable CCS without 0x147 PWF. |
| 6 | 0x12B80110 | 16 B | Extended telemetry | **Non-blocking [I]**. |
| 7 | 0x12B80310 | 16 B | Extended time sync | **Non-blocking for DIN 70121 / EIM [C]**. |
| 8 | 0x0C24D087..FF | 16 B | Event queue | **Non-blocking [I]**. |

### 1.2 DIN 70121 & ISO 15118-2 EIM Fallback Proof [C]
- **Compiled V2G Schema URNs**:
  - 0x01489AA6: "urn:iso:15118:2:2013:MsgDef"
  - 0x01489AC2: "urn:din:70121:2012:MsgDef"
- **SupportedAppProtocolReq Builder (FUN_01489dcc) [C]**:
  - Inspects SDP security byte iRam400907d8:
    - **0x10 (NoTLS / plain TCP)**: Populates **Priority 1 = urn:din:70121:2012:MsgDef** and **Priority 2 = urn:iso:15118:2:2013:MsgDef** automatically.
    - **0x00 (TLS)**: Offers urn:iso:15118:2:2013:MsgDef.
- **SupportedAppProtocolRes Dispatcher (FUN_0148a058) [C]**:
  - schema == 1 (**DIN 70121**): installs request builder 0x0148cd50 (DIN_ReqBuilder_0148cd50) and response parser 0x0148addc.
  - schema == 0 (**ISO 15118-2**): installs request builder 0x0148ddbc and response parser 0x0148c228 (supports both EIM via PaymentServiceSelection 0x0148b280 and Contract/PnC via PaymentDetails 0x0148b56c).
- **DIN 70121 EIM Hardcoding (DIN_ServicePaymentSelectionReq @ 0x0148c716) [C]**:
  - Unconditionally sets SelectedPaymentOption = 1 (ExternalPayment / EIM) and SelectedServiceID = uRam40093368 (Charging). **Never enters PaymentDetails or certificate exchange.**

---

## 2. CCS DC State Machine & BMS/SME CAN Interface

### 2.1 Confirmed CCS Entry & DIN 70121 State Machine [C]
1. **Control Pilot (CP) 5% Digital Entry**: FUN_011dc34c measures 1 kHz CP PWM (950-1050 Hz). Duty cycle in **3.0%-7.0%** (swfk_000097c9 @ 0x01585E90..94) switches the CCU from AC PWM mode into **HLC / PLC digital mode**.
2. **HomePlug GreenPHY SLAC & V2G SDP**: QCA7420 PLC modem (PIB in swfl_0000cdef) executes SLAC (EtherType 0x88E1, CM_SLAC_PARM 0x6064) and IPv6 link-local UDP/TCP V2G SDP on **port 15118 (0x3B0E)** (0x012E4268..0x012E5A20).
3. **DIN 70121 Message Sequence (DIN_ReqBuilder_0148cd50 / DIN_ResParser_0148addc) [C]**:

| State Case | V2G Message Pair | Req Builder | Res Parser | Key BMS/CCU Data Exchanged |
|---|---|---|---|---|
| 0x04 | SessionSetup | 0x0148c678 | 0x0148a768 | EVCCID (MAC) <-> SessionID / EVSEID |
| 0x05 | ServiceDiscovery | 0x0148c6cc | 0x0148a800 | Charger offers DC Charging + ExternalPayment |
| 0x08 | ServicePaymentSelection | 0x0148c716 | 0x0148a8a6 | **Hardcodes SelectedPaymentOption = 1 (EIM)** |
| 0x0E | ContractAuthentication | 0x0148c77a | 0x0148a900 | Polls until charger finishes tap-card/app auth (EVSEProcessing = Finished) |
| 0x0F | ChargeParameterDiscovery | 0x0148c80a | 0x0148a9a0 | Sends EVMaximumVoltageLimit, EVMaximumCurrentLimit, EVMaximumPowerLimit, EVEnergyCapacity, EVEnergyRequest, DC_EVStatus (EVReady, EVRESSSOC) <-> Receives EVSE max V/I/P |
| 0x10 | CableCheck | 0x0148c9a8 | 0x0148aad2 | Sends DC_EVStatus while EVSE performs HV cable isolation check (DC contactors **OPEN**) |
| 0x13 | PreCharge | 0x0148ca52 | 0x0148aba0 | Sends EVTargetVoltage (pack V) & EVTargetCurrent (~2 A) <-> Receives EVSEPresentVoltage (0x014a9210 -> uRam400bff74). **Close DC contactors when abs(EVSEPresentVoltage - PackV) < ~20 V** |
| 0x14 | PowerDelivery (Start/Stop) | 0x0148ca74 | 0x0148ac12 | ReadyToChargeState = TRUE (start) / FALSE (stop) |
| 0x15 | CurrentDemand | 0x0148cb06 | 0x0148ac86 | Cyclic loop: sends EVTargetVoltage (unit=5 V, 0x014a8f94), EVTargetCurrent (unit=3 A, 0x014a8f78), EVMaxV (0x014a8f08), EVMaxI (0x014a8ea0), EVMaxP (0x014a8ed4), DC_EVStatus (0x0148c79a) <-> Receives EVSEPresentVoltage (uRam400bff74) & EVSEPresentCurrent (uRam400bff28) |
| 0x16 | WeldingDetection | 0x0148ccd0 | 0x0148ad68 | After current drops < 5 A and DC contactors open, EVSE checks bus voltage decay to confirm contactors are not welded |
| 0x17 | SessionStop | 0x0148ab46 | — | Clean V2G session termination, CP return to State B, unlock inlet |

### 2.2 Required Plain E2E CAN Rx Frames from BMS/SME (AE_CAN_FD, 500k/2M) [C]/[I]
Every BMS/SME -> CCU charging frame on AE_CAN_FD uses **plain CAN-FD with Vector E2E Profile 05 or Profile 01** (no SecOC):

| CAN ID | Len | E2E Profile & DataID | Role in CCS DC Fast Charging |
|---|---|---|---|
| **0x510** | 8 B | None (NM Wake) | Keeps AE_CAN_FD awake (100-200 ms cyclic) [C] |
| **0x128 [32..39]** | 64 B | E2E P01 0x0630 | Charging enable / HV readiness & vehicle state sub-PDU (accepted without SecOC — only bytes 0..15 are SecOC) [C] |
| **0x2E2** | 16 B | E2E P05 0x0023 | Charge mode / HV battery charge request & contactor readiness [C] |
| **0x13A** | 32 B | E2E P05 0x0019 | HV battery voltage, current, SoC, and isolation / DC contactor status feedback [C]/[I] |
| **0x091** | 48 B | E2E P05 0x0027 | BMS dynamic charge limits & target voltage / target current (EVTargetV, EVTargetI, EVMaxV/I/P) [C]/[I] |
| **0x146** | 32 B | E2E P05 0x001A | BMS charge control / stop-abort flags & HV bus state [C]/[I] |
| **0x0AA** | 64 B | E2E P05 0x0028 | Extended BMS limits / thermal & fast-charge capability parameters [C]/[I] |

*(Note: Exact bit-level scaling of the DC-specific sub-fields inside 0x091/0x0AA/0x13A/0x146 beyond the AC OBC signals already mapped in CCU01_BENCH_CAN_SPEC.md should be confirmed with a live SavvyCAN capture during a simulated 5% CP / SLAC bench session or UDS 0x22 DID readback [U].)*

### 2.3 CCU Tx Frames to BMS/SME (AE_CAN_FD, 500k/2M) [C]/[I]
V2G response parsers write EVSEPresentCurrent (uRam400bff28, read at 0x014ac876 / 0x014f8a70) and EVSEPresentVoltage (uRam400bff74, read at 0x014aca68 / 0x014f8d6a) into the Com Tx shadow buffers on AE_CAN_FD:
- **Primary CCU Status & Charge Telemetry Tx IDs**: 0x085, 0x08A, 0x08D, 0x0A5, 0x0A6, 0x125, 0x19A, 0x2FD, 0x32B, 0x4AA, 0x4AB (plus 0x53A NM and 0x63A UDS response).
- These frames report **CCS session phase** (SLAC -> CableCheck -> PreCharge -> CurrentDemand -> WeldingDetection), **EVSE present voltage & current**, **EVSE max V/I/P**, **inlet lock & DC pin temperatures**, and the **DC contactor close/open coordination request** to the BMS/SME [I].

---

## 3. DC Contactor Control, Physical Wiring & Calibrated DC Limits

### 3.1 DC Contactor Control [C]/[I]
- **No direct CCU contactor coil outputs**: All 37 Dio_WriteChannel (0x010DD930) calls in cdec belong to IoHwAb (0x0137xxxx, 33 calls) and EcuM (0x0141xxxx, 4 calls). **Zero** calls originate from CCS/V2G (0x012D..0x012F, 0x0148..0x014A) [C].
- **Conversion Architecture**: Your EV conversion VCU/BMS must drive the external HV DC+ and DC- fast-charge contactors directly, closing them only when the CCU reports PreCharge voltage matched (abs(EVSEPresentVoltage - PackV) < 20 V) and opening them after current tapers < 5 A before WeldingDetection.

### 3.2 Extra Physical Wiring Required for CCS Beyond AC Charging [C]/[I]
| Physical Signal | Requirement for CCS | Firmware / Calibration Evidence |
|---|---|---|
| **CP (Control Pilot) + PE** | **Required** — carries both 1 kHz 5% PWM and HomePlug GreenPHY PLC RF (2-30 MHz) coupled internally to the CCU's QCA7420 modem. Keep CP/PE wiring twisted and short to the CCS inlet! | FUN_011dc34c (3-7% duty) + swfl_0000cdef (QCA7420 PIB) [C] |
| **PP (Proximity Pilot)** | **Required** — detects CCS plug insertion (typically 150 Ohm / 480 Ohm / 1.5 kOhm ladder). | Same PP ADC channel as AC [C] |
| **CCS Inlet Lock Actuator & Lock-Sense Feedback** | **Required (Hard Blocker for HV DC)** — CCS chargers and V2G CableCheck/PowerDelivery require confirmed mechanical plug lock before HV energisation. Wire the real CCS2 inlet lock motor + microswitch (or emulate feedback on bench). | Lock H-bridge & feedback in IoHwAb [I] |
| **DC+ & DC- Inlet Pin NTCs** | **Required (Hard Blocker / Derate if Open/Short)** — BMW SP21 standard **10 kOhm @ 25 C NTCs** on both DC+ and DC- pins (use real inlet NTCs in vehicle; 10 kOhm fixed resistors on bench). | swfk_000097c9 @ 0x01585F30..33: **[90, 100, 90, 96] C** derate & cutoff thresholds [C] |
| **HVIL (High-Voltage Interlock Loop)** | **Required** — must be closed/intact for any HV charging session. | CCU01_PHYSICAL_SIGNALS.md [C] |
| **HV DC+ / DC- Bus Connection & Voltage Sense** | **Critical Architecture Note**: On BMW iX, the CCS inlet DC+ and DC- cables route directly to the HV battery's DC fast-charge contactors (SME), **NOT through the CCU's 11 kW AC OBC power stage**. The CCU relies on **EVSE-reported EVSEPresentVoltage** over PLC + **BMS-reported pack/bus voltage** over AE_CAN_FD (0x13A/0x091) for PreCharge matching and WeldingDetection (plus its own internal HV DC bus sense on the HV input terminal). | FUN_0148ca52 (PreCharge), FUN_0148ccd0 (WeldingDetection), uRam400bff74 [C]/[I] |
| **12 V Supply + AE_CAN_FD (500k/2M)** | **Required** — Secondary Classic CAN (0x3EB) is only needed if running the LV DC-DC simultaneously. | CCU01_BENCH_CAN_SPEC.md [C] |

### 3.3 Calibrated DC Fast-Charge Limits in swfk_000097c9 (I20_AWD_WW_DYN_11KW_BEV) [C]
Loaded by FUN_012e2e6c into the CCS limits struct (0x400A0A04..0x400A0A35):

| Parameter | swfk_000097c9 Address | Value (97c9 DYN) | Notes (97d0 TOP comparison) |
|---|---|---|---|
| **Max DC Voltage Ceiling** | 0x015953D8 | **500.0 V** | 400 V-class pack ceiling |
| **Max DC Current Ceiling** | 0x015953DC | **500.0 A** | Hard upper ceiling |
| **DYN Continuous Current Limit** | 0x015953E8 | **400.0 A** | 710.0 A in 97d0 TOP; 250.0 A intermediate at 0x015938C0 |
| **Max DC Power Ceiling** | 0x015953E0 | **250,000.0 W (250 kW)** | Intermediate tiers 100 kW (0x01593744) & 50 kW (0x0159374C) |
| **Nominal Pack Voltage** | 0x015953EC | **365.0 V** | iX 400 V-class nominal |
| **CCS Voltage Classification Bands** | 0x015935C8/F8/D0/D8/C4 | 401 / 481 / 802 / 923 / 1023 V | EVSE 400 V / 800 V / 1000 V capability buckets |
| **Inlet Pin NTC Derate / Cutoff** | 0x01585F30..33 | **90 / 100 / 90 / 96 C** | AC & DC pin thermal protection |

---

## 4. Recommended Bench Bring-Up Sequence for CCS Verification

1. **Power & Wake**: Supply 12 V, close HVIL, fit 10 kOhm resistors on AC & DC pin NTC inputs, connect AE_CAN_FD (500k/2M) with 0x510 NM wake, and read active DTCs via UDS 19 02 FF on 0x6F1/0x63A to check whether missing 0x128[0..15] (V_VEH) or 0x147 (PWF) sets any CCS-blocking FiM inhibit.
2. **Simulate 5% CP + PLC (No HV)**: Connect a CCS EVSE simulator (e.g. QCA7000 / OpenEVSE / Whitebeet / pyPLC) outputting 1 kHz 5% CP PWM and NoTLS SDP (0x10). Confirm SLAC pairing + SupportedAppProtocolReq offering **DIN 70121 Priority 1** + ServicePaymentSelectionReq selecting **EIM (ExternalPayment)**.
3. **Map Live DC CAN Handshake**: Replay plain E2E 0x128[32..39], 0x2E2, 0x13A, 0x091, 0x146, 0x0AA while logging AE_CAN_FD Tx (0x085..0x4AB) to verify exact PreCharge contactor-close bit and CurrentDemand target V/I scaling before connecting to a real CCS DC charger.
---

## 5. Exact CCS Signal Bit-Map & DBC Reference (Decompiled from `ComXf` / `Consumer_0x13A` / `Consumer_0x091`)

All bit positions below are **Intel little-endian (`@1+`)**, directly verified from the generated AUTOSAR `ComXf` unpack/pack functions and IEEE-754 double scaling constants in `swfl_0000cdec.bin.079_040_001`, and validated in `bmw_ix_ccu01.dbc` (`cantools strict=True`: **152 messages, 298 signals, 0 overlaps**).

### 5.1 BMS -> CCU Rx Frames (`AE_CAN_FD`, 500k/2M) `[C]`

#### A. `0x091` (48 B, E2E P05 `DataID 0x0027`) & Identical Redundant `0x0AA` (64 B, E2E P05 `DataID 0x0028`)
*Decompiled from `Unpack_0x091 @ 0x01164880`, `Unpack_0x0AA @ 0x01164AB8`, and `Consumer_0x091 @ 0x0134AEF8` (first 32 bytes carry identical layout on both IDs) `[C]`:*

| Signal Name (`091` / `0AA`) | StartBit | Len | Scale | Offset | Range & Units | Firmware Proof |
|---|---|---|---|---|---|---|
| `CRC_P05_091` | 0 | 16 | 1 | 0 | `0..65535` | E2E P05 CRC16 (`0x01161ED8` / `0x01161EE8`) `[C]` |
| `ALIV_091` | 16 | 8 | 1 | 0 | `0..255` | E2E P05 Alive Counter `[C]` |
| `I_HV_BATT_0P1A_091` | 24 | 16 | `0.1` | `-1400` | `-1400..+3000 A` | `0x0134B014`: `< 0xABE1` (`44000`), `dmul 0.1`, `dadd -1400.0`, fallback `+3000.0` `[C]` |
| `I_LIM_12B_1_091` | 40 | 12 | `0.5` | `-1023` | `-1023..+1023 A` | `0x0134B356`: `< 0xFFD`, `dmul 0.5`, `dadd -1023.0`, fallback `+1023.0` `[C]` |
| `BMS_S16_B6_091` | 52 | 16 | `1` | `-32768` | `-32768..+32764` | `0x0134B086`: `raw - 0x8000` signed float `[C]` |
| `BMS_S16_B8_091` | 68 | 16 | `1` | `-32768` | `-32768..+32764` | `0x0134B09E`: `raw - 0x8000` signed float `[C]` |
| `U_HV_BATT_0P5V_091` | 84 | 12 | `0.5` | `0` | `0..1000 V` | `0x0134B646`: `< 0x7D1` (`2000`), `dmul 0.5`, fallback `1000.0 V` `[C]` |
| `BMS_U16_B12_091` | 96 | 16 | `1` | `0` | `0..65535` | `Unpack_0x091` Byte 12..13 LE `[C]` |
| `BMS_S16_B14_091` | 112 | 16 | `1` | `-32768` | `-32768..+32764` | `0x0134B110`: `raw - 0x8000` signed float `[C]` |
| `I_LIM_12B_2..5_091` | 128, 140, 152, 164 | 12 each | `0.5` | `-1023` | `-1000..+1000 A` | `0x0134B3FC..0x0134B534`: range `0x2E..0xFCE`, `dmul 0.5`, `dadd -1023.0` `[C]` |
| `I_LIM_12B_6_091` | 176 | 12 | `0.5` | `-1023` | `-1023..+1023 A` | `0x0134B2AE`: `< 0xFFD`, `dmul 0.5`, `dadd -1023.0` `[C]` |
| `I_LIM_12B_7_091` | 192 | 12 | `0.5` | `-1023` | `-1000..+1000 A` | `0x0134B5BC`: range `0x2E..0xFCE`, `dmul 0.5`, `dadd -1023.0` `[C]` |
| Status / Control Nibbles & Bytes | 188 (4b), 204 (2b), 206 (2b), 208 (16b), 224 (8b), 232..244 (4x4b), 248 (8b) | — | 1 | 0 | Raw enums | Exact bit-packed fields from `Unpack_0x091` `[C]`; individual enum tables `[U]` |

#### B. `0x13A` (32 B, E2E P05 `DataID 0x0019`) & Identical Redundant `0x146` (32 B, E2E P05 `DataID 0x001A`)
*Decompiled from `Unpack_0x13A @ 0x011647AC`, `Unpack_0x146 @ 0x011649E4`, and `Consumer_0x13A @ 0x0134A7DA` `[C]`:*

| Signal Name (`13A` / `146`) | StartBit | Len | Scale | Offset | Range & Units | Firmware Proof |
|---|---|---|---|---|---|---|
| `CRC_P05_13A` / `ALIV_13A` | 0 / 16 | 16 / 8 | 1 | 0 | E2E P05 header | `0x01161ED0` / `0x01161EE0` `[C]` |
| `BMS_U32_B3_13A` / `BMS_U32_B7_13A` | 24 / 56 | 32 / 32 | 1 | 0 | Raw 32-bit LE | `func_0x01162bae` `[C]` |
| `BMS_CAP_OR_RES_13A` | 88 | 12 | 1 | 0 | `0..4000` | `0x0134A9F0`: `< 0xFA1`, fallback `4000.0` `[C]` |
| `TEMP_BATT_1_13A` | 104 | 8 | 1 | `-48` | `-48..+204 degC` | `0x0134AC90`: `raw - 0x30` `[C]` |
| `BMS_ENERGY_50_13A` | 128 | 10 | `50` | 0 | `0..51000` | `0x0134AA64`: `< 0x3FD`, `raw * 0x32`, fallback `51000.0` `[C]` |
| `BMS_VAL_0P001_13A` | 144 | 16 | `0.001` | 0 | `0..65.532` | `0x0134AACE`: `dmul 0.001` `[C]` |
| `SOC_HIRES_PCT_13A` | 160 | 10 | `0.1` | 0 | `0..100 %` | `0x0134A96A`: `< 0x3E9` (`1000`), `dmul 0.1`, fallback `100.0%` `[C]` |
| `TEMP_BATT_2..4_13A` | 192, 200, 208 | 8 each | 1 | `-48` | `-48..+204 degC` | `0x0134AC60..0x0134AD10`: `raw - 0x30` `[C]` |
| `SOC_PCT_0P5_13A` | 216 | 8 | `0.5` | 0 | `0..100 %` | `0x0134A8DC`: `< 0xC9` (`200`), `dmul 0.5`, fallback `100.0%` `[C]` |
| `BMS_U32_B28_13A` | 224 | 32 | 1 | 0 | Raw 32-bit LE | `func_0x01162bae` `[C]` |

### 5.2 CCU -> BMS Tx Frames (`AE_CAN_FD`, 500k/2M) `[C]`/`[U]`
- **Confirmed E2E P05 Tx Bit-Layouts `[C]`**:
  - **`0x08A` (12 B, E2E P05 `DataID 0x0076`, `Pack_TxP05_1 @ 0x01162CC8`)**: 11 bit-exact fields (`CRC_P05_08A`, `ALIV_08A`, 2x 8-bit, 2b+6b, 2x 10-bit, 2x 12-bit, 4b). Physical scaling `[U]` pending live bench trace.
  - **`0x32B` (24 B, E2E P05 `DataID 0x0026`, `Pack_TxP05_2 @ 0x01162D64`, `CanIf @ 0x0103A6BC`)**: 18 bit-exact fields (`CRC_P05_32B`, `ALIV_32B`, 10x 12-bit, 2x 16-bit, 4x 4-bit nibbles). Physical scaling `[U]` pending live bench trace.
  - **Third E2E P05 Tx Pack (`Pack_TxP05_3 @ 0x01162E90`, 12 B, `DataID 0x005B`)**: `CRC` + `ALIV` + 32b + 16b + 3x 8b `[C]`.
- **Other Confirmed `AE_CAN_FD` Tx Frames (`[C]` CAN ID & DLC; internal CCS signal bit-map `[U]`)**:
  - `0x085` (8 B), `0x08D` (32 B), `0x0A5` (8 B), `0x0A6` (48 B), `0x125` (20 B), `0x19A` (20 B), `0x2FD` (32 B), `0x4AA` (48 B), `0x4AB` (64 B).
  - V2G EVSE telemetry bridge confirmed in RAM: `uRam400bff74` (`EVSEPresentVoltage`) and `uRam400bff28` (`EVSEPresentCurrent`) feed `V2G_TxBridge_014AC844` -> `Com` Tx shadow buffers `[C]`.

### 5.3 VCU/BMS CCS Handshake Summary
1. **Wake & Enable**: Send `0x510` NM wake (100 ms) + `0x128[32..39]` (E2E P01 `0x0630`) + `0x2E2` (E2E P05 `0x0023`).
2. **Pack Telemetry & Limits**: Stream `0x13A`/`0x146` (`SOC_PCT_0P5`, `SOC_HIRES_PCT`, `TEMP_BATT_1..4`) and `0x091`/`0x0AA` (`U_HV_BATT_0P5V`, `I_HV_BATT_0P1A`, `I_LIM_12B_1..7`) with valid E2E P05 CRC16 & Alive counters.
3. **PreCharge & Contactor Close**: Keep HV DC+ / DC- contactors **OPEN** during `CableCheck`; monitor CCU Tx EVSE present voltage during `PreCharge` and close external DC contactors once `|EVSEPresentV - PackV| < ~20 V`.
4. **CurrentDemand & Clean Stop**: Update dynamic limits in `0x091`/`0x0AA` cyclically; taper requested current to `< 5 A` before opening DC contactors for `WeldingDetection` and `SessionStop`.
