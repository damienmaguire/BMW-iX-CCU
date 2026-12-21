# BMW iX CCU_01_EV (Panasonic 11 kW) — Bench Reverse-Engineering Package

**Target ECU**: BMW iX Combined Charging Unit **`CCU_01_EV`** (I020, Diagnostic Address **`0x3A`**, Bus `AE_CAN_FD`)  
**Manufacturer Match `[C]`**: **Panasonic** — confirmed directly in BMW `kiswb/I020/KIS.data` (`0000CDED` = *"Programmstand PIC SP21 SC Pana LEV4VEZ"*, `0000A32E` = *"Bootloader CCU-01 11kW"*, `0000CDEC` = *"Programmstand CCU SP21 LEV4ZEV"*, `0000CDEE` = *"Programmstand DSP SP21 SC LEV4VEZ"*).  
**Damien's Physical Unit `[O]`**: `BMW Model: CCU110G-02; 6144 5A5CA28; 02; Panasonic; P/N CE-CENBE1AED*; AC INPUT 100-240V ~ 50/60Hz; DC OUTPUT 1: 15.5V 254A Max; DC OUTPUT 2: 200-470V 42A Max`.  
**Firmware Analysed**: `I020_26_11_520_V_004_000_001` — `swfl_0000cdec.bin.079_040_001` (ST SPC58 Line PowerPC VLE, 32-bit BE, `0x01000000..0x0157FFFF`, 5.5 MB main application), `blup_0000a330.bin.039_174_001`, `swfl_0000cdef.bin.079_010_040` (delivery dataset + QCA7420 HomePlug GreenPHY PLC PIB), and **byte-exact matched BMW iX 11 kW calibrations `swfk_000097c9.bin.079_040_003` (`I20_AWD_WW_DYN_11KW_BEV`) & `swfk_000097d0.bin.079_040_003` (`I20_AWD_WW_TOP_11KW_BEV`)** (`0x01580000..0x015BFFFF`).

---

## Evidence Labels Used Throughout
- **`[O]`** Observed directly on Damien's physical unit label or PSdZData filenames/ODX/KIS metadata.
- **`[C]`** Confirmed directly in disassembled/decompiled firmware code or byte-exact matched calibration tables.
- **`[I]`** Inferred from firmware architecture, standard BMW/IEC conventions, or partial code trace.
- **`[H]`** Hypothesis requiring verification.
- **`[X]`** Open item requiring live bench verification on Damien's physical unit.

---

## 1. BMW SP21 CCU Variant & Manufacturer Matrix (`CCU_01`..`CCU_06`) `[C]`/`[O]`

| Variant | Manufacturer `[C]` | MCU & Flash Base `[C]` | Main App / BTLD | Vehicle Series `[O]` | Diag / Bus | Notes |
|---|---|---|---|---|---|---|
| **`CCU_01_EV`** | **Panasonic** (`Pana` in KIS `0000CDED`, `app-i20/config/ppc.Sp2021`) | ST SPC58 (PowerPC VLE, 32-bit BE), `0x01000000..0x0157FFFF` (5.5 MB) + PIC + DSP + QCA7420 PLC | `btld_0000a32e` (`blup_a330`), `swfl_0000cdec` (5.5 MB), `cded` (PIC), `cdee` (DSP), `cdef` (Dataset/PLC), `swfk_97c9/97d0` | **`I020`**, `G070`, `RR21`, `S18A`, `U006` | `0x3A` / `AE_CAN_FD` (500k/2M) + Secondary Classic CAN (500k) + GB/T CAN (250k) | **DIRECT MATCH** for Damien's `CCU110G-02` (`5A5CA28`, 11 kW Panasonic) |
| `CCU_02_EV` | **Delta Energy Systems** | ST SPC58 Chorus (PowerPC VLE, 32-bit BE), `0x08FE0000..0x094FFFBF` (5.1 MB) | `btld_0000a16c`, `swfl_0000a060`, `swfk_a063..a06a` | `I020`, `G070`, `RR21`, `S18A`, `U006` | `0x3A` / `AE_CAN_FD` (500k/2M) + Secondary Classic CAN (500k) | Completed earlier (`CCU220G-01`, 22 kW / 7.4 kW Delta) |
| `CCU_03_EV` | **Delta Energy Systems** (`XML <DESC>` & string) | ST SPC58 Chorus (PowerPC VLE, 32-bit BE), `0x08FE0000..0x094FFFBF` | `btld_0000a16d`, `swfl_0000a070`, `a2cb/ad7a`, `a43d/ba09` | `G045`, `G070`, `S18A`, `U006` | `0x3A` / `AE_CAN_FD` | Delta SmartCharging sibling (not I020) |
| `CCU_04_EV` | **Delta Energy Systems** (`XML <DESC>`) | ST SPC58 Chorus (PowerPC VLE, 32-bit BE), `0x08FE0000..0x094FFFBF` | `btld_0000bc58`, `swfl_0000bd6e`, `bd6f`, `bd71` | `G070` | `0x3A` / `AE_CAN_FD` | Delta G070 variant |
| `CCU_05_EV` | **Panasonic platform** (`app-i20/config/ppc.Sp2021`, `CCU_BLU.cfg`) | ST SPC58 (PowerPC VLE, 32-bit BE), `0x01000000..0x0157FF6F` | `btld_0000b7aa`, `swfl_0000ba78`, `ba79`, `ba7a`, `ba7b` | `G070` | `0x3A` / `AE_CAN_FD` | G070 sibling of `CCU_01_EV` (same 5.5 MB flash layout & PIC/DSP companions) |
| `CCU_06_EV` | **Delta Energy Systems** (`XML <DESC>` & string) | ST SPC58 Chorus (PowerPC VLE, 32-bit BE), `0x08FE0000..0x094FFFBF` | `btld_0000ba7f`, `swfl_0000bd2c`, `bd2d`, `bd2e` | `G070` | `0x3A` / `AE_CAN_FD` | Delta G070 variant |

---

## 2. Executive Summary (Bench Bring-Up Answers for Damien's Panasonic `CCU110G-02`)

1. **Does `CCU_01_EV` match Damien's Panasonic `CCU110G-02` (`5A5CA28`)? — YES `[C]`**:  
   `I020` (BMW iX) only ships two CCU variants: `CCU_02_EV` (Delta 22 kW / 7.4 kW) and **`CCU_01_EV` (Panasonic 11 kW)**. KIS explicitly names `CCU_01_EV`'s PIC image *"Pana"* and its bootloader *"Bootloader CCU-01 11kW"*, with I020 calibrations `swfk_000097c9` (`I20_AWD_WW_DYN_11KW_BEV`) and `swfk_000097d0` (`I20_AWD_WW_TOP_11KW_BEV`).
2. **CAN-FD vs Classic CAN Hardware Verification — YES, TWO BUSES NEEDED `[C]`**:  
   Verified in Bosch M_CAN init function `FUN_01034864` (40 MHz M_CAN clock, 4 controllers):
   - **`AE_CAN_FD`** (M_CAN `0xF7EE8000`, `CanIf` Rx `ctrl=1` / Tx `bus=2`): **CAN-FD 500 kbps nominal / 2.0 Mbps data phase** (`CCCR` bits `FDOE|BRSE = 0x300`, `NBTP = 0x1C003F0E` or `0x04040B02`, `DBTP = 0x00800A73` with TDC or `0x00010521`). Carries NM `0x510`/`0x53A`, UDS `0x6F1`/`0x63A`, and all OBC control/status frames.
   - **Secondary Classic CAN** (M_CAN `0xFBEF0000`, `CanIf` Rx `ctrl=2` / Tx `bus=3`): **Classic CAN 500 kbps** (`NBTP = 0x04040B02`, `DBTP = 0`, `FDOE = 0`). Carries **`0x3EB` (LV DC-DC setpoint & enable)**!
   - **GB/T 27930 / Aux CAN** (M_CAN `0xFBEE8000`, `CanIf` Rx `ctrl=0` / Tx `bus=0`): **Classic CAN 250 kbps** (`NBTP = 0x00130401`). Not needed for European AC/LV bench operation.
3. **SecOC Bench-Impact Verdict — DOES NOT BLOCK BENCH OPERATION `[C]`**:  
   Verified directly in `SecOC_RxIndication` (`0x010482E4`), `SecOC_ForwardVerified` (`0x01047C94`), and `SecOC_RxPduInfo` (`0x01048594..0x010487AF`):
   - Exactly **9 SecOC Rx PDUs** (and 2 Tx PDUs), all configured in **strict verify-and-drop mode** (`verifyFlag = 0x01` on all 9 entries; bad MAC sets state `0x05` and drops before `Com`, identical to omitting the frame).
   - **Zero power-stage control messages use SecOC**: LV DC-DC (`0x3EB`), OBC AC current limit (`0x128` bytes `32..39`), OBC limits (`0x2E2`), OBC 32-byte control frames (`0x091`, `0x0AA`, `0x13A`, `0x146`), NM (`0x510`), and UDS (`0x6F1`/`0x63A`) are all **plain CAN / CAN-FD with standard E2E Profile 01 / Profile 05** — **identical CAN IDs, E2E DataIDs, and bit/byte layouts to `CCU_02_EV`!**
4. **Power Output & Limits (`swfk_000097c9`) `[C]`**:  
   - **AC Charger (OBC)**: **11 kW** 3-phase (`16.0 A`/phase @ 230 Vrms, `11,000 W`), up to `32.0 A` single-phase, `13.0 A` Mode-2, `4.0 A` minimum; HV DC output `200–470 V` (`470.0 V` ceiling at `0x0159339C`), `42 A` max `[O]`.
   - **LV DC-DC**: **`11.50–15.50 V`** (`14.50 V` nominal/fallback at `0x0158B590`, `15.50 V` max at `0x0158B580`, `11.50 V` min at `0x0158B584`), `254.0 A` max (`2540` at `0x015932D4`).
   - **Hardware Interlocks**: LV DC-DC requires **no CP/PP**; AC charging uses standard IEC 61851-1 **PP** (`75 / 150 / 330 / 1000 / 2700 Ω` at `0x01593644..0x01593664`) and **CP** PWM.

---

## 3. Connector Pinout — `N8` `A662*1B` (58-pin LV)

BMW ISTA mating-face pinout for Combined Charging Unit **`N8`**, LV connector **`A662*1B`** (BMW PN `8526162` / `12528526161`). Diagram orientation: CCU male header, looking into the CCU from outside. Full pin assignment, other `N8` connectors, and bench signal mapping: [CCU01_PHYSICAL_SIGNALS.md](CCU01_PHYSICAL_SIGNALS.md). Printable / downloadable PDF: [../images/bmw_ix_ccu_a662_1b_pinout_mating_face.pdf](../images/bmw_ix_ccu_a662_1b_pinout_mating_face.pdf).

![BMW iX CCU N8 A662*1B 58-pin mating-face pinout](../images/bmw_ix_ccu_a662_1b_pinout_mating_face.png)

---

## 4. Files Included in This Package
- `README.md` — Variant/manufacturer matrix and executive summary.
- `CCU01_BENCH_CAN_SPEC.md` — Hardware M_CAN baud-rate verification, SecOC verdict, E2E DataIDs, decompiled signal layouts, and step-by-step bench bring-up recipe.
- `CCU01_PHYSICAL_SIGNALS.md` — Physical bench signals, BMW ISTA `A662*1B` 58-pin LV connector pinout, and other `N8` connectors.
- `CCU01_LIMITS_AND_SENSORS.md` — Matched `swfk_000097c9` / `97d0` calibration limits, IEC 61851-1 PP thresholds, and thermal fallback notes.
- `CCU01_AUDIT_PASSES.md` — Detailed 4-pass reverse-engineering log with exact flash/Ghidra addresses.
- `bmw_ix_ccu01.dbc` — Strict `cantools`-validated DBC (152 messages, 187 signals).
- `iX_CCU01_results.zip` — Complete archive of all deliverables.
