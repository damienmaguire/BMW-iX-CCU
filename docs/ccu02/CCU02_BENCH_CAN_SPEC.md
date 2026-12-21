# BMW iX CCU_02_EV — Bench CAN-FD Specification (`AE_CAN_FD`)

All addresses and tables below are confirmed `[C]` in `swfl_0000a060.bin.079_210_061` (ST SPC58 Chorus, 32-bit Big-Endian PowerPC VLE, base `0x08FE0000`).

---

## 1. CAN-FD Hardware Verification (All 5 Bosch M_CAN Controllers) `[C]`

Decompilation of `Can_InitController` (`FUN_094b74be`) and inspection of the controller configuration table at `0x08FFC668` (stride `0x1C`), timing tables (`0x08FFC5F8` `NBTP`, `0x08FFC6F4` `DBTP`, `0x08FFCFFA` `TDCR`), and element-size tables (`0x08FFCFE0` `RXESC`/`TXESC`) confirm:

- `FUN_094b74be` sets `CCCR.INIT=1`, `CCCR.CCE=1`, then writes `DBTP` (`+0x0C`), `TDCR` (`+0x48`), `NBTP` (`+0x1C`), `RXESC` (`+0xBC`), and `TXESC` (`+0xC8`).
- Vehicle bench communication uses **Controller 3 (`0xFBEF0000`, `AE_CAN_FD`, ODX bus `CCU2_3A_AE_CAN_FD`)**: **CAN-FD + BRS is REQUIRED** (104 of 107 Tx PDUs set the CAN-FD bit `0x40000000`; 33 Tx PDUs exceed 8 bytes, up to 64 bytes).

| Ctrl | M_CAN Base | Protocol `[C]` | Nominal / Data Timing (40 MHz clk) | RXESC (F0 / F1 / RB) | TXESC | Tx PDUs (FD / >8B) |
|---|---|---|---|---|---|---|
| **0** | `0xF7EE8000` | **CAN-FD + BRS** | 500 kbps (`0x1C003F0E`) / 2.000 Mbps (`0x00800A77`, `TDCR=0x0C00`) | 64 B / 8 B / 8 B | 64 B | 5 (3 FD / 4 >8B) |
| **1** | `0xF7EEC000` | Classic CAN | `DBTP=0`, `TDCR=0` | 8 B / 64 B / 8 B | 12 B | 23 (0 FD / 0 >8B) |
| **2** | `0xFBEEC000` | Classic CAN | `DBTP=0`, `TDCR=0` | 8 B / 8 B / 8 B | 8 B | 41 (0 FD / 0 >8B) |
| **3** | `0xFBEF0000` | **CAN-FD + BRS (`AE_CAN_FD`)** | **500 kbps (81.25% SP) / 2.000 Mbps (60.0% SP, TDC=1)** | **64 B / 64 B / 64 B** | **64 B** | **107 (104 FD / 33 >8B)** |
| **4** | `0xFBEE8000` | Classic CAN | `DBTP=0`, `TDCR=0` | 32 B / 8 B / 8 B | 8 B | 12 (0 FD / 0 >8B) |

**Bench interface requirement `[C]`**: Use a CAN-FD capable adapter (e.g., Peak PCAN-USB FD, SavvyCAN-compatible CAN-FD adapter, SocketCAN `can0` with `bitrate 500000 sample-point 0.8125 dbitrate 2000000 dsample-point 0.60 fd on`) and 120 Ω bus termination `[X]`.

---

## 2. Step 1 Bench Contact: Diagnostics & Network Management `[C]`

### UDS / OBD / XCP Channels
| Channel | Rx CAN ID (Host -> CCU) | Tx CAN ID (CCU -> Host) | DLC | Addressing |
|---|---|---|---|---|
| **UDS (ISO-TP Extended)** | `0x6F1` (accepts `0x6F0..0x6FD`) | `0x63A` | 64 B CAN-FD | Byte 0 = `0x3A` (request), `0xF1` (response) |
| **OBD** | `0x7B0` | `0x7B1` | 64 B CAN-FD | Standard OBD-II / WWH-OBD |
| **XCP** | `0x790` | `0x78F` | 8 B CAN-FD | Production-locked |

### Network Management (CanNm)
- **Wake / Keep-Alive Rx**: Send **`0x510`** (8 B CAN-FD, `CanNm_RxIndication @ 0x08FF8AA4`, filter mask `0x400007FF`) every **200 ms**.
- **CCU NM Tx**: Expect **`0x53A`** (8 B, `CanNm_TxConfirmation @ 0x08FF8AF4`) and **`0x5BA`** (8 B, alive/network status `0x580 + 0x3A`) upon wakeup.
- **First UDS verification `[X]`**: Read SVK / active SWFL IDs (`22 F1 01`, `22 F1 8A`, `22 F1 95`) and active DTCs (`19 02 FF`) on `0x6F1 -> 0x63A` to confirm whether Damien's Panasonic `5A5CA28` unit runs `swfl_0000a060` (`CCU_02_EV`) or a `CCU_01_EV` / Panasonic SWFL.

---

## 3. SecOC (Message Authentication) Bench-Impact Assessment — DOES NOT BLOCK AC CHARGING OR LV DC-DC `[C]`

### Final Code-Verified Verdict
- **(A) AC Charging (OBC) — DOES NOT BLOCK `[C]`**: Missing SecOC frames (or frames with wrong MACs) do not inhibit the OBC AC-charger state machine (`FUN_093AB044`) or AC current controller (`FUN_09363752`). Missing `0x035` substitutes a non-zero cold-temperature derating fallback (`-20.0 °C` / `70`). Although missing `0x12B80110` (`DemEv 0x0147`) and `0x035` (`DemEv 0x0125`) inhibit FiM FIDs `36, 38, 40, 42, 54, 67`, tracing every endpoint of all 6 FIDs proves they feed only non-FiM secondary DEMs (`0x1BB..0x1C6`, `0x256`), XCP/measurement buffers, and status counters (`[C]`; RTE shadow copy `0x090B5390..B8` inferred diagnostic/TX `[I]`, recommend live `19 02 FF` check on bench `[X]`).
- **(B) LV DC-DC Output — DOES NOT BLOCK `[C]`**: LV DC-DC code (`0x0938B0B8`, `0x0938CE20`, `0x09395000..0x093A3000`) makes **0 calls** to `FiM_GetFunctionPermission`, reads **0** FiM-driven flags, and takes **0** enable/setpoint inputs from any of the 9 SecOC Rx PDUs.
- **(C) Wrong MAC on the Bus — EQUIVALENT TO MISSING FRAME `[C]`**: All 9 SecOC Rx PDUs (`0x0917F0B2..`, stride `0x36`) use normal verify-and-drop mode (`0x02`, `e6 = 2`, `maxVerifyAttempts = 2`; no `IgnoreVerificationResult` pass-through configured). On MAC failure (`param_1 != 0`), `SecOC_HandleVerifyResult` (`FUN_0917e61c`, called by `FUN_0917e79c`) drops the PDU before `PduR_SecOCRxIndication` (`FUN_0917e466`), so `Com` and SWC Rx-timeout monitors hit the exact same timeout paths as when the frame is absent, plus logging the 7 non-FiM SecOC DEMs (`0x26C`–`0x272`) after 3 consecutive bad MACs.

### Plain-Language Explanation
SecOC (Secure Onboard Communication) appends a short cryptographic "tamper seal" (MAC) and freshness counter to 9 selected CAN messages so the CCU rejects spoofed frames. On a standalone bench without paired car modules, those 9 frames are either absent or—if sent with an invalid MAC—dropped inside `SecOC` before reaching `Com`.

### Individual Trace of All 9 Authoritative SecOC-Authenticated Rx CAN IDs `[C]`
*(Verified directly from `/workspace/ian_ix_ccu/scripts/com_rx_map.json` and `Com` ROM routing tables `0x09006180`/`0x0901A0D0`/`0x0901C26C`.)*

| SecOC Slot | ComRx PDU | Rx CAN ID(s) | Routing / Container | Data Consumer Trace `[C]` | Timeout / E2E DEM → FiM Endpoint `[C]` | Blocks Bench? |
|---|---|---|---|---|---|---|
| `SecOC[0]` | `237` (SG 58) | **`0x147`** (11-bit) | Cont `off=0,len=16` + `off=16,len=8` | E2E `0x090C9D24` → `FUN_09215c9c` → 3 power signals → IPC `0x400DDA40/DE074/DE07C` → **0 Core 1 readers** | `dm_en=0`; SWC DEMs `0x011B/0x0119/0x011A` — **none in FiM** | **No `[C]`** |
| `SecOC[1]` | `249` (SG 63) | **`0x127`** (11-bit) | Cont `off=7,len=8` + `off=15,len=8` (23 B) | `FUN_09261992` (Global TimeSync `SYNC`/`FUP` half 1) → `0x400AA528..54` → Core 0 TimeSync only (**0 Core 1 readers**) | `dm_en=1` (`dm_idx=158`); `Com` DM (`FUN_08ffeea4` + all 890 callbacks) has **0 1-hop/2-hop DEM calls** | **No `[C]`** |
| `SecOC[2]` | `250` (SG 64) | **`0x12B80310`** (29-bit) | Cont `off=0,len=8` + `off=8,len=8` (16 B) | `FUN_09261912` (Global TimeSync `SYNC`/`FUP` half 2) → `0x400AA528..54` → Core 0 TimeSync only (**0 Core 1 readers**) | `dm_en=1` (`dm_idx=159`); `Com` DM has **0 1-hop/2-hop DEM calls** | **No `[C]`** |
| `SecOC[3]` | `269` (SG 76) | **`0x12B80110`** (29-bit) | Cont `off=0,len=8` + `off=8,len=8` (16 B) | `FUN_09213688` → `0x400D8E6F` → IPC `0x8A9` (`FUN_0924b148`) → `0x400E14C1` (`FUN_09254470`) → `0x09493D48`/`0x09483234` (status copy, not OBC/DC-DC enable) | `dm_en=0`; Timeout **`DemEv 0x0147` IN FiM** (`UNK_09500040=1`) → FIDs `36, 38, 54, 67`: `uRam40080308`/`983` (0 ext readers), `cRam400801fb`/`fe` (XCP `0x09163B94` only), `0x400B36F4` (counter `0x093B7050`), `FID 54` (`FUN_0930c854` → `Dem 0x256` [not in FiM] & `uRam40081b26` [0 control readers]) | **No `[C]`** |
| `SecOC[4]` | `284` (SG 84) | **`0x128`** / **`0x16C`** (11-bit) | `0x128` Cont `off=0,len=16`; `0x16C` Direct | BMW `V_VEH` (`0..350 km/h`). Core 1 `FUN_094201A8` (uses `0.0 km/h` on quality `0x0F`) & LV DC-DC `FUN_0939CABC/897E/F27C/A03F8` (uses `350.0 km/h`, driving/active) | `dm_en=0`; SWC DEMs `0x0155/0x0153/0x0154` — **none in FiM** | **No `[C]`** |
| `SecOC[5]` | `273` (SG 78) | **`0x121`** (11-bit) | Cont `off=16,len=5` + `off=21,len=8` | `FUN_0926247E` → `FUN_0926261E` & `0x092E17E2` (TimeSync/Freshness) → `DemEv 0x1F6`/`0x1F3` (**not in FiM**) | `dm_en=1` (`dm_idx=175`); `Com` DM has **0 1-hop/2-hop DEM calls** | **No `[C]`** |
| `SecOC[6]` | `246` | **`0x0C24D087`..`FF`** (17× 29-bit) | Cont `off=0,len=8` + `off=8,len=8` (16 B) | `FUN_090a78c0` → Queue 6 → Core 0 `0x0926B7E8`/`0x0928C0CC`/`0x0928CFD4` (`DemEv 0x1F5` not in FiM, **0 Core 1 XREFs**) | `dm_en=1` (`dm_idx=155`); `Com` DM has **0 1-hop/2-hop DEM calls** | **No `[C]`** |
| `SecOC[7]` | `248` (SG 62) | **`0x03A`** (11-bit) | Direct (8 B) | `FUN_090aa1f0` → Queue 7 → same Core 0 consumers (`DemEv 0x1F5` not in FiM, **0 Core 1 XREFs**) | `dm_en=1` (`dm_idx=157`); `Com` DM has **0 1-hop/2-hop DEM calls** | **No `[C]`** |
| `SecOC[8]` | `241` | **`0x035`** (11-bit) | Cont `off=0,len=8` + `off=8,len=7` (15 B) | `FUN_0923338a`/`3430` → `0x400E09D0` → OBC `FUN_093115F0/3324/5E6C/8D18` (cold-temp fallback `-20.0 °C` / `70`, non-zero) | `dm_en=0`; Timeout **`DemEv 0x0125` IN FiM** (`UNK_0950008d=1`) → FIDs `36, 38, 40, 42` (`FUN_093b1240`): `uRam40080308`/`983` (0 ext readers), non-FiM secondary DEMs `0x1BB..0x1C6`, XCP `0x09163B94`, counter `0x093B7050` | **No `[C]`** |

### Resolution of the Vehicle-Speed (`V_VEH`, `0x128`/`0x16C`) Fallback Contradiction `[C]`
Both `350.0 km/h` and `0.0 km/h` occur in the firmware, in **two different Core 1 consumers** reading the same IPC struct:
1. **Core 0 producer (`FUN_09212b68`)**: On timeout/SNA, writes **two fields** into IPC `0x400E0E5C/60`: `fRam400e0e5c = 350.0f` (speed) **and** `bRam400e0e60 = 0x0F` (invalid quality byte).
2. **Core 1 Consumer A (`FUN_094201A8`)**: Reads `bRam400e0e60`, tests `(_UNK_09510c70 >> q) & 1 == 0` (`_UNK_09510c70 = 0x0002`), sees `0x0F` is invalid, and substitutes its own local fallback `fRam400e1acc = 0.0f` (`_UNK_09510ccc`) + sets `bRam400e1731 = true`.
3. **Core 1 Consumer B (LV DC-DC `FUN_0939CABC`)**: Copies `fRam40080f50` (speed float) and `bRam40080f55` (direction/status) and **never reads `bRam40080f54` (the quality byte)**, so `uRam4007ed74` literally receives `350.0 * 64 = 22,400`. Downstream (`FUN_0939F27C`, `FUN_0939897E`, `FUN_093A03F8`), `> 7.00 km/h` selects driving/active status (`uRam4007ec54 = 1`) and skips only the standstill-only sub-branch (`<= 1.00 km/h`).
## 4. E2E Protection Profiles `[C]`

All **75** AUTOSAR E2E configurations in `swfl_0000a060` were verified:
- **64 × E2E Profile 01 (P01)**: 8-bit CRC-8 SAE J1850 (poly `0x1D`, init `0xFF`, XORout `0xFF`, DataID low/high XORed per P01A), 4-bit alive counter, `MaxDeltaCounterInit = 13`, `MaxNoNewOrRepeatedData = 14`, `SyncCounterInit = 1`.
- **11 × E2E Profile 05 (P05)**: 16-bit CRC-16 CCITT-FALSE (poly `0x1021`, init `0xFFFF`), 8-bit alive counter, `MaxDeltaCounter = 2`.

---

## 5. Control Architecture & Bench Enable Path `[C]`/`[I]`/`[X]`

### Traced Firmware Signal Flow `[C]`
```
AE_CAN_FD Rx -> CanIf (0x08FF5514) -> PduR -> Com_RxIndication (0x09001C44)
  -> Rte_ComCbk_* (0x090A1000..0x090AAAE0) / E2E Rx Wrappers (0x090C6EF4..0x090CB654) / Rte_Read_* (0x090F0000..0x0910FFFF)
  -> CAN-RX Conditioning SWCs (0x0921xxxx..0x092Exxxx) -> 0x400E0400..0x400E1900
  -> Inter-Partition Copy Tasks (0x0948D5B6, 0x0948B028, 0x0948C8AA, 0x094982CC)
  -> Power-Stage Controllers:
       * LV DC-DC Regulator: FUN_0938CE20 -> FUN_0938B0B8 (reads 0x40080E14..0x40080EA0)
       * LV DC-DC Avail Power: FUN_093EC942 (20 W/LSB CAN output scaling: × 0.05)
       * LV DC-DC / Stage Current Limiter: FUN_0945E646
       * AC Charger (OBC) State Machine: FUN_093AB044 (reads mode cRam400719a5 ∈ {1,2,8}, state cRam4008177d ∈ {1..6,8,9})
       * AC Current Controller: FUN_09363752 (32 A / 16 A max)
       * IEC 61851-1 CP/PP Evaluator: FUN_092F8AF8
```

### LV DC-DC Control Variables Confirmed in Code `[C]`
- **Enable valid flag**: `0x400E165E` -> `0x40080E31` -> `uRam4007eab8` (written via inter-partition copy `FUN_0948b028`).
- **Enable bitmask**: `0x40080E56` -> `uRam4007eab6` (masked against calibration `_UNK_09508d80 = 0x001C` in `FUN_0938B0B8` line 74; any of bits 2–4 enables LV DC-DC when `cRam4007eab8 != 0`).
- **Voltage setpoint**: `0x4007180C` (`u16/64` V, clamped `11.00–15.50 V`, fallback `14.50 V`) and `0x4007EAC8` (`float32` V, clamped `12.80–15.50 V`, default `13.80 V`).
- **What still requires live capture / UDS correlation `[X]`**: Exact `AE_CAN_FD` Rx CAN ID + bit-value mapping upstream of `FUN_0948b028`/`FUN_0948c8aa`/`FUN_094982cc` for `0x40080E56` (enable mask) and `0x400E165E` (valid flag), exact Tx status frame scaling, and physical HVIL pinout.

---

## 5. Pass 9 — Exact Payloads of All 9 SecOC Rx Messages & What Is Lost on the Bench `[C]`

**Direct Answer to Damien's Question**: **NO — none of the 9 SecOC Rx messages carry the AC charge power setpoint, AC current limit, HV DC target voltage/current, charger start command, or LV DC-DC enable/voltage setpoint `[C]`.**

| SecOC Slot | CAN ID(s) | ComRx / SG | Com Signals (bitpos:bitlen) `[C]` | Real-World Vehicle Data `[C]` | Missing-Frame Fallback `[C]` | Practical Bench Loss |
|---|---|---|---|---|---|---|
| `SecOC[0]` | **`0x147`** | P237 / SG58 | `0:16, 16:8, 52:12, 64:6, 80:2, 84:2` (E2E P01 `DataID=0x00C6`) | 3 vehicle power signals (`FUN_09215bf8`): 1× 12-bit (`16 W/LSB`, `0..64,000 W`) + 2× 16-bit (`1 W/LSB`, `-32,000..+32,767 W`) → IPC `0x400DDA40/DE074/DE07C` with **0 Core 1 readers** | `64,000 W` / `32,767 W` + quality `0x0F` | **None `[C]`** (unused by CCU_02 power stages; NOT the AC charge power setpoint) |
| `SecOC[1]` | **`0x127`** | P249 / SG63 | `56:4, 60:4, 80:2, 82:14, 96:32` (23 B) | AUTOSAR Global TimeSync (`SYNC`/`FUP` half 1, 32-bit time + domain/status) → Core 0 `0x400AA528..54` (**0 Core 1 readers**) | Local free-running timer | Synced vehicle wall-clock timestamps for DTC freeze-frames only `[C]` |
| `SecOC[2]` | **`0x12B80310`** (29-bit) | P250 / SG64 | `0:8, 8:4, 12:4, 24:16, 32:16, 40:16, 48:4, 52:4` (16 B) | AUTOSAR Global TimeSync (`SYNC`/`FUP` half 2) → Core 0 `0x400AA528..54` (**0 Core 1 readers**) | Local free-running timer | Synced vehicle wall-clock timestamps for DTC freeze-frames only `[C]` |
| `SecOC[3]` | **`0x12B80110`** (29-bit) | P269 / SG76 | 9× 6-bit (`4:6..58:6`, E2E P01 `DataID=0x0BE4`) | Vehicle/diagnostic telemetry (`FUN_09213688`, `< 44,001`) → UDS DID (`0x092AEC24`/`0x092B02E4`) & Core 1 status copy (`0x400E14C1` → `0x09483234`) | `3000.0f` (`0x453B8000`) + quality `0x0F`; FiM FIDs `36,38,54,67` (diag/XCP only) | Diagnostic/fleet telemetry & non-blocking DTCs only `[C]` |
| `SecOC[4]` | **`0x128`** / **`0x16C`** | P284 / SG85 | `4:4, 8:4, 12:8, 20:4, 24:8, 48:4` (E2E P01 `DataID=0x00CF`) | BMW `V_VEH` vehicle speed (`0..350 km/h` @ `1/64 km/h/LSB`) + direction + quality | Core 0: `350.0 km/h` + quality `0x0F`. `FUN_094201A8` uses `0.0 km/h`; LV DC-DC `FUN_0939CABC` uses `350.0 km/h` (active/driving) | Standstill-only (`<= 1.00 km/h`) LV DC-DC sub-branch skipped; does NOT block output `[C]` |
| `SecOC[5]` | **`0x121`** | P273 / SG78 | `0:8, 24:2` (E2E P05 `DataID=0x0028`) | SecOC Freshness / TimeSync status (`FUN_0926247E`) | Non-FiM DEMs `0x1F6`/`0x1F3` | Freshness sync status only `[C]` |
| `SecOC[6]` | **`0x0C24D087..FF`** (17× 29-bit) | P246 | `72:8` (16 B) | Core 0 security/diagnostic event queue 6 (`0x0926B7E8`/`0x0928C0CC`, **0 Core 1 XREFs**) | Non-FiM `DemEv 0x1F5` | Security/diagnostic event logging only `[C]` |
| `SecOC[7]` | **`0x03A`** | P248 | `64:4, 68:4` (8 B) | Core 0 security/diagnostic event queue 7 (`0x0928CFD4`, **0 Core 1 XREFs**) | Non-FiM `DemEv 0x1F5` | Security/diagnostic event logging only `[C]` |
| `SecOC[8]` | **`0x035`** | P241 | `40:8, 48:8` (15 B) | 12-bit temperature / ambient physical value (`< 2001`) → OBC cold-temp derating (`FUN_093115F0`/`FUN_09318D18`) | Core 0: `160.0` + quality `0x0F`; OBC cold-temp fallback **`-20.0 °C` / `70`**; FiM FIDs `40,42,54` (diag/XCP only) | Cold-temp derating fallback (`-20 °C`) instead of live ambient temp; does NOT block charging `[C]` |

---

## 6. Pass 9 — Plain (Non-SecOC) Bench Enable & Setpoint Control CAN IDs `[C]`

All power-stage control frames identified below are **PLAIN CAN / CAN-FD (NO SecOC)**, protected only by standard AUTOSAR **E2E Profile 01** (8-bit CRC + 4-bit counter + 16-bit DataID) or **E2E Profile 05** (16-bit CRC + 8-bit counter + 16-bit DataID) `[C]`:

| Subsystem | CAN ID & Bus | SecOC? | E2E Profile & DataID `[C]` | Exact Bit Layout & Scaling `[C]` | Core 0 → Core 1 Consumer `[C]` |
|---|---|---|---|---|---|
| **OBC AC Current Limit** | **`0x128`** (`AE_CAN_FD`, `Cont(off=32, len=8)`, ComRx `208` / SG `43`) | **NO (PLAIN sub-PDU)** *(note: `off=0..15` is `SecOC[4]` `V_VEH`, `off=32..39` is PLAIN)* | **E2E Profile 01**, `DataID = 0x0630`, `len = 8 B` | Sub-PDU byte 7 (`sigId 0x51E`, container bit `312:8`): **`raw * 0.5 A`**, clamped **`16.0..32.0 A`**, `0xFF = SNA` | `FUN_0922384a` → `FUN_090de8fc` (`0x40070920`) |
| **OBC Limits / Mode / %** | **`0x2E2`** (`AE_CAN_FD`, Direct, ComRx `265` / SG `74`) | **NO (PLAIN CAN-FD)** | **E2E Profile 05**, `DataID = 0x0023`, `len = 16 B` | `b0:16` CRC16, `b16:8` Ctr, `b24:4` Mode (`0xD`=init, `0xE/F`=SNA), `b28:12` / `b40:12` / `b56:12` 3× limits (`raw * 2.5`, `0..10,000`, fallback `10,000`), `b72:6` % (`raw * 2%`, `0..100%`, fallback `100%`) | `FUN_0921718c` (`ComXf 0x09004BD4`) → IPC `0x0924A4BE`/`0x0924ECD6` |
| **OBC / HV 32-Byte E2E P05 Set** | **`0x091`** (P275), **`0x0AA`** (P278), **`0x13A`** (P277), **`0x146`** (P280) on `AE_CAN_FD` | **NO (PLAIN CAN-FD)** | **E2E Profile 05**, `DataIDs = 0x0027, 0x0028, 0x0019, 0x001A`, `32 B` each | Multi-signal 32-byte HV/OBC control & state frames (see DBC `BO_ 314`, `BO_ 326`) | `SWC 0x09213738` (`0x091`), `0x092146C0` (`0x0AA`), `0x09211A5E` (`0x13A`), `0x09213F80` (`0x146`) |
| **LV DC-DC Voltage Setpoint & Enable** | **`0x3EB`** (`CanIf w4=2` -> M_CAN **Ctrl 4** Classic `[I]`, NOT on AE) | **NO (PLAIN)** | **E2E Profile 01**, `DataID = 0x0E7A`, `len = 8 B` | `b0:8` CRC8, `b8:4` Ctr, `b16:2`/`b18:3`/`b21:3` flags, `b24:12` & `b36:12` 2× LV Vset (**`raw * 0.01 V`**, `< 2901`, fallback **`14.50 V`**), `b48:3` Enable/Mode (`0..3`, `7 = SNA`) | `FUN_09215510` (`ComXf 0x0900418C`) → IPC `0x0924BBB4`/`0x0924FECA`/`0x092513E8` → Core 1 `FUN_0938b0b8` (`cRam4007eab8 != 0 && (uRam4007eab6 & 0x001C) != 0`; `11.00–15.50 V`, fallback `14.50 V`) |

---

## 7. Pass 9b — Effect of Missing `SecOC[8]` (`0x035`) Ambient → `-20 °C` Fallback `[C]`

**Plain answer**: Missing `0x035` does **not** stop AC charging or LV DC-DC. It forces the OBC ambient-temperature derating path to the **cold** calibration curve (identical on all `a063..a06a`). That reduces the ambient-derating contribution to roughly **~55–75%** of a valid **+20 °C** reading (exact ratio depends on variant and operating point); it does **not** go to 0%. LV DC-DC is unaffected (0 references).

### Exact chain when `0x035` is missing `[C]`
1. Core 0 `FUN_0923338a`: Rx timeout / SNA (`raw >= 0x7D1`) → float `160.0` + quality `0x0F` (and `DemEv 0x0125` / FiM FIDs `36,38,40,42` — diag only).
2. Core 1 `FUN_093115F0`: quality invalid → `iRam4007fbb0 = UNK_0950172c = 70` and `uRam4007fb34 = 1` (all SWFK).
3. Core 1 `FUN_09318D18`: because `cRam4007fb34 != 0`, the derating lookup **ignores** `70` and uses **`UNK_09503162 = -200`** (all `a063..a06a`) as the temperature-axis input to `FUN_09426028`.
4. Weight axis `UNK_09503076` (0.1 °C units): e.g. `a063 = [-154, 202, 546]` (−15.4 / +20.2 / +54.6 °C), `a068 = [-167, 10, 532]`. Input **−200 (= −20.0 °C)** is below the cold breakpoint → weight triple **`[200,0,0]`** @ `0x0950417E` = **100% cold curve** (same on every SWFK).
5. Cold vs mid capability tables (11-point Y @ `0x095031DC` vs `0x095032CE`, X = 0..200): at max X, cold/mid = **693/1436 ≈ 48%** (`a063`) and **866/1171 ≈ 74%** (`a068`). Blended vs a valid +20 °C reading (`fbb0/10` axis input ≈ 2): ambient-derating contribution ≈ **~56–68%** (`a063`) / **~75%** (`a068`) of the +20 °C case — **never 0%**.
6. Output `uRam4007fd44` is consumed in thermal coordination `FUN_0930CC48` (thresholded status, `fd44/20` vs `UNK_095013F0=25`); it is **not** a direct write into the AC current controller `FUN_09363752` or LV DC-DC `FUN_0938B0B8`.
7. **`FUN_09315E6C`** still sees `fbb0=70` for other comparisons; **LV DC-DC code has 0 refs** to `0x4007FBB0` / `0x40081A98` / `0x4007FB34`.

### What SecOC is for (bench vs vehicle) `[C]` / plain language
SecOC’s job in the car is to reject **spoofed** copies of those 9 frames. On a standalone bench the frames are absent, so SecOC drops them the same way — and BMW did **not** hard-gate OBC start or LV DC-DC enable on those MACs. You still get a conservative ambient substitute (−20 °C cold curve) instead of a live cabin/outside temp.

## Pass 10 — Bench Bring-Up: Exact kW Cap, LV/OBC Recipes, Interlocks, Tx Status [C]/[I]/[H]/[U]/[X]

### 1. Exact kW Cap from -20 C Fallback (FUN_0930CC48 / uRam4007fd44) — Answer for Damien [C]

Question: So an 11 kW unit would max out at? when uRam4007fd44 = 866 (vs threshold 500).

Confirmed answer [C]: Neither the 11 kW (a068) nor the 22 kW (a063) unit is power/current-capped by fd44 = 866. Both remain at their firmware-rated OBC limits.

Evidence chain [C]:
1. FUN_09318D18 writes uRam4007fd44 from the cold/mid/hot capability blend (cold max 866 on a068, 693 on a063 at axis X=200).
2. Sole consumer outside the writer is FUN_0930CC48: uVar26 = fd44/20 (sat 255), compared to UNK_095013F0 = 25 (raw threshold 500). When fd44 > 500 and quals pass, it only sets a thermal status debounce flag — not an OBC setpoint.
3. FUN_09363752 (AC current/power limiter): 0 references to uRam4007fd44 [C].
4. Therefore 866 > 500 means cold-curve capability is above the status threshold (OK), not limit to 866 W. Units stay at rated a068 = 11 kW / 16 A and a063 = 22 kW / 32 A (ambient-derating contribution still on cold curve ~55-75% of +20 C — Pass 9b — which is not a hard kW ceiling from fd44).

| Variant | Rated OBC [C] | Cold fd44 max | vs thresh 500 | Cap from fd44? |
|---|---|---|---|---|
| a068 (11 kW) | 11 kW / 16 A | 866 | passes | None — full rated |
| a063 (22 kW) | 22 kW / 32 A | 693 | passes | None — full rated |

### 2. Complete LV DC-DC Bench-Run Recipe [C]/[I]/[H]

#### Bus map — 2 CAN buses required [C]
| Role | CanIf | Physical M_CAN | Protocol | Baud | Key Rx ID |
|---|---|---|---|---|---|
| Vehicle / NM / UDS / OBC | w4=1 (260 Rx) | Ctrl 3 0xFBEF0000 AE_CAN_FD [C] | CAN-FD+BRS | 500 kbps / 2.0 Mbps [C] | 0x510, 0x2E2, 0x128@off32, 0x091/0x0AA/0x13A/0x146 |
| LV DC-DC setpoint & enable | w4=2 (22 Rx) | Ctrl 4 0xFBEE8000 Classic [I] (ID-space w/ Ctrl4 TX 0x1F4..0x1FF / 0x7F8/0x7FB) | Classic CAN | 500 kbps [H] | 0x3EB only on w4=2 [C] |

Verdict [C]: Bench LV DC-DC needs 2 CAN buses — AE_CAN_FD plus secondary Classic carrying 0x3EB. AE alone cannot deliver 0x3EB. No AE Rx duplicates the 0x3EB enable/Vset path; AE companions writing 0x40080E56/0x400E165E/Vset remain [U]/[X] (not required if 0x3EB E2E is valid).

#### 0x3EB frame recipe [C]
- CAN ID 0x3EB, Classic, DLC 8, cycle [H] 10-20 ms.
- E2E Profile 01, DataID 0x0E7A:
  - Byte0 = CRC-8 SAE J1850 over DataID_H, DataID_L, Byte1..Byte7 (poly 0x1D, init 0xFF, xorout 0xFF, P01A)
  - Byte1[3:0] = alive counter 0..14 (skip 15)
- Signals (Intel bit numbering as DBC):
  - Vset0 @bit24 len12: 0.01 V/LSB, valid <2901; bench 1450 = 14.50 V
  - Vset1 @bit36 len12: same; bench 1450
  - EnableMode @bit48 len3: 1, 2, or 3 (NOT 0, NOT 7=SNA)
- Core1 enable gate [C] (FUN_0938B0B8): cRam4007eab8 != 0 AND (uRam4007eab6 & 0x001C) != 0. Voltage clamp 11.00-15.50 V (u16/64) / 12.80-15.50 V (float).
- SWC path [C]: 0x3EB -> FUN_09215510 -> IPC -> FUN_0948b028 (valid) / FUN_0948c8aa (float Vset) / FUN_094982cc (0x4007180C).

### 3. Complete AC Charger (OBC) Bench-Run Recipe [C]/[I]

All on AE_CAN_FD (Ctrl 3), plain (no SecOC on control fields below):

| Purpose | CAN ID | E2E | Key fields | Bench target |
|---|---|---|---|---|
| AC current limit | 0x128 sub-PDU off=32..39 | P01 DataID 0x0630 | byte7 raw*0.5 A, clamp 16..32 A | 32 (16.0 A) for 11 kW / 64 (32.0 A) for 22 kW |
| Mode / limits / % | 0x2E2 16 B FD | P05 DataID 0x0023 | Mode @b24:4 (avoid 0xD/0xE/0xF); limits @b28/40/56:12 *2.5; % @b72:6 *2% | active mode; limits 10000; % 100 |
| HV/OBC 32 B sets | 0x091 / 0x0AA / 0x13A / 0x146 | P05 DataIDs 0x0027 / 0x0028 / 0x0019 / 0x001A | SWCs FUN_09213738 / 0x092146C0 / 0x09211A5E / 0x09213F80 | Valid E2E + non-SNA enums |

OBC SM [C] (FUN_093AB044): mode cRam400719a5 in {1,2,8}; state cRam4008177d in {1..6,8,9}. Exact bit->mode/state table from 32 B frames remains [I]/[X] pending live correlation.

### 4. Hardware & Interlock Prerequisites [C]/[I]/[H]/[X]

#### CP / PP (FUN_092F8AF8) [C]
- PP resistance bands (cal 0x09500880..9C, a063=a068): 75-150 Ohm -> 63 A; 150-330 -> 32 A; 330-1000 -> 16 A; 1000-2700 -> 13; else 0.
- CP duty -> available A: 8-10% -> 6 A; 10-85% -> 0.6*duty; 96-97% -> 80 A; invalid -> 0. Drive IEC 61851-1 State C (~6 V, PWM 10-85%).
- LV DC-DC does NOT require CP/PP [C].

#### Other inhibits
| Input | LV DC-DC | OBC AC | Notes |
|---|---|---|---|
| KL15 / wake / NM 0x510 @ 200 ms | Needed [H] | Needed [H] | Without NM module may sleep |
| HVIL hardwired | [X] pinout | Expect open HVIL inhibits HV [H] | Confirm on 5A5CA28 |
| Crash CAN flag | Not in plain set above [C] | May sit in 32 B HV frames [I] | Keep crash enums OK |
| Coolant / internal temp | Derate only [C] | Derate via thermal tables [C] | Not hard-zero from fd44 |
| SecOC missing | Does not block [C] | Does not block [C] | -20 C ambient substitute only |

### 5. Key Tx Status CAN IDs on AE_CAN_FD (Ctrl 3) [C]/[I]/[X]

Ctrl3 transmits 103 PDUs (NM 0x53A, alive 0x5BA, UDS 0x63A). FUN_093EC942 packs LV avail power at 20 W/LSB [C]; exact Tx CAN ID [X] — correlate live on SavvyCAN while stepping enable/Vset. Candidate large TX: 0x085/0x08A/0x08D/0x0A5/0x0A6/0x125/0x19A/0x2FD/0x32B/0x4AA.

### Bench Bring-Up Checklist

#### A. LV DC-DC only
1. 12 V KL30 + KL15; coolant optional for short LV test [H].
2. Terminate two CAN buses (AE-FD + secondary Classic) with 120 Ohm.
3. AE-FD @ 500k/2M: send 0x510 every 200 ms; expect 0x53A/0x5BA.
4. Secondary Classic @ 500k [H]: send 0x3EB E2E P01 DataID 0x0E7A, Vset 14.50 V, EnableMode 1/2/3, 10-20 ms.
5. Confirm LV output ~14.5 V; watch Ctrl3 TX for power/status (20 W/LSB).
6. CP/PP not required for LV [C].

#### B. AC Charger (OBC)
1. Do A.1-A.3 (module awake on AE-FD).
2. Wire IEC 61851-1 CP State C + PP resistor in 16 A or 32 A band [C].
3. Close HVIL [H]/[X]; apply HV DC within CCU ratings.
4. Send AE-FD: 0x128@off32 current limit, 0x2E2 mode/limits/%, 0x091/0x0AA/0x13A/0x146 valid E2E P05.
5. Expect OBC mode in {1,2,8}, state in {1..6,8,9}; AC current per limit; ambient missing -> cold curve only (not hard off) [C].

