# BMW iX CCU_01_EV (Panasonic 11 kW) — Physical Bench Signals Reference

**Target Hardware**: Panasonic BMW iX `CCU_01_EV` (`CCU110G-02`, `6144 5A5CA28`, `P/N: CE-CENBE1AED*`, `100–240 V ~ 50/60 Hz`, LV `15.5 V / 254 A`, HV `200–470 V / 42 A`)  
**Analyzed Firmware**: `swfl_0000cdec.bin.079_040_001` (ST SPC58 PowerPC VLE, `0x01000000..0x0157FFFF`) + `swfk_000097c9.bin.079_040_003` (`I20_AWD_WW_DYN_11KW_BEV`, aliased at `0x09580000..0x095BFFFF`), companion PIC `swfl_0000cded` & DSP `swfl_0000cdee`.

**Evidence Labels**: `[C]` confirmed in firmware/calibration, `[I]` inferred from BMW SP21 / firmware structure, `[H]` hypothesis, `[U]` undetermined (needs live bench UDS check), `[O]` observed from BMW ISTA vehicle wiring / physical unit.

---

## Connector Pinout — `N8` CCU `A662*1B` (58-pin LV) `[O]`

Verified BMW ISTA assignment for Combined Charging Unit **`N8`**, LV connector **`A662*1B`** (BMW PN **`8526162`** / **`12528526161`**, repair kit **`83302410550`**).

**Diagram orientation**: CCU male header — mating face (looking into the CCU from outside). This matches the wire-entry side of female harness plug `A662*1B` and is the horizontal mirror of the ISTA female plug face.

![BMW iX CCU N8 A662*1B 58-pin mating-face pinout](../images/bmw_ix_ccu_a662_1b_pinout_mating_face.png)

Printable / downloadable PDF: [bmw_ix_ccu_a662_1b_pinout_mating_face.pdf](../images/bmw_ix_ccu_a662_1b_pinout_mating_face.pdf)

### Large pins 1–6

| Pin | Signal | Wire | Target | Notes |
|---|---|---|---|---|
| **1** | `M_CV` | 0.35 mm² GR/BR | `Y82` (`Y339*1B` P2) | Coolant changeover valve 1 |
| **2** | `L_REL` | 0.5 mm² GE/WS | `K5` (`K5*5B` P2) | Relay K5 |
| **3** | `M_CV2` | 0.35 mm² SW/BR | `Y316` (`Y340*1B` P2) | Coolant changeover valve 2 |
| **4** | `T_LLK` | 0.75 mm² BR | `X13*1B` P26 | Sensor / ground return (`T_LLK`) |
| **5** | `!30<36` (KL30) | 0.35 mm² RT | `F36` P23 (7.5 A) | +12 V constant logic supply |
| **6** | `!31` (KL31) | 0.35 mm² BR | `Z10*1B` (RHD) / `Z10*2B` (LHD) | Logic ground |

### Small pins 7–58

All unlisted pins are unpopulated / NC.

| Pin | Signal | Wire | Target | Notes |
|---|---|---|---|---|
| **11** | `CAN-FD4H` | 0.35 mm² WS | `A547*1B` P1 | CAN-FD4 High (to A547) |
| **12** | `CAN-FD4L` | 0.35 mm² GN | `A547*1B` P2 | CAN-FD4 Low (to A547) |
| **13** | `CAN-FD4H` | 0.35 mm² WS | `A46*1B` P41 | CAN-FD4 High (to A46 BCP / `AE_CAN_FD`) |
| **14** | `CAN-FD4L` | 0.35 mm² GN | `A46*1B` P42 | CAN-FD4 Low (to A46 BCP / `AE_CAN_FD`) |
| **18** | `Shield` (`W9110.2`) | — | `X578` (`A655*1B` P4) | CP/PP cable shield |
| **19** | `LD_CP` | 0.75 mm² WS | `X578` (`A655*1B` P9) | Control Pilot (1 kHz PWM ±12 V / PLC) |
| **23** | `CCU_CANH` | 0.5 mm² BL/GE | `X578` (`A655*1B` P7) | CCU_CAN High (charging socket electronics) |
| **24** | `CCU_CANL` | 0.5 mm² BL/GR | `X578` (`A655*1B` P1) | CCU_CAN Low (charging socket electronics) |
| **31** | `LD_PP` | 0.75 mm² WS/BR | `X578` (`A655*1B` P8) | Proximity Pilot (`680 Ω` = 16 A / `220 Ω` = 32 A) |
| **35** | `CAN-FD_H` | 0.35 mm² WS | `A332*1B` P12 | CAN-FD High (to A332) |
| **36** | `CAN-FD_L` | 0.35 mm² GN/BL | `A332*1B` P11 | CAN-FD Low (to A332) |
| **38** | `30C` (KL30C) | 0.35 mm² GR/VI | `X45*1V` | +12 V switched / comfort supply |
| **48** | `CAN-FD_H` | 0.35 mm² WS | `A528*8B` P22 | CAN-FD High (to A528) |
| **49** | `CAN-FD_L` | 0.35 mm² GN/BL | `A528*8B` P21 | CAN-FD Low (to A528) |
| **50** | `H_LIN_3` | 0.35 mm² VI/GE | `X618*1V` | LIN bus 3 |
| **51** | `ETH_WUP` | 0.35 mm² GE | `X2373*1V` | Hardware / Ethernet wake-up |

### Other `N8` connectors (ISTA)

| Connector | Assignment |
|---|---|
| **`A662*2B`** | AC mains to `X578` — P1 `L1` (6.0 BR/RT), P2 `L2` (6.0 SW), P3 `N` (6.0 BL/SW), P4 `L3` (6.0 GR), P0 Shield (`W9110.4`) |
| **`A662*3B`** | `!B+` (50.0 RT) → `Z4*1B` (heavy +12 V DC-DC output stud) |
| **`A662*4B`** | `!31` (50.0 SW) → `Z10*69B` (heavy LV DC-DC ground stud) |
| **`A662*8B`** | `31_PA` (6.0 BR) → `Z10*81B` (equipotential bonding ground) |
| **`A662*6B`** | HV DC main — P1 `HV+` (6.0 OR, via `Z17` `F01HV` 100 A), P2 `HV-` (6.0 OR) |
| **`A662*7B`** | HV DC branch — P1 `HV+` (6.0 OR), P2 `HV-` (6.0 OR) → `X44*1B` & `A192*2B` |

Charge-port lock actuator / lock-feedback and external AC inlet NTC circuits are **not** among the 22 populated `A662*1B` pins listed above. Those remain on the charge-port / `X578` side and still need a live bench check `[U]`.

---

## Quick Bench Wiring Checklist

| Mode | Minimum Physical Signals Required |
|---|---|
| **Base Wake & UDS** | `A662*1B` Pin **5** `KL30` (+12 V) and Pin **6** `KL31` (GND); `AE_CAN_FD` on Pins **13/14** (500k/2M CAN-FD + NM `0x510`); Pin **51** `ETH_WUP` if `0x510` alone does not wake `0x53A` |
| **LV DC-DC Only** | Base + **HV DC rail** on `A662*6B` (`200–470 V`) + **LV 12 V output stud** `A662*3B` / ground stud `A662*4B` (battery/load) + **HVIL loop bridged** + **Secondary Classic CAN** (500k, `0x3EB`) |
| **AC Charging (OBC)** | LV DC-DC signals + **AC Mains** on `A662*2B` (`L1/N/PE` or `L1/L2/L3/N/PE`) + **CP** Pin **19** (1 kHz PWM) + **PP** Pin **31** (`680 Ω` or `220 Ω` to PE) + **Charge-port lock actuator or spoofed lock-feedback switch** + **External AC inlet pin NTC(s)** (`10 kΩ` fixed resistor for ~25 °C) |

---

## 1. Always Required — Base Wake & Comms

| Signal | Electrical Requirement | Blocker Verdict | Firmware / Calibration Evidence |
|---|---|---|---|
| **KL30 (+12 V) & KL31 (GND)** | `A662*1B` Pin **5** (`!30<36` / KL30) and Pin **6** (`!31` / KL31). `12.0–14.5 V` nominal (operating window `8.0–18.175 V`) | **Hard blocker** (always) `[C]`/`[O]` | `swfk_000097c9 @ 0x01580292` (`8000 / 18175 mV`); LV DC-DC output clamp `11.0–15.5 V` in `FUN_01247a98` `[C]`. ISTA: Pin 5 from `F36` P23 (7.5 A), Pin 6 to `Z10*1B` (RHD) / `Z10*2B` (LHD) `[O]` |
| **`AE_CAN_FD` Bus** | `A662*1B` Pins **13** (`CAN-FD4H`) / **14** (`CAN-FD4L`) to A46 BCP. 500 kbps nominal / 2 Mbps data CAN-FD, 120 Ω termination; send NM **`0x510`** (unit replies **`0x53A`**; UDS `0x6F1 → 0x63A`) | **Hard blocker** (for wake & control) `[C]`/`[O]` | `M_CAN` `0xF7EE8000` (`ctrl=1`); `CanIf`/`CanNm` Rx `0x510` registered at `0x01036684` & `0x01039B50` `[C]`. ISTA names Pins 13/14 as CAN-FD4 to `A46*1B` P41/P42 (`AE_CAN_FD`) `[O]` |
| **Hardware Wake-Up Line (`KL15WUP` / `KL30F` / `WUP` / `ETH_WUP`)** | `A662*1B` Pin **51** `ETH_WUP`. Active wake edge on `WKPU_0` (`0xF7F98000`). Try `0x510` CAN NM first; if silent, apply `+12 V` via `1–10 kΩ` series resistor to Pin 51. Pin **38** `30C` (KL30C) is the switched/comfort +12 V supply | **Conditional** — may be needed alongside `0x510` `[I]`/`[O]` | `Icu_Config @ 0x01424800` enables **4 `WKPU` pins**: `WKPU_23` (`ch[4]`, `EcuM_WakeupSource=0x200`, callback `FUN_01369504 → uRam400a7341=1`, active-low read in `FUN_014b99b8`) and `WKPU_10/14/15` (`ch[5..7]`, `FUN_0137b730`) `[C]`. ISTA assigns Pin 51 as `ETH_WUP` `[O]`. MCU `WKPU_23` ↔ Pin 51 mapping still needs a live bench check `[U]` |

---

## 2. Required for LV DC-DC Only

| Signal | Electrical Requirement | Blocker Verdict | Firmware / Calibration Evidence |
|---|---|---|---|
| **HV DC Rail (`HV+` / `HV-`)** | **`200.0–470.0 V DC`** on `A662*6B` P1 `HV+` / P2 `HV-` (and branch `A662*7B`) | **Hard blocker** `[C]`/`[O]` | `97c9 @ 0x01584520` (`200.0 V`), `0x0159339C` (`470.0 V`), physical label `200-470V` `[C]`. ISTA: `A662*6B` via `Z17` `F01HV` 100 A `[O]` |
| **LV 12 V Power Output Stud & GND** | `A662*3B` `!B+` stud (`Z4*1B`) and `A662*4B` `!31` stud (`Z10*69B`), connected to 12 V battery or active load (`11.5–15.5 V`, fallback `14.30–14.50 V`, `254 A` max) | **Hard blocker** `[C]`/`[O]` | `FUN_01247a98`, `0x0158B544..88`, `0x015932D4` (`2540 × 0.1 A`) `[C]`. ISTA heavy DC-DC studs `[O]` |
| **Secondary Classic CAN** | **500 kbps Classic CAN**, 120 Ω termination; send **`0x3EB`** (E2E P01 `0x0E7A`, enable bits 2–4) | **Hard blocker** for commanded LV DC-DC `[C]` | `M_CAN` `0xFBEF0000` (`ctrl=2`); `FUN_01247a98` gates enable on `(uRam400b3252 & 0x001C) != 0` (`uRam0958b50a = 0x001C`) `[C]` |
| **HVIL (High-Voltage Interlock Loop)** | **Passive DC continuity / series interlock bridge** across HV connector HVIL pins (NOT an SPC58 85/100 Hz PWM loop) | **Bridge on bench** — likely hard blocker on DSP/PIC `[I]`/`[U]` | `Pwm_Config @ 0x0136ED30` has only **1** PWM output (`eMIOS_2`) and `Icu_Config @ 0x01424800` has only **1** PWM-measurement input (`eMIOS_13` = CP 1 kHz) `[C]`. No SPC58 HVIL PWM exists; bridge HVIL pins before applying HV and verify HVIL DID via UDS `0x22` `[U]` |
| **Crash / Pyro / E-Stop Pin** | None wired to SPC58 LV DC-DC handler; crash status is on CAN (`AE_CAN_FD`) | **Not required** as a physical pin for LV DC-DC `[C]`/`[I]` | `FUN_01247a98` does not gate on a dedicated hardware crash pin `[C]`; keep CAN crash/HV-off flags clear `[I]` |

*Confirmed NOT needed for LV DC-DC `[C]`*: AC mains, CP, PP, charge-port lock actuator/feedback, charge-port NTCs, PLC/CCS, LIN/LEDs.

---

## 3. Additional Physical Signals Required for AC Charging (OBC)

| Signal | Exact Electrical Requirement | Blocker Verdict | Firmware / Calibration Evidence |
|---|---|---|---|
| **AC Mains** | `A662*2B`: P1 `L1`, P2 `L2`, P3 `N`, P4 `L3`, P0 Shield. `100–240 Vrms`, `50/60 Hz`: **`L1 + N + PE`** (1-ph up to `32 A` / `7.4 kW`) or **`L1 + L2 + L3 + N + PE`** (3-ph up to `16 A`/ph / `11 kW`) | **Hard blocker** `[C]`/`[O]` | `97c9 @ 0x015897F4..0x01589830` (`16.0 A` 3-ph, `32.0 A` 1-ph), `0x015819CE` (`11000 W`) `[C]`. ISTA AC connector to `X578` `[O]` |
| **Control Pilot (CP)** | `A662*1B` Pin **19** `LD_CP` (shield Pin **18**). **`1 kHz` PWM** (`950.0–1050.0 Hz`), `-12 V` negative rail (`-14.0 V .. -2.0 V`).<br>States: **A** `10.0–13.0 V`, **B** `7.1–10.0 V`, **C** `4.1–7.0 V` (unit pulls B→C via internal S2), **D** `2.0–4.1 V`.<br>Duty: `8–10%` → `6 A`; `10–85%` → `0.6 × duty`; `85–96%` → `(duty − 64) × 2.5`; `96–97%` → `80 A` | **Hard blocker** `[C]`/`[O]` | `FUN_011dc34c` + `FUN_012d82b2`; `97c9 @ 0x01585E30..0x01585EFC`; `eMIOS_13` (`Icu ch[3]`) `[C]`. ISTA: Pin 19 to `X578` (`A655*1B` P9) `[O]` |
| **Proximity Pilot (PP)** | `A662*1B` Pin **31** `LD_PP`. Fixed resistor from PP pin to PE/GND:<br>`75–150 Ω` = `63 A`; **`150–330 Ω` = `32 A` (use `220 Ω`)**; **`330–1000 Ω` = `16 A` (use `680 Ω`)**; `1000–2700 Ω` = `13 A`; `> 2700 Ω` (open `> 7999 Ω`) = `0 A` | **Hard blocker** `[C]`/`[O]` | `FUN_012d82b2`; `97c9 @ 0x01593644..64` & `0x01585E3C..7C` `[C]`. ISTA: Pin 31 to `X578` (`A655*1B` P8) `[O]` |
| **Charge-Port Lock Actuator & Lock-Position Feedback** | H-bridge motor output + lock-position feedback switch (BMW SP21 charge-port actuator). Firmware retries **3 times** with `300–6000 ms` drive windows | **Hard blocker** for AC charging `[C]`/`[I]` | `97c9 @ 0x01585E08..24` (timers), `0x01585F40..41 = 3, 3` (retries), `0x01585F54..64 = 1` (active feature flags) read by `0x011DE000..0x011E0FFF` `[C]`. **Bench workaround**: plug in a real BMW lock actuator, or spoof the lock-feedback switch to "locked" when lock is commanded (confirm switch polarity/resistance via pinout or UDS DID `[U]`) |
| **External Temperature Sensors (AC Pin / Inlet NTCs)** | External AC charge-port pin NTC(s) — standard BMW SP21 **`10 kΩ @ 25 °C` NTC**. Use a **`10 kΩ` (or `12 kΩ`) fixed resistor** to mimic `20–25 °C`. Internal power-stage/coolant NTCs are already wired inside the sealed CCU housing | **Likely hard blocker / heavy derate** if open or shorted `[I]`/`[U]` | `97c9 @ 0x01585F30..33` (`90 / 100 / 90 / 96 °C` inlet derate/cutoff) & `0x01594AE0..B2C` (`80/90/110/140 °C`); 40 12-bit `SARADC` channels in `Adc_Config @ 0x014248E0..0x01424C3C` `[C]`. Verify exact pull-up & open-NTC verdict via UDS `0x22` on first power-up `[U]` |
| **DC Charge-Port / CCS / PLC** | Not needed for AC PWM charging | **Not required** `[C]` | `FUN_011dc34c` runs AC PWM cleanly at `8–97%` CP duty; PLC (`QCA7420`) is only entered on `3–7%` (5%) CP duty `[C]` |

---

## 4. Optional / Ignorable on Bench

| Signal / Interface | Why It Can Be Left Unconnected | Evidence |
|---|---|---|
| **Charge-Port LED Ring / `LINFlexD_0`** | Status indication only; does not inhibit LV DC-DC or AC OBC (non-blocking DTC at most). ISTA LIN is `A662*1B` Pin **50** `H_LIN_3` | `LINFlexD_0 @ 0xF7E90000` `[C]`/`[I]`; Pin 50 `[O]` |
| **Charge-Stop Button & Charge-Flap Switch** | User-convenience inputs; not required for commanded AC or LV DC-DC bench run | Non-blocking in `FUN_01247a98` & `FUN_011dc34c` `[I]` |
| **DC Fast-Charge / CCS Pins & `QCA7420` PLC** | ISO 15118 / DIN 70121 DC charging only (`3–7%` CP duty) | `FUN_011dc34c` `[C]` |
| **GB/T 27930 Aux CAN (`ctrl=0`) & XCP CAN** | China GB/T DC bus (`0xFBEE8000`, 250k) and factory calibration bus (`0xFBEEC000`) — unused on EU/WW AC & LV DC-DC | `CanIf` controller map `[C]` |
| **`0x035` Ambient Temp CAN Frame** | Missing `0x035` does not stop LV DC-DC or AC OBC (verify cold-curve current ceiling on live bench) | `97c9 @ 0x015850AC` `[C]`/`[I]` |
