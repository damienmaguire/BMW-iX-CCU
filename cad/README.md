# BMW iX CCU 3D CAD / Packaging Envelope

Photo-estimated parametric FreeCAD model of the Gen 5 BMW iX Combined Charging Unit, plus the salvage photo sheet used to calibrate it.

## Contents

| File | Description |
|---|---|
| [`bmw_ix_ccu_parametric.FCStd`](bmw_ix_ccu_parametric.FCStd) | Parametric FreeCAD model with a `Params` spreadsheet of **23 named dimensions**. |
| [`bmw_ix_ccu_parametric.step`](bmw_ix_ccu_parametric.step) | Exported STEP model with 5 solids: housing, 12 V / GND studs, `A662*1B` 58-pin LV header, coolant ports, and orange HV ports. |
| [`build_ccu_model.py`](build_ccu_model.py) | FreeCAD Python script that builds the model from the same named parameters. |
| [`bmw_ix_ccu_3d_preview.png`](bmw_ix_ccu_3d_preview.png) | 4-view 3D CAD preview. |
| [`bmw_ix_ccu_photo_sheet.png`](bmw_ix_ccu_photo_sheet.png) | 6-view multi-angle salvage photo reference sheet. |

![4-view 3D CAD preview of the BMW iX CCU packaging envelope](bmw_ix_ccu_3d_preview.png)

![6-view multi-angle salvage photo reference sheet](bmw_ix_ccu_photo_sheet.png)

## Dimension accuracy

**All dimensions are photo-estimated (±10–15% tolerance).** They were calibrated from:

- the `A662*1B` 58-pin LV header
- the 4×6 in shipping label in the side view
- NW16 coolant ports
- BMW catalogue weights: **`15.97 kg`** for the 11 kW `CCU110G-02` and **`18.95 kg`** for the 22 kW Delta `CCU220G-01`

Treat the model as a packaging envelope for bench layout and mounting studies. Measure the physical unit before using these numbers for fabrication.

## Key estimated dimensions

- Main housing: **~345 mm W × 265 mm** main base (**330 mm** with the rear step, **354 mm** to the rear dual-bolt foot)
- Height: **200 mm** rear lid, **212 mm** rear step, **115 mm** front slope
- Overall width including the right-side HV plugs: **~391 mm**
- **4 mounting points** on `Z = 0`

## Open and edit in FreeCAD

1. Install [FreeCAD](https://www.freecad.org/).
2. Open `bmw_ix_ccu_parametric.FCStd`.
3. In the model tree, double-click the **`Params`** spreadsheet.
4. Edit the **Value_mm** cells (column B) with tape-measure readings from the physical unit. Leave the alias names in column A unchanged.
5. Recompute the document (**Ctrl+Shift+R**, or the refresh toolbar button). The housing, studs, header, coolant ports, and HV plugs update automatically from the spreadsheet expressions.

`bmw_ix_ccu_parametric.step` opens in FreeCAD or any other STEP-capable CAD package. It is a static export; edit the `.FCStd` file when the solid should follow new measurements.

To rebuild from source, run `build_ccu_model.py` in FreeCAD’s Python console or with `freecadcmd`. The script currently writes to `/workspace/bmw_ix_ccu/`; change those output paths if you run it locally.
