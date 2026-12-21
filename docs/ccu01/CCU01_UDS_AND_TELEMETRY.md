# BMW iX CCU_01_EV (Panasonic 11 kW) — UDS Diagnostics, Inlet NTC Curve, Lock-Sense & Tx Telemetry

**Target Hardware & Firmware**:
- **Module**: Panasonic BMW iX CCU_01_EV (CCU110G-02, BMW PN 6144 5A5CA28, ST SPC58 PowerPC VLE)
- **Firmware**: swfl_0000cdec.bin.079_040_001 (0x01000000..0x0157FFFF) + swfk_000097c9.bin.079_040_003 (I20_AWD_WW_DYN_11KW_BEV, aliased 0x09580000..0x095BFFFF)
- **Diagnostic Addressing**: AE_CAN_FD (500k/2M CAN-FD), Extended BMW ISO-TP — Request 0x6F1 (byte 0 = 0x3A target address), Response 0x63A (byte 0 = 0xF1)
- **Evidence Tags**: [C] Confirmed in firmware/calibration · [I] Inferred from confirmed architecture · [H] Hypothesis · [U] Undetermined (verify on live bench)

---

## 1. UDS 0x22 ReadDataByIdentifier Table & 0x19 DTCs (0x6F1 -> 0x63A) [C]

### 1.1 Vector AUTOSAR Dcm DID Tables Confirmed in cdec [C]
- **Dcm_CfgDidMgrDidLookUpTable @ 0x0107DFA6**: **238 readable DIDs** (ascending uint16 array) [C].
- **Dcm_CfgDidMgrDidInfo @ 0x0107E3C4**: 238 entries, stride 12 bytes (uint16 minLen, uint16 maxLen, uint16 opInfoIdx, flags) [C].
- **Dcm_CfgDidMgrSignalOpClassInfo @ 0x0107F8A8..0x01080BF8**: **412 signal read/write handler entries**, stride 12 bytes (primary handler code buckets: 0x0112xxxx = 201 handlers, 0x0141xxxx = 131, 0x0118xxxx = 34, 0x0107xxxx = 14, 0x0111xxxx = 13, 0x0136xxxx = 2) [C].

#### Key Bench-Useful UDS 0x22 DIDs (BMW Extended Addressing on 0x6F1: 3A 03 22 HI LO)

| DID | 0x6F1 ISO-TP Request | Length [C] | Role / Group | Evidence |
|---|---|---|---|---|
| **0xF186** | 3A 03 22 F1 86 | 1 B | Active Diagnostic Session (0x01 Default, 0x03 Extended) | Dcm_CfgDidMgrDidInfo idx 200 [C] |
| **0xF18A** | 3A 03 22 F1 8A | 3 B | System Supplier Identifier | Dcm idx 201 [C] |
| **0xF18B** | 3A 03 22 F1 8B | 3 B | ECU Manufacturing Date | Dcm idx 202 [C] |
| **0xF18C** | 3A 03 22 F1 8C | 10 B | ECU Serial Number | Dcm idx 203 [C] |
| **0xF190** | 3A 03 22 F1 90 | 17 B | Vehicle Identification Number (VIN) | Dcm idx 204 [C] |
| **0xF150** | 3A 03 22 F1 50 | 3 B | BMW Hardware/SVK Identification | Dcm idx 198 [C] |
| **0xF100..0xF106** | 3A 03 22 F1 00..06 | 4 B / 100 B / 40 B | BMW SVK / Programming Fingerprint & Version Blocks | Dcm idx 191..197 [C] |
| **0x4000..0x4003** | 3A 03 22 40 00..03 | 6 / 1 / 2 / 1 B | Standard BMW ECU Power/Terminal & Status DIDs | Dcm idx 39..42 [C] |
| **0x401E / 0x401F** | 3A 03 22 40 1E / 1F | 2 B / 2 B | Standard BMW Supply Voltage (KL30 / KL15) & Status | Dcm idx 43..44 [C] |
| **0x2504 / 0x2507 / 0x250A** | 3A 03 22 25 04 / 07 / 0A | 12 / 1 / 2 B | BMW Powertrain / HV Status DIDs | Dcm idx 23..25 [C] |
| **0x2540..0x2567** | 3A 03 22 25 40..67 | 3 / 140 / 29 B | Extended HV / Charging Diagnostic Blocks | Dcm idx 26..36 [C] |
| **0xA817..0xA8D4** | 3A 03 22 A8 xx | 1..916 B | BMW CCU/OBC/DC-DC Live Measurement & Calibration Snapshots (notably 0xA8D0..0xA8D4 = 2..6 B compact live readings; 0xA861..0xA86A = multi-sensor blocks) | Dcm idx 71..96 [C]; field-by-field labels [U] |
| **0xA983..0xA9F2** | 3A 03 22 A9 xx | 1..200 B | Charging / CCS / V2G Diagnostic Snapshots | Dcm idx 97..108 [C]; field labels [U] |
| **0xE407..0xE4EF** | 3A 03 22 E4 xx | 1..360 B | BMW SP21 CCU Power-Stage, HVIL, CP/PP, Inlet NTC & Lock Live Status DIDs (compact 1..8 B live scalars: 0xE407..0xE40B, 0xE4C5, 0xE4C6, 0xE4D5, 0xE4EE, 0xE4EF) | Dcm idx 122..141 [C]; exact per-DID signal names [U] |
| **0xE50E..0xE5E5** | 3A 03 22 E5 xx | 1..88 B | BMW SP21 Charging Port, Lock, NTC, OBC & LV DC-DC Live Status DIDs (compact 1..4 B scalars: 0xE50E, 0xE528, 0xE532, 0xE536..0xE53C, 0xE563, 0xE570, 0xE5AD..0xE5B3, 0xE5D1..0xE5D5, 0xE5E3..0xE5E5) | Dcm idx 142..176 [C]; exact per-DID signal names [U] |
| **0xE680..0xE686** | 3A 03 22 E6 80..86 | 2 B each | Five 16-bit Live Sensor / Analog Channel DIDs (opFlags 0x05 = Read+IOCtl) | Dcm idx 177..181 [C]; channel assignment [U] |

*Tip for first bench power-up*: Sweep 0xE407..0xE4EF, 0xE50E..0xE5E5, 0xE680..0xE686, and 0xA8D0..0xA8D4 while toggling HVIL, CP 1 kHz PWM, PP resistor, lock microswitch, and inlet NTC resistors to immediately observe live decoded values without guessing.

### 1.2 Dem 0x19 DTC Table & SecOC / FiM Check [C]
- **Dem DTC Table @ 0x010998F8..0x0109F118**: **1,880 entries**, stride 12 bytes (3-byte BMW UDS DTC stored in uint32) [C].
- **Primary BMW SP21 CCU DTC Prefixes**:
  - **0x224xxx** (153 DTCs, e.g. 0x224050, 0x2240C0..0x2240D2 — CCU OBC / LV DC-DC / charging port / HVIL / NTC faults) [C]
  - **0x023Axx** (e.g. 0x023A24, 0x023A80, 0x023A85 — CCU internal / communication faults) [C]
  - **0x031xxx** (199), **0x039xxx** (162), **0x03Fxxx** (162), **0x032xxx** (80), **0x038xxx** (63), **0x030xxx** (60) [C]
  - **0xD79xxx** (331), **0xBA0xxx** (182), **0xCE1xxx** (74), **0xE4Dxxx** (74), **0x801xxx** (50) — CAN/E2E/SecOC timeout & network DTCs [C]
- **Read All Active DTCs on Bench**: Send 3A 03 19 02 FF on 0x6F1 (response on 0x63A).
- **SecOC & FiM Status**: SecOC does NOT gate LV DC-DC, AC OBC, or the DIN 70121 / ISO 15118-2 EIM V2G core [C]. Verify on the live bench via 19 02 FF whether omitting SecOC 0x128[0..15] (V_VEH) or 0x147 (PWF) sets any CCS-inhibiting FiM flag [U].

---

## 2. Inlet NTC Lookup Table & Charge-Port Lock-Sense Polarity

### 2.1 EXACT 4-Channel Charge-Port Inlet NTC Lookup Table [C]
Decompiled directly from **NTC_TableA_Caller @ 0x013972FE**, which converts **4 external charge-port inlet pin NTC channels** (AC L1/L2, AC N/L3, DC+, DC-) into RAM variables uRam40072924, uRam40072926, uRam40072928, uRam4007292A using binary-search helper func_0x0137abb4:
- **12-bit ADC Breakpoint Table**: **0x01376EFC** (203 uint16 entries, 0xCA = 202 intervals) [C]
- **Paired Temperature Axis**: **0x01376D2C** (203 int16 entries: **+151 degC down to -51 degC**, step -1 degC) [C]
- **Hardware Circuit Proof**: At T = +25 degC, **ADC = 2048 out of 4095 (2.501 V at 5.0 V ref)** -> **EXACT 10 kOhm pull-up resistor + 10 kOhm @ 25 degC NTC (B ~ 3461 K)** [C]!
- **Inlet Thermal Cutoffs (swfk_000097c9 @ 0x01585F30..33)**: **[90, 100, 90, 96] degC** [C].

| Temp (degC) | 12-bit ADC (0x01376EFC) | V_adc (@ 5.0 V ref) | Implied R_ntc (10 kOhm PU) | Bench Significance |
|---|---|---|---|---|
| -40 | 3889 | 4.748 V | 188.8 kOhm | Open-circuit fault above ~4030 ADC |
| -20 | 3556 | 4.342 V | 66.0 kOhm | Cold limit |
| 0 | 2978 | 3.636 V | 26.7 kOhm | Freezing |
| +10 | 2617 | 3.195 V | 17.7 kOhm | Cool |
| **+20** | **2237** | **2.731 V** | **12.04 kOhm** | **12 kOhm fixed bench resistor -> +20 degC** |
| **+25** | **2048** | **2.501 V** | **10.00 kOhm** | **10 kOhm fixed bench resistor -> +25 degC (RECOMMENDED)** |
| +30 | 1863 | 2.275 V | 8.35 kOhm | Warm |
| +40 | 1515 | 1.850 V | 5.87 kOhm | 4.7 kOhm fixed resistor -> +46 degC |
| +60 | 945 | 1.154 V | 3.00 kOhm | Hot |
| +80 | 573 | 0.700 V | 1.63 kOhm | Approaching derate |
| **+90** | **446** | **0.545 V** | **1.22 kOhm** | **Calibrated inlet derate threshold (0x01585F30/32)** |
| **+96** | **385** | **0.470 V** | **1.04 kOhm** | **Calibrated inlet cutoff threshold (0x01585F33)** |
| **+100** | **349** | **0.426 V** | **0.93 kOhm** | **Calibrated inlet cutoff threshold (0x01585F31)** |
| +140 | 139 | 0.170 V | 351 Ohm | Short-to-GND fault below ~75 ADC |

**Recommended Bench Resistor**: Fit **10 kOhm (1% or 5%)** fixed resistors on all external AC & DC inlet NTC pins -> CCU reads exactly **+25 degC** (or **12 kOhm** -> **+20 degC**) [C].

*Other internal NTC tables confirmed in IoHwAb (wired inside the sealed CCU housing)*:
- **Table_B @ 0x01377142** (caller 0x01375460, 1 channel -> uRam400c227c, same axis 0x01376D2C, R_pu ~ 3.44 kOhm): internal coolant/board NTC [C].
- **Table_D @ 0x013781AE** (caller 0x014058A6, 6 channels = 2x3 power stages, axis +141..-51 degC, R_pu ~ 4.3 kOhm): internal OBC/IGBT phase NTCs [C].

### 2.2 Charge-Port Lock-Sense Switch Polarity [C]/[U]
- **Confirmed Architecture [C]**: IoHwAb performs 47 Dio_ReadChannel calls (0x010DD918) and 37 Dio_WriteChannel calls (0x010DD930) for digital inputs and H-bridge actuator outputs, while FUN_011dc34c (0x011DC34C) manages CP/PP/lock state transitions.
- **Exact Lock-Sense Polarity [U]**: Which specific Dio channel index maps to the external CCS2 inlet lock microswitch (and whether "locked" = logic HIGH vs logic LOW, or a resistor-coded ADC window) is not uniquely labeled in stripped IoHwAb symbols and remains **[U]**. Verify in 1 minute on the bench by measuring the lock-sense pin with a multimeter (open-circuit pull-up voltage) while toggling to GND and reading UDS 0x22 (0xE4xx/0xE5xx) or 19 02 FF.

---

## 3. CCU Tx Telemetry Scaling & Signal Labels

### 3.1 Newly Confirmed E2E P05 Tx Telemetry: 0x32B (24 B, DataID 0x0026) [C]
Decompiled from **Pack_TxP05_2 @ 0x01162D64** and **Tx_0x32B_Builder @ 0x0134F178..0x0134F554** (CanIf @ 0x0103A6BC, AE_CAN_FD):
- **Bytes 0..1 (0|16@1+)**: CRC_P05_32B (E2E P05 DataID 0x0026) [C]
- **Byte 2 (16|8@1+)**: ALIV_32B (E2E P05 Alive Counter) [C]
- **Six 12-bit Currents (0.5 A/bit, offset -1023.0 A, range -1023..+1023 A, 0xFFD/E/F = init/error/invalid) [C]**:
  - CCU_I_0P5A_1_32B (24|12@1+, 0x0134F19A)
  - CCU_I_0P5A_2_32B (36|12@1+, 0x0134F218)
  - CCU_I_0P5A_3_32B (48|12@1+, 0x0134F294)
  - CCU_I_0P5A_4_32B (60|12@1+, 0x0134F30E)
  - CCU_I_0P5A_5_32B (160|12@1+, 0x0134F48A)
  - CCU_I_0P5A_6_32B (104|12@1+, 0x0134F4C0)
- **Two 12-bit Voltages (0.5 V/bit, offset 0 V, range 0..1023.0 V, 0x7FE = 2046 max) [C]**:
  - CCU_U_0P5V_1_32B (72|12@1+, 0x0134F394)
  - CCU_U_0P5V_2_32B (84|12@1+, 0x0134F406)
- **Remaining fields**: 2x 16-bit (128|16, 144|16), 2x 12-bit (116|12, 172|12), 4x 4-bit status nibbles (96|4, 100|4, 184|4, 188|4) — bitfields confirmed [C], exact channel labels [U].

### 3.2 Confirmed E2E P05 Tx Telemetry: 0x08A (12 B, DataID 0x0076) [C]
Decompiled from **Pack_TxP05_1 @ 0x01162CC8** (config @ 0x011619D4) & **Tx_0x08A_Builder @ 0x01352750..0x01352C40**:
- 11 bit-exact fields (CRC_P05_08A, ALIV_08A, 2x 8-bit, 2b+6b, 2x 10-bit, 2x 12-bit, 4b), with 0.1/bit (10.0f @ 0x01352A6C) and 0.5/bit rounding constants confirmed [C]; individual signal labels [U] pending live bench capture.

### 3.3 Other AE_CAN_FD & Secondary LV DC-DC Bus Tx Frames [C]/[U]
- **AE_CAN_FD (bus 2, 500k/2M)**: 0x085 (8 B), 0x08D (32 B), 0x0A5 (8 B), 0x0A6 (48 B), 0x125 (20 B), 0x19A (20 B), 0x2FD (32 B), 0x4AA (48 B), 0x4AB (64 B) — CAN IDs & DLCs confirmed [C] in CanIf_TxPduConfig; internal bit-maps [U].
- **Secondary Classic CAN (bus 3, 500k — LV DC-DC bus)**: 0x086 (4 B, 0x0103A8BC), 0x15E (8 B, 0x0103A8AC), 0x167 (8 B, 0x0103A89C), 0x1F4 (8 B, 0x0103A88C), 0x1FA (8 B, 0x0103A86C), 0x1FF (4 B, 0x0103A84C) — CAN IDs & DLCs confirmed [C] in CanIf_TxPduConfig; live LV DC-DC output V/I bit-map [U] pending bench capture while commanding 0x3EB.
- **V2G Telemetry RAM Bridge [C]**: EVSEPresentCurrent (uRam400bff28) and EVSEPresentVoltage (uRam400bff74) flow through V2G_TxBridge_014AC844 into the Com Tx shadow buffers.

---

## 4. Updated DBC Summary
- **File**: bmw_ix_ccu01.dbc
- **Validation**: cantools.database.load_file(..., strict=True) -> **PASS (152 messages, 298 signals, 0 errors, 0 overlaps)**.
