# BMW iX Gen 5 CCU Bench Tool

A simple Python bench tool and browser dashboard to wake, inspect, and run Gen 5 BMW iX Combined Charging Units (CCU) on the bench:
- **12 V DC-DC converter** (up to 15.5 V / 254 A)
- **AC on-board charger** (11 kW Panasonic `CCU_01` or 22 kW Delta `CCU_02`)
- **Standalone CCS DC fast-charge** BMS emulation (DIN 70121 / ISO 15118-2 EIM, no BMW OEM backend or Plug&Charge certs needed)

No SecOC keys are needed to run the LV DC-DC, AC charger, or DIN 70121 / EIM CCS on the bench.

---

## Telling the Two Units Apart

There are two BMW iX CCU hardware versions. This tool supports both via `--variant` and **defaults to `ccu01` (Panasonic 11 kW)**.

| Variant | Maker | Model on Label | AC Power | LV DC-DC | HV DC |
|---|---|---|---|---|---|
| **`ccu01` (default)** | **Panasonic** | `CCU110G-02` (e.g. `6144 5A5CA28`) | **11 kW** (16 A/ph 3-ph, 32 A 1-ph) | 11.5–15.5 V, 254 A max | 200–470 V, 42 A max |
| **`ccu02`** | **Delta Energy Systems** | `CCU220G-01` | **22 kW** (32 A/ph) / 11 kW | 11.0–15.5 V, 247 A max | 200–470 V |

### Panasonic 11 kW (`CCU_01_EV` / `CCU110G-02`)
Look for **PANASONIC** and **`CCU110G-02`** on the label:

![Panasonic CCU_01_EV label closeup](docs/images/ccu01_panasonic_label.png)

![Panasonic CCU_01_EV whole unit](docs/images/ccu01_panasonic_unit.png)

### Delta 22 kW (`CCU_02_EV` / `CCU220G-01`)
Look for **Delta** / **`CCU220G-01`** on the label:

![Delta CCU_02_EV label](docs/images/ccu02_delta_label.jpg)

---

## Physical Bench Wiring Checklist

> **High-voltage safety**: HV DC (200–500 V) and AC mains are lethal. Connect and bleed liquid cooling before sustained power runs (>1 kW).

| Bench Mode | What You Need Wired |
|---|---|
| **1. Base Wake & UDS** | **12 V power** on `A662*1B` Pin **5** (KL30 +12 V) and Pin **6** (KL31 GND) + **`AE_CAN_FD`** on Pins **13/14** (CAN-FD 500k/2M, 120 Ω terminated). If `0x510` alone does not wake `0x53A`, apply +12 V through a 1–10 kΩ resistor to Pin **51** `ETH_WUP`. |
| **2. LV DC-DC Only** | Base Wake + **HV DC rail** (200–470 V) on `A662*6B` + **12 V battery/load** on LV stud `A662*3B` / ground stud `A662*4B` + **HVIL loop bridged** + **Secondary Classic CAN** (500k, 120 Ω terminated, carries `0x3EB`). *No AC mains, CP, PP, lock, or NTCs needed.* |
| **3. AC Charging (OBC)** | LV DC-DC wiring + **AC mains** on `A662*2B` (L1/N/PE or 3-ph L1/L2/L3/N/PE) + **CP** on Pin **19** (1 kHz PWM) + **PP** on Pin **31** to PE (`680 Ω` = 16 A, `220 Ω` = 32 A) + **charge-port lock actuator or spoofed lock switch** + **`10 kΩ` resistor** on external AC inlet NTC pins (~25 °C). |
| **4. CCS DC Fast Charge** | Base Wake + **HVIL bridged** + **short twisted CP + PE** (carries 5% PWM + PLC RF) + **PP** + **CCS inlet lock & feedback** + **`10 kΩ` resistors** on DC+ and DC- pin NTCs. **Important**: the CCU does **not** drive external HV DC contactors — your VCU/BMS must close them during PreCharge (`|EVSE_V - Pack_V| < 20 V`) and open them after current drops below 5 A. |

### CCU `A662*1B` 58-pin LV connector pinout

BMW ISTA mating-face pinout for Combined Charging Unit **`N8`**, connector **`A662*1B`** (BMW PN `8526162` / `12528526161`). The diagram looks into the CCU male header from outside (wire-entry side of the female harness plug). Full pin table: [docs/ccu01/CCU01_PHYSICAL_SIGNALS.md](docs/ccu01/CCU01_PHYSICAL_SIGNALS.md). Printable / downloadable PDF: [docs/images/bmw_ix_ccu_a662_1b_pinout_mating_face.pdf](docs/images/bmw_ix_ccu_a662_1b_pinout_mating_face.pdf).

![BMW iX CCU N8 A662*1B 58-pin mating-face pinout](docs/images/bmw_ix_ccu_a662_1b_pinout_mating_face.png)

---

## 3D CAD / Packaging Envelope

Photo-estimated packaging model of the CCU housing, connectors, coolant ports, and mounting feet. Dimensions are **±10–15%** and should be checked with a tape measure. FreeCAD edit instructions, the STEP export, and the salvage photo sheet live in [`cad/`](cad/).

![BMW iX CCU 4-view 3D CAD preview](cad/bmw_ix_ccu_3d_preview.png)

---

## Quick Start (Linux / SocketCAN)

Bring up `can0` (`AE_CAN_FD`, CAN-FD + BRS required):

```bash
sudo ip link set can0 up type can bitrate 500000 sample-point 0.8125 dbitrate 2000000 dsample-point 0.60 fd on
```

Bring up `can1` (`SEC_CAN`, Classic CAN for LV DC-DC `0x3EB`):

```bash
sudo ip link set can1 up type can bitrate 500000
```

Listen only (default — transmits nothing):

```bash
python3 ccu_bench.py --listen
```

Wake the unit and read its software version & DTCs over UDS (`0x6F1 -> 0x63A`):

```bash
python3 ccu_bench.py --uds-id
```

Try it with no CAN hardware using the built-in simulator:

```bash
python3 ccu_bench.py --uds-id --mock
```

Read the key bench DIDs and active DTCs (with plain-English fault groups):

```bash
python3 ccu_bench.py --uds-sweep
```

Full DID / DTC / inlet NTC / telemetry notes: [docs/ccu01/CCU01_UDS_AND_TELEMETRY.md](docs/ccu01/CCU01_UDS_AND_TELEMETRY.md)

Interactive bench shell (starts in safe standby; unlock only what you need):

```bash
python3 ccu_bench.py --interactive --allow-dcdc --allow-obc --allow-ccs
```

Launch the browser dashboard on port **8767** (demo mode, no hardware):

```bash
python3 ccu_dash.py --demo
```

The dashboard has a **Diagnostics** panel: identify the ECU, read and clear fault codes (with a confirm step), read any single DID in hex, and run the bench DID sweep with a filter, copy-report and JSON download. In `--demo` mode it shows sample answers, so you can try it without hardware.

Launch the browser dashboard on live SocketCAN (starts LISTEN-ONLY until you click **Arm TX**):

```bash
python3 ccu_dash.py --ae-can can0 --sec-can can1
```

Run the test suite:

```bash
pytest -v
```

*(Add `--variant ccu02` to any command above for a Delta `CCU220G-01` unit.)*

---

## DBC Files & Reverse-Engineering Findings

- **3D CAD / packaging envelope**: [`cad/`](cad/) (parametric FreeCAD model, STEP export, preview, and photo sheet)
- **DBC files**: [`dbc/bmw_ix_ccu01.dbc`](dbc/bmw_ix_ccu01.dbc) (Panasonic 11 kW) and [`dbc/bmw_ix_ccu02.dbc`](dbc/bmw_ix_ccu02.dbc) (Delta 22 kW)
- **Panasonic 11 kW (`CCU_01_EV`) notes**:
  - [Overview & variant matrix](docs/ccu01/README.md)
  - [Bench CAN spec](docs/ccu01/CCU01_BENCH_CAN_SPEC.md)
  - [Physical bench signals & `A662*1B` pinout](docs/ccu01/CCU01_PHYSICAL_SIGNALS.md)
  - [Standalone CCS DC fast-charging analysis](docs/ccu01/CCU01_CCS_ANALYSIS.md)
  - [Limits & sensors](docs/ccu01/CCU01_LIMITS_AND_SENSORS.md)
  - [Audit passes](docs/ccu01/CCU01_AUDIT_PASSES.md)
- **Delta 22 kW (`CCU_02_EV`) notes**:
  - [Overview](docs/ccu02/README.md)
  - [Bench CAN spec](docs/ccu02/CCU02_BENCH_CAN_SPEC.md)
  - [Limits & sensors](docs/ccu02/CCU02_LIMITS_AND_SENSORS.md)
  - [Audit passes](docs/ccu02/CCU02_AUDIT_PASSES.md)

---

## License

Licensed under the **GNU General Public License v3.0 (GPL-3.0)** — see [LICENSE](LICENSE).
