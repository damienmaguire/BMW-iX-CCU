import FreeCAD as App
import Part, json, os

doc = App.newDocument("BMW_iX_CCU_Parametric")

# Create Spreadsheet of named parameters (all in mm)
sp = doc.addObject("Spreadsheet::Sheet", "Params")
params = [
    ("Body_Width",       345.0, "Overall main housing width X (excl. right HV plugs) [ESTIMATED]"),
    ("Main_Length",      265.0, "Main rectangular base length Y (front to rear bulkhead) [ESTIMATED]"),
    ("Rear_Ext_Length",   65.0, "Rear center raised step protrusion Y [ESTIMATED]"),
    ("Rear_Ext_Width",   125.0, "Rear center raised step width X [ESTIMATED]"),
    ("Rear_Ext_X0",       95.0, "Rear center raised step start X [ESTIMATED]"),
    ("Front_Height",     115.0, "Front nose height Z [ESTIMATED]"),
    ("Rear_Height",      200.0, "Main rear lid height Z [ESTIMATED]"),
    ("Rear_Step_Height", 212.0, "Rear center HV-warning step height Z [ESTIMATED]"),
    ("Slope_End_Y",      125.0, "Y coordinate where front top slope meets flat rear lid [ESTIMATED]"),
    ("Shelf_Width",       88.0, "Left 12V stud shelf width X [ESTIMATED]"),
    ("Shelf_Height",     135.0, "Left 12V stud shelf height Z [ESTIMATED]"),
    ("Shelf_Start_Y",     95.0, "Left 12V stud shelf start Y [ESTIMATED]"),
    ("Mount_Hole_Dia",    12.0, "Mounting foot bolt clearance hole dia (M8/M10 bushing) [ESTIMATED]"),
    ("Mount_Foot_H",      18.0, "Mounting foot boss thickness Z [ESTIMATED]"),
    ("Mount_Rear_Pitch",  84.0, "Rear dual-bolt central foot hole-to-hole pitch X [ESTIMATED]"),
    ("LV_Conn_W",         66.0, "A662*1B 58-pin LV header shroud width X [CALIBRATION REF]"),
    ("LV_Conn_H",         42.0, "A662*1B 58-pin LV header shroud height Z [CALIBRATION REF]"),
    ("LV_Conn_D",         45.0, "A662*1B 58-pin LV header protrusion Y [ESTIMATED]"),
    ("Coolant_OD",        26.0, "Coolant quick-connect spigot collar OD [ESTIMATED]"),
    ("Coolant_Len",       48.0, "Coolant spigot protrusion Y [ESTIMATED]"),
    ("HV_Plug_Depth",     46.0, "Right-side orange HV plug protrusion X [ESTIMATED]"),
    ("Stud_Shroud_OD",    46.0, "12V/GND black stud shroud OD [ESTIMATED]"),
    ("Stud_Height",       40.0, "12V/GND stud height above shelf Z [ESTIMATED]"),
]

sp.set("A1", "Parameter")
sp.set("B1", "Value_mm")
sp.set("C1", "Notes")
for idx, (name, val, note) in enumerate(params, start=2):
    sp.set(f"A{idx}", name)
    sp.set(f"B{idx}", str(val))
    sp.setAlias(f"B{idx}", name)
    sp.set(f"C{idx}", note)

doc.recompute()

def add_box(name, l_expr, w_expr, h_expr, x_expr, y_expr, z_expr):
    o = doc.addObject("Part::Box", name)
    o.setExpression("Length", l_expr)
    o.setExpression("Width",  w_expr)
    o.setExpression("Height", h_expr)
    o.setExpression("Placement.Base.x", x_expr)
    o.setExpression("Placement.Base.y", y_expr)
    o.setExpression("Placement.Base.z", z_expr)
    return o

def add_cyl(name, r_expr, h_expr, x_expr, y_expr, z_expr, rot_axis=None, rot_deg=0):
    o = doc.addObject("Part::Cylinder", name)
    o.setExpression("Radius", r_expr)
    o.setExpression("Height", h_expr)
    o.setExpression("Placement.Base.x", x_expr)
    o.setExpression("Placement.Base.y", y_expr)
    o.setExpression("Placement.Base.z", z_expr)
    if rot_axis:
        o.Placement.Rotation = App.Rotation(App.Vector(*rot_axis), rot_deg)
    return o

# 1. Main body block + front slope wedge cut + left 12V shelf cut + rear raised center step
main_raw = add_box("Main_Raw", "Params.Body_Width", "Params.Main_Length", "Params.Rear_Height", "0", "0", "0")

# Part::Wedge: base face at Y=Ymin is [Xmin..Xmax] x [Zmin..Zmax], top face at Y=Ymax is [X2min..X2max] x [Z2min..Z2max]
slope_cut = doc.addObject("Part::Wedge", "Front_Slope_Cut")
slope_cut.setExpression("Xmin", "-1")
slope_cut.setExpression("Xmax", "Params.Body_Width + 1")
slope_cut.setExpression("X2min", "-1")
slope_cut.setExpression("X2max", "Params.Body_Width + 1")
slope_cut.setExpression("Ymin", "-1")
slope_cut.setExpression("Ymax", "Params.Slope_End_Y")
slope_cut.setExpression("Zmin", "Params.Front_Height")
slope_cut.setExpression("Zmax", "Params.Rear_Height + 2")
slope_cut.setExpression("Z2min", "Params.Rear_Height")
slope_cut.setExpression("Z2max", "Params.Rear_Height + 2")

cut1 = doc.addObject("Part::Cut", "Body_Sloped")
cut1.Base = main_raw
cut1.Tool = slope_cut

# Left 12V stud shelf cutout
shelf_cut = add_box(
    "Left_Shelf_Cut",
    "Params.Shelf_Width",
    "Params.Main_Length - Params.Shelf_Start_Y + 2",
    "Params.Rear_Height - Params.Shelf_Height + 5",
    "-1",
    "Params.Shelf_Start_Y",
    "Params.Shelf_Height"
)
cut2 = doc.addObject("Part::Cut", "Body_Shelved")
cut2.Base = cut1
cut2.Tool = shelf_cut

# Rear raised center step
rear_step = add_box(
    "Rear_Center_Step",
    "Params.Rear_Ext_Width",
    "Params.Rear_Ext_Length",
    "Params.Rear_Step_Height",
    "Params.Rear_Ext_X0",
    "Params.Main_Length",
    "0"
)

# 4 Mounting Feet (flush at Z=0)
fl_boss = add_box("Foot_FL_Boss", "28", "32", "Params.Mount_Foot_H", "-22", "8", "0")
fl_hole = add_cyl("Foot_FL_Hole", "Params.Mount_Hole_Dia / 2", "Params.Mount_Foot_H + 4", "-11", "24", "-2")
foot_fl = doc.addObject("Part::Cut", "Foot_FL")
foot_fl.Base, foot_fl.Tool = fl_boss, fl_hole

fr_boss = add_box("Foot_FR_Boss", "28", "32", "Params.Mount_Foot_H", "Params.Body_Width - 6", "8", "0")
fr_hole = add_cyl("Foot_FR_Hole", "Params.Mount_Hole_Dia / 2", "Params.Mount_Foot_H + 4", "Params.Body_Width + 11", "24", "-2")
foot_fr = doc.addObject("Part::Cut", "Foot_FR")
foot_fr.Base, foot_fr.Tool = fr_boss, fr_hole

rc_boss = add_box(
    "Foot_Rear_Boss",
    "Params.Mount_Rear_Pitch + 34",
    "28",
    "Params.Mount_Foot_H",
    "Params.Rear_Ext_X0 + (Params.Rear_Ext_Width - Params.Mount_Rear_Pitch - 34) / 2",
    "Params.Main_Length + Params.Rear_Ext_Length - 4",
    "0"
)
rc_h1 = add_cyl("Foot_Rear_H1", "Params.Mount_Hole_Dia / 2", "Params.Mount_Foot_H + 4",
                "Params.Rear_Ext_X0 + Params.Rear_Ext_Width / 2 - Params.Mount_Rear_Pitch / 2",
                "Params.Main_Length + Params.Rear_Ext_Length + 12", "-2")
rc_h2 = add_cyl("Foot_Rear_H2", "Params.Mount_Hole_Dia / 2", "Params.Mount_Foot_H + 4",
                "Params.Rear_Ext_X0 + Params.Rear_Ext_Width / 2 + Params.Mount_Rear_Pitch / 2",
                "Params.Main_Length + Params.Rear_Ext_Length + 12", "-2")
rc_c1 = doc.addObject("Part::Cut", "Foot_Rear_Tmp")
rc_c1.Base, rc_c1.Tool = rc_boss, rc_h1
foot_rear = doc.addObject("Part::Cut", "Foot_Rear")
foot_rear.Base, foot_rear.Tool = rc_c1, rc_h2

housing = doc.addObject("Part::MultiFuse", "CCU_Housing")
housing.Shapes = [cut2, rear_step, foot_fl, foot_fr, foot_rear]

# 2. 12V / GND Shrouded Stud Terminals on Left Shelf
s1_shroud = add_cyl("Stud_12V_Shroud", "Params.Stud_Shroud_OD / 2", "26", "44", "178", "Params.Shelf_Height")
s1_bolt   = add_cyl("Stud_12V_Bolt",   "5", "Params.Stud_Height", "44", "178", "Params.Shelf_Height")
s2_shroud = add_cyl("Stud_GND_Shroud", "Params.Stud_Shroud_OD / 2", "26", "44", "238", "Params.Shelf_Height")
s2_bolt   = add_cyl("Stud_GND_Bolt",   "5", "Params.Stud_Height", "44", "238", "Params.Shelf_Height")
terminals_12v = doc.addObject("Part::MultiFuse", "Terminals_12V_GND")
terminals_12v.Shapes = [s1_shroud, s1_bolt, s2_shroud, s2_bolt]

# 3. A662*1B 58-pin LV Header (rear-right upper)
lv_conn = add_box(
    "Connector_A662_1B_LV_58Pin",
    "Params.LV_Conn_W",
    "Params.LV_Conn_D",
    "Params.LV_Conn_H",
    "Params.Body_Width - Params.LV_Conn_W - 22",
    "Params.Main_Length",
    "Params.Rear_Height - Params.LV_Conn_H - 18"
)

# 4. Coolant Quick-Connect Ports (rear-left lower, protruding +Y)
c_in  = add_cyl("Coolant_Port_1", "Params.Coolant_OD / 2", "Params.Coolant_Len", "56", "Params.Main_Length", "78", (1,0,0), -90)
c_out = add_cyl("Coolant_Port_2", "Params.Coolant_OD / 2", "Params.Coolant_Len", "26", "Params.Main_Length", "48", (1,0,0), -90)
coolant_ports = doc.addObject("Part::MultiFuse", "Coolant_Ports")
coolant_ports.Shapes = [c_in, c_out]

# 5. Orange HV Connectors (3x right-side stacked + 1x rear lower-right)
hv1 = add_box("HV_Right_Top", "Params.HV_Plug_Depth", "92", "34", "Params.Body_Width", "128", "130")
hv2 = add_box("HV_Right_Mid", "Params.HV_Plug_Depth", "92", "34", "Params.Body_Width", "105", "80")
hv3 = add_box("HV_Right_Bot", "Params.HV_Plug_Depth", "92", "34", "Params.Body_Width", "112", "28")
hv4 = add_box("HV_Rear_Port", "38", "46", "40", "Params.Body_Width - 68", "Params.Main_Length", "36")
hv_conns = doc.addObject("Part::MultiFuse", "Connectors_HV_Orange")
hv_conns.Shapes = [hv1, hv2, hv3, hv4]

doc.recompute()

parts = [
    ("CCU_Housing", housing, "#B8C2CC"),
    ("Terminals_12V_GND", terminals_12v, "#2C323B"),
    ("Connector_A662_1B_LV_58Pin", lv_conn, "#1A1E24"),
    ("Coolant_Ports", coolant_ports, "#E6C229"),
    ("Connectors_HV_Orange", hv_conns, "#F26419"),
]
for name, obj, _ in parts:
    bb = obj.Shape.BoundBox
    print(f"{name}: valid={obj.Shape.isValid()}, vol={obj.Shape.Volume/1e6:.2f} L, bbox=({bb.XMin:.1f}..{bb.XMax:.1f}, {bb.YMin:.1f}..{bb.YMax:.1f}, {bb.ZMin:.1f}..{bb.ZMax:.1f})")

fcstd_path = "/workspace/bmw_ix_ccu/bmw_ix_ccu_parametric.FCStd"
step_path  = "/workspace/bmw_ix_ccu/bmw_ix_ccu_parametric.step"
doc.saveAs(fcstd_path)
Part.export([o for _, o, _ in parts], step_path)
print("Saved FCStd:", os.path.getsize(fcstd_path), "bytes; STEP:", os.path.getsize(step_path), "bytes")

mesh_data = []
for name, obj, col in parts:
    verts, tris = obj.Shape.tessellate(1.5)
    mesh_data.append({
        "name": name,
        "color": col,
        "verts": [[v.x, v.y, v.z] for v in verts],
        "tris": tris,
    })
with open("/workspace/bmw_ix_ccu/photos/_ccu_mesh.json", "w") as f:
    json.dump(mesh_data, f)
print("Mesh exported OK")
