# BMW Electric A/C Compressor (EKK) — LIN Bus Protocol Specification

**Target Hardware:** BMW High-Voltage Electric A/C Compressor (`EKK` / `Elektrischer Klimakompressor`)  
**Platforms Covered:** BMW iX (`I20`/`I020`), i4 (`G26`/`S18A`), i5 (`G60`), i7 (`G70`), and `S18A`/`SP18`/`SP21` PHEV & BEV thermal platforms  
**Firmware Sources Analysed (Owned PSdZData SWFLs — 2-Pass Independent Verification):**
- **`IHKA5`** (`S18A` i4/G26, `IHKA_PR03_EV`): `swfl_0000a309` (1,859,424 B, Infineon Traveo II ARM Cortex-M Thumb-2 LE, load base `0x10048000`, Vector MICROSAR AUTOSAR)
- **`BCP`** (`I020` iX / `G070` i7, `BCP__01__EV`): `swfl_0000ab84` (15,954,576 B, Big-Endian Green Hills `GHS`, load base `0x70400200`)
- **`IHKA4`** (`S18A` earlier `IHKA__PR02_EV`): `swfl_000051c4` (31 segments, Big-Endian, LIN `0xB1` tables in segment `1F0000`)

**Evidence Labelling Convention:**
- **`[C]`** — Confirmed directly in firmware binary (exact ROM/RAM addresses cited).
- **`[I]`** — Inferred from firmware arithmetic, init/timeout values, or cross-module structure.
- **`[X]`** — External reference (LIN 2.x standard / BMW DTC database) corroborated against firmware.
- **`[U]`** — Undetermined from static ROM alone (requires brief live bench capture to lock exact physical unit/enum).

---

## 1. Executive Summary & Immobiliser Check

1. **Immobiliser / EWS / ISN / Crypto MAC:** **NONE `[C]`.** Neither EKK command frame (`TX 0x10`, `TX 0x2A`, `TX 0x12`, nor `TX 0x0F`) carries any VIN, ISN, EWS challenge-response, rolling counter, or cryptographic MAC. Verified directly in `IHKA5` `Com_TxSigInfo` (`0x10148AB0`) and TX dispatch (`0x1008D4B0..0x1008D5AA`). Both EKK variants are **fully bench-controllable standalone** over LIN 2.x.
2. **Two Distinct EKK LIN Slave Variants Confirmed `[C]`:** All three firmwares (`IHKA4`, `IHKA5`, and `BCP`) configure **two distinct EKK LIN 2.0/2.1 slave variants** on the HV thermal LIN channel (`IHKA5` Bus 1 = `LIN0_CH1` @ `0x40508100`; `BCP` `ACLIN3` @ `0x704A0782..0x704A0942`; `IHKA4` segment `1F0000` @ `+0x199E..+0x19EE`) with non-overlapping NADs and primary frame IDs:
   - **EKK Variant #1 (`NAD = 0x4A`, `SupplierID = 0x7FFF` wildcard, `Msg = 0x3100..0x3108`):**
     - **`TX 0x10`** (`PID 0x50`, DLC 2, 5 signals — primary speed & mode command), **`TX 0x2A`** (`PID 0x6A`, DLC 3, 1 signal — secondary command), **`TX 0x0F`** (`PID 0xCF`, DLC 2 — shared 4-bit query).
     - **`RX 0x1F`** (`PID 0x1F`, DLC 8, 10 signals — primary telemetry, `B5[7]` `Response_Error`, and 11-bit fault bitmask `B6..B7[2]`), **`RX 0x30`** (`PID 0xF0`, DLC 8, 11 signals — 4-bit header + 10× 6-bit packed extended status/ID), **`RX 0x15`** (`PID 0x55`, DLC 2, 3 signals — query response).
     - Mapped in `IHKA5` to **`DTC 0xE71480`** (*LIN timeout, 0x1F, AC-LIN4: sender electric A/C compressor* `[X]`), **`DTC 0x8011DF`** (*EKK current sensor phase 3 above valid range* `[X]`), and **`DTC 0x8011EA`** (*EKK HV-DC current sensor interruption* `[X]`) `[C]`.
   - **EKK Variant #2 (`NAD = 0x03`, `SupplierID = 0x0002`, `Msg = 0x2100..0x2107`):**
     - **`TX 0x12`** (`PID 0x92`, DLC 4, 4 signals — primary speed, power/current limit, HV shutdown & mode command), **`TX 0x0F`** (`PID 0xCF`, DLC 2 — shared 4-bit query).
     - **`RX 0x11`** (`PID 0x11`, DLC 4, 6 signals — primary telemetry & `B3[0]` `Response_Error`), **`RX 0x13`** (`PID 0xD3`, DLC 3, 12× 2-bit fault flags), **`RX 0x1C`** (`PID 0x9C`, DLC 8, 11 signals — identical 4-bit + 10× 6-bit layout to `RX 0x30`), **`RX 0x0D`** (`PID 0x0D`, DLC 2, 2 signals — query response).
     - Mapped in `IHKA5` to **`DTC 0xE71473`** (`RX 0x13 B0[3:2]`, EventId 647) and EventIds `307..311, 443..447` `[C]`.
3. **Critical HV Safe-State Shutdown Polarity `[C]`:** Verified in `IHKA5` (`0x1007730A..0x1007732A`) and normal TX dispatch (`0x1008D4C6`, `0x1008D554`):
   - On HV safe-state shutdown, the master sets **target speed `B0 = 0x00`** AND sets the 2-bit shutdown flag (**`TX 0x10 B1[1:0]`** for `NAD 0x4A`, **`TX 0x12 B2[1:0]`** for `NAD 0x03`) to **`0x01`**.
   - In normal operation, `TX 0x12 B2[1:0]` is **hardcoded `0x00`** (`0x1008D4C6: movs r0, #0`). Sending `0x00` permits normal operation; sending `0x01` forces immediate HV safe shutdown.

---

## 2. Physical Layer, Timing & Schedule Tables

| Parameter | Value | Evidence |
|---|---|---|
| **LIN Standard** | LIN 2.0 / 2.1 (`0xB1 AssignFrameId`) | `[C]` `IHKA5` `0x1015C424..0x1015C4E4`, `BCP` `0x704A0782..0x704A07FA` |
| **Baud Rate** | **19,200 bps** | `[C]` `IHKA5` `Lin_Config` @ `0x1015BCE8` (`LIN0_CH1` @ `0x40508100`) |
| **Break Length** | **13-bit** dominant break (`0x0C + 1`) | `[C]` `IHKA5` `Lin_Config` @ `0x1015BCF4` |
| **Checksum (Unconditional)** | **Enhanced** (includes PID) on all EKK frames | `[C]` `IHKA5` `LinIf_FrameList` @ `0x1015C85C` (`cs = 0x00`) |
| **Checksum (`0x3C` / `0x3D`)** | **Classic** (data bytes only) | `[C]` `IHKA5` `LinIf_FrameList` (`cs = 0x01`) |
| **`LinIf` Timebase Tick** | **10 ms** | `[C]` `IHKA5` `LinIf_ScheduleTable` @ `0x1015D558` |

### 2.1 `IHKA5` Bus 1 EKK Schedule Tables `[C]`

| Schedule | Cycle | Slots (Frame @ Slot Delay) | Purpose |
|---|---|---|---|
| **`Sched[36]`** | **30 ms** | `TX 0x10` @ 10 ms, `RX 0x1F` @ 10 ms, `RX 0x30` @ 10 ms | Dedicated **`NAD 0x4A`** normal operating cycle |
| **`Sched[37]`** | **40 ms** | `TX 0x10` @ 10 ms, `RX 0x1F` @ 10 ms, `RX 0x30` @ 10 ms, `TX 0x2A` @ 10 ms | Dedicated **`NAD 0x4A`** extended cycle (with `TX 0x2A`) |
| **`Sched[46]`** | **40 ms** | `TX 0x10` @ 10 ms, `RX 0x1F` @ 30 ms | Compact **`NAD 0x4A`** minimal cycle |
| **`Sched[44]`** | **40 ms** | `RX 0x11` @ 10 ms, `TX 0x12` @ 10 ms, `RX 0x13` @ 10 ms, `RX 0x1C` @ 10 ms | Dedicated **`NAD 0x03`** full operating cycle |
| **`Sched[54]`** | **30 ms** | `RX 0x11` @ 10 ms, `TX 0x12` @ 10 ms, `RX 0x1C` @ 10 ms | Dedicated **`NAD 0x03`** compact cycle (no `RX 0x13`) |
| **`Sched[41]`** | **30 ms** | `RX 0x15` @ 10 ms, `RX 0x0D` @ 10 ms, `TX 0x0F` @ 10 ms | Shared query/status cycle (`NAD 0x4A` + `NAD 0x03`) |
| **`Sched[50]`** | **20 ms** | `TX 0x26` @ 10 ms, `TX 0x36` @ 0 ms, `TX 0x10` @ 10 ms, `TX 0x12` @ 0 ms | HV safe-state shutdown broadcast (both heaters + both EKKs) |
| **`Sched[40]`** | **140 ms** | Combined HV bus cycle (`0x25, 0x26, 0x12, 0x36, 0x11, 0x13, 0x37, 0x38, 0x30, 0x1C, 0x2E, 0x2F, 0x2D, 0x2C`) | Full vehicle HV thermal bus schedule |
| **`Sched[51/52]`** | **190 ms** | `0x3C` `0xB1 AssignFrameId` startup sequence (10 ms/slot) | Startup PID assignment for `NAD 0x4A`, `NAD 0x7A`, `NAD 0x03`, etc. |

---

## 3. Cross-Firmware Comparison (`IHKA4` vs `IHKA5` vs `BCP`) `[C]`

| Variant | Message ID | Frame ID | PID | Dir / DLC (`IHKA5`) | `IHKA4` | `IHKA5` | `BCP` (`ACLIN3`) |
|---|---|---|---|---|---|---|---|
| **`NAD 0x4A`** (`Sup 0x7FFF`) | `0x3100` | `0x1F` | `0x1F` | RX / 8 B | Yes | Yes | Yes |
| **`NAD 0x4A`** | `0x3101` | `0x10` | `0x50` | TX / 2 B | Yes | Yes | Yes |
| **`NAD 0x4A`** | `0x3102` | `0x30` | `0xF0` | RX / 8 B | Yes | Yes | Yes |
| **`NAD 0x4A`** | `0x3104` | `0x2A` | `0x6A` | TX / 3 B | — | FrameList | Yes |
| **`NAD 0x4A`** | `0x3105` | `0x0F` | `0xCF` | TX / 2 B | — | FrameList | Yes |
| **`NAD 0x4A`** | `0x3106` | `0x15` | `0x55` | RX / 2 B | — | FrameList | Yes |
| **`NAD 0x4A`** | `0x3107` | `0x16` | `0xD6` | *(BCP only)* | — | — | Yes `[C]` |
| **`NAD 0x4A`** | `0x3108` | `0x1D` | `0xDD` | *(BCP only)* | — | — | Yes `[C]` |
| **`NAD 0x03`** (`Sup 0x0002`) | `0x2100` | `0x13` | `0xD3` | RX / 3 B | Yes | Yes | Yes |
| **`NAD 0x03`** | `0x2101` | `0x11` | `0x11` | RX / 4 B | Yes | Yes | Yes |
| **`NAD 0x03`** | `0x2102` | `0x12` | `0x92` | TX / 4 B | Yes | Yes | Yes |
| **`NAD 0x03`** | `0x2103` | `0x1C` | `0x9C` | RX / 8 B | Yes | Yes | Yes |
| **`NAD 0x03`** | `0x2104` | `0x0F` | `0xCF` | TX / 2 B | — | FrameList | Yes |
| **`NAD 0x03`** | `0x2105` | `0x0D` | `0x0D` | RX / 2 B | — | Yes | Yes |
| **`NAD 0x03`** | `0x2106` | `0x17` | `0x97` | *(BCP only)* | — | — | Yes `[C]` |
| **`NAD 0x03`** | `0x2107` | `0x19` | `0x99` | *(BCP only)* | — | — | Yes `[C]` |

*Note on `BCP` extra frames (`0x16/0x1D` on `NAD 0x4A`, `0x17/0x19` on `NAD 0x03`):* Present in `BCP` `ACLIN3` (`0x704A07B2..0x704A07FA`) for SP21 iX/i7 extended diagnostics/telemetry, but **not required** for core bench operation — `IHKA4` and `IHKA5` run both EKK variants using only the core frames above `[C]`.

---

## 4. EKK Variant #1 (`NAD = 0x4A`) — Complete Frame Layouts

### 4.1 `TX 0x10` (PID `0x50`, DLC = 2, Master → EKK `NAD 0x4A`)

- **ROM Init Bytes (`Com_TxPduInit` @ `0x101482E8 + 0xAD`):** `FF FF` `[C]`
- **Normal TX Dispatch (`0x1008D538..0x1008D576`) & HV Safe-State (`0x10077322..0x1007732A`):** `[C]`

| Byte | Bits | Len | `IHKA5` `txSig` | RTE RAM | Init / SNA | Behaviour & Meaning | Tag |
|---|---|---|---|---|---|---|---|
| **B0** | `[7:0]` | 8 b | `0x0F4` | `0x0800E2A7` | `0xFF` | **Target Compressor Speed Setpoint** (`0x00` = OFF / 0 rpm; zeroed on HV shutdown @ `0x10077324`; paired directly with `RX 0x1F B0` actual speed in UDS DID @ `0x100AC7F6`). Typical BMW EKK scaling: `50 rpm/LSB` (0..12,700 rpm) or `100 rpm/LSB` — confirm on bench. | `[C]` bit/role, `[U]` exact rpm/LSB |
| **B1** | `[1:0]` | 2 b | `0x0F5` | `0x0800E2A6` | `3` | **HV Safe-State Shutdown / Release Flag** (`0` = Normal / Run Permitted; **`1` = HV Safe-State Immediate Shutdown** @ `0x10077328`; `3` = SNA). | `[C]` bit & shutdown polarity |
| **B1** | `[3:2]` | 2 b | `0x104` | `0x0800E2A9` | `3` | **Operating / Acoustic / Derating Mode** (supports UDS `0x2F` override @ `0x1008D558`; send `0` for normal bench operation). | `[C]` bit, `[U]` enum |
| **B1** | `[5:4]` | 2 b | `0x008` | `0x0800E2A5` | `3` | **Compressor Control / Enable Sub-Mode** (exposed in UDS DID @ `0x100AC81C`; send `0` for normal bench operation). | `[C]` bit, `[U]` enum |
| **B1** | `[7:6]` | 2 b | `0x079` | *(hardcoded)* | `3` | **Reserved — Hardcoded `0`** in normal TX dispatch (`0x1008D574: movs r0, #0`). | `[C]` |

---

### 4.2 `TX 0x2A` (PID `0x6A`, DLC = 3, Master → EKK `NAD 0x4A`)

- **ROM Init Bytes (`0x101482E8 + 0xAA`):** `FF FF FF` `[C]`
- **TX Dispatch (`0x1008D57A..0x1008D59C`):** Reads `0x0800DD42`; if `< 0x80`, transmits `(val & 0x7F) << 1` (even values `0..254`); else sends `0xFF` if `[0x0800E0A4] == 2` or `0x00` otherwise `[C]`.

| Byte | Bits | Len | `IHKA5` `txSig` | RTE RAM | Init / SNA | Behaviour & Meaning | Tag |
|---|---|---|---|---|---|---|---|
| **B0** | `[7:0]` | 8 b | `0x019` | `0x0800DD42` | `0xFF` | **Secondary Parameter** (ambient/coolant temp or power/current limit forwarded from CAN RX sig `0x0D` @ `0x100DDBF4`; optional — `Sched[36]` and `Sched[46]` omit `TX 0x2A` entirely). | `[C]` bit/math, `[I]` optional |
| **B1..B2** | `[7:0]` | 16 b | *(none)* | — | `FF FF` | Unused — fill with `0xFF`. | `[C]` |

---

### 4.3 `RX 0x1F` (PID `0x1F`, DLC = 8, EKK `NAD 0x4A` → Master)

- **Bitmask Coverage:** `B0..B7 = 0xFF` (100% of all 64 bits mapped, zero overlaps) `[C]`.
- **Timeout DTC:** `DTC 0xE71480` (*Message OBD, LIN timeout, 0x1F, AC-LIN4: sender electric A/C compressor*) `[C]/[X]`.

| Byte | Bits | Len | `IHKA5` `rxSig` | RTE RAM | Firmware Notes & Confirmed BMW DTC Mapping | Tag |
|---|---|---|---|---|---|---|
| **B0** | `[7:0]` | 8 b | `0x03B` | `0x0800DF16` | **Actual Compressor Speed** (paired directly with `TX 0x10 B0` target speed in UDS DID @ `0x100AC7F8` and closed-loop check @ `0x1007EE38`). Same rpm/LSB scaling as `TX 0x10 B0`. | `[C]` bit/role, `[U]` rpm/LSB |
| **B1** | `[7:0]` | 8 b | `0x05C` | `0x0800DF1B` | **8-bit Telemetry #1** (HV current / inverter power / torque; normalized @ `0x100E8B2C`, UDS DID @ `0x100AA30C`). | `[C]` bit, `[U]` unit |
| **B2** | `[7:0]` | 8 b | `0x058` | `0x0800DF17` | **8-bit Telemetry #2** (HV DC bus voltage; normalized @ `0x100E8AF8`, UDS DID @ `0x100AA312`). | `[C]` bit, `[U]` unit |
| **B3** | `[7:0]` | 8 b | `0x05A` | `0x0800DF19` | **8-bit Telemetry #3** (inverter / IGBT / motor temperature; normalized @ `0x100E8AD8`, UDS DID @ `0x100AA33A`). | `[C]` bit, `[U]` unit |
| **B4** | `[7:0]` | 8 b | `0x05B` | `0x0800DF1A` | **8-bit Telemetry #4** (power / current / secondary temp; monitored @ `0x1007EE22` & `0x100A54E6`). | `[C]` bit, `[U]` unit |
| **B5** | `[6:0]` | 7 b | `0x059` | `0x0800DF18` | **7-bit Status / Derating / Operating State** (monitored @ `0x1007EE46`, `0x1009FD9A`, `0x100E861E`). | `[C]` bit |
| **B5** | `[7]` | 1 b | `0x1B3` | `0x0800DF13` | **LIN `Response_Error`** (standard LIN 2.x 1-bit slave response error flag; UDS DID @ `0x100AA37A`). | `[C]` bit, `[I]` Response_Error |
| **B6..B7** | `B6[0]..B7[2]` | 11 b | `0x1FC` | `0x0800E498` | **11-bit Compressor Fault Bitmask** (tested bit-by-bit in `0x1007CA10..0x1007CC1A`: bit 2 `B6[2]` → Ev 304, bit 3 `B6[3]` → Ev 305, bit 10 `B7[2]` → Ev 430; same handler sets **`DTC 0x8011DF`** [Ev 693, phase-3 current sensor high] and **`DTC 0x8011EA`** [Ev 704, HV-DC current sensor open] `[C]/[X]`). | **`[C]` fault mask + DTCs** |
| **B7** | `[5:3]` | 3 b | `0x03C` | `0x0800DF15` | **3-bit Compressor State / Shutdown Reason** (UDS DID @ `0x100AA372`). | `[C]` bit |
| **B7** | `[7:6]` | 2 b | `0x2A1` | `0x0800DF1C` | **2-bit Status / Reserved** (received @ `0x100CCFBA`). | `[C]` bit |

---

### 4.4 `RX 0x30` (PID `0xF0`, DLC = 8, EKK `NAD 0x4A` → Master)

- **Bitmask Coverage:** `B0..B7 = 0xFF` (100% packed: 4-bit header + 10× 6-bit fields = 64 bits) `[C]`.
- **Layout:** Identical 64-bit structure to `NAD 0x03 RX 0x1C`:
  - `B0[3:0]` (4 b, `rxSig 0x2D2`): Mux / Frame Counter / Header
  - `B0[4]..B1[1]` (`0x2DC`), `B1[7:2]` (`0x2DB`), `B2[5:0]` (`0x2D3`), `B2[6]..B3[3]` (`0x2D4`), `B3[4]..B4[1]` (`0x2D5`), `B4[7:2]` (`0x2D6`), `B5[5:0]` (`0x2D7`), `B5[6]..B6[3]` (`0x2D8`), `B6[4]..B7[1]` (`0x2D9`), `B7[7:2]` (`0x2DA`): 10× 6-bit extended status / internal fault / identification fields `[C]`.

### 4.5 `RX 0x15` (PID `0x55`, DLC = 2, EKK `NAD 0x4A` → Master)

- Paired with shared `TX 0x0F` in `Sched[41]` `[C]`.
- `B0[3:0]` (4 b, `rxSig 0x046`, RAM `0x0800DF07`): Query index echo / status.
- `B0[4]` (1 b, `rxSig 0x285`): 1-bit status flag.
- `B0[6:5]` (2 b, `rxSig 0x288`, RAM `0x0800DF08`): 2-bit fault/ack flag (`0` = Pass, `1` = Fail → `Dem_SetEventStatus(Ev=65)` @ `0x1007EDB4`) `[C]`.

---

## 5. EKK Variant #2 (`NAD = 0x03`) — Complete Frame Layouts

### 5.1 `TX 0x12` (PID `0x92`, DLC = 4, Master → EKK `NAD 0x03`)

- **ROM Init Bytes (`Com_TxPduInit` @ `0x101482E8 + 0xF1`):** `FF FF F3 FF` `[C]`
- **Normal TX Dispatch (`0x1008D4B0..0x1008D4E6`) & HV Safe-State (`0x1007730A..0x10077312`):** `[C]`

| Byte | Bits | Len | `IHKA5` `txSig` | RTE RAM | Init / SNA | Behaviour & Meaning | Tag |
|---|---|---|---|---|---|---|---|
| **B0** | `[7:0]` | 8 b | `0x0EE` | `0x0800E2A4` | `0xFF` | **Target Compressor Speed Setpoint** (`0x00` = OFF / 0 rpm; zeroed on HV shutdown @ `0x1007730C`; UDS DID @ `0x100A9010`). | `[C]` bit/role, `[U]` rpm/LSB |
| **B1** | `[7:0]` | 8 b | `0x01A` | `0x0800E2A1` | `0xFF` | **Power / Current Limit Setpoint** (sourced from EKK SWC `0x080144D0` with UDS `0x2F` override @ `0x1010D118`). Send `0x00` when OFF, or moderate limit (e.g. `0x32` = 50) during low-speed bench test. | `[C]` bit, `[I]` power/current limit, `[U]` W/LSB |
| **B2** | `[1:0]` | 2 b | `0x0C6` | *(hardcoded)* | `3` | **HV Safe-State Shutdown Flag** (**Hardcoded `0`** in normal TX dispatch @ `0x1008D4C6`; **Hardcoded `1`** on HV safe-state shutdown @ `0x10077310`). | `[C]` bit & exact polarity |
| **B2** | `[3:2]` | 2 b | `0x09A` | `0x0800E2A2` | `0` | **Operating Mode** (init `0` in `0xF3`; UDS override @ `0x1008D4D6`; send `0` for normal operation). | `[C]` bit, `[U]` enum |
| **B2..B3** | `B2[7:4], B3[7:0]` | 12 b | *(none)* | — | `F, FF` | Unused — fill with `0xF` / `0xFF`. | `[C]` |

---

### 5.2 `RX 0x11` (PID `0x11`, DLC = 4, EKK `NAD 0x03` → Master)

- **Bitmask Coverage:** `B0..B2 = 0xFF, B3 = 0x7F` `[C]`.

| Byte | Bits | Len | `IHKA5` `rxSig` | RTE RAM | Firmware Notes | Tag |
|---|---|---|---|---|---|---|
| **B0** | `[7:0]` | 8 b | `0x266` | `0x0800DF11` | **Actual Compressor Speed / Telemetry #1** (normalized @ `0x100A54DA` & `0x100E8BC4`, UDS DID @ `0x100A901E`). | `[C]` bit, `[U]` unit |
| **B1** | `[7:0]` | 8 b | `0x1FB` | `0x0800DF10` | **8-bit Telemetry #2** (HV current / power; normalized @ `0x100E8B98`, UDS DID @ `0x100A9024`). | `[C]` bit, `[U]` unit |
| **B2** | `[7:0]` | 8 b | `0x278` | `0x0800DF12` | **8-bit Telemetry #3** (inverter temp / HV voltage; normalized @ `0x100E8B78`, UDS DID @ `0x100A9018`). | `[C]` bit, `[U]` unit |
| **B3** | `[0]` | 1 b | `0x021` | `0x0800DF0C` | **LIN `Response_Error`** (standard LIN 2.x 1-bit slave response error flag). | `[C]` bit, `[I]` Response_Error |
| **B3** | `[2:1]` | 2 b | `0x10E` | `0x0800DF0E` | **2-bit Compressor Operating State** (consumed @ `0x1008DA3C`). | `[C]` bit |
| **B3** | `[6:3]` | 4 b | `0x1D3` | `0x0800DF0F` | **4-bit Compressor Status / Derating State** (consumed @ `0x100A7618`, UDS DID @ `0x100AA9A6`). | `[C]` bit |

---

### 5.3 `RX 0x13` (PID `0xD3`, DLC = 3, EKK `NAD 0x03` → Master — 12× 2-bit Fault Flags)

- **Bitmask Coverage:** `B0..B2 = 0xFF` (12 contiguous 2-bit fault flags, `0` = OK, `1` = Fault, `3` = SNA) `[C]`.

| Byte | Bits | `rxSig` | RTE RAM | `IHKA5` Dem EventId / Confirmed BMW DTC | Tag |
|---|---|---|---|---|---|
| **B0** | `[1:0]` | `0x071` | `0x0800DEF4` | EventId 444 (@ `0x1007CDA4`) | `[C]` |
| **B0** | `[3:2]` | `0x09D` | `0x0800DEFC` | **`DTC 0xE71473`** (EventId 647 @ `0x1007CDD2`) | **`[C]` DTC** |
| **B0** | `[5:4]` | `0x078` | `0x0800DEF6` | EventId 307 (@ `0x1007CE0E`) | `[C]` |
| **B0** | `[7:6]` | `0x0A2` | `0x0800DEFD` | EventId 308 (@ `0x1007CE3C`) | `[C]` |
| **B1** | `[1:0]` | `0x08F` | `0x0800DEF9` | EventId 310 (@ `0x1007CEB2`) | `[C]` |
| **B1** | `[3:2]` | `0x092` | `0x0800DEFB` | EventId 447 (@ `0x1007CF94`) | `[C]` |
| **B1** | `[5:4]` | `0x090` | `0x0800DEFA` | EventId 445 (@ `0x1007CF2A`) | `[C]` |
| **B1** | `[7:6]` | `0x063` | `0x0800DEF3` | EventId 309 (@ `0x1007CE6A`) | `[C]` |
| **B2** | `[1:0]` | `0x08B` | `0x0800DEF7` | 2-bit fault flag (received @ `0x100CCD38`) | `[C]` |
| **B2** | `[3:2]` | `0x073` | `0x0800DEF5` | 2-bit fault flag (received @ `0x100CCD4A`) | `[C]` |
| **B2** | `[5:4]` | `0x08C` | `0x0800DEF8` | 2-bit fault flag (received @ `0x100CCD5E`) | `[C]` |
| **B2** | `[7:6]` | `0x061` | `0x0800DEF2` | EventId 311 (@ `0x1007CED6`) | `[C]` |

### 5.4 `RX 0x1C` (PID `0x9C`, DLC = 8) & `RX 0x0D` (PID `0x0D`, DLC = 2)

- **`RX 0x1C`:** Identical 64-bit packed layout to `NAD 0x4A RX 0x30` (`B0[3:0]` 4-bit header `rxSig 0x003` + 10× 6-bit fields `0x1E5, 0x1E4, 0x03E..0x045`), copied as an 11-byte struct @ `0x100CF12C..0x100CF19C` → `0x0800E674` `[C]`.
- **`RX 0x0D`:** Paired with shared `TX 0x0F` (`B0[3:0]` `txSig 0x029`, init `FF FF`). `B0[3:0]` (`rxSig 0x047`, RAM `0x0800DF0A`) = query echo/status; `B0[5:4]` (`rxSig 0x287`, RAM `0x0800DF0B`) = 2-bit fault flag (EventId 443 @ `0x1007ED9C`) `[C]`.

---

## 6. Verified Ready-to-Send Bench Frames (Pass 2 Checksum-Verified `[C]`)

All unconditional frames use **Enhanced checksum** (PID + data); all `0x3C` startup config frames use **Classic checksum** (data only).

### 6.1 Unconditional Control Frames (Enhanced Checksum)

| Frame | ID | PID | Payload (Hex) | Enhanced CS | Purpose |
|---|---|---|---|---|---|
| **`NAD 0x4A` Idle / Normal OFF** | `0x10` | `0x50` | `00 00` | **`0xAF`** | 0 rpm, normal release (`B1[1:0] = 0`) |
| **`NAD 0x4A` HV Safe-State OFF** | `0x10` | `0x50` | `00 01` | **`0xAE`** | 0 rpm, immediate HV shutdown (`B1[1:0] = 1`) |
| **`NAD 0x4A` Low-Speed Test** | `0x10` | `0x50` | `14 00` | **`0x9B`** | Raw speed `0x14` (20), normal mode (`B1 = 0x00`) |
| **`NAD 0x4A` Secondary Idle** | `0x2A` | `0x6A` | `FF FF FF` | **`0x95`** | Optional secondary frame (SNA) |
| **`NAD 0x03` Idle / Normal OFF** | `0x12` | `0x92` | `00 00 F0 FF` | **`0x7C`** | 0 rpm, limit 0, normal release (`B2[1:0] = 0`) |
| **`NAD 0x03` HV Safe-State OFF** | `0x12` | `0x92` | `00 00 F1 FF` | **`0x7B`** | 0 rpm, immediate HV shutdown (`B2[1:0] = 1`) |
| **`NAD 0x03` Low-Speed Test** | `0x12` | `0x92` | `14 32 F0 FF` | **`0x36`** | Raw speed `0x14` (20), limit `0x32` (50), normal |
| **Shared Query Index 0** | `0x0F` | `0xCF` | `F0 FF` | **`0x3F`** | Optional shared query frame |

### 6.2 Optional `0x3C` Startup `AssignFrameId` Frames (Classic Checksum)

Send once after 12 V wake-up (10 ms spacing) if a fresh/unconfigured unit does not respond to unconditional headers immediately:

| Target | ID | PID | Payload (Hex) | Classic CS | Assigns |
|---|---|---|---|---|---|
| `NAD 0x4A` | `0x3C` | `0x3C` | `4A 06 B1 FF 7F 00 31 1F` | **`0x2E`** | `Msg 0x3100` → `RX 0x1F` |
| `NAD 0x4A` | `0x3C` | `0x3C` | `4A 06 B1 FF 7F 01 31 50` | **`0xFB`** | `Msg 0x3101` → `TX 0x10` |
| `NAD 0x4A` | `0x3C` | `0x3C` | `4A 06 B1 FF 7F 02 31 F0` | **`0x5A`** | `Msg 0x3102` → `RX 0x30` |
| `NAD 0x03` | `0x3C` | `0x3C` | `03 06 B1 02 00 00 21 D3` | **`0x4E`** | `Msg 0x2100` → `RX 0x13` |
| `NAD 0x03` | `0x3C` | `0x3C` | `03 06 B1 02 00 01 21 11` | **`0x10`** | `Msg 0x2101` → `RX 0x11` |
| `NAD 0x03` | `0x3C` | `0x3C` | `03 06 B1 02 00 02 21 92` | **`0x8D`** | `Msg 0x2102` → `TX 0x12` |
| `NAD 0x03` | `0x3C` | `0x3C` | `03 06 B1 02 00 03 21 9C` | **`0x82`** | `Msg 0x2103` → `RX 0x1C` |

---

## 7. Bench Test & Probe Procedure

1. **LV-Only Variant Identification (12 V on LV connector, NO HV applied):**
   - Configure LIN master at **19,200 bps**, 13-bit break, Enhanced checksum on unconditional frames, 10 ms tick.
   - Optionally send the `0x3C` `AssignFrameId` frames from Section 6.2 (Classic checksum) once at startup.
   - Run a 40 ms loop sending **both** Idle/OFF frames (zero bus contention — non-overlapping IDs):
     - `TX 0x10` = `00 00` (CS `0xAF`), poll `RX 0x1F` (8 B) and `RX 0x30` (8 B).
     - `TX 0x12` = `00 00 F0 FF` (CS `0x7C`), poll `RX 0x11` (4 B), `RX 0x13` (3 B), and `RX 0x1C` (8 B).
   - **Identify your unit immediately:**
     - Answers on `RX 0x1F` / `RX 0x30` → **`NAD 0x4A`** (`Sup 0x7FFF`).
     - Answers on `RX 0x11` / `RX 0x13` / `RX 0x1C` → **`NAD 0x03`** (`Sup 0x0002`).
2. **Telemetry Scaling Lock-Down (HV applied, 0 rpm idle):**
   - With HV bus at a known voltage (e.g. 350–400 V DC) and compressor at ambient temperature (e.g. 20 °C), log `RX 0x1F B1..B4` (for `NAD 0x4A`) or `RX 0x11 B1..B2` (for `NAD 0x03`) to lock down the exact **V/LSB**, **°C/LSB + offset**, and **A/LSB or W/LSB** scaling `[U]`.
3. **Safe Low-Speed Spin Test (only with refrigerant/oil charge or brief dry-bump per workshop safety):**
   - **Never run a scroll A/C compressor dry for more than a 1–2 second verification bump** — POE oil lubrication depends on refrigerant circulation.
   - Send `TX 0x10` = `14 00` (CS `0x9B`, `NAD 0x4A`) or `TX 0x12` = `14 32 F0 FF` (CS `0x36`, `NAD 0x03`) and confirm `RX 0x1F B0` (or `RX 0x11 B0`) tracks `0x14` — compare against acoustic/tachometer RPM to lock exact **rpm/LSB** `[U]`.
   - Command immediate stop via Idle/OFF (`B0 = 0x00`) or HV Safe-State OFF (`B1[1:0] = 1` / `B2[1:0] = 1`).
