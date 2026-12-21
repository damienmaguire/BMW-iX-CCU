# BMW iX CCU_01_EV (Panasonic 11 kW) — Calibration Limits & Sensors

**Matched Calibrations `[C]`**:
- `swfk_000097c9.bin.079_040_003` — `I20_AWD_WW_DYN_11KW_BEV` (`0x01580000..0x015BFFFF`, 262,096 B)
- `swfk_000097d0.bin.079_040_003` — `I20_AWD_WW_TOP_11KW_BEV` (`0x01580000..0x015BFFFF`, 7,824 differing bytes vs `97c9`)
- `swfl_0000cdef.bin.079_010_040` — Delivery dataset + QCA7420 HomePlug GreenPHY PLC PIB (`PIB-QCA7420-1.1.0.727-02-FINAL`)
- Main app `swfl_0000cdec` directly references `0x01580000..0x015BFFFF` via 303 confirmed flash pointers (e.g. `0x010345B4 -> 0x01580000`).

---

## 1. Power, Voltage & Current Limits (`swfk_000097c9`) `[C]`

| Subsystem | Parameter | Value | Calibration Address / Source | Label |
|---|---|---|---|---|
| **OBC AC Input** | 3-Phase Rated Current (L1/L2/L3) | **`16.0 A` / phase** (11.04 kW @ 230 Vrms) | `0x01580074`, `0x01580084`, `0x01580094`; `0x015897F4`, `0x0158980C..14` | `[C]` |
| **OBC AC Input** | 1-Phase / Split-Phase Max Current | **`32.0 A`** (7.4 kW @ 230 Vrms) | `0x01589808`, `0x01589830` | `[C]` |
| **OBC AC Input** | Mode-2 Cable Limit | **`13.0 A`** | `0x01589880`, `0x01589884` | `[C]` |
| **OBC AC Input** | Minimum AC Current | **`4.0 A`** (IEC 61851-1 min 6 A CP) | `0x015897F8..00`, `0x01589854` (`6.0`) | `[C]` |
| **OBC AC Power** | Rated AC Power | **`11,000 W`** (11 kW) | `u16 11000` @ `0x015819CE`, `0x01581A74`, `0x01581ABA` | `[C]` |
| **OBC HV DC Output** | Operating Voltage Range | **`200.0 – 470.0 V`** | `470.0 V` @ `0x0159339C`, `200.0 V` @ `0x01584520`, label `200-470V` | `[C]`/`[O]` |
| **OBC HV DC Output** | Max HV DC Current | **`42 A`** | Physical unit label (`DC OUTPUT 2: 200-470V 42A Max`) | `[O]` |
| **LV DC-DC Output** | Max Voltage Ceiling | **`15.500 V`** | `0x0158B580`, `0x0158B588` (matches label `15.5V`) | `[C]`/`[O]` |
| **LV DC-DC Output** | Nominal / Fallback Voltage | **`14.500 V`** | `0x0158B590`, `0x01584F64` | `[C]` |
| **LV DC-DC Output** | Standby / Float Thresholds | **`13.797 V` / `12.797 V`** | `0x0158B574`, `0x0158B57C` | `[C]` |
| **LV DC-DC Output** | Min Voltage Floor | **`11.500 V`** (low clamp `11.000 V`) | `0x0158B584`, `0x0158B594`; `0x0158C8AC` | `[C]` |
| **LV DC-DC Output** | Max Output Current | **`254.0 A`** (~3.6 kW @ 14.2 V) | `u16 2540` @ `0x015932D4`, `0x01593584` (matches label `254A Max`) | `[C]`/`[O]` |

---

## 2. IEC 61851-1 Proximity Pilot (PP) Resistance Thresholds `[C]`

Confirmed directly in `swfk_000097c9` at `0x01593630..0x01593664`:
- **`75.0 Ω` – `150.0 Ω`** (`0x01593648`, `0x01593644`, `0x01593658`): **63 A cable**
- **`150.0 Ω` – `330.0 Ω`** (`0x01593654`, `0x01593660`): **32 A cable**
- **`330.0 Ω` – `1000.0 Ω`** (`0x01593650`, `0x0159365C`): **16 A cable** (recommended bench resistor: **`680 Ω`** for 16 A / 11 kW or **`220 Ω`** for 32 A)
- **`1000.0 Ω` – `2700.0 Ω`** (`0x0159364C`): **13 A cable**
- **`> 2700.0 Ω`**: No cable / open circuit

---

## 3. Companion Sub-Processors & Thermal Fallback Notes
- **Multi-MCU Architecture `[C]`**: Unlike Delta's `CCU_02_EV`, Panasonic's `CCU_01_EV` ships four coordinated firmware images:
  1. `swfl_0000cdec` — Main ST SPC58 PowerPC VLE AUTOSAR host (CAN-FD, SecOC, E2E, UDS, state machines).
  2. `swfl_0000cded` (29,696 B) — `Programmstand PIC SP21 SC Pana LEV4VEZ` (auxiliary supervisor PIC).
  3. `swfl_0000cdee` (245,760 B) — `Programmstand DSP SP21 SC LEV4VEZ` (power-stage digital control DSP).
  4. `swfl_0000cdef` / `swfk_000097c9` — Calibration dataset + Qualcomm `QCA7420` HomePlug GreenPHY PLC PIB (ISO 15118 DC fast charging — not needed for AC or LV DC-DC bench operation).
- **Missing `0x035` Ambient Temperature `[C]`/`[I]`**: Calibration contains `-20.0 °C` cold-temperature curve breakpoints (`0x015850AC`, `0x015850EC`). As on `CCU_02_EV`, omitting `0x035` does not stop AC charging or affect the LV DC-DC; verify actual bench current ceiling once powered `[X]`.
