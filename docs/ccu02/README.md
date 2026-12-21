# BMW iX CCU_02_EV — Bench Reverse-Engineering Package

**Target ECU**: BMW iX Combined Charging Unit **`CCU_02_EV`** (I020, Diagnostic Address **`0x3A`**, Bus `CCU2_3A_AE_CAN_FD`)  
**Firmware Analysed**: `I020_26_11_520_V_004_000_001` — `btld_0000a16c.bin.029_030_014`, `swfl_0000a060.bin.079_210_061` (ST SPC58 Chorus, 32-bit BE PowerPC VLE, `0x08FE0000..0x094FFFBF`), and **byte-exact matched calibrations `swfk_0000a063..a06a.bin.079_210_063`** (`0x09500000..0x0953FFBF`, 22 kW `a063` vs 11 kW `a068`).  
**Damien's Physical Unit `[O]`**: `BMW Model: CCU110G-02; 6144 5A5CA28; S/N 22B256100267; 13-09-22; PANASONIC AUTOMOTIVE SYSTEMS EUROPE GMBH; P/N CE-CENBE1AED*; AC INPUT 100-240V ~ 50/60Hz; DC OUTPUT 1: 15.5V 254A Max; DC OUTPUT 2: 200-470V 42A Max`.

---

## Evidence Labels Used Throughout
- **`[O]`** Observed directly on Damien's physical unit label or PSdZData filenames/ODX metadata.
- **`[C]`** Confirmed directly in disassembled/decompiled firmware code or byte-exact matched calibration tables.
- **`[I]`** Inferred from firmware architecture, standard BMW/IEC conventions, or partial code trace.
- **`[H]`** Hypothesis requiring verification.
- **`[X]`** Open item requiring live bench verification on Damien's physical unit.

---

## Executive Summary (Answering Damien's Key Questions)

1. **Does it use CAN-FD? — YES, REQUIRED `[C]`**:  
   Verified directly in the Bosch M_CAN hardware driver (`FUN_094b74be`, config table `0x08FFC668`): vehicle bus **Controller 3 (`0xFBEF0000`, `AE_CAN_FD`)** configures **500 kbps nominal** (`NBTP = 0x1C003F0E`, 81.25% SP), **2.000 Mbps data phase with BRS + TDC** (`DBTP = 0x00800A77`, 60.0% SP, `TDCR = 0x0C00`), and **64-byte CAN-FD FIFO/buffer elements** (`RXESC = 64B/64B/64B`, `TXESC = 64B`). Out of 107 Tx PDUs on Ctrl 3, **104 set the CAN-FD flag** and **33 exceed 8 bytes (up to 64 B)**. A classic CAN-only interface will not work.

2. **"Is this SecOC thing going to kill us?" — NO: DOES NOT BLOCK (A) AC CHARGING OR (B) LV DC-DC ON THE BENCH `[C]`**:  
   - **Plain-language explanation**: SecOC adds a cryptographic "tamper seal" (MAC) + freshness counter to 9 selected `AE_CAN_FD` Rx messages so the CCU rejects messages not sent by a paired car module. There is **no classic EWS/ISN immobiliser challenge-response** in CCU_02 `[C]`.
   - **Authoritative 9 SecOC-authenticated `AE_CAN_FD` Rx CAN IDs `[C]`** (from `com_rx_map.json` and `Com` ROM tables `0x09006180`/`0x0901A0D0`/`0x0901C26C`):  
     `SecOC[0]` `0x147` (ComRx 237), `SecOC[1]` `0x127` (ComRx 249), `SecOC[2]` `0x12B80310` (ComRx 250, 29-bit), `SecOC[3]` `0x12B80110` (ComRx 269, 29-bit), `SecOC[4]` `0x128`/`0x16C` (ComRx 284, `V_VEH`), `SecOC[5]` `0x121` (ComRx 273), `SecOC[6]` `0x0C24D087`..`0x0C24D0FF` (ComRx 246, 17× 29-bit), `SecOC[7]` `0x03A` (ComRx 248), `SecOC[8]` `0x035` (ComRx 241).
   - **What if a SecOC frame is present with a wrong MAC? `[C]`**: All 9 PDUs run in normal verify-and-drop mode (`0x02`, `e6 = 2`, `maxVerifyAttempts = 2`; no `IgnoreVerificationResult` pass-through configured). On MAC failure (`param_1 != 0`), `SecOC_HandleVerifyResult` (`FUN_0917e61c`, called by `FUN_0917e79c`) drops the PDU before `PduR_SecOCRxIndication` (`FUN_0917e466`), so `Com` and SWC timeout monitors behave **identically to the frame being absent**, plus `FUN_092036b8` logs 7 non-FiM SecOC DEMs (`0x26C`–`0x272`) after 3 consecutive failures.
   - **Exhaustive MAC-failure DEM & Rx-timeout DEM → FiM trace `[C]`**:
     - SecOC MAC-failure DEMs (`0x26C`–`0x272`): **0** appear in the FiM table (`0x0907BD88`–`0x0907C591`, 343 entries / 81 FIDs / 523 rules), and their 7 RAM bytes (`0x40079B43`–`0x40079B49`) have **0 readers** `[C]`.
     - `Com` Deadline Monitoring (`dm_idx` `155, 157, 158, 159, 175` for `0x0C24D087..FF`, `0x03A`, `0x127`, `0x12B80310`, `0x121`): `FUN_08ffeea4` writes timeout defaults and invokes the 890-entry `Com` callback table (`0x090192E4..0x0901A0CC`), which has **0 1-hop and 0 2-hop calls** to `Dem_SetEventStatus` `[C]`.
     - SWC Rx-timeout DEMs for `SecOC[0]` (`0x147`: `0x011B/0x0119/0x011A`) and `SecOC[4]` (`0x128/0x16C`: `0x0155/0x0153/0x0154`) are **not in FiM** `[C]`.
     - SWC Rx-timeout DEMs for **`SecOC[3]` (`0x12B80110` → `DemEv 0x0147`, `UNK_09500040 = 1`)** and **`SecOC[8]` (`0x035` → `DemEv 0x0125`, `UNK_0950008d = 1`)** **ARE in FiM**, inhibiting **FIDs `36, 38, 40, 42, 54, 67`** across all 8 SWFK calibration sets (`a063..a06a`) `[C]`. Tracing every output of all 6 FIDs confirms they **do not block** OBC AC charging or LV DC-DC `[C]`:
       - `FID 36/38/40/42/67` (`FUN_093b1240`): `uRam40080308` and `uRam40080983` have **0 external readers**; secondary DEMs `0x1BB/1BC/1BE/1BF/1C6` are **not in FiM**; `cRam400801fb`/`cRam400801fe` are only referenced by XCP/measurement table `0x09163B94`; RTE ports `0x400B36F2/F4/FA` have 0 `Rte_Read` callers and only feed a diagnostic counter (`0x093B7050`, `uRam40085ce9`) + RTE shadow table `0x090B5390..B8` (`[I]` diagnostic/TX copy).
       - `FID 54` (`FUN_0930c854`, debounce `300` ticks): `bRam400b0a04` → `bRam4007faca` → `FUN_0930e472` only calls `Dem_SetEventStatus(0x256)` (**not in FiM**); `cRam400b09f5` → `cRam4007fae9` → `FUN_0930ba74` → `uRam40081b26` has **0 control-logic readers** in OBC (`FUN_093AB044`/`FUN_09363752`) or LV DC-DC (`FUN_0938B0B8`).
     - **LV DC-DC (`0x0938B0B8`, `0x09395000..0x093A3000`)**: **0 calls** to `FiM_GetFunctionPermission`, **0 reads** of any FiM-driven flag, and **0 SecOC enable/setpoint inputs** `[C]`.
   - **What data is in the 9 SecOC messages (and is the AC charge power setpoint in them)? — NO `[C]`**: None of the 9 SecOC Rx messages carry the AC charge power setpoint, AC current limit, HV DC target voltage/current, charger start command, or LV DC-DC enable/setpoint. `SecOC[0]` (`0x147`) carries 3 power signals (`16 W/LSB` + 2× `1 W/LSB`) with **0 Core 1 readers**; `SecOC[1]/[2]` (`0x127`/`0x12B80310`) carry Global TimeSync; `SecOC[3]` (`0x12B80110`) carries vehicle/diag telemetry; `SecOC[4]` (`0x128`/`0x16C`) carries `V_VEH` speed; `SecOC[5]` (`0x121`) carries Freshness status; `SecOC[6]/[7]` (`0x0C24D087..FF`/`0x03A`) carry Core 0 diag event queues; `SecOC[8]` (`0x035`) carries ambient temp (`-20 °C` fallback). All actual OBC & LV DC-DC control frames (`0x2E2`, `0x128` plain sub-PDU `off=32`, `0x091`/`0x0AA`/`0x13A`/`0x146`, and `0x3EB` on `w4=2`) are **PLAIN (non-SecOC)** E2E P01/P05 frames `[C]`.
   - **Vehicle speed (`0x128`/`0x16C`, `V_VEH`) dual-fallback behaviour resolved `[C]`**: Core 0 (`FUN_09212b68`) writes both `350.0 km/h` (`fRam400e0e5c`) and invalid quality `0x0F` (`bRam400e0e60`). Consumer `FUN_094201A8` checks quality `0x0F` and substitutes `0.0 km/h`; LV DC-DC consumer `FUN_0939CABC` ignores the quality byte and uses `350.0 km/h` (`22,400`), selecting driving/active state (`> 7.00 km/h`) and skipping only the standstill-only sub-branch (`<= 1.00 km/h`).
3. **Two Manufacturers (Panasonic `5A5CA28` vs Delta Energy Systems) `[O]`/`[C]`/`[X]`**:  
   - BMW I020 PSdZData contains **two distinct CCU variants** `[C]`: **`CCU_01_EV`** (`swfl_0000cdec..cdef`, flash `0x01000000`, PowerPC VLE, string `"CCU-01"`) and **`CCU_02_EV`** (`btld_0000a16c`, `swfl_0000a060..a062`, `swfk_0000a063..a06a`, ST SPC58 `0x08FE0000`, contains `"Delta Energy Systems"` QCA7000 PIB strings).
   - Damien's physical unit `5A5CA28` (`CCU110G-02`) is manufactured by **Panasonic** `[O]`. Neither `cdec` nor `a060` contains the string `"Panasonic"` or `"5A5CA28"`. Notably, `swfk_0000a068` (11 kW) matches Damien's label ratings closely (`15.5 V`, `±247 A` vs `254 A Max`, `200–470 V`). **First bench step `[X]`**: read UDS SVK/SWFL IDs on `0x6F1 -> 0x63A` to confirm which SWFL Damien's unit actually runs.

4. **Power Output (Label `[O]` vs Matched Firmware `[C]`)**:
   - **AC Charger (HV DC Output)**: Label `200–470 V, 42 A Max` (~19.7 kW at 470 V) `[O]`. Matched firmware `a063` (22 kW) vs `a068` (11 kW) `[C]`: HV DC `200.0–470.0 V`, AC max current `32.0 A/ph` (`a063`, 22 kW 3-ph / `7,400 W` 1-ph) vs `16.0 A/ph` (`a068`, 11 kW 3-ph), OBC stage power `11,000 W` (`a063`) vs `5,500 W` (`a068`).
   - **LV DC-DC Output**: Label `15.5 V, 254 A Max` (~3.94 kW peak) `[O]`. Matched firmware `[C]`: voltage `11.00–15.50 V` (`14.50 V` fallback, `13.80 V` float default), available power (`FUN_093EC942`, 20 W/LSB) **`2,800 W` max / `2,500 W` fallback** (`a063`) vs **`2,400 W` max / `2,100 W` fallback** (`a068`), secondary power limits `3,250 / 2,710 W` (`a063`) vs `2,620 / 2,174 W` (`a068`), current limits (`FUN_0945E646`) **`+430 / -380 A`** (`a063`) vs **`+247 / -247 A`** (`a068`).

---

3. **Pass 10 — Bench bring-up (Damien: anything to make it run on the bench) [C]**:
   - **11 kW unit would max out at?** with fd44=866: **full rated 11 kW / 16 A** — fd44 is thermal status only, not an OBC kW/A cap (FUN_09363752 has 0 refs) [C]. Same for 22 kW / 32 A (a063).
   - **LV DC-DC needs 2 CAN buses [C]**: AE_CAN_FD (Ctrl 3) for wake/NM/UDS **plus** secondary Classic (Ctrl 4 [I]) for **0x3EB** (E2E P01 DataID 0x0E7A, 14.50 V, EnableMode 1..3). 0x3EB is **not** on AE.
   - **OBC**: AE-FD plain 0x128@off32 + 0x2E2 + 0x091/0x0AA/0x13A/0x146; CP State C + PP 16/32 A resistor; HVIL [H]/[X].
   - **Checklist**: see CCU02_BENCH_CAN_SPEC.md Pass 10.

## Files in This Package
| File | Contents |
|---|---|
| `README.md` | This overview and executive summary |
| `CCU02_BENCH_CAN_SPEC.md` | CAN-FD hardware timing (all 5 M_CAN controllers), UDS/NM bench wake, complete 9-PDU SecOC code trace, E2E profiles (75 configs), and control-path enable architecture |
| `CCU02_LIMITS_AND_SENSORS.md` | Byte-exact matched calibration (`swfk_0000a063` 22 kW vs `swfk_0000a068` 11 kW) power/voltage/current/CP/PP/thermal limits with exact code-reader addresses |
| `CCU02_AUDIT_PASSES.md` | Complete 9-pass audit log documenting every verification, discrepancy catch, and correction |
| `bmw_ix_ccu02.dbc` | Firmware-backed CAN-FD DBC (**91 messages, 404 signals**), `cantools --strict` validated |
