# BMW iX CCU_01_EV (Panasonic 11 kW) — Bench CAN & Bring-Up Specification

**Firmware**: `swfl_0000cdec.bin.079_040_001` (`0x01000000..0x0157FFFF`, ST SPC58 PowerPC VLE) + `swfk_000097c9.bin.079_040_003` (`I20_AWD_WW_DYN_11KW_BEV`).

---

## 1. Hardware CAN-FD vs Classic CAN Verification `[C]`

Decompiled directly from `Can_InitBaud` (`FUN_01034864`), controller table `0x010362C0` (stride `0x20`), `NBTP` table `0x01036268`, `DBTP` table `0x01036340`, and FD-enable flag table `0x01036362`. All bit timings derive cleanly from a **40.0 MHz M_CAN peripheral clock** `[C]`:

| M_CAN Base | CanIf Rx / Tx | Baud Idx | `NBTP` Reg | Nominal Rate & SP | `DBTP` Reg | Data Rate & Mode | Bench Role |
|---|---|---|---|---|---|---|---|
| **`0xF7EE8000`** | `ctrl=1` / `bus=2` | 2 / 3 | `0x04040B02` / `0x1C003F0E` | **500 kbps** (16 TQ / 80 TQ, SP 81.25%) | `0x00010521` / `0x00800A73` | **2.0 Mbps CAN-FD** (`CCCR |= 0x300`, BRS + TDC) | **`AE_CAN_FD` (Primary vehicle bus: NM, UDS, OBC)** |
| **`0xFBEF0000`** | `ctrl=2` / `bus=3` | 4 | `0x04040B02` | **500 kbps** (16 TQ, SP 81.25%) | `0x00000000` | **Classic CAN** (`FDOE=0, BRSE=0`) | **Secondary CAN (LV DC-DC `0x3EB`)** |
| **`0xFBEE8000`** | `ctrl=0` / `bus=0` | 0 / 1 | `0x00130401` / `0x04040B02` | **250 kbps** (8 TQ) / 500 kbps | `0x00000000` | **Classic CAN** | GB/T 27930 DC charge / Aux CAN (omit on EU bench) |
| `0xFBEEC000` | — / `bus=1` | 1 | `0x04040B02` | 500 kbps | `0x00000000` | Classic CAN / XCP | Internal / XCP (`0x610`/`0x621`) |

**Key takeaway `[C]`**: Just like `CCU_02_EV`, running the **LV DC-DC** on the bench requires **two CAN buses**: `AE_CAN_FD` (500k/2M CAN-FD) for NM wake + diagnostics + OBC, and the Secondary Classic CAN (500k) for `0x3EB`.

---

## 2. SecOC Bench-Impact Verdict `[C]`

Verified in `SecOC_RxIndication` (`0x010482E4`), `SecOC_ForwardVerified` (`0x01047C94`), `SecOC_VerifyMAC` (`0x01047ED0`), and `SecOC_RxPduInfo` (`0x01048594..0x010487AF`):

- **Count**: Header `0x01048588 = 09 00 02 00` → **9 SecOC Rx PDUs** (indices `0..8`) and 2 SecOC Tx PDUs `[C]`.
- **Bad-MAC behaviour**: All 9 entries have `verifyRequired = 0x01` (`0x01048598 + i*0x3C`). In `FUN_01047c94`, payloads are forwarded to `PduR`/`Com` via `func_0x01047bc2` **only** when bit 4 of the state byte (`0x10`, verified) is set. A bad MAC transitions to state `0x05`, logs/notifies if enabled, and resets to `0` without forwarding — **strict verify-and-drop with zero pass-through** `[C]`.
- **Authenticated Rx CAN IDs (omit on bench)**: `0x035` (15B, ambient temp), `0x03A` (8B, diag), `0x121` (64B, sync), `0x127` (23B, time sync), `0x128` bytes `0..15` / `0x16C` (8B, `V_VEH`), `0x147` (24B, vehicle power), `0x12B80110` (16B, telemetry), `0x12B80310` (16B, time sync), `0x0C24D087..FF` (16B, event queue) `[C]`.
- **Bench Verdict**: **SecOC does NOT block either the LV DC-DC or AC charger (OBC) on `CCU_01_EV`** `[C]`. None of the power-stage enable, voltage setpoint, or AC current/power limit messages pass through SecOC. Omitting the 9 SecOC frames yields non-blocking diagnostic DTCs and a `-20 °C` ambient temperature fallback `[I]` (check active DTCs via UDS `19 02 FF` once powered `[X]`).

---

## 3. Plain Bench Control Messages & Decompiled Signal Layouts `[C]`

Every bench power-stage control message on `CCU_01_EV` uses **plain CAN / CAN-FD with standard Vector E2E Profile 01 or Profile 05** (identical IDs, DataIDs, and layouts to `CCU_02_EV`):

### 3.1 Wake & Diagnostics (`AE_CAN_FD`, 500k/2M)
- **NM Wake Rx**: `0x510` (8B, `CanNm`, `ul=1`) — send periodically (e.g. every 200–500 ms) to hold the CCU awake. CCU responds with **`0x53A`** (8B, `CanNm` Tx) `[C]`.
- **UDS Diagnostics**: Physical request **`0x6F1`** (64B CAN-FD, `CanTp`, `ul=3`, BMW diag address `0x3A`), response **`0x63A`** (64B CAN-FD). Functional OBD `0x7DF` / physical `0x7E3` → `0x7EB` (8B) `[C]`.

### 3.2 LV DC-DC Control — `0x3EB` (Secondary Classic CAN, 500 kbps, 8B)
- **E2E Config `@0x01161C44`**: **E2E Profile 01**, `DataID = 0x0E7A`, `DataLength = 64 bits (8 B)`, `CRCOffset = 0`, `CounterOffset = 8`, `DataIDNibbleOffset = 12`, `DataIDMode = 3` (CRC-8 SAE J1850, poly `0x1D`) `[C]`.
- **Unpacker `FUN_01163b6c`** (called from `FUN_010f61a4`):
  - `Byte 0` (bits `0..7`): `CRC_3EB` (E2E Profile 01 CRC-8)
  - `Byte 1` bits `0..3`: `ALIV_3EB` (alive counter `0..14`, skip `15`)
  - `Byte 1` bits `4..7`: `E2E_DID_NIB_3EB` (`0xA` / high nibble of DataID mode 3)
  - `Byte 2` bits `0..1`: 2-bit flag; **bits `2..4`: `DCDC_EN_MODE` (3-bit enable/mode — use `1`, `2`, or `3`; avoid `0`/`7` `[I]`)**; bits `5..7`: 3-bit sub-mode
  - `Bytes 3..4` (bits `24..35`, 12-bit LE): **`DCDC_VSET_1`** — `raw * 0.01 V` (e.g. `1450` = `14.50 V`; range `11.50..15.50 V`)
  - `Bytes 4..5` (bits `36..47`, 12-bit LE): **`DCDC_VSET_2`** — `raw * 0.01 V` (match `DCDC_VSET_1`)
  - `Byte 6` bits `0..2`: 3-bit status; `Bytes 6..7` (bits `51..63`, 13-bit LE): auxiliary 13-bit field
- **Cycle time**: Send every `10–20 ms` `[H]`. **Does NOT require CP or PP** `[C]`.

### 3.3 AC Charger (OBC) Control (`AE_CAN_FD`, 500k/2M)
1. **`0x128` (64B CAN-FD container) — AC Current Limit Sub-PDU at Bytes `32..39`**:
   - Bytes `0..15` are the SecOC `V_VEH` sub-PDU (leave zero/omit).
   - **Bytes `32..39`** are **plain E2E Profile 01** (`@0x01161D4C`, `DataID = 0x0630`, 8B, `Mode = 3`), unpacked by `FUN_01164090` (called from `FUN_010f75f8`):
     - Sub-byte `0`: CRC-8; Sub-byte `1`: Counter `[3:0]` + DataID nibble `[7:4]`; Sub-bytes `2..5`: two 16-bit fields; Sub-byte `6`: two 4-bit nibbles; **Sub-byte `7` (frame byte `39`): `OBC_IAC_LIM` = `raw * 0.5 A`** (e.g. `32` = `16.0 A` for 11 kW 3-phase) `[C]`.
2. **`0x2E2` (16B CAN-FD) — OBC Limits & Mode**:
   - **Plain E2E Profile 05** (`@0x01161E8C`, `DataID = 0x0023`, 128 bits, `MaxDeltaCounter = 2`), unpacked by `FUN_011645c0` (called from `FUN_010f8bb8`):
     - `Bytes 0..1`: CRC-16; `Byte 2`: Alive counter `0..255`; `Byte 3` bits `0..3`: 4-bit mode; bits `28..39`, `40..51`, `56..67`: three 12-bit limits (`raw * 2.5`); `Byte 9` bits `0..5`: 6-bit percentage (`raw * 2%`) `[C]`.
3. **`0x13A` (32B), `0x091` (48B), `0x146` (32B), `0x0AA` (64B) — OBC Control & State Set**:
   - All **plain E2E Profile 05** (`@0x01161ED0..0x01161EE8`, `DataIDs = 0x0019, 0x0027, 0x001A, 0x0028`, 256-bit E2E window, `MaxDeltaCounter = 2`). Exact mode enum transitions to be verified in one live bench pass `[X]`.

---

## 4. Hardware Interlocks & Tx Status Frames to Watch on SavvyCAN

- **LV DC-DC**: Needs KL30 12V, HV DC input (`200–470 V`), HVIL loop closed `[H]`/`[X]`, NM `0x510` on `AE_CAN_FD`, and `0x3EB` on Secondary Classic CAN. No CP/PP required `[C]`.
- **AC Charger (OBC)**: Additionally requires IEC 61851-1 **PP** resistor (`150–330 Ω` → 32 A, `330–1000 Ω` → 16 A, `1000–2700 Ω` → 13 A) and **CP** 1 kHz PWM (State B → State C, `10–85%` duty = `0.6 * duty` A) `[C]`.
- **Key Tx Status IDs on `AE_CAN_FD` (`bus=2`) `[C]`**: `0x085` (8B), `0x08A` (12B), `0x08D` (32B), `0x0A5` (8B), `0x0A6` (48B), `0x125` (20B), `0x19A` (20B), `0x2FD` (32B), `0x32B` (24B), `0x4AA` (48B), `0x4AB` (64B), `0x53A` (NM), `0x63A` (UDS).
- **Key Tx Status IDs on Secondary Classic CAN (`bus=3`) `[C]`**: `0x086` (4B), `0x15E` (8B), `0x167` (8B), `0x1F4` (8B), `0x1F7` (8B), `0x1FA` (8B), `0x1FD` (4B), `0x1FF` (4B).
