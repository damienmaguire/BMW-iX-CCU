# BMW iX CCU_02_EV — Limits, Power Ratings & Sensors (Matched Calibration)

All firmware limits below were re-verified directly against **byte-exact matched calibration files `swfk_0000a063..a06a.bin.079_210_063`** (`0x09500000..0x0953FFBF`, 262,080 B) paired with `swfl_0000a060.bin.079_210_061`.

> **Pass 4 Calibration Alignment Correction `[C]`**: Earlier Pass 1–3 analysis used `swfl_0000a43b/c.bin.079_200_000`, which belongs to `a060.079_200_001` and was shifted by `+0x3C..+0x60` bytes relative to `a060.079_210_061`. In particular, `0x095166E8` (previously reported as `20,000 W` in `FUN_0945E254`) is actually `0.0` in the matched `swfk_0000a063..a06a` calibrations, and all boolean flag bytes (`0x09508E1B=1`, `0x09508E24=1`, `0x09516744..46=0`) now align cleanly as `0`/`1`. All values below come from the matched `a063` (22 kW) and `a068` (11 kW) calibrations with exact code-reader addresses.

---

## 1. Power Output Summary — Label `[O]` vs Matched Firmware `[C]`

| Subsystem / Parameter | Damien's Unit Label (`5A5CA28`) `[O]` | `swfk_0000a063` (22 kW Cal) `[C]` | `swfk_0000a068` (11 kW Cal) `[C]` | Firmware Address & Reader `[C]` |
|---|---|---|---|---|
| **HV DC Output Voltage** | `200–470 V` | `200.0 – 470.0 V` | `200.0 – 470.0 V` | `0x0950049C` (`0x092f3276`), `0x095005D8` (`0x092f579a`) |
| **HV DC Output Current** | `42 A Max` (~19.7 kW @ 470 V) | Power-capped (no `42.0` float) | Power-capped (no `42.0` float) | Verified via full float32 scan of `a063`/`a068` |
| **AC Input Max Current / Phase** | `100–240 V ~ 50/60 Hz` | **`32.0 A`** (22 kW 3-ph) | **`16.0 A`** (11 kW 3-ph) | `0x09507BF4` (`FUN_09363752`), `0x0950A34C` |
| **OBC Stage / Mode Power Limit** | — | **`11,000.0 W`** | **`5,500.0 W`** | `0x0950A12C` (`0x093abd0e` in `FUN_093ab044`) |
| **OBC 1-Phase 32 A Power Limit** | — | **`7,400.0 W`** | **`7,400.0 W`** | `0x0950A3B4` (`0x093aee9c`) |
| **Upper Power / Saturation Cap** | — | `20,000.0` | `20,000.0` | `0x09504B98` (`0x0931b61c`), `0x095058D4` (`0x09327646`), `0x09509160` (`0x0938f22c`) |
| **LV DC-DC Voltage Range (`u16/64`)** | `15.5 V` | **`11.00 – 15.50 V`** (fallback `14.50 V`, alt min `11.50 V`) | **`11.00 – 15.50 V`** (fallback `14.50 V`) | `0x09508DBE/C4/A8/D4` (`FUN_0938b0b8`) |
| **LV DC-DC Voltage Range (`float32`)** | `15.5 V` | **`12.80 – 15.50 V`** (default `13.80 V`) | **`12.80 – 15.50 V`** (default `13.80 V`) | `0x09508DF4/E00/DEC` (`FUN_0938b0b8`) |
| **LV DC-DC Available Power (CAN 20 W/LSB)** | `15.5 V × 254 A = 3.94 kW` peak | **`2,800.0 W`** max / **`2,500.0 W`** fallback | **`2,400.0 W`** max / **`2,100.0 W`** fallback | `0x0950E490` / `0x0950E494` (`FUN_093ec942`, `× 0.05`) |
| **Secondary Power Limit Pair** | — | `3,250.0 W` / `2,710.0 W` | `2,620.0 W` / `2,174.0 W` | `0x09510ABC` / `0x09510AC0` (`0x0941ca86`) |
| **Bidirectional Current Limits** | `254 A Max` (DC Output 1) | **`+430.0 / -380.0 A`** (alt `+390 / -365 A`) | **`+247.0 / -247.0 A`** (alt `±247.0 A`) | `0x095149EC..F8` (`FUN_0945e646`) |

**Calibration Variant Mapping (`swfk_0000a063..a06a.bin.079_210_063`) `[C]`**:
- **22 kW (32 A/ph) calibrations**: `a063`, `a064`, `a065`, `a066`, `a067`, `a069`.
- **11 kW (16 A/ph) calibrations**: `a068`, `a06a` (note: `a068`'s `±247 A` / `15.5 V` / `200–470 V` envelope matches Damien's `5A5CA28` label closely `[I]`).

---

## 2. IEC 61851-1 Control Pilot (CP) & Proximity Pilot (PP) `[C]`

- **Control Pilot (CP)** (`FUN_092F8AF8`): Standard IEC 61851-1 1 kHz PWM pilot evaluation (State A +12 V unplugged, State B +9 V connected, State C +6 V charging ready, -12 V diode check).
- **Proximity Pilot (PP) Resistor Windows** (verified in matched `a063`/`a068` at `0x09500864..0x09500898`):
  - `190 – 250 Ω` (32 A cable, nominal 220 Ω)
  - `790 Ω` upper bound (20 A cable, nominal 680 Ω)
  - `1,280 – 1,730 Ω` (13 A cable, nominal 1,500 Ω)

---

## 3. Thermal Derating & Cooling `[C]`/`[I]`

- **Coolant / Power-Stage Derating Axis** (verified in matched `a063`/`a068` at `0x09500D68..0x09500D80`): monotonic breakpoints at **`80.0 / 85.0 / 90.0 / 95.0 / 98.0 / 100.0 °C`** (secondary ramp at `50.0 / 55.0 / 67.0 °C`).
- **Bench requirement `[I]`**: Connect and bleed liquid cooling before sustained DC-DC (>1 kW) or AC charging tests.

---

## 4. Interlocks & Two-Manufacturer Hardware Note `[O]`/`[C]`/`[X]`

- **HVIL (High-Voltage Interlock Loop)**: Standard BMW HV connector interlock; open HVIL inhibits HV power stages `[I]` — confirm physical pinout and UDS HVIL status DID before applying HV `[X]`.
- **QCA7000 HomePlug GreenPHY PLC Modem**: Embedded in `swfl_0000a060` (for ISO 15118 / DIN 70121 DC fast-charge); not required for basic IEC 61851-1 AC PWM charging or LV DC-DC `[I]`.
- **Two Manufacturers in BMW I020 PSdZData**:
  - **`CCU_02_EV`** (`swfl_0000a060`, ST SPC58 `0x08FE0000`) contains `"Delta Energy Systems"` QCA7000 PIB strings `[C]`.
  - **`CCU_01_EV`** (`swfl_0000cdec`, PowerPC VLE `0x01000000`, string `"CCU-01"`) is a completely separate hardware/firmware build `[C]`.
  - Damien's `5A5CA28` (`CCU110G-02`) is labeled **Panasonic Automotive Systems Europe GmbH** `[O]`. Confirm its running SWFL via UDS `0x6F1 -> 0x63A` before applying HV/AC power `[X]`.

---

## Pass 10 Additions — CP/PP Bands & -20 C kW Clarification [C]

### Ambient fd44 is NOT a kW ceiling [C]
Cold-curve max uRam4007fd44 (866 a068 / 693 a063) only feeds FUN_0930CC48 status (fd44/20 vs 25). It does not enter FUN_09363752. Rated OBC power/current unchanged: 11 kW / 16 A (a068), 22 kW / 32 A (a063).

### IEC 61851-1 PP resistance -> ampacity (FUN_092F8AF8, cal 0x09500880..) [C]
| PP Ohm band | Ampacity code |
|---|---|
| 75 – 150 | 63 A |
| 150 – 330 | 32 A |
| 330 – 1000 | 16 A |
| 1000 – 2700 | 13 |
| else | 0 (no cable) |

### CP duty -> available current [C]
8–10% -> 6 A; 10–85% -> 0.6×duty; 96–97% -> 80 A; invalid -> 0. LV DC-DC ignores CP/PP.

### LV enable mask [C]
UNK_09508d80 = 0x001C on a063/a068 — any of bits 2–4 enables when valid flag set.

