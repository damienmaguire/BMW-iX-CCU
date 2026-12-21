# BMW iX CCU_01_EV (Panasonic 11 kW) — Audit Passes Log

All passes conducted passively on owned BMW PSdZData firmware (`I020_26_11_520_V_004_000_001`) with zero security bypass, forging, or unlocking.

---

## Pass 1 — PSdZData Variant & Manufacturer Matrix (`CCU_01`..`CCU_06`)
- **Action**: Located, copied, and NRV2B-decompressed all `CCU_01` and `CCU_03`..`CCU_06` application/bootloader binaries; cross-referenced `mainseries/*/odx-d`, `odx-f`, `blumap_ccu2_ccu__01.xml`, and `kiswb/I020/KIS.data`.
- **Findings `[C]`/`[O]`**:
  - `CCU_02_EV`, `CCU_03_EV`, `CCU_04_EV`, `CCU_06_EV` are all **Delta Energy Systems** (ST SPC58 Chorus, `0x08FE0000..0x094FFFBF`).
  - **`CCU_01_EV`** (`swfl_0000cdec`, `0x01000000..0x0157FFFF`) is **Panasonic 11 kW** (`0000CDED` = *"Programmstand PIC SP21 SC Pana LEV4VEZ"*, `0000A32E` = *"Bootloader CCU-01 11kW"*), with `CCU_05_EV` (`G070`) as its sibling.
  - Matched I020 11 kW calibrations identified: `swfk_000097c9` (`I20_AWD_WW_DYN_11KW_BEV`) and `swfk_000097d0` (`I20_AWD_WW_TOP_11KW_BEV`).
  - Selected **`CCU_01_EV`** as the primary analysis target (direct match to Damien's `CCU110G-02` / `5A5CA28`).

## Pass 2 — Bosch M_CAN Hardware Verification & Complete `CanIf` Rx/Tx Map
- **Action**: Imported `cdec_01000000.bin` into Ghidra 12.2 (`PowerPC:BE:64:VLE-32addr`, base `0x01000000`, `vle=1`), decompiled `Can_InitBaud` (`FUN_01034864`), and parsed `CanIf_Rx` (`0x0103873C..0x01039FD8`, 315 entries) and `CanIf_Tx` (`0x0103A00C..0x0103A8CC`, 140 entries).
- **Findings `[C]`**:
  - Confirmed 40 MHz M_CAN clock across 4 controllers (`0xFBEE8000`, `0xFBEEC000`, `0xF7EE8000`, `0xFBEF0000`).
  - Confirmed **`AE_CAN_FD`** (`0xF7EE8000`, Rx `ctrl=1` / Tx `bus=2`) runs **CAN-FD 500 kbps / 2.0 Mbps** (`CCCR |= 0x300`, `NBTP = 0x1C003F0E` / `0x04040B02`, `DBTP = 0x00800A73` / `0x00010521`).
  - Confirmed **Secondary CAN** (`0xFBEF0000`, Rx `ctrl=2` / Tx `bus=3`) runs **Classic CAN 500 kbps** (`DBTP = 0`) and carries **`0x3EB`** (LV DC-DC).
  - Confirmed **Aux/GB/T CAN** (`0xFBEE8000`, Rx `ctrl=0` / Tx `bus=0`) runs **Classic CAN 250 kbps** (`NBTP = 0x00130401`, GB/T 27930 `0x00xxF456` / `0x18xx56F4`).

## Pass 3 — E2E Profile 01/05 Configs & Bench Control Signal Unpackers
- **Action**: Located complete Vector E2E Profile 01 (38 configs) and Profile 05 tables (`0x011619C0..0x01161F20`), traced VLE xrefs to their wrapper functions, and decompiled the exact signal unpackers in Ghidra.
- **Findings `[C]`**:
  - `0x3EB` (LV DC-DC): E2E P01 `DataID = 0x0E7A` (`@0x01161C44`), wrapper `FUN_010f61a4`, unpacker `FUN_01163b6c` (3-bit enable/mode at `byte 2[4:2]`, dual 12-bit `Vset` at `bits 24..35` & `36..47`).
  - `0x128` (OBC AC current limit sub-PDU): E2E P01 `DataID = 0x0630` (`@0x01161D4C`), wrapper `FUN_010f75f8`, unpacker `FUN_01164090` (`sub-byte 7` = `0.5 A/LSB`).
  - `0x2E2` (OBC limits/mode): E2E P05 `DataID = 0x0023` (`@0x01161E8C`), wrapper `FUN_010f8bb8`, unpacker `FUN_011645c0`.
  - `0x13A`/`0x091`/`0x146`/`0x0AA`: E2E P05 `DataIDs = 0x0019, 0x0027, 0x001A, 0x0028` (`@0x01161ED0..E8`), `0x13A` unpacker `FUN_011647ac`.

## Pass 4 — SecOC Bench-Impact Verdict, Calibration Limits & Strict DBC Validation
- **Action**: Traced `CanIf_HlIndication` (`0x010375D2`) → `PduR_MmRom` (`0x01041EE0..0x010421F0`) → `SecOC_RxIndication` (`0x010482E4`), `SecOC_ForwardVerified` (`0x01047C94`), `SecOC_VerifyMAC` (`0x01047ED0`), and `SecOC_RxPduInfo` (`0x01048594..0x010487AF`); extracted limits from `swfk_000097c9`; generated and strict-validated `bmw_ix_ccu01.dbc`.
- **Findings `[C]`**:
  - Confirmed **9 SecOC Rx PDUs** (`0x01048588 = 09 00 02 00`), all in **strict verify-and-drop mode** (`verifyRequired = 1`, zero pass-through on bad MAC).
  - Confirmed **zero bench power-stage control messages use SecOC** — omitting all 9 SecOC frames does not block LV DC-DC or AC charging.
  - Extracted matched `swfk_000097c9` limits: LV DC-DC `11.5–15.5 V` (`14.5 V` fallback), `254 A`; OBC `16 A` 3-phase / `32 A` 1-phase / `11,000 W`, HV `200–470 V`; IEC 61851-1 PP `75/150/330/1000/2700 Ω`.
  - Validated `bmw_ix_ccu01.dbc` (152 messages, 187 signals) with `cantools.database.load_file(..., strict=True)` — **PASS**.
