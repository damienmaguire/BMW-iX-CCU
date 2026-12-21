# BMW iX CCU_01_EV (Panasonic 11 kW) — Physical Bench Signals Reference

**Target Hardware**: Panasonic BMW iX `CCU_01_EV` (`CCU110G-02`, `6144 5A5CA28`, `P/N: CE-CENBE1AED*`, `100–240 V ~ 50/60 Hz`, LV `15.5 V / 254 A`, HV `200–470 V / 42 A`)  
**Analyzed Firmware**: `swfl_0000cdec.bin.079_040_001` (ST SPC58 PowerPC VLE, `0x01000000..0x0157FFFF`) + `swfk_000097c9.bin.079_040_003` (`I20_AWD_WW_DYN_11KW_BEV`, aliased at `0x09580000..0x095BFFFF`), companion PIC `swfl_0000cded` & DSP `swfl_0000cdee`.

**Evidence Labels**: `[C]` confirmed in firmware/calibration, `[I]` inferred from BMW SP21 / firmware structure, `[H]` hypothesis, `[U]` undetermined (needs connector pinout or live bench UDS check).

---

## Quick Bench Wiring Checklist

| Mode | Minimum Physical Signals Required |
|---|---|
| **Base Wake & UDS** | `KL30` (+12 V), `KL31` (GND), `AE_CAN_FD` (500k/2M CAN-FD + NM `0x510`), plus hardware `WUP`/`KL15WUP` if `0x510` alone does not wake `0x53A` |
| **LV DC-DC Only** | Base + **HV DC rail** (`200–470 V`) + **LV 12 V output stud** (battery/load) + **HVIL loop bridged** + **Secondary Classic CAN** (500k, `0x3EB`) |
| **AC Charging (OBC)** | LV DC-DC signals + **AC Mains** (`L1/N/PE` or `L1/L2/L3/N/PE`) + **CP** (1 kHz PWM) + **PP** (`680 Ω` or `220 Ω` to PE) + **Charge-port lock actuator or spoofed lock-feedback switch** + **External AC inlet pin NTC(s)** (`10 kΩ` fixed resistor for ~25 °C) |

---

## 1. Always Required — Base Wake & Comms

| Signal | Electrical Requirement | Blocker Verdict | Firmware / Calibration Evidence |
|---|---|---|---|
| **KL30 (+12 V) & KL31 (GND)** | `12.0–14.5 V` nominal (operating window `8.0–18.175 V`) | **Hard blocker** (always) `[C]` | `swfk_000097c9 @ 0x01580292` (`8000 / 18175 mV`); LV DC-DC output clamp `11.0–15.5 V` in `FUN_01247a98` `[C]` |
| **`AE_CAN_FD` Bus** | 500 kbps nominal / 2 Mbps data CAN-FD, 120 Ω termination; send NM **`0x510`** (unit replies **`0x53A`**; UDS `0x6F1 → 0x63A`) | **Hard blocker** (for wake & control) `[C]` | `M_CAN` `0xF7EE8000` (`ctrl=1`); `CanIf`/`CanNm` Rx `0x510` registered at `0x01036684` & `0x01039B50` `[C]` |
| **Hardware Wake-Up Line (`KL15WUP` / `KL30F` / `WUP`)** | Active wake edge on `WKPU_0` (`0xF7F98000`). Try `0x510` CAN NM first; if silent, apply `+12 V` via `1–10 kΩ` series resistor to BMW `WUP` pin | **Conditional** — may be needed alongside `0x510` `[I]`/`[U]` | `Icu_Config @ 0x01424800` enables **4 `WKPU` pins**: `WKPU_23` (`ch[4]`, `EcuM_WakeupSource=0x200`, callback `FUN_01369504 → uRam400a7341=1`, active-low read in `FUN_014b99b8`) and `WKPU_10/14/15` (`ch[5..7]`, `FUN_0137b730`) `[C]`. Exact connector pin mapping of `WKPU_23` (`WUP` vs CAN `INH` vs `CP` wake) needs pinout/bench check `[U]` |

---

## 2. Required for LV DC-DC Only

| Signal | Electrical Requirement | Blocker Verdict | Firmware / Calibration Evidence |
|---|---|---|---|
| **HV DC Rail (`HV+` / `HV-`)** | **`200.0–470.0 V DC`** | **Hard blocker** `[C]` | `97c9 @ 0x01584520` (`200.0 V`), `0x0159339C` (`470.0 V`), physical label `200-470V` `[C]` |
| **LV 12 V Power Output Stud & GND** | Connected to 12 V battery or active load (`11.5–15.5 V`, fallback `14.30–14.50 V`, `254 A` max) | **Hard blocker** `[C]` | `FUN_01247a98`, `0x0158B544..88`, `0x015932D4` (`2540 × 0.1 A`) `[C]` |
| **Secondary Classic CAN** | **500 kbps Classic CAN**, 120 Ω termination; send **`0x3EB`** (E2E P01 `0x0E7A`, enable bits 2–4) | **Hard blocker** for commanded LV DC-DC `[C]` | `M_CAN` `0xFBEF0000` (`ctrl=2`); `FUN_01247a98` gates enable on `(uRam400b3252 & 0x001C) != 0` (`uRam0958b50a = 0x001C`) `[C]` |
| **HVIL (High-Voltage Interlock Loop)** | **Passive DC continuity / series interlock bridge** across HV connector HVIL pins (NOT an SPC58 85/100 Hz PWM loop) | **Bridge on bench** — likely hard blocker on DSP/PIC `[I]`/`[U]` | `Pwm_Config @ 0x0136ED30` has only **1** PWM output (`eMIOS_2`) and `Icu_Config @ 0x01424800` has only **1** PWM-measurement input (`eMIOS_13` = CP 1 kHz) `[C]`. No SPC58 HVIL PWM exists; bridge HVIL pins before applying HV and verify HVIL DID via UDS `0x22` `[U]` |
| **Crash / Pyro / E-Stop Pin** | None wired to SPC58 LV DC-DC handler; crash status is on CAN (`AE_CAN_FD`) | **Not required** as a physical pin for LV DC-DC `[C]`/`[I]` | `FUN_01247a98` does not gate on a dedicated hardware crash pin `[C]`; keep CAN crash/HV-off flags clear `[I]` |

*Confirmed NOT needed for LV DC-DC `[C]`*: AC mains, CP, PP, charge-port lock actuator/feedback, charge-port NTCs, PLC/CCS, LIN/LEDs.

---

## 3. Additional Physical Signals Required for AC Charging (OBC)

| Signal | Exact Electrical Requirement | Blocker Verdict | Firmware / Calibration Evidence |
|---|---|---|---|
| **AC Mains** | `100–240 Vrms`, `50/60 Hz`: **`L1 + N + PE`** (1-ph up to `32 A` / `7.4 kW`) or **`L1 + L2 + L3 + N + PE`** (3-ph up to `16 A`/ph / `11 kW`) | **Hard blocker** `[C]` | `97c9 @ 0x015897F4..0x01589830` (`16.0 A` 3-ph, `32.0 A` 1-ph), `0x015819CE` (`11000 W`) `[C]` |
| **Control Pilot (CP)** | **`1 kHz` PWM** (`950.0–1050.0 Hz`), `-12 V` negative rail (`-14.0 V .. -2.0 V`).<br>States: **A** `10.0–13.0 V`, **B** `7.1–10.0 V`, **C** `4.1–7.0 V` (unit pulls B→C via internal S2), **D** `2.0–4.1 V`.<br>Duty: `8–10%` → `6 A`; `10–85%` → `0.6 × duty`; `85–96%` → `(duty − 64) × 2.5`; `96–97%` → `80 A` | **Hard blocker** `[C]` | `FUN_011dc34c` + `FUN_012d82b2`; `97c9 @ 0x01585E30..0x01585EFC`; `eMIOS_13` (`Icu ch[3]`) `[C]` |
| **Proximity Pilot (PP)** | Fixed resistor from PP pin to PE/GND:<br>`75–150 Ω` = `63 A`; **`150–330 Ω` = `32 A` (use `220 Ω`)**; **`330–1000 Ω` = `16 A` (use `680 Ω`)**; `1000–2700 Ω` = `13 A`; `> 2700 Ω` (open `> 7999 Ω`) = `0 A` | **Hard blocker** `[C]` | `FUN_012d82b2`; `97c9 @ 0x01593644..64` & `0x01585E3C..7C` `[C]` |
| **Charge-Port Lock Actuator & Lock-Position Feedback** | H-bridge motor output + lock-position feedback switch (BMW SP21 charge-port actuator). Firmware retries **3 times** with `300–6000 ms` drive windows | **Hard blocker** for AC charging `[C]`/`[I]` | `97c9 @ 0x01585E08..24` (timers), `0x01585F40..41 = 3, 3` (retries), `0x01585F54..64 = 1` (active feature flags) read by `0x011DE000..0x011E0FFF` `[C]`. **Bench workaround**: plug in a real BMW lock actuator, or spoof the lock-feedback switch to "locked" when lock is commanded (confirm switch polarity/resistance via pinout or UDS DID `[U]`) |
| **External Temperature Sensors (AC Pin / Inlet NTCs)** | External AC charge-port pin NTC(s) — standard BMW SP21 **`10 kΩ @ 25 °C` NTC**. Use a **`10 kΩ` (or `12 kΩ`) fixed resistor** to mimic `20–25 °C`. Internal power-stage/coolant NTCs are already wired inside the sealed CCU housing | **Likely hard blocker / heavy derate** if open or shorted `[I]`/`[U]` | `97c9 @ 0x01585F30..33` (`90 / 100 / 90 / 96 °C` inlet derate/cutoff) & `0x01594AE0..B2C` (`80/90/110/140 °C`); 40 12-bit `SARADC` channels in `Adc_Config @ 0x014248E0..0x01424C3C` `[C]`. Verify exact pull-up & open-NTC verdict via UDS `0x22` on first power-up `[U]` |
| **DC Charge-Port / CCS / PLC** | Not needed for AC PWM charging | **Not required** `[C]` | `FUN_011dc34c` runs AC PWM cleanly at `8–97%` CP duty; PLC (`QCA7420`) is only entered on `3–7%` (5%) CP duty `[C]` |

---

## 4. Optional / Ignorable on Bench

| Signal / Interface | Why It Can Be Left Unconnected | Evidence |
|---|---|---|
| **Charge-Port LED Ring / `LINFlexD_0`** | Status indication only; does not inhibit LV DC-DC or AC OBC (non-blocking DTC at most) | `LINFlexD_0 @ 0xF7E90000` `[C]`/`[I]` |
| **Charge-Stop Button & Charge-Flap Switch** | User-convenience inputs; not required for commanded AC or LV DC-DC bench run | Non-blocking in `FUN_01247a98` & `FUN_011dc34c` `[I]` |
| **DC Fast-Charge / CCS Pins & `QCA7420` PLC** | ISO 15118 / DIN 70121 DC charging only (`3–7%` CP duty) | `FUN_011dc34c` `[C]` |
| **GB/T 27930 Aux CAN (`ctrl=0`) & XCP CAN** | China GB/T DC bus (`0xFBEE8000`, 250k) and factory calibration bus (`0xFBEEC000`) — unused on EU/WW AC & LV DC-DC | `CanIf` controller map `[C]` |
| **`0x035` Ambient Temp CAN Frame** | Missing `0x035` does not stop LV DC-DC or AC OBC (verify cold-curve current ceiling on live bench) | `97c9 @ 0x015850AC` `[C]`/`[I]` |
