"""H22 hython. City 1.64 Water: shapes, surfaces, looks, motion, the Water HUD, and Deploy rows at rest (weight 0)."""
import json
import math
import os
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import hou
import numpy as np
from pxr import Usd, UsdGeom, UsdShade

root = Path(__file__).resolve().parents[1]
version = os.getenv("METROPOLARIS_CITY_VERSION", "1.65")
otls = Path(os.getenv("METROPOLARIS_OTLS_DIR", root / "otls"))
hou.hda.installFile(str(otls / f"metropolaris_city_{version}.hda"), change_oplibraries_file=False, force_use_assets=True)
tmp = tempfile.mkdtemp(prefix="metropolaris_water_")
n = hou.node("/stage").createNode("metropolaris::city::" + version, "Water")
m = n.hdaModule()
n.setParms(dict(plan_source="grid", grid_sizex=600, grid_sizey=600, grid_blockx=150, grid_blocky=150, infill=1, traffic_mode="off",
                paving_mode="basic", wt_cache=tmp))


def area(ring):
    r = np.asarray(ring, float)
    return abs(float((r[:, 0] * np.roll(r[:, 1], -1) - np.roll(r[:, 0], -1) * r[:, 1]).sum())) / 2


def read():
    return m.authored_load(n.evalParm("authored"))


def lake(a, i):
    return next(r for r in a["site"]["lakes"] if r["id"] == i)


def stage():
    s = n.stage()
    assert s and not n.errors(), n.errors()
    return s


def surfaces(s):
    """{body id: mesh prim} of the city's water."""
    out = {}
    for p in s.Traverse():
        d = p.GetCustomDataByKey("metropolaris") or {}
        if p.IsA(UsdGeom.Mesh) and ("/Water/" in str(p.GetPath())):
            out[str(d.get("id") or p.GetName())] = p
    return out


def material(p):
    return UsdShade.MaterialBindingAPI(p).ComputeBoundMaterial()[0].GetPrim()


def samples(prim):
    return [a for q in Usd.PrimRange(prim) for a in q.GetAttributes() if a.GetNumTimeSamples()]


# --- records: every water keeps the line it was drawn from and survives the text round trip
a = read()
ids = dict(river=m.authored_river_add(a, [(-400, -100), (0, -60), (400, -120)], 60),
           canal=m.authored_canal_add(a, [(-200, 150), (100, 150), (100, 420)], 20),
           lake=m.authored_lake_add(a, [(-160, 30), (-40, 30), (-40, 110), (-160, 110)]))
assert m.authored_dump(m.authored_load(m.authored_dump(a))) == m.authored_dump(a)
b = m.authored_load(m.authored_dump(a))
assert lake(b, ids["river"])["width"] == 60 and lake(b, ids["canal"])["kind"] == "canal" and len(lake(b, ids["lake"])["line"]) == 4
before = area(lake(b, ids["river"])["pts"])
m.authored_water_edit(b, ids["river"], width=30)
assert abs(area(lake(b, ids["river"])["pts"]) / before - .5) < .03
m.authored_water_edit(b, ids["canal"], line=[(-200, 150), (100, 150)])
q = np.array(lake(b, ids["canal"])["pts"])
assert set(q[:, 1]) == {140, 160} and set(q[:, 0]) == {-200, 100}, q  # straight, and it ends where it was drawn
whole = area(lake(b, ids["lake"])["pts"])
isle = [(-115, 55), (-85, 55), (-85, 85), (-115, 85)]
m.authored_island_add(b, ids["lake"], isle)
ring = lake(b, ids["lake"])["pts"]
assert whole - area(m.smooth_ring(isle)) - area(ring) < 20 and not m._pip(np.array([-100.]), np.array([70.]), ring)[0]
assert m._pip(np.array([-140.]), np.array([70.]), ring)[0] and len(m.water_loops([list(p) for p in ring])) == 2
assert len(lake(m.authored_load(m.authored_dump(b)), ids["lake"])["islands"]) == 1
for bad in (lambda: m.authored_island_add(b, ids["lake"], [(500, 500), (520, 500), (520, 520)]),
            lambda: m.authored_water_edit(b, "lk_999", width=5)):
    try:
        bad()
    except ValueError:
        pass
    else:
        raise AssertionError("accepted a water that cannot be")
old = m.authored_load(json.dumps({"site": {"lakes": [{"id": "lk_001", "pts": [[0, 0], [50, 0], [50, 50]], "band": 0}]}}))
assert "line" not in old["site"]["lakes"][0]  # data from before 1.64 keeps its outline
print("OK records: river, canal, lake, island, edits, refusals")

# --- surfaces: one mesh per water in its place, meshed to the shore, with its own flow and a moving material
n.parm("authored").set(m.authored_dump(b))
s = stage()
got = surfaces(s)
assert set(ids.values()) <= set(got), (sorted(got), n.warnings())
assert not n.node("water").warnings(), n.node("water").warnings()
for kind, i in ids.items():
    g = UsdGeom.Mesh(got[i])
    P = np.array(g.GetPointsAttr().Get())
    T = np.array(g.GetFaceVertexIndicesAttr().Get()).reshape(-1, 3)
    e, f = P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]]
    up = np.cross(e, f)[:, 1] / 2
    want = sum((1 if k == 0 else -1) * area(r) for k, r in enumerate(sorted(m.water_loops([list(p) for p in lake(b, i)["pts"]]), key=area, reverse=True)))
    assert (up > 0).all() and abs(up.sum() / want - 1) < .01, (kind, up.sum(), want)
    api = UsdGeom.PrimvarsAPI(g)
    for k in ("water_uv", "water_dir", "depth_m", "shore_dist_m"):
        v = np.array(api.GetPrimvar(k).Get())
        assert len(v) == len(P) and np.isfinite(v).all(), (kind, k)
    assert material(got[i]).GetName().startswith("Water_")
d = np.array(UsdGeom.PrimvarsAPI(got[ids["canal"]]).GetPrimvar("water_dir").Get())
assert (d @ (1, 0) > .99).all()  # downstream, as drawn
print("OK surfaces: area, facing, flow, primvars, material")

# --- motion: the loop closes, the middle moves; still water has no time samples
mat = material(got[ids["river"]])
moving = samples(mat)
assert moving
for x in moving:
    assert x.Get(1) == x.Get(241) == x.Get(481) and x.Get(1) != x.Get(120), x.GetPath()
    turns = x.Get(240.999) - x.Get(1)
    assert min(abs(turns / u - round(turns / u)) for u in (1, 2 * math.pi)) < .002, (x.GetPath(), turns)  # whole tiles or turns: no jump
cooks = [n.node(k).cookCount() for k in ("generate", "sidewalks")]
n.parm("wt_animate").set(0)
s = stage()
assert not samples(material(surfaces(s)[ids["river"]]))
n.parm("wt_animate").set(1)

# --- looks: city-wide, per body, presets; the city is not built again
def value(i, what):
    for q in Usd.PrimRange(material(surfaces(stage())[i])):
        if q.GetName() == what:
            return q
river, canal = ids["river"], ids["canal"]
assert material(surfaces(stage())[river]) == material(surfaces(stage())[canal])
m.water_set(n, river, "rough", .3)
assert m.water_values(n, river)["rough"] == .3 != m.water_values(n)["rough"] and m.water_row(n, river) == 1
assert material(surfaces(stage())[river]) != material(surfaces(stage())[canal])
for k, (label, v) in m.WATER_PRESETS.items():
    m.water_set(n, "", "preset", k)
    now = m.water_values(n)
    assert all(np.allclose(now[x], v[x], atol=1e-6) for x in m.WATER_KEYS), (k, now)
m.water_set(n, "", "wind", 9.)
assert n.parm("wt_preset").evalAsString() == "custom"
m.water_forget(n, river)
assert m.water_row(n, river) == 0
n.setParms(dict(wt_sea_on=1, wt_sea_level=-1.5, wt_sea_size=20))
sea = surfaces(stage())["open"]
q = np.array(UsdGeom.Mesh(sea).GetPointsAttr().Get())
assert np.allclose(q[:, 1], -1.5) and np.ptp(q[:, 0]) == 20000 and "open" in m.water_body_menu(n)
n.parm("wt_on").set(0)
assert "open" not in surfaces(stage()) and not material(surfaces(stage())[river]).GetName().startswith("Water_")
n.parm("wt_on").set(1)
assert [n.node(k).cookCount() for k in ("generate", "sidewalks")] == cooks, "a water edit built the city again"
print("OK looks and motion: loop, still, presets, own look, open water, no city cook")

# --- undo, save and reopen, and the exported stage on its own
text = n.evalParm("authored")
hou.undos.clear()
m.water_set(n, canal, "foam", .9)
assert m.water_row(n, canal)
hou.undos.performUndo()
assert not m.water_row(n, canal)
m.water_set(n, canal, "foam", .9)
hip = tmp + "/water.hip"
hou.hipFile.save(hip)
hou.hipFile.load(hip, suppress_save_prompt=True, ignore_load_warnings=True)
n = hou.node("/stage/Water")
m = n.hdaModule()
assert n.evalParm("authored") == text and abs(m.water_values(n, canal)["foam"] - .9) < 1e-6
stage().Export(tmp + "/water.usdc")
clean = Usd.Stage.Open(tmp + "/water.usdc")
got = surfaces(clean)
assert set(ids.values()) | {"open"} <= set(got) and samples(material(got[river]))
for x in Usd.PrimRange(material(got[river])):
    for at in x.GetAttributes():
        if at.GetTypeName() == "asset" and at.Get():
            assert os.path.isfile(at.Get().resolvedPath or at.Get().path), at.Get()
print("OK undo, save and reopen, exported stage")

# --- the Water HUD and the viewport tool
ctx = {"__name__": "water_test", "kwargs": {"type": n.type()}}
exec(n.type().definition().sections()["ViewerStateModule"].contents(), ctx)
ctx["STRICT"] = True
assert ctx["KEYS"]["water"] == "B" and ctx["section_of"]("water") == "water" and len(set(ctx["KEYS"].values())) == len(ctx["KEYS"])


class Quiet:
    def __getattr__(self, name):
        return lambda *a, **k: None


state = object.__new__(ctx["CityState"])
state.node, state.scene_viewer, state.picker, state.stroke, state.shud, state.hud, state.shud_msg = n, Quiet(), None, None, None, None, ""
state.ghost = state.snapmark = state.ring = state.hbox = state.marks = Quiet()
state.plan_mode, state.hud_hidden, state.edit_mode, state.interrupted = "inspect", False, True, False
state._hud = lambda: None
state._overlays = lambda **k: None
state._road_clear()
state.kz_pts, state.kz_free = [], None
state._switch("water")
R = hou.uiEventReason


class Mouse:
    def __init__(self, ctrl=False, shift=False):
        self.c, self.s = ctrl, shift
    isLeftButton = lambda self: True
    isCtrlKey = lambda self: self.c
    isShiftKey = lambda self: self.s


def at(x, z, reason=R.Picked, **k):
    return state._water_mouse(reason, Mouse(**k), (x, 0., z), (x, 300., z))


state._section_action("tool", tool="canal")
state._section_action("set", key="ia_wt_width", value=24.)
for x, z in ((-250, 230), (0, 230)):
    at(x, z)
assert state._shud_model("water")["status"].startswith("WATER    |    2 points")
count = len(read()["site"]["lakes"])
assert state._dispatch_key("Enter", None, False)
new = n.evalParm("ia_wt_sel")
assert len(read()["site"]["lakes"]) == count + 1 and lake(read(), new)["width"] == 24 and state._water_tool() == "select"
at(0, 230, R.Start)
at(40, 240, R.Active)
at(40, 240, R.Changed)
assert lake(read(), new)["line"][-1] == [40, 240], lake(read(), new)["line"]
grip = state._water_grip(state._water_rec())
at(*grip, R.Start)
at(grip[0], grip[1] + 8, R.Active)
at(grip[0], grip[1] + 8, R.Changed)
assert abs(lake(read(), new)["width"] - 40) < .5, lake(read(), new)["width"]
at(-105, 235, ctrl=True)
assert len(lake(read(), new)["line"]) == 3
at(-105, 235, shift=True)
assert len(lake(read(), new)["line"]) == 2
state._section_action("flip")
assert lake(read(), new)["line"][0] == [40, 240]
at(-140, 70)
assert n.evalParm("ia_wt_sel") == ids["lake"]
at(280, 280)
assert n.evalParm("ia_wt_sel") == ""
state._section_action("tool", tool="lake")
at(0, 0)
state._water_finish()
assert "at least 3" in state.shud_msg and len(state.road_pts) == 1  # refused, the point stays
state._dispatch_key("Esc", None, False)
assert not state.road_pts
state._section_action("body", value=new)
state._section_action("delete")
assert new not in [r["id"] for r in read()["site"]["lakes"]] and n.evalParm("ia_wt_sel") == ""
print("OK viewport tool: draw, drag, width, add and remove points, flip, pick, refuse, delete")

W = ctx["QtWidgets"]
app = W.QApplication.instance() or W.QApplication([])
window = W.QWidget()
window.resize(1360, 820)
window.show()
hud = ctx["SectionHud"](window, state._section_action)
state.shud, state.shud_on = hud, True
for tab in ("shape", "look", "motion"):
    state._section_action("tab", value=tab)
    app.processEvents()
    assert hud.inspector.isVisibleTo(window) and hud.bar_buttons["river"].isVisibleTo(window)
    if os.getenv("WATER_HUD_PNG"):
        window.grab().save(os.environ["WATER_HUD_PNG"] % tab)
box = next(x for x in hud.inspector.findChildren(W.QDoubleSpinBox) if x.accessibleName().startswith("Wind (") )
box.setValue(4.5)
box.editingFinished.emit()
assert n.evalParm("wt_wind") == 4.5
combo = hud.inspector.findChildren(W.QComboBox)[0]
combo.activated.emit(combo.findData("open"))
assert n.evalParm("ia_wt_sel") == "open" and not hud.switch_buttons["water"].icon().isNull()
state._section_action("water", key="wind", value=14.)
assert n.evalParm("wt_wind") == 4.5 and m.water_values(n, "open")["wind"] == 14
print("OK Water HUD: tabs, values, bodies")

# --- Deploy: a row of weight 0 rests: it is never picked, and the rows after it keep their names
box = tmp + "/box.usda"
Path(box).write_text('#usda 1.0\n(defaultPrim = "b")\ndef Cube "b" {}\n')
row = dict(name="b", file=box, w=20., d=20., h=40., tris=12, lods=["", "", ""], district="commercial", type="")
bank = m.deploy_models([dict(row, weight=0), row])[0]
assert [x["weight"] for x in bank] == [0, 1] and bank[1]["name"].startswith("dep2_")
print("OK Deploy weights")
print("WATER PASS")
