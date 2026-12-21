# BMW iX CCU_02_EV — Independent 3-Pass Audit Log

This document records the three distinct analysis passes performed on `CCU_02_EV` (`I020_26_11_520_V_004_000_001`), detailing what each pass checked, what errors or discrepancies were caught and corrected, and what remains open for live bench testing.

---

## Pass 1 — Firmware Extraction, Architecture, AUTOSAR Stack & Initial Limit Mapping

### What Was Checked
1. **PSdZData Variant Selection**: Verified `CCU_02_EV.odx-f` in `I020_26_11_520_V_004_000_001`, extracted and decompressed `btld_0000a16c`, `swfl_0000a060` (23/23 NRV segments), `swfl_0000a43b` (22 kW cal), and `swfl_0000a43c` (11 kW cal). Confirmed all containers are unencrypted (`enc=[]`) and excluded S18A's `swfl_0000a18e`.
2. **MCU & Ghidra Setup**: Confirmed ST SPC58 Chorus (32-bit BE PowerPC VLE e200z4), flash `0x08FE0000..0x0953FFBF`, RAM `0x40000000..0x400EFFFF`, 5 Bosch M_CAN controllers. Built headless Ghidra project `/workspace/ian_ix_ccu/gh/proj/CCU02`.
3. **AUTOSAR BSW Stack**: Located `CanIf_RxPduConfig` (`0x08FF5514`, 372 entries), `CanIf_TxPduConfig` (`0x08FF727C`, 107 `AE_CAN_FD` Tx PDUs), `PduR` routing tables, `IpduM` container/mux tables, `Com` Rx/Tx PDU & signal tables (2,013 Rx signals), `CanNm` (`0x510` Rx / `0x53A` Tx), UDS (`0x6F1 -> 0x63A`, diag addr `0x3A`), and `SecOC_RxIndication` (`0x0917EC4C`).
4. **Initial Power & Pilot Mapping**: Identified `FUN_0938B0B8` (LV DC-DC), `FUN_0945E254` & `FUN_093AA368` (OBC power limits), and `FUN_092F8AF8` (IEC 61851-1 CP/PP).

### Key Pass 1 Findings
- **Supplier Discrepancy Discovered**: `swfl_0000a060` contains embedded QCA7000 PIB strings naming **Delta Energy Systems**, whereas Damien's unit label (`5A5CA28` / `CCU110G-02`) is **Panasonic Automotive Systems Europe GmbH**, with no KIS link tying `5A5CA28` to `CCU_02_EV`.
- **SecOC Narrowed**: Only 9 `AE_CAN_FD` Rx PDUs route through `SecOC_RxIndication`; 161 `AE_CAN_FD` Rx CAN IDs are unauthenticated.

---

## Pass 2 — Independent Verification, Discrepancy Catches & Corrections

### What Was Independently Re-Checked
1. **M_CAN Bit Timing Verification**: Inspected the full M_CAN configuration block `0x08FFC5F0..0x08FFC710` across all 5 controllers and confirmed Ctrl 3 (`0xFBEF0000`, `AE_CAN_FD`) uses `NBTP = 0x1C003F0E` (**500 kbps**, 81.25% SP) and `DBTP = 0x00800A77` (**2.000 Mbps**, 60.0% SP, TDC enabled).
2. **E2E Table Completeness**: Initial naive parser missed 4 of 75 E2E configs (2 P01s with `cntOff=52/crcOff=56` and 2 3-byte P01s). Rewrote parser to match exact P01 (`MaxDelta=13, MaxNoNew=14, Sync=1`) and P05 (`MaxDelta=2`) signatures and verified **75 / 75 configs** (64 P01 + 11 P05) with zero unrecognized bytes.
3. **Power Output Audit (Damien's `[t846u]` Request)**: Decompiled `FUN_0945E254` and `FUN_0938B0B8` and diffed all 10,484 differing bytes between `a43b` (22 kW) and `a43c` (11 kW).

### Errors / Discrepancies Caught & Corrected in Pass 2
1. **`a060 (079_210_061)` vs `a43b (079_200_000)` CAL Alignment Catch**: Decompilation of `FUN_0938B0B8` and `FUN_0945E254` showed boolean flag reads (`0x09508E24 = 62`, `0x09516744 = 66`) landing on float32 high bytes in `a43b`, proving a small struct-offset shift between `079_200_000` (`a43b`) and `079_210_061` (`a060`). **Correction**: All reported calibration limits (`11.5–15.5 V`, `14.5 V`, `250.0 A`, `20,000 / 15,000 W`, `11,000 / 5,500 W`, `32 / 16 A`, `200–470 V`, `2,800 / 2,400 W`) were verified directly as intact float32 clusters in `a43b`/`a43c` rather than trusting shifted boolean-flag byte offsets.
2. **`Rte_Init` vs Runtime Writer Catch**: First RAM-writer scan (`0x0913903A`, `0x0913B18A`, `0x0915BC6C`) turned out to be `Rte_Init` zero-initialisation routines. **Correction**: Excluded `Rte_Init` and isolated the actual runtime writers (`0x0938D6A6`, `0x0948C8AA`, `0x093ABD64`, `0x094600AA`).
3. **`CanIf_RxPduConfig` Minimum DLC Catch**: Signals in `CAN 0x110` reached bit 324 even though `CanIf_RxPduConfig` listed `dlc=8`. **Correction**: Confirmed Vector MICROSAR `CanIfRxPduDlc` is a *minimum* length check (0 = unchecked), and sized CAN-FD DBC frames to the full valid CAN-FD DLC covering all confirmed `Com_RxAccessInfo` bits.
4. **Label `42 A` vs Firmware Check**: Scanned `a43b` for float32 `42.0` → **0 hits** `[C]`. Confirmed `a43b` caps HV DC charging by power (`20,000 W`) and AC phase current (`32.0 A`), rather than a hardcoded `42.0 A` HV DC current constant.

---

## Pass 3 — Bench-Readiness Audit, Cross-Document Consistency & Strict DBC Validation

### What Was Checked
1. **Strict DBC Validation**: Generated `/workspace/ian_ix_ccu/bmw_ix_ccu02.dbc` from firmware-confirmed `CanIf`, `PduR`, and `Com_RxAccessInfo` tables and validated with `/workspace/.venv-cantools/bin/python3` using `cantools.database.load_file(..., strict=True)` → **PASSED** (**84 messages, 375 signals**, 0 overlaps, 0 out-of-range bits, valid CAN-FD DLCs & `VFrameFormat` attributes).
2. **Cross-Document Consistency Check**: Verified that diagnostic address (`0x3A`), bitrates (`500 kbps / 2 Mbps`), NM IDs (`0x510 / 0x53A / 0x5BA`), SecOC count (9 Rx PDUs), E2E count (75 configs: 64 P01 + 11 P05), and all charger & DC-DC power/voltage/current figures match identically across `README.md`, `CCU02_BENCH_CAN_SPEC.md`, `CCU02_LIMITS_AND_SENSORS.md`, and `bmw_ix_ccu02.dbc`.
3. **Safety & Scope Check**: Confirmed zero immobiliser analysis, zero seed-key/security bypass content, and read-only PSdZData handling.

### Open Items Requiring Live Bench Verification `[X]`
1. **Exact Running SWFL on Damien's Panasonic `CCU110G-02` (`5A5CA28`)**: Read via UDS `22 F1 8A` / `22 F1 01` / `22 F1 95` on `0x6F1 -> 0x63A` to confirm whether it matches `swfl_0000a060` (Delta) or a Panasonic SWFL.
2. **SecOC Bench-Inhibit Check**: Read UDS DTCs (`19 02 FF`) with only `0x510` NM wake active to see if any of the 9 SecOC Rx IDs inhibit DC-DC or AC charging.
3. **Exact Tx Telemetry Signal Scaling & Enable Command Bit-Values**: Confirm exact physical scaling of Tx status frames (HV V/I, LV V/I, AC V/I/P, temps) and exact Rx enable/setpoint bit-values via live SavvyCAN capture + UDS DID correlation once Step 1–2 confirm the unit's SWFL.
4. **Connector Pinout & HVIL Loop**: Confirm physical 12 V, `AE_CAN_FD`, HVIL, CP/PP, and coolant port pinouts for `5A5CA28` before applying HV or AC power.

---

## Pass 4 — Matched Calibration Fix, CAN-FD Hardware Driver Proof, SecOC Consumer Trace & Manufacturer Audit

### What Was Checked & Fixed
1. **Byte-Exact Matched Calibration Found (`swfk_0000a063..a06a.bin.079_210_063`) `[C]`**:
   - Extracted and decompressed all 8 `swfk_0000a063..a06a.bin.079_210_063` files (`0x09500000..0x0953FFBF`, 262,080 B each).
   - Proved 100% byte-exact struct alignment with `swfl_0000a060.bin.079_210_061`: all boolean flag reads in `FUN_0938B0B8` (`0x09508E1B=1`, `0x09508E24=1`) and `FUN_0945E254` (`0x09516744..46=0`) now read clean `0`/`1` flags.
   - **Critical Error Caught & Corrected**: `0x095166E8` (previously reported as `20,000 W` from shifted `a43b.079_200_000`) is actually `0.0` in matched `a063..a06a`. Replaced every calibration limit in `CCU02_LIMITS_AND_SENSORS.md` with code-verified reads from matched `a063` (22 kW) vs `a068` (11 kW): LV DC-DC `2,800 / 2,500 W` vs `2,400 / 2,100 W` (`FUN_093ec942`, 20 W/LSB), secondary `3,250 / 2,710 W` vs `2,620 / 2,174 W` (`0x0941ca86`), current limits `+430/-380 A` vs `±247 A` (`FUN_0945e646`), OBC `11,000 W` vs `5,500 W` (`0x093abd0e`), `7,400 W` 1-ph (`0x093aee9c`), and `32 A` vs `16 A` (`FUN_09363752`).
2. **CAN-FD Hardware Driver Verification (`FUN_094b74be`) `[C]`**:
   - Located the Bosch M_CAN driver at `0x094B72AE..0x094B8FE2` and decompiled `Can_InitController` (`FUN_094b74be`).
   - Verified hardware register writes to `CCCR` (`+0x18`), `DBTP` (`+0x0C = 0x00800A77`), `TDCR` (`+0x48 = 0x0C00`), `NBTP` (`+0x1C = 0x1C003F0E`), `RXESC` (`+0xBC = 64B/64B/64B` on Ctrl 3), and `TXESC` (`+0xC8 = 64B` on Ctrl 3). Confirmed Ctrl 0 and Ctrl 3 are CAN-FD + BRS while Ctrl 1, 2, 4 are Classic CAN.
3. **Complete SecOC Failure & 9-PDU Consumer Trace `[C]`**:
   - Decompiled `SecOC_HandleVerifyResult` (`FUN_0917e61c`): proved failed MAC verification increments `verifyFailCount`, calls `FUN_0917d79e(pdu, 1)` (`SECOC_VERIFICATIONFAILURE`), and **drops the frame without calling `PduR_SecOCRxIndication` (`FUN_0917e466`)**, causing Com Rx timeout and downstream `SNA`/fallback substitution.
   - Traced all 9 SecOC Rx PDUs via `Com_RxAccessInfo` (`0x09006194`, stride `0x24`), `Com_RxSigGrpInfo` (`0x0901C276`, stride `0x14`), and `Com_RxNotification` (`0x090192A0`): confirmed none write directly into `FUN_0938B0B8` (LV DC-DC) or `FUN_093AB044`/`FUN_09363752` (OBC), while flagging indirect upstream DEM fault-inhibit as `[X]` pending live bench UDS DTC read.
4. **Manufacturer Variant Audit (`CCU_01_EV` vs `CCU_02_EV`) `[C]`**:
   - Decompressed `CCU_01_EV` `swfl_0000cdec.bin.079_040_001` (5.77 MB, flash `0x01000000`, PowerPC VLE, string `"CCU-01"`) and confirmed it is a distinct MCU/flash build from `CCU_02_EV` (`0x08FE0000`, `"Delta Energy Systems"` QCA7000 PIB strings). Confirmed neither image contains plaintext `"Panasonic"` or `"5A5CA28"`.

---

## Pass 5 — Independent Re-Verification of Limits, DBC & Cross-Document Consistency

### What Was Independently Re-Verified
1. **Strict DBC Validation**: Updated `/workspace/ian_ix_ccu/bmw_ix_ccu02.dbc` with firmware-backed SecOC signal names (`SecOC035_*`, `SecOC03A_*`, `SecOC127_*`, `SecOC12B80110_*`, `SecOC12B80310_*`), scrubbed any unauthenticated-workaround wording, and re-validated with `cantools.database.load_file(..., strict=True)` → **PASSED** (**84 messages, 375 signals**, 0 errors).
2. **Calibration Cross-Check**: Confirmed every reported power, voltage, current, PP, and thermal limit in `README.md` and `CCU02_LIMITS_AND_SENSORS.md` matches the exact Python-verified reads from `swfk_0000a063` and `swfk_0000a068`.
3. **Evidence-Label & Safety Audit**: Confirmed every claim carries explicit `[O]`/`[C]`/`[I]`/`[X]` labels, zero bypass/forging/disabling or alternate-path instructions appear in any file, and open live-bench items (running SWFL on `5A5CA28`, missing-SecOC DTC inhibit check, exact Rx enable bitmask values, HVIL pinout) are stated transparently.

---

## Pass 6: Exhaustive SecOC, DEM, FiM & Core 0 → Core 1 IPC Audit `[C]`

- **Scope**: Close the previously open SecOC indirect-inhibit question (`0x147`, `0x127`, `0x035`, `0x128`/`0x16C`, plus SecOC DEM→FiM inhibit matrix) with 100% code-backed evidence in `swfl_0000a060.bin.079_210_061` + `swfk_a063`/`a068`.
- **Verification Checks Performed**:
  1. **SecOC Verification Callout & DEM Event IDs `[C]`**: Decompiled `FUN_0917d79e`, `FUN_092036b8`, `FUN_092037ec`, `FUN_0920353c`, `FUN_092035a8`, `FUN_09203630`. Confirmed 7 SecOC DEM Event IDs (`0x26C`–`0x272`, decimal 620–626) triggered after 3 consecutive MAC failures, plus 7 RAM fault bytes (`0x40079B43`–`0x40079B49`). Ghidra XREFs confirmed `0x40079B43`–`0x40079B49` have **0 readers** (write/clear only).
  2. **Complete FiM Inhibit Table Audit `[C]`**: Decompiled `FiM_GetFunctionPermission` (`FUN_0907bd10` → `FUN_0907bb60`), locating the 81-FID / 523-rule inhibit table (`0x0907C592`), 5 FiM event-group objects (`0x0907CBA4`), and the 343-entry 6-byte `DemEventId → FiM` table (`0x0907BD88`–`0x0907C591`, DemEventIds `0x0003`–`0x0343`). Confirmed **0 of `0x26C`–`0x272`** appear in the FiM table.
  3. **Core 0 → Core 1 IPC & Consumer Audit `[C]`**: Decompiled Core 1 IPC unpackers (`FUN_092528b0` for `0x400DC9C8`, `FUN_09254470` for `0x400DD5F0`), `FUN_09126590` (`0x035`), `FUN_0912738c` (`0x128` `V_VEH`), and all Core 1 consumers (`FUN_094201A8`, `FUN_0939CABC`, `FUN_0939F27C`, `FUN_0939897E`, `FUN_093A03F8`, `FUN_0939E318`, `FUN_093115F0`, `FUN_09313324`, `FUN_09315E6C`, `FUN_09318D18`). Verified signed-offset PowerPC VLE `e_lis` (`hi=0x4008`/`0x400B`/`0x400E`) XREFs across the entire image:
     - `0x147` (`0x400DDA40`/`0x400DE074`) and `0x127` (`0x400DCCF1`): **0 Core 1 readers**.
     - `0x035` (`0x400E09D0` → `0x40081A98` → `iRam4007fbb0`/`uRam4007fb34`): fallback `70` / `-200` (`-20.0°C`) selects 100% weight (`[200,0,0]` @ `0x0950417e`) on the cold-temperature OBC derating table (non-zero, non-blocking).
     - `0x128`/`0x16C` (`V_VEH`, `0x400E0E5C/60` → `uRam4007ed74 = 22,400` = `350.0 km/h`): `FUN_094201A8` substitutes `0.0 km/h` on quality `0x0F`; LV DC-DC selects driving/active status (`uRam4007ec54 = 1`) and skips only the standstill-only sub-branch (`V_VEH <= 1.00 km/h` AND `cRam4007eced != 0`).
  4. **LV DC-DC Regulator Enable Gate Verification `[C]`**: Decompiled `FUN_0938B0B8` and read matched calibration `swfk_a063`/`a068`: enable gate requires `cRam4007eab8 != 0` AND `(uRam4007eab6 & 0x001C) != 0` (`_UNK_09508d80 = 0x001C`), clamping `fRam4007eac8` to `[12.80, 15.50] V`.
  5. **Verdict (superseded by Pass 7)**: MAC-failure DEMs `0x26C`–`0x272` do not inhibit FiM `[C]`; see Pass 7 for Rx-timeout DEM → FiM audit and corrected 9-ID list.

---

## Pass 7: SecOC ID Reconciliation, Individual 9-PDU Trace, Rx-Timeout FiM Audit & `V_VEH` Resolution `[C]`/`[U]`

- **Scope**: Reconcile the 9 SecOC Rx CAN IDs across all docs and `bmw_ix_ccu02.dbc` against `com_rx_map.json`; trace all 9 SecOC Rx PDUs individually; audit **Rx-timeout DEM events** (not just MAC-failure DEMs) against the FiM table; resolve the `V_VEH` `350 km/h` vs `0 km/h` fallback contradiction; and state an evidence-bounded verdict.
- **Findings**:
  1. **Authoritative 9 SecOC Rx CAN IDs `[C]`**: `0x147` (`SecOC[0]`, ComRx 237), `0x127` (`SecOC[1]`, ComRx 249), `0x12B80310` (`SecOC[2]`, ComRx 250), `0x12B80110` (`SecOC[3]`, ComRx 269), `0x128`/`0x16C` (`SecOC[4]`, ComRx 284), `0x121` (`SecOC[5]`, ComRx 273), `0x0C24D087..FF` (`SecOC[6]`, ComRx 246), `0x03A` (`SecOC[7]`, ComRx 248), `0x035` (`SecOC[8]`, ComRx 241). Removed the 5 erroneous IDs from `README.md` and `CCU02_BENCH_CAN_SPEC.md`, and added missing SecOC frames (`0x147`, `0x128`, `0x16C`, `0x121`, `0x0C24D087`) to `bmw_ix_ccu02.dbc`.
  2. **Rx-Timeout DEM → FiM Inhibit Paths Found `[C]`**:
     - `SecOC[3]` (`0x12B80110`, `FUN_09213688`): Rx timeout passes `0x090D43AC` (`DemEv 0x0147 = 327`, enabled by `UNK_09500040 = 1` across all 8 SWFK datasets `a063..a06a`), which is in FiM (`0x0907C2B6`, `b0=0x27`) and inhibits **FIDs `36, 38, 54, 67`**.
     - `SecOC[8]` (`0x035`, `FUN_0923338a`): Rx timeout passes `0x09107D28` (`DemEv 0x0125 = 293`, enabled by `UNK_0950008d = 1` across all 8 SWFK datasets `a063..a06a`), which is in FiM (`0x0907C274`, `b0=0x1C`) and inhibits **FIDs `36, 38, 40, 42`**.
     - `SecOC[0]` (`0x147`) timeout/E2E DEMs (`0x011B/0x0119/0x011A`) and `SecOC[4]` (`0x128/0x16C`) DEMs (`0x0155/0x0153/0x0154`) are **not** in FiM `[C]`.
     - `FID 36/38/40/42/67` drive Core 1 fault/mode manager `FUN_093b1240` (`uRam40080308 |= 0x0095`, `uRam40080983 = 1`, `cRam400801fb = 1`, `cRam400801fe = 1`, secondary DEMs `0x1BB/1BC/1BE/1BF/1C6`); `FID 54` drives OBC `FUN_0930c854` (`cRam400b0a14 = 1`, bit 0 of OBC fault bitmask). LV DC-DC code (`0x09395000..0x093A3000`) makes **0 direct calls** to `FiM_GetFunctionPermission` and has **0 direct reads** of those RAM flags `[C]`.
  3. **`V_VEH` Contradiction Resolved `[C]`**: Core 0 writes both `350.0 km/h` and quality `0x0F`; `FUN_094201A8` checks quality `0x0F` and substitutes `0.0 km/h`, whereas LV DC-DC `FUN_0939CABC` ignores the quality byte and uses `350.0 km/h`.
  4. **Updated Verdict**: **UNDETERMINED `[U]`** until downstream consumers of `uRam40080308`/`cRam400801fe`/`cRam400b0a14`, `0x12B80110` Core 1 data, and `Com` DM callbacks (`dm_idx` `155/157/158/159/175`) are traced to the OBC and LV DC-DC enable gates (and LV DC-DC enable CAN IDs upstream of `cRam4007eab8`/`uRam4007eab6 & 0x001C` remain `[X]`).

---

## Pass 8: Final Closure of All 3 SecOC/FiM Gaps & Wrong-MAC Drop Proof `[C]`

- **Scope**: Close the 3 remaining gaps from Pass 7 (FiM FID `36, 38, 40, 42, 54, 67` final endpoints, `SecOC[3]` `0x12B80110` Core 1 data consumer, and `Com` DM timeout callbacks for `dm_idx` `155, 157, 158, 159, 175`) plus verify `SecOC_HandleVerifyResult` (`FUN_0917e61c`) behaviour when a SecOC frame is present on the bus with an invalid MAC.
- **Findings `[C]`**:
  1. **Wrong-MAC behaviour (`FUN_0917e79c` → `FUN_0917e61c`)**: All 9 SecOC Rx PDUs (`0x0917F0B2..`, stride `0x36`) configure `e6 = 2`, `maxVerifyAttempts = 2` with normal runtime mode `0x02` (`SecOC_VerifyStatusOverride` `FUN_0917efd8` is only called at startup/sync by `FUN_0926237c` for 150 messages, then reverts to `0x02`). On MAC failure (`param_1 != 0`), `FUN_0917e61c` returns immediately without calling `PduR_SecOCRxIndication` (`FUN_0917e466`). A wrong MAC therefore produces the exact same `Com`/SWC Rx-timeout path as a missing frame, plus logs the non-FiM SecOC DEMs (`0x26C`–`0x272`) after 3 consecutive failures.
  2. **FiM FID `36, 38, 40, 42, 54, 67` final endpoints**:
     - `uRam40080308` and `uRam40080983` (`FUN_093b1240`): **0 external readers** anywhere in ROM (earlier hits were `0x40081540 + 0x308 = 0x40081848`). Secondary DEMs `0x1BB/1BC/1BE/1BF/1C6` are **not in FiM**.
     - `cRam400801fb` (`FID 36/38/40/42`) and `cRam400801fe` (`FID 67`): **0 control-logic readers** in OBC or LV DC-DC (only XCP/measurement jump table `0x09163B94`). RTE ports `0x400B36F2/F4/FA` have 0 `Rte_Read` callers (`0x090DA06C/7C/A4`); direct reader `0x093B7050` (`FID 36`) only updates diagnostic counter `uRam40085ce9` (RTE shadow table `0x090B5390..B8` inferred diagnostic/TX `[I]`).
     - `FID 54` (`FUN_0930c854`, debounce `300`, masks `_UNK_09501356/58 = 0x00FF`): `bRam400b0a04` → `bRam4007faca` → `FUN_0930e472` calls only `Dem_SetEventStatus(0x256)` (**not in FiM**); `cRam400b09f5` → `cRam4007fae9` → `FUN_0930ba74` → `uRam40081b26` has **0 control-logic readers** in OBC (`FUN_093AB044`/`FUN_09363752`) or LV DC-DC (`FUN_0938B0B8`).
  3. **`SecOC[3]` (`0x12B80110`) Core 1 data consumer**: `0x400D8E6F` → IPC `0x400DD5F0 + 0x8A9` (`FUN_0924b148`) → `0x400E14C1` (`FUN_09254470`, `0x09255608`) → copied at `0x09493D48` into `0x09483234` (status copy, not OBC or LV DC-DC enable).
  4. **`Com` DM timeout callbacks (`dm_idx` `155, 157, 158, 159, 175`)**: `FUN_08ffeea4` + exhaustive scan of all 890 `Com` callbacks (`0x090192E4..0x0901A0CC`) confirms **0 1-hop and 0 2-hop calls** to `Dem_SetEventStatus`.
  5. **Definitive Verdict**: Missing SecOC frames (or wrong-MAC SecOC frames) **DO NOT BLOCK** **(A) AC charging (OBC)** or **(B) LV DC-DC output** on the bench `[C]`. Live bench `19 02 FF` DTC verification remains recommended `[X]`.

---

## Pass 9 — Full 9-PDU SecOC Payload Decode, Plain Control CAN IDs & Panasonic Local Check `[C]`
- **9 SecOC Rx Payloads**: Extracted exact `Com_RxAccessInfo` (`0x09006180`) bitpos/bitlen for all 9 SecOC PDUs and decompiled `SecOC[0] 0x147` (`FUN_09215bf8`) and `SecOC[3] 0x12B80110` (`FUN_09213688`). Confirmed **NO** AC charge power setpoint, AC current limit, HV DC target voltage/current, charger start command, or LV DC-DC enable/setpoint exists in ANY of the 9 SecOC messages `[C]`.
- **Plain (Non-SecOC) Bench Control CAN IDs**: Mapped all 48 E2E Rx wrappers (`0x090C786C..0x090CB5D8`) via exact `FUN_09001e40(SG)` → `Com_RxPduInfo` → `CanIf_RxPduConfig` (`0x08FF5C1C`, 282 entries across `w4=1` `AE_CAN_FD` and `w4=2` secondary bus), proving `0x128` (`Cont(off=32, len=8)`, PLAIN non-SecOC sub-PDU, E2E P01 `DataID=0x0630`, `sigId 0x51E` `0.5 A/LSB`, `16.0..32.0 A`), `0x2E2` (PLAIN CAN-FD, E2E P05 `DataID=0x0023`, 16 B), `0x091`/`0x0AA`/`0x13A`/`0x146` (PLAIN CAN-FD, E2E P05 `32 B`), and `0x3EB` (`CanIf w4=2` `[I]`, PLAIN, E2E P01 `DataID=0x0E7A`, 8 B, LV DC-DC 14.50 V setpoint & enable) `[C]`.
- **Panasonic Variant Check**: Scanned all local images (`a060_flat.bin`, `btld_flat.bin`, `ccu01_check/seg_01000000.bin`, `swfk/a063`, `swfk/a068`): only `a060_flat.bin` contains `"Delta Energy Systems"` (`0x090B24FC`); no `"Panasonic"` or `"5A5CA28"` strings found locally `[C]`. Desktop (`61843fd2-f01a-46d4-b321-75d4163bc165`) was offline (`connected: false`), so `CCU_03..CCU_06` check and Dropbox copy are deferred until Desktop is back online `[X]`.

---

## Pass 10: Bench Bring-Up Closure [C]/[I]/[H]/[U]/[X]

- Scope: Damien request — everything needed to run CCU_02 on the bench (exact -20 C kW effect, LV 1-vs-2 bus, full LV/OBC recipes, CP/PP/HVIL, Tx status).
- Findings:
  1. fd44=866 does NOT cap kW/A [C]: only thermal status in FUN_0930CC48 (thresh fd44/20 > 25); FUN_09363752 has 0 refs. 11 kW & 22 kW units stay at rated power.
  2. LV needs 2 buses [C]: 0x3EB is only on CanIf w4=2 (not on AE_CAN_FD). w4=2 -> M_CAN Ctrl 4 Classic [I]; AE = Ctrl 3 FD.
  3. 0x3EB recipe [C]: E2E P01 DataID 0x0E7A, Vset 0.01 V/LSB (14.50 V), EnableMode 1..3; Core1 gate (mask & 0x001C) && valid.
  4. OBC recipe [C]: AE-FD 0x128@off32, 0x2E2, 0x091/0x0AA/0x13A/0x146; SM mode in {1,2,8} state in {1..6,8,9}.
  5. CP/PP [C]: PP Ohm bands -> 63/32/16/13 A; CP duty bands -> available A; LV does not need CP/PP.
  6. Tx status [C]/[X]: FUN_093EC942 packs LV avail power at 20 W/LSB; exact Tx CAN IDs need one live SavvyCAN diff session.
- Deliverables updated: README.md, CCU02_BENCH_CAN_SPEC.md (checklist), CCU02_LIMITS_AND_SENSORS.md, bmw_ix_ccu02.dbc, iX_CCU02_results.zip.
