"""City 1.65: a hand-drawn road leaves the automatic districts and the skyline where they are (hython)."""
import json
import math
import os
from pathlib import Path
from tempfile import TemporaryDirectory

import hou
from pxr import UsdGeom

root = Path(__file__).resolve().parents[1]
version = os.getenv("METROPOLARIS_CITY_VERSION", "1.65")
otls = Path(os.getenv("METROPOLARIS_OTLS_DIR", root / "otls"))
hou.hda.installFile(str(otls / f"metropolaris_city_{version}.hda"), change_oplibraries_file=False, force_use_assets=True)
n = hou.node("/stage").createNode("metropolaris::city::" + version, "RoadDistricts")
m = n.hdaModule()
n.setParms(dict(plan_source="grid", grid_sizex=1050, grid_sizey=900, grid_blockx=150, grid_blocky=125, infill=1, zone_mode="auto",
                traffic_mode="off", paving_mode="basic"))
g = n.node("generate")
failed = []


def cook(a=None):
    n.parm("authored").set(m.authored_dump(a) if a else "")
    stage = g.stage()
    assert stage and not g.errors(), g.errors()
    ix = m.lot_index()
    return ix, {i: (tuple(c), z, h) for i, c, z, h in zip(ix["ids"], ix["c"].round(2).tolist(), ix["zone"], ix["h"].round(3).tolist())}


def compare(label, a, least=.9):
    """The lots the edit leaves in place keep their zone and height."""
    ix, new = cook(a)
    same = [i for i in base if i in new and math.dist(new[i][0], base[i][0]) < .05]
    zones = sum(new[i][1] != base[i][1] for i in same)
    heights = sum(new[i][2] != base[i][2] for i in same)
    tall = [sum(v[1] == "skyscraper" for v in d.values()) for d in (base, new)]
    print(f"{label}: {len(same)}/{len(base)} lots in place, {zones} changed zone, {heights} changed height, skyscrapers {tall[0]} -> {tall[1]}")
    if zones or heights or len(same) < least * len(base):
        failed.append(label)
    return ix


ix, base = cook()
assert base
pts = [p for r in ix["roads"] for p in r[1]]
x0, x1 = min(p[0] for p in pts), max(p[0] for p in pts)
z0, z1 = min(p[1] for p in pts), max(p[1] for p in pts)
print("plan", x0, x1, z0, z1, "roads", len(ix["roads"]))

# a highway of the Blueprint kind, clear of the grid
a = m.authored_load("")
m.authored_add_road(a, [(600, -690), (600, -1310)], "primary", w=30, kind="highway")
compare("far highway", a)
box = UsdGeom.Camera(g.stage().GetPrimAtPath("/World/Cameras/Plan"))
eye = box.ComputeLocalToWorldTransform(0).ExtractTranslation()
half = box.GetVerticalApertureAttr().Get() / 20  # orthographic: tenths of a metre
if not (eye[2] - half <= -1310 + 1 and eye[2] + half >= z1 - 1):
    failed.append("the Plan camera covers the road")

# the same highway from the Roads tool: an overlay deck, which takes no lot away
a = m.authored_load("")
m.rw_apply(a, [m.rw_design([[600, -690, 9], [600, -1310, 9]], dict(kind="Highway", elevation=9.0))])
compare("Roads tool highway", a, 1)

# a street that starts on the plan's edge: only the lots beside the new junction may move
a = m.authored_load("")
m.authored_add_road(a, [(x1, (z0 + z1) / 2 + 30), (x1 + 620, (z0 + z1) / 2 + 30)], "primary")
compare("street out of the edge", a)

# streets out of each outer street: the blocks along it keep their names, so their parcels and lot ids stay
for lots, least in (("parcels", 1), ("frontage", .98)):  # frontage lots stand on the street that is cut
    n.parm("lot_method").set(lots)
    ix, base = cook()
    for side, line in (("south", [(115, z1), (115, z1 + 600)]), ("north", [(115, z0), (115, z0 - 600)]),
                       ("east", [(x1, -40), (x1 + 600, -40)]), ("west", [(x0, -40), (x0 - 600, -40)])):
        a = m.authored_load("")
        m.authored_add_road(a, line, "primary")
        compare(f"{lots}, street {side}", a, least)
        m.authored_add_road(a, [(q[0] + (30 if side in ("north", "south") else 0), q[1] - (30 if side in ("east", "west") else 0)) for q in line], "primary")
        compare(f"{lots}, two streets {side}", a, least)
n.parm("lot_method").set("parcels")
ix, base = cook()

# a street saved before 1.65 has no `names`: it keeps renaming the blocks, because that scene's locks and overrides use those ids
a = m.authored_load("")
m.authored_add_road(a, [(115, z1), (115, z1 + 600)], "primary")
a["roads"][0].pop("names")
if not any(i.startswith("blk_grid_ew_000_7_") for i in cook(a)[1]):
    failed.append("the ids of an older scene")

# the plan's own edge street reshaped by hand still marks the plan's edge
edge = max(ix["roads"], key=lambda r: min(p[0] for p in r[1]))
a = m.authored_load("")
m.authored_add_road(a, [(p[0] + 60 * (0 < k < len(edge[1]) - 1), p[1]) for k, p in enumerate(edge[1])], "residential")
a["roads"][-1]["replace"], a["roads_removed"] = edge[0], [edge[0]]
compare("reshaped edge street", a, .85)

# the block at the new junction gets another name and centre, and keeps its district
n.parm("park_amount").set(.15)
ix, base = cook()
a = m.authored_load("")
m.authored_add_road(a, [(1050, -130), (1650, -130)], "primary")
compare("junction beside a block", a)
n.parm("park_amount").revertToDefaults()

# no streets but drawn ones: they are the plan, so the city still has its centre
n.parm("plan_source").set("none")
a = m.authored_load("")
for k in range(5):
    m.authored_add_road(a, [(k * 150, 0), (k * 150, 600)], "residential")
    m.authored_add_road(a, [(0, k * 150), (600, k * 150)], "residential")
ix, drawn = cook(a)
zones = {z: sum(v[1] == z for v in drawn.values()) for z in {v[1] for v in drawn.values()}}
print("drawn city", zones)
if not zones.get("skyscraper") or len(zones) < 3:
    failed.append("a city of drawn streets")

# a map without a boundary: a long street out of it does not turn zoning by blocks into zoning by cells
N = 22
rows = [[[i * 150, 0], [i * 150, (N - 1) * 125]] for i in range(N)] + [[[0, i * 125], [(N - 1) * 150, i * 125]] for i in range(N)]
with TemporaryDirectory() as tmp:
    path = Path(tmp, "plan.geojson")
    path.write_text(json.dumps(dict(type="FeatureCollection", metropolaris=dict(crs="local_m"), features=[
        dict(type="Feature", id="s%02d" % i, properties=dict(highway="residential"), geometry=dict(type="LineString", coordinates=r))
        for i, r in enumerate(rows)])), encoding="utf8")
    n.setParms(dict(gis_file=path.as_posix(), lot_method="frontage", lot_rows=1))
    ix, base = cook()
    z = -430 if min(p[1] for r in ix["roads"] for p in r[1]) < -1 else 430
    a = m.authored_load("")
    m.authored_add_road(a, [(3150, z), (11150, z)], "primary")
    compare("long street out of a map", a)

    # Advanced City Plan places its centres on the junctions of the map
    n.setParms(dict(osm_adapt="advanced", osm_block=0, lot_rows=1))
    ix, base = cook()
    compare("street out of an advanced plan", a)

assert not failed, "moved: " + ", ".join(failed)
print("ROAD DISTRICTS OK")
