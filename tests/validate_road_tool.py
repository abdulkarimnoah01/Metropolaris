"""City 1.63 road tool: draw, snap, height, length, bridge sections, piers, railways and interchange groups (hython)."""
import math
import os
import time
from pathlib import Path
from types import SimpleNamespace

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import hou

root = Path(__file__).resolve().parents[1]
version = os.getenv("METROPOLARIS_CITY_VERSION", "1.65")
otls = Path(os.getenv("METROPOLARIS_OTLS_DIR", root / "otls"))
hou.hda.installFile(str(otls / f"metropolaris_city_{version}.hda"), change_oplibraries_file=False, force_use_assets=True)
n = hou.node("/stage").createNode("metropolaris::city::" + version, "RoadTool")
m = n.hdaModule()
n.setParms(dict(plan_source="grid", grid_sizex=600, grid_sizey=600, grid_blockx=150, grid_blocky=150, ia_mode="road",
                infill=1, traffic_mode="off", paving_mode="basic"))
g = n.node("generate")


def cook():
    stage = g.stage()
    assert stage and not g.errors(), g.errors()
    return m.lot_index()


def read():
    return m.authored_load(n.evalParm("authored"))


def write(a, label):
    n.parm("authored").set(m.authored_dump(a))


def parts(rid):
    return {str(p.GetPath()).rsplit("/", 1)[1] for p in g.stage().Traverse() if "/%s/" % rid in str(p.GetPath())}


ix = cook()
plan_roads = {r[0] for r in ix["roads"]}
xs = sorted({round(p[0]) for r in ix["roads"] for p in r[1]})
zs = sorted({round(p[1]) for r in ix["roads"] for p in r[1]})
x0, x1, z0, z1 = xs[1], xs[2], zs[1], zs[2]
xm, zm = (x0 + x1) / 2, (z0 + z1) / 2

ctx = {"__name__": "road_tool_test", "kwargs": {"type": n.type()}}
exec(n.type().definition().sections()["ViewerStateModule"].contents(), ctx)
W = ctx["QtWidgets"]
app = W.QApplication.instance() or W.QApplication([])
parent = W.QWidget()
parent.resize(1360, 820)
parent.show()
hud = ctx["HudOverlay"](parent)
state = SimpleNamespace(node=n, hud=hud, shud=None, _m=lambda: m, _authored=read, _index=cook, _write=write, _redraw=lambda: None,
                        _terrain=lambda: None, _cell=lambda: 100.)
panel = ctx["RoadHud"](state)
panel.show(True)
app.processEvents()
SHIFT, CTRL = ctx["QtCore"].Qt.ShiftModifier, ctx["QtCore"].Qt.ControlModifier


def click(x, z, mods=0):
    panel.mouse("start", (x, z), mods)
    panel.mouse("end", (x, z), mods)


def drag(a, b, mods=0, rays=(None, None)):
    panel.mouse("start", a, mods, ray=rays[0])
    panel.mouse("drag", b, mods, ray=rays[1])
    panel.mouse("end", b, mods, ray=rays[1])


def hover(x, z, mods=0):
    panel.mouse("hover", (x, z), mods)


# --- snapping: the kind is known before the click
hover(x0 + 1, z0 + 2)
assert panel.snap["kind"] == "crossing" and len(panel.snap["roads"]) == 2, panel.snap
hover(xm, z0 + 3)
assert panel.snap["kind"] == "road" and panel.snap["point"][:2] == [xm, z0], panel.snap
hover(xs[0] + 1, zm)
hover(xm, zm)
assert panel.snap is None

# --- a flat road is a normal street: it joins the grid and gets its own class and width
panel.kind("Road")
click(xm, z0 + 2)
hover(xm, zm)
assert "%d m" % round(zm - z0) in panel.label.text(), panel.label.text()
click(xm, z1 - 2)
assert panel.key("Enter")
a = read()
street = a["roads"][-1]
assert not street.get("rw") and street["pts"] == [[xm, z0], [xm, z1]], street
ix = cook()
assert not ix["road_profiles"][street["id"]][0][0] and street["id"] in {r[0] for r in ix["roads"]}

# --- typed length and 15 degree steps
panel.key("Escape")
click(-1000., 1000.)
hover(-900., 1003.)
for k in "117":
    assert panel.key(k)
hover(-900., 1001., SHIFT)
assert "117 m" in panel.label.text(), panel.label.text()
click(-900., 1001., SHIFT)
assert panel.controls[-1][:2] == [-883., 1000.] and not panel.typed, panel.controls
for k in "50":
    panel.key(k)
panel.key("BackSpace")
assert panel.typed == "5" and panel.key("Escape") and not panel.typed and len(panel.controls) == 2
assert panel.key("BackSpace") and len(panel.controls) == 1

# --- height: Page Up raises the next point, the raised road is a bridge with piers, and it flies over the street below
panel.reset()
panel.set("step", 5.)
click(xm - 340., zm)
assert panel.key("PageUp") and panel.key("PageUp") and panel.key("PageUp") and panel.next == 15.
hover(xm - 240, zm)
assert "15.0 %" in panel.label.text(), panel.label.text()
click(xm - 120, zm)
hover(x0 + 1, zm)
assert panel.snap is None, "a deck 15 m up does not join the street under it"
panel.set("style", "Arch")
click(xm + 120, zm)
panel.set("style", "Automatic")
for _ in range(9):
    panel.key("PageDown")
assert panel.next == 0.
click(xm + 340., zm)
assert len(panel.controls) == 4 and [s["style"] for s in panel.sections] == ["Automatic", "Arch", "Automatic"], panel.sections
geo = panel.solid()
assert len(geo.prims()) > 300 and geo.findPointAttrib("Cd")
assert 14.5 < geo.boundingBox().maxvec()[1] - 15. < 70
panel.key("Enter")
bridge = read()["roads"][-1]
assert bridge["rw"]["options"]["kind"] == "Road" and max(bridge["ys"]) == 15.
cook()
assert {"Deck", "Piers", "Rib", "Hangers"} <= parts(bridge["id"]), parts(bridge["id"])

# --- edit: select it, change one section, move and remove a pier, raise a point with its handle
panel.tool("Edit")
click(xm, zm)
assert panel.editing == bridge["id"] and len(panel.controls) == 4, (panel.editing, panel.controls)
click(xm + 30., zm)
assert panel.section == 1
panel.fields["style"].setCurrentText("Cable-stayed")
piers = panel.pier_marks()
count = len(piers)
first = piers[0][1]
panel.mouse("start", (first[0], first[2]), 0)
assert panel.pier == 0, panel.pier
panel.mouse("drag", (first[0] + 9., first[2]), 0)
panel.mouse("end", (first[0] + 9., first[2]), 0)
assert abs(panel.pier_marks()[0][1][0] - first[0] - 9) < .5 and len(panel.piers) == count
assert panel.key("Delete") and len(panel.pier_marks()) == count - 1
p = panel.controls[1]
eye = (p[0], p[2] + 60., p[1] + 400.)


def ray(target):
    d = [b - a for a, b in zip(eye, target)]
    L = math.hypot(*d)
    return eye, tuple(v / L for v in d)


panel.eye = eye
top = panel.arrow(p)
panel.mouse("start", (p[0], p[1]), ray=ray(top))
assert panel.drag[0] == "height", panel.drag
panel.mouse("drag", (p[0], p[1]), ray=ray((top[0], top[1] + 5., top[2])))
panel.mouse("end", (p[0], p[1]), ray=ray((top[0], top[1] + 5., top[2])))
assert abs(panel.controls[1][2] - 20.) < .2, panel.controls[1]
low, top = panel.world(panel.controls[1]), panel.arrow(panel.controls[1])
assert panel.grab(p, panel.val("lanes") * 0, ray([a + .7 * (b - a) for a, b in zip(low, top)]))[0] == "height"  # its shaft
click((p[0] + panel.controls[2][0]) / 2, zm, CTRL)
assert len(panel.controls) == 5 and [s["style"] for s in panel.sections][1:3] == ["Cable-stayed"] * 2
panel.pop()
panel.commit()
cook()
assert {"Stays", "Pylons"} <= parts(bridge["id"]) and "Rib" not in parts(bridge["id"])
row = next(r for r in read()["roads"] if r["id"] == bridge["id"])
assert len(row["rw"]["piers"]) == count - 1

# --- flattened again it becomes a street; a street of the plan can be reshaped and comes back when the new one goes
panel.tool("Edit")
panel.load(street["id"])
assert panel.type == "Road" and len(panel.controls) == 2
panel.controls[1][:2] = [xm + 20., z1]
panel.refresh()
panel.commit()
assert next(r for r in read()["roads"] if r["id"] == street["id"])["pts"][-1] == [xm + 20., z1]
cook()
plan = sorted(plan_roads)[0]
panel.load(plan)
panel.controls[0][0] += 5
panel.refresh()
panel.commit()
a = read()
assert plan in a["roads_removed"] and a["roads"][-1]["replace"] == plan
m.authored_remove_road(a, a["roads"][-1]["id"])
assert plan not in a["roads_removed"]
write(a, "restore")
cook()

# --- a ramp between two roads merges with both by itself
panel.kind("Highway")
panel.tool("Draw")
click(-1200., 1500.)
click(1200., 1500.)
panel.commit()
low = read()["roads"][-1]["id"]
panel.next = 9.
click(0., 900.)
click(0., 2100.)
panel.commit()
high = read()["roads"][-1]["id"]
panel.kind("Ramp")
panel.next = 0.
click(-250., 1500.)
panel.next = 9.
hover(0., 1250.)
assert panel.snap["kind"] == "road" and panel.snap["roads"][0][0] == high
click(0., 1250.)
assert not panel.preview or panel.preview[0]["links"][0] and panel.preview[0]["links"][1]
panel.commit()
ramp = read()["roads"][-1]
assert [k[0] for k in ramp["rw"]["links"]] == [low, high] and ramp["rw"]["options"]["one_way"]
ix = cook()
assert abs(ix["road_profiles"][ramp["id"]][0][-1] - 9.) < .05

# --- a railway: own limits, rails and sleepers, kept out of the car traffic, buildings stand clear
panel.kind("Rail")
assert panel.val("grade") == 3.5 and panel.val("radius") == 150.
panel.next = 0.
click(xm - 500., zm + 25)
panel.next = 8.
click(xm + 500., zm + 25)
assert panel.preview and "Grade above target" not in panel.stats.text()
panel.commit()
rail = read()["roads"][-1]
assert rail["kind"] == "rail" and rail["rw"]["options"]["kind"] == "Rail"
ix = cook()
assert {"Rails", "Sleepers", "Piers"} <= parts(rail["id"])
import json
traffic = json.loads(g.stage().GetPrimAtPath("/World/City").GetAttribute("metropolaris:trafficRoads").Get())
assert rail["id"] not in {r[0] for r in traffic} and bridge["id"] in {r[0] for r in traffic}
assert ix["road_profiles"][rail["id"]]

# --- interchange: place, turn, raise as one, commit, take it back as a group and move it
before = len(read()["roads"])
panel.tool("Interchange")
panel.set("preset", "Diamond")
click(6000., 6000.)
assert len(panel.preview) == 6
drag(panel.turn_point()[:2], (6000. + 200., 6000. + 200.))
assert abs(panel.val("yaw") - 45.) < .01
panel.commit()
made = [r["id"] for r in read()["roads"][before:]]
assert len(made) == 6
cook()
panel.tool("Interchange")
hub = panel.roads[made[0]]
at = m.rw_station(hub, .3)[0]
click(*at[:2])
assert sorted(panel.members) == made and abs(panel.val("yaw")) < 1e-6
panel.fields["cx"].setValue(6100.)
panel.fields["lift"].setValue(4.)
panel.commit()
ix = cook()
moved = ix["road_profiles"][made[1]]
assert min(moved[0]) == 4. and len(read()["roads"]) == before + 6
new = m.rw_station([[q[0], q[2], y] for q, y in zip(moved[1], moved[0])], .5)[0]
old = m.rw_station(panel.roads[made[1]], .5)[0]
panel.sync(ix)
assert abs(new[0] - 6100.) < 1. and abs(new[1] - 6000.) < 1., new

# --- an interchange dropped on a crossing uses the two roads that are there
panel.tool("Interchange")
panel.set("reach", 120.)
hover(x0 + 1, z0 + 1)
click(x0 + 1, z0 + 1)
hosts = {d.get("replace") or d.get("update") for d in panel.preview} - {None, ""}
assert panel.preview and hosts & plan_roads, panel.stats.text()
panel.reset()

# --- the whole mouse path stays interactive
panel.tool("Draw")
panel.kind("Highway")
panel.next = 12.
click(3000., -3000.)
click(3400., -3000.)
t = time.perf_counter()
for i in range(20):
    hover(3700. + i, -2900.)
    panel.solid()
ms = (time.perf_counter() - t) * 50
print("mouse move with the solid preview of 700 m: %.0f ms" % ms)
assert ms < 120
panel.close()
hud.close()
# A height taken from a road is a suggestion: the next point still joins a lower road, and a new road starts on the ground.
panel.tool("Draw")
panel.given, panel.next = False, 10.
assert panel.aim((1., 2.), ((1., 300., 2.), (0., -1., 0.)), ctx["QtCore"].Qt.NoModifier) is not None
seen = []
find, panel.find = panel.find, lambda p, ray, h: seen.append(h)
for given in (False, True):
    panel.given, panel.next = given, 10.
    panel.aim((1., 2.), None, ctx["QtCore"].Qt.NoModifier)
del panel.find
assert seen == [None, 10.]
panel.given, panel.next = False, 10.
panel.reset()
assert panel.next == 0. and panel.fields["preset"].isEnabled()
panel.lift(1)
panel.reset()
assert panel.next == panel.val("step")
for kind, rails in (("Rail", False), ("Road", True)):
    panel.kind(kind)
    assert panel.val("rails") == rails
panel.lift(-1)
panel.set("style", "Suspension")
panel.tool("Draw")
assert panel.val("style") == "Automatic"

# F6 looks for the viewer again when a window covered it at the start.
from types import SimpleNamespace
opened = []
stub = SimpleNamespace(edit_mode=False, shud=None, _hud_open=lambda: opened.append(1), _hud=lambda: None)
ctx["CityState"]._toggle_edit(stub)
assert opened and stub.edit_mode

limits = [800, 800]
views = [SimpleNamespace(settings=lambda i=i: SimpleNamespace(getInstancedLightLimit=lambda: limits[i],
                                                              setInstancedLightLimit=lambda v: limits.__setitem__(i, v))) for i in (0, 1)]
viewer = SimpleNamespace(scene_viewer=SimpleNamespace(viewports=lambda: views))
ctx["CityState"]._lamp_limit(viewer, True)
assert limits == [0, 0]
ctx["CityState"]._lamp_limit(viewer, False)
assert limits == [800, 800]
print("OK road tool: snapping, streets, typed length, height, sections, piers, ramps, rail, interchange groups")
