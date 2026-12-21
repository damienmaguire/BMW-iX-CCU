# BMW BorgWarner EDH05 (9 kW HV Coolant Heater) — LIN Bus Protocol Specification

**Target Hardware:** BMW High-Voltage Coolant Heater `EDH05` (9 kW, BMW P/N `6412 5B36BF9`, BorgWarner P/N `E298007133850`)  
**Platforms Covered:** BMW iX (`I20`/`I020`), i4 (`G26`/`S18A`), i5 (`G60`), i7 (`G70`)  
**Firmware Sources Analysed (Owned PSdZData SWFLs):**
- **`IHKA5`** (`S18A` i4/G26, `IHKA_PR03_EV`): `swfl_0000a309` (1,859,424 B, Infineon Traveo II ARM Cortex-M Thumb-2 LE, load base `0x10048000`, Vector MICROSAR AUTOSAR)
- **`BCP`** (`I020` iX / `G070` i7, `BCP__01__EV`): `swfl_0000ab84` (15,954,576 B, Big-Endian Green Hills `GHS`, load base `0x70400200`)
- **`IHKA4`** (`S18A` earlier `IHKA__PR02_EV`): `swfl_000051c4` (31 segments, Big-Endian, LIN `0xB1`/`0xB7` tables in segment `1F0000`)

**Evidence Labelling Convention:**
- **`[C]`** — Confirmed directly in firmware binary (exact ROM/RAM addresses cited).
- **`[I]`** — Inferred from firmware arithmetic, init/timeout values, or cross-module structure.
- **`[X]`** — External reference (LIN 2.x standard / BMW DTC database) corroborated against firmware.
- **`[U]`** — Undetermined from static ROM alone (requires 2-minute live bench capture to lock exact physical unit/enum).

---

## 1. Executive Summary & Immobiliser Check

1. **Immobiliser / EWS / ISN / Crypto MAC:** **NONE `[C]`.** Neither LIN heater command frame (`TX 0x36` nor `TX 0x26`) carries any VIN, ISN, EWS challenge-response, rolling counter, or cryptographic MAC. Verified directly in `IHKA5` `Com_TxSigInfo` (`0x10148AB0`) and TX dispatch (`0x1008D4EA..0x1008D634`). The unit is **fully bench-controllable standalone** over LIN 2.x.
2. **Two LIN Heaters Confirmed `[C]`:** In response to Damien's question (*"there might be 2 LIN heaters"*), **ALL THREE** firmwares (`IHKA4`, `IHKA5`, and `BCP`) configure **TWO distinct LIN electric auxiliary heater slaves on the SAME HV thermal LIN channel** (`IHKA5` Bus 1 = `LIN0_CH1` @ `0x40508100`; `BCP` `ACLIN4` @ `0x704A1914..0x704A192C`):
   - **Heater #1 (`NAD = 0x7A`) — Multi-Frame HV Coolant Heater (`EDH` / `EDH05`):**
     - **`TX 0x36`** (`PID 0x76`, DLC 8, 7 signals), **`RX 0x37`** (`PID 0x37`, DLC 8, 11 signals), **`RX 0x38`** (`PID 0x78`, DLC 8, 19 signals).
     - Configured via **LIN 2.0 `0xB1` (`AssignFrameId`)** with `SupplierID = 0x7FFF`, `MessageID = 0x0005 / 0x0006 / 0x0007`.
     - Mapped in `IHKA5` to **`DTC 0x8012DB`** (*Electric auxiliary heater: PCB temperature sensor 1 — short to B+ / open*) and **`DTC 0xE71473`** `[C]`.
   - **Heater #2 (`NAD = 0x50`) — Compact Single-Byte-Command Auxiliary Heater:**
     - **`TX 0x26`** (`PID 0xA6`, DLC 2, 1 signal `B0[7:0]`), **`RX 0x25`** (`PID 0x25`, DLC 8, 13 signals).
     - Configured via **LIN 2.1 `0xB7` (`AssignFrameIdRange`)** with `StartIndex = 0`, `PID0 = 0x25`, `PID1 = 0xA6`.
     - Mapped in `IHKA5` to **`DTC 0x8012DD`** (*Electric auxiliary heater: PCB temperature sensor 1 — below operating range*) `[C]`.
   - **Simultaneous Scheduling `[C]`:** Both `NAD 0x7A` (`0x36/0x37/0x38`) and `NAD 0x50` (`0x26/0x25`) appear **simultaneously** in `IHKA5` Bus 1 composite schedule tables `Sched[22..28]` and are configured back-to-back in `BCP` `ACLIN4` (`0x704A1914..0x704A192C`) and `IHKA4` (`+0x19B6..0x1A1E`). Their frame formats are **completely different** (8-byte 7-signal TX + 2× 8-byte RX vs 2-byte 1-signal TX + 1× 8-byte RX).
   - **Bench Identification Note `[I]`:** On the bench, probe **both** `NAD 0x7A` (`0x36/0x37/0x38`) and `NAD 0x50` (`0x26/0x25`) — a live `EDH05` will immediately answer either `RX 0x37`/`RX 0x38` (if `NAD 0x7A`) or `RX 0x25` (if `NAD 0x50`) with zero risk of bus contention, since they use non-overlapping LIN IDs and NADs. Based on signal count (30 RX telemetry/fault signals + 7 TX control fields + `NvmBlockEDH` 9 kW power map `0xE1 = 225 -> 9.0 kW @ 40 W/LSB`), **`NAD 0x7A` (`0x36/0x37/0x38`)** is the primary multi-stage HV coolant heater (`EDH`), while **`NAD 0x50` (`0x26/0x25`)** is the secondary/alternate single-demand LIN auxiliary heater (e.g. second coolant/battery heater or alternate-generation PTC/HVH) `[I]`.

---

## 2. Physical Layer, Timing & Checksum `[C]`

| Parameter | Value | Evidence |
|---|---|---|
| **Protocol** | LIN 2.0 / LIN 2.1 | `[C]` `0xB1` (`NAD 0x7A`) and `0xB7` (`NAD 0x50`) in `IHKA4`, `IHKA5`, `BCP` |
| **Baud Rate** | **19,200 bps** | `[C]` `IHKA5` `Lin_Config` `0x1015BCEC = 0x00131313` (3× `19` = 19.2 kbps) |
| **Break Field** | **13 dominant bits** (+ 1-bit delimiter) | `[C]` `IHKA5` `Lin_Init` `0x100A1642..0x100A1664`: `CTL0 = 0xC00C0000` written to `LIN0_CH1` (`0x40508100`, Bus 1) |
| **Checksum (Unconditional Frames)** | **Enhanced (LIN 2.x)** — over `PID + Data[0..DLC-1]` | `[C]` `IHKA5` `LinIf_FrameList` (`0x1015C85C`): `ft = 0` (unconditional, Enhanced CS) for `0x36, 0x37, 0x38, 0x26, 0x25` |
| **Checksum (Diag/Config `0x3C`/`0x3D`)** | **Classic (LIN 1.x)** — over `Data[0..7]` only | `[X]` LIN 2.x specification requirement for `0x3C`/`0x3D` |
| **`LinIf` Tick Period** | **10 ms / tick** | `[C]` `IHKA5` `LinIf_ChannelConfig` `0x1015BD20 / 0x1015BD30 / 0x1015BD3C = 0x0A` (10 ms; matches max 8-byte LIN slot at 19.2 kbps = 9.1 ms) |
| **Recommended Bench Cycle (`NAD 0x7A`)** | **90 ms** (`TX 0x36` @ 30 ms, `RX 0x37` @ 20 ms, `RX 0x38` @ 40 ms) | `[C]` `IHKA5` `Sched[45]` & `Sched[26]` (`3t, 2t, 4t` = 9 ticks = 90 ms, ~11.1 Hz) |
| **Recommended Bench Cycle (`NAD 0x50`)** | **50–100 ms** (`TX 0x26` + `RX 0x25`, >= 10 ms slot spacing) | `[C]` `IHKA5` `Sched[22..28]` (`RX 0x25(1t), TX 0x26(1t)` inside bus cycle) |
| **Byte Order** | **Little-Endian (Intel)** | `[C]` All `Com_TxSigInfo` / `Com_RxAccessInfo` bit offsets in `IHKA5` are LSB-first |

---

## 3. Cross-Firmware Verification Matrix (`IHKA5` vs `BCP` vs `IHKA4`) `[C]`

| Slave | Frame | Dir | LIN ID | 8-bit PID | DLC | `IHKA5` (`S18A` i4) | `BCP` (`I020` iX / `G070` i7) | `IHKA4` (`PR02_EV`) |
|---|---|---|---|---|---|---|---|---|
| **Heater #1 (`NAD 0x7A`)** | Master Cmd | **TX** | `0x36` | **`0x76`** | **8** | `LinIf_FrameList[55]`, `ComTx=44` | `0x704A1924` (`0xB1 Msg=0x0005`) | `1F0000 +0x19B6` (`0xB1 Msg=0x0005`) |
| **Heater #1 (`NAD 0x7A`)** | Status 1 | **RX** | `0x37` | **`0x37`** | **8** | `LinIf_FrameList[72]`, `ComRx=140` | `0x704A191C` (`0xB1 Msg=0x0006`) | `1F0000 +0x19BE` (`0xB1 Msg=0x0006`) |
| **Heater #1 (`NAD 0x7A`)** | Status 2 / Faults | **RX** | `0x38` | **`0x78`** | **8** | `LinIf_FrameList[71]`, `ComRx=139` | `0x704A1914` (`0xB1 Msg=0x0007`) | `1F0000 +0x19C6` (`0xB1 Msg=0x0007`) |
| **Heater #2 (`NAD 0x50`)** | Master Cmd | **TX** | `0x26` | **`0xA6`** | **2** | `LinIf_FrameList[52]`, `ComTx=36` | `0x704A192C` (`0xB7 idx=1`) | `1F0000 +0x1A1E` (`0xB7 idx=1`) |
| **Heater #2 (`NAD 0x50`)** | Status / Faults | **RX** | `0x25` | **`0x25`** | **8** | `LinIf_FrameList[69]`, `ComRx=127` | `0x704A192C` (`0xB7 idx=0`) | `1F0000 +0x1A1E` (`0xB7 idx=0`) |

*(Note: Other HV slaves on `IHKA5` Bus 1 / `BCP` `ACLIN3` were also identified and explicitly excluded so there is zero confusion: `NAD 0x03` (`TX 0x12 / RX 0x11, 0x13, 0x1C`) and `NAD 0x4A` (`TX 0x10 / RX 0x1F, 0x30`) are the **Electric A/C Compressor (`EKK`)**, confirmed via `DTC 0xE71482` = "LIN timeout 0x13, sender electric A/C compressor" `[C]`.)*

---

## 4. Heater #1 (`NAD = 0x7A`) — Complete Frame Layouts

### 4.1 `TX 0x36` (PID `0x76`, DLC = 8, Master -> Heater #1)

- **ROM Init Bytes (`Com_TxPduInit` @ `0x101482E8`):** `FF FF FF FF FF FF FF FF` `[C]`
- **Unused Bytes:** `B4..B7` = `0xFF` (no signals mapped; bitmask `B0=0xFF B1=0x7F B2=0xFF B3=0xFF B4..B7=0x00`) `[C]`
- **HV Safe-State Shutdown (`0x10077318..0x1007731E`):** Explicitly sets **`B0[3:0] = 0`** and **`B1[6:3] = 0`** `[C]`.

| Byte | Bits | Len | `IHKA5` `txSig` | RTE RAM | Init / SNA | Behaviour & Meaning | Tag |
|---|---|---|---|---|---|---|---|
| **B0** | `[3:0]` | 4 b | `0x0DC` | `0x0800E2AE` | `0x0F` | **Primary Heater Enable / Power Stage Command** — explicitly zeroed (`0`) on HV safe-state shutdown (`0x10077318`) and bypassed when safe-state flag `r3==1` (`0x1008D4EA`). | `[C]` bit/shutdown, `[I]` enable/stage |
| **B0** | `[5:4]` | 2 b | `0x0DB` | `0x0800E2AD` | `0x03` | **Operating Mode / Release Flag** (2-bit enum: `0..2`, `3 = SNA`). | `[C]` bit, `[U]` exact enum |
| **B0** | `[7:6]` | 2 b | `0x106` | `0x0800E2B1` | `0x03` (RAM `0x00`) | **Unused / Reserved** — never written anywhere in `IHKA5` (always sends `0b00` from BSS RAM). | `[C]` |
| **B1** | `[2:0]` | 3 b | `0x19B` | `0x0800E2B2` | `0x07` | **Control Mode / Fault-Reset / Derating Request** (3-bit enum; sourced from u16 `0x08014632` truncated to u8). | `[C]` bit, `[U]` exact enum |
| **B1** | `[6:3]` | 4 b | `0x0F3` | `0x0800E2B0` | `0x0F` | **Secondary Enable / Power Limit Stage** — explicitly zeroed (`0`) on HV safe-state shutdown (`0x1007731E`) and bypassed when safe-state flag `r3==1` (`0x1008D4EA`). | `[C]` bit/shutdown, `[I]` limit/stage |
| **B1** | `[7]` | 1 b | *(none)* | — | `1` | Unused padding bit (`1` from `0xFF` init). | `[C]` |
| **B2** | `[7:0]` | 8 b | `0x0E6` | `0x0800E2AF` | `0xFF` | **Target Heating Power / Duty Setpoint** (`0x00` = 0 W; `NvmBlockEDH` @ `0x101154F4 +0x40` shows 5-step power map `41, 83, 125, 167, 225` = `0xE1` -> **40 W/LSB** gives `225 * 40 W = 9,000 W = 9.0 kW` max; `0xC8 = 200` = 8.0 kW / 100%). | `[C]` bit, `[I]` 40 W/LSB (verify on bench) |
| **B3** | `[7:0]` | 8 b | `0x006` | `0x0800E2AC` | `0xFF` | **Target Coolant Outlet Temperature / Limit Setpoint** — UDS `0x2F` override in `IHKA5` (`0x1010CE66..0x1010CE74`) applies `wire = ((uds_raw * 5) >> 1) - 43` (`2.5 * raw - 43`). | `[C]` bit & override formula, `[I]` temp setpoint |
| **B4..B7** | `[7:0]` | 32 b | *(none)* | — | `0xFF` | Unused — fill with `0xFF`. | `[C]` |

---

### 4.2 `RX 0x37` (PID `0x37`, DLC = 8, Heater #1 -> Master: Telemetry)

- **Bitmask Coverage:** `B0=0xFF B1=0xFF B2=0xFF B3=0xFF B4=0xFF B5=0xFF B6=0xFF B7=0xC0` `[C]`.

| Byte | Bits | Len | `IHKA5` `rxSig` | RTE RAM | Firmware Scaling / Timeout / Notes | Tag |
|---|---|---|---|---|---|---|
| **B0** | `[3:0]` | 4 b | `0x1EF` | `0x0800DF51` | 4-bit status/state enum; packed into UDS DID @ `0x100A93EA`. | `[C]` bit |
| **B0** | `[7:4]` | 4 b | `0x1C8` | `0x0800DFD1` | 4-bit status/mode enum; packed into UDS DID @ `0x100AA9DC`. | `[C]` bit |
| **B1** | `[3:0]` | 4 b | `0x24D` | `0x0800DD13` | 4-bit status/stage enum. | `[C]` bit |
| **B1** | `[5:4]` | 2 b | `0x0EE` | *(direct)* | 2-bit status/fault flag. | `[C]` bit |
| **B1** | `[7:6]` | 2 b | `0x23E` | *(direct)* | 2-bit status/fault flag. | `[C]` bit |
| **B2** | `[7:0]` | 8 b | `0x221` | `0x0800DCBC` | 8-bit telemetry (e.g. actual HV power or inlet temp). | `[C]` bit, `[U]` unit |
| **B3** | `[7:0]` | 8 b | `0x24F` | `0x0800DD1B` | **Scaled `(raw * 255) / 254`** @ `0x100E8290..0x100E82A4` (`0..254` valid, `0xFF = SNA`); timeout substitution = `0x4B` (75) @ `0x101159E8`. | `[C]` bit & formula |
| **B4** | `[7:0]` | 8 b | `0x209` | `0x0800DF8F` | 8-bit telemetry (compared with `3` / threshold @ `0x100CE742`; cleared to `0` on init @ `0x100A691E`). | `[C]` bit, `[U]` unit |
| **B5** | `[7:0]` | 8 b | `0x208` | `0x0800DF8E` | 8-bit telemetry (paired with `B4`; cleared to `0` on init @ `0x100A6906`). | `[C]` bit, `[U]` unit |
| **B6** | `[7:0]` | 8 b | `0x1BC` | `0x0800DC4A` | 8-bit telemetry / boolean-tested (`!= 0 -> 1` @ `0x100E7836`, timeout default `0x00` @ `0x10115890`). | `[C]` bit |
| **B7** | `[5:0]` | 6 b | *(none)* | — | Unused. | `[C]` |
| **B7** | `[7:6]` | 2 b | `0x24C` | `0x0800DD12` | 2-bit status/validity flag. | `[C]` bit |

---

### 4.3 `RX 0x38` (PID `0x78`, DLC = 8, Heater #1 -> Master: Temperatures & Fault Flags)

- **Bitmask Coverage:** `B0..B7 = 0xFF` (all 64 bits mapped across 19 signals) `[C]`.

| Byte | Bits | Len | `IHKA5` `rxSig` | RTE RAM | Firmware Scaling / Confirmed BMW DTC Mapping | Tag |
|---|---|---|---|---|---|---|
| **B0** | `[7:0]` | 8 b | `0x269` | `0x0800DFB2` | **Scaled `raw / 3`** @ `0x100AACFA` and **`(raw * 64) / 3` (Q6)** @ `0x100EA24E` (likely HV current or power: `0.333 A/LSB` -> `0..85 A` or `0.333 kW/LSB`). | `[C]` bit & formula, `[I]` current/power |
| **B1** | `[3:0]` | 4 b | `0x1C7` | `0x0800DFD0` | 4-bit fault/state code (packed into UDS DID @ `0x100AA9CE`). | `[C]` bit |
| **B1** | `[5:4]` | 2 b | `0x090` | `0x0800DEFA` | 2-bit fault flag (checked @ `0x1007CF2A`, EventId 445). | `[C]` bit |
| **B1** | `[7:6]` | 2 b | `0x1D1` | `0x0800DFBB` | 2-bit status/fault flag. | `[C]` bit |
| **B2** | `[1:0]` | 2 b | `0x087` | `0x0800DF80` | 2-bit fault flag. | `[C]` bit |
| **B2** | `[5:2]` | 4 b | `0x1CA` | `0x0800DF4E` | 4-bit fault/status enum (`0x0F = SNA` @ `0x100CD7AA`; UDS DID @ `0x100A93AA`). | `[C]` bit |
| **B2** | `[7:6]` | 2 b | `0x23F` | *(direct)* | 2-bit fault flag. | `[C]` bit |
| **B3** | `[2:0]` | 3 b | `0x064` | `0x0800DF6E` | 3-bit fault enum (`3 -> 0` @ `0x100CDB5A`). | `[C]` bit |
| **B3** | `[5:3]` | 3 b | `0x059` | *(direct)* | 3-bit fault enum. | `[C]` bit |
| **B3** | `[7:6]` | 2 b | `0x065` | `0x0800DF2F` | **`DTC 0x8012DB`** (EventId 516 @ `0x1007D0F0..0x1007D110`): *Electric auxiliary heater: PCB temp sensor 1 — short to B+ / open* `[X]`. | **`[C]` DTC link** |
| **B4** | `[1:0]` | 2 b | `0x24E` | `0x0800DF58` | 2-bit status/fault flag (UDS DID @ `0x100A9376`). | `[C]` bit |
| **B4** | `[3:2]` | 2 b | `0x08A` | `0x0800DECC` | 2-bit fault flag (tested `& 3 == 1` @ `0x1007C8E2`). | `[C]` bit |
| **B4** | `[5:4]` | 2 b | `0x05E` | *(direct)* | 2-bit fault flag. | `[C]` bit |
| **B4** | `[7:6]` | 2 b | `0x09D` | `0x0800DEFC` | **`DTC 0xE71473`** (EventId 647 @ `0x1007CDC0..0x1007CDD2`, tested `& 3 == 1`). | **`[C]` DTC link** |
| **B5** | `[7:0]` | 8 b | `0x1C9` | `0x0800DF4D` | 8-bit telemetry (packed into UDS DID @ `0x100A93A6`). | `[C]` bit |
| **B6** | `[7:0]` | 8 b | `0x09E` | `0x0800DF82` | 8-bit telemetry / status (`3 -> 0` @ `0x100CDB12`). | `[C]` bit |
| **B7** | `[4:0]` | 5 b | `0x1C4` | `0x0800DEDE` | 5-bit status/derating bitfield. | `[C]` bit |
| **B7** | `[5]` | 1 b | `0x01C` | *(direct)* | **LIN Response Error bit** (standard LIN 2.x 1-bit `Response_Error` flag). | `[C]` bit, `[I]` Response_Error |
| **B7** | `[7:6]` | 2 b | `0x24B` | `0x0800DD23` | 2-bit status flag (timeout default `0` @ `0x10115A12`). | `[C]` bit |

---

## 5. Heater #2 (`NAD = 0x50`) — Complete Frame Layouts

### 5.1 `TX 0x26` (PID `0xA6`, DLC = 2, Master -> Heater #2)

- **ROM Init Bytes (`Com_TxPduInit` @ `0x101482E8`):** `FF FF` `[C]`
- **HV Safe-State Shutdown (`0x10077330`):** Explicitly sets **`B0[7:0] = 0x00`** `[C]`.

| Byte | Bits | Len | `IHKA5` `txSig` | RTE RAM | Init / SNA | Behaviour & Meaning | Tag |
|---|---|---|---|---|---|---|---|
| **B0** | `[7:0]` | 8 b | `0x1F6` | `0x0800E2AA` | `0xFF` | **Single-Byte Heater Power / Duty Demand** (`0x00` = OFF; zeroed on HV safe-state shutdown @ `0x10077330`). Typical BMW LIN heater scaling is `0..200` (`0.5 %/LSB`) or `0..250` (`40 W/LSB` / `0.4 %/LSB`). | `[C]` bit/shutdown, `[I]` power/duty |
| **B1** | `[7:0]` | 8 b | *(none)* | — | `0xFF` | Unused — fill with `0xFF`. | `[C]` |

---

### 5.2 `RX 0x25` (PID `0x25`, DLC = 8, Heater #2 -> Master)

- **Bitmask Coverage:** `B0..B4=0xFF, B5=0xCC, B6=0xFF, B7=0x83` `[C]`.

| Byte | Bits | Len | `IHKA5` `rxSig` | RTE RAM | Firmware Notes / Confirmed BMW DTC Mapping | Tag |
|---|---|---|---|---|---|---|
| **B0** | `[7:0]` | 8 b | `0x22D` | `0x0800DFBF` | 8-bit telemetry (init `0` @ `0x100A68C6`). | `[C]` bit |
| **B1** | `[7:0]` | 8 b | `0x00D` | `0x08022DB0` | 8-bit telemetry (widely consumed: 53 references in `IHKA5`). | `[C]` bit |
| **B2** | `[7:0]` | 8 b | `0x265` | `0x0800DFA8` | 8-bit telemetry. | `[C]` bit |
| **B3** | `[7:0]` | 8 b | `0x25E` | `0x0800DEE7` | 8-bit telemetry. | `[C]` bit |
| **B4** | `[7:0]` | 8 b | `0x0E4` | *(direct)* | 8-bit telemetry. | `[C]` bit |
| **B5** | `[3:2]` | 2 b | `0x20A` | `0x0800DF9C` | 2-bit status (`3 -> 0` @ `0x100CDCBE`). | `[C]` bit |
| **B5** | `[7:6]` | 2 b | `0x06F` | `0x0800DF62` | 2-bit fault flag (EventId 347 @ `0x1007B7BE`). | `[C]` bit |
| **B6** | `[1:0]` | 2 b | `0x06D` | `0x0800DEC9` | 2-bit fault flag (EventId 442 @ `0x1007C964`). | `[C]` bit |
| **B6** | `[3:2]` | 2 b | `0x05F` | `0x0800DF1F` | **`DTC 0xE70C44`** (EventId 94 @ `0x1007B748`). | **`[C]` DTC link** |
| **B6** | `[5:4]` | 2 b | `0x09C` | `0x0800DECD` | **`DTC 0x8011E6`** (EventId 104 @ `0x1007C986`). | **`[C]` DTC link** |
| **B6** | `[7:6]` | 2 b | `0x058` | `0x0800DF17` | 2-bit status/fault flag. | `[C]` bit |
| **B7** | `[1:0]` | 2 b | `0x061` | `0x0800DEF2` | **`DTC 0x8012DD`** (EventId 311 @ `0x1007CEC2`, tested `& 3 == 1`): *Electric auxiliary heater: PCB temp sensor 1 — below operating range* `[X]`. | **`[C]` DTC link** |
| **B7** | `[7]` | 1 b | `0x018` | `0x0800DEE1` | **LIN Response Error bit** (1-bit `Response_Error` flag). | `[C]` bit, `[I]` Response_Error |

---

## 6. Pass 2 Verified Wire Frames (Ready for Bench Testing)

All PIDs and checksums independently verified in Python against LIN 2.x parity (`P0 = ID0^ID1^ID2^ID4`, `P1 = ~(ID1^ID3^ID4^ID5)`) and carry-folded inverted checksum rules.

### 6.1 Optional LIN Startup Configuration Frames (`ID 0x3C`, Classic Checksum)
*(Only required if a fresh/unconfigured slave does not respond to default PIDs; send once at power-up with 20 ms spacing.)*

| Target | Purpose | ID | PID | 8-Byte Payload (Hex) | Classic CS |
|---|---|---|---|---|---|
| `NAD 0x7A` | Assign `Msg 0x0005` -> `TX 0x36` | `0x3C` | `0x3C` | `7A 06 B1 FF 7F 05 00 76` | **`0xD2`** |
| `NAD 0x7A` | Assign `Msg 0x0006` -> `RX 0x37` | `0x3C` | `0x3C` | `7A 06 B1 FF 7F 06 00 37` | **`0x11`** |
| `NAD 0x7A` | Assign `Msg 0x0007` -> `RX 0x38` | `0x3C` | `0x3C` | `7A 06 B1 FF 7F 07 00 78` | **`0xCE`** |
| `NAD 0x50` | Assign Range -> `RX 0x25`, `TX 0x26` | `0x3C` | `0x3C` | `50 06 B7 00 25 A6 FF FF` | **`0x26`** |

### 6.2 Unconditional Control Frames (Enhanced Checksum)

| Frame | Purpose | ID | PID | DLC | Payload (Hex) | Enhanced CS |
|---|---|---|---|---|---|---|
| **`TX 0x36`** | Heater #1 Safe-State / OFF | `0x36` | `0x76` | 8 | `00 00 00 00 FF FF FF FF` | **`0x89`** |
| **`TX 0x36`** | Heater #1 Init / SNA (ROM default) | `0x36` | `0x76` | 8 | `FF FF FF FF FF FF FF FF` | **`0x89`** |
| **`TX 0x26`** | Heater #2 OFF | `0x26` | `0xA6` | 2 | `00 FF` | **`0x59`** |
| **`TX 0x26`** | Heater #2 ~25% (`0x32 = 50`) | `0x26` | `0xA6` | 2 | `32 FF` | **`0x27`** |
| **`TX 0x26`** | Heater #2 ~50% (`0x64 = 100`) | `0x26` | `0xA6` | 2 | `64 FF` | **`0xF4`** |
| **`TX 0x26`** | Heater #2 ~100% (`0xC8 = 200`) | `0x26` | `0xA6` | 2 | `C8 FF` | **`0x90`** |
| **`TX 0x26`** | Heater #2 Init / SNA (ROM default) | `0x26` | `0xA6` | 2 | `FF FF` | **`0x59`** |

---

## 7. Bench Bring-Up & Live Verification Procedure

1. **LV Power Only First (12 V + GND + LIN, NO HV):**
   - Configure LIN master at **19,200 bps**, 13-bit break, Enhanced checksum.
   - Poll **`RX 0x37` (PID `0x37`, 8 B)**, **`RX 0x38` (PID `0x78`, 8 B)**, and **`RX 0x25` (PID `0x25`, 8 B)** at 100 ms intervals while sending `TX 0x36` OFF (`00 00 00 00 FF FF FF FF`, CS `0x89`) and `TX 0x26` OFF (`00 FF`, CS `0x59`).
   - Whichever RX ID(s) answer immediately identifies whether your `EDH05` hardware is `NAD 0x7A` (`0x36/0x37/0x38`) or `NAD 0x50` (`0x26/0x25`). If neither answers initially, send the `0x3C` configuration frames from Section 6.1 once and re-poll.
   - Record idle `RX 0x37` / `RX 0x38` (or `RX 0x25`) bytes at ambient temperature (~20 °C) to confirm exact temperature byte offsets (`raw = T_C + 40`) and HV-undervoltage fault bit with HV off.
2. **Coolant Loop + Current-Limited HV Supply (e.g., 350–400 V DC, 5 A limit, coolant flowing):**
   - Confirm HV-undervoltage flag clears and HV voltage telemetry byte tracks supply voltage.
   - Sweep `TX 0x36` enable/stage nibbles (`B0[3:0] = 1`, `B1[6:3] = 1`, `B0[5:4] = 1`) and ramp `B2` (`0x19, 0x32, 0x64`) while logging `RX 0x37` / `RX 0x38` (and/or ramp `TX 0x26 B0` if `NAD 0x50`) to lock final kW/LSB and °C/LSB calibration on live hardware.
