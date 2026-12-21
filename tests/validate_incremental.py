"""1.63: an edit that reuses what it can gives the same city as a build from scratch, and rebuilds only the tiles it touches."""
from pathlib import Path
import hashlib
import json
import sys
import hou
import numpy as np

root = Path(__file__).resolve().parents[1]
version = (root/"VERSION").read_text().strip()
hou.hda.installFile((root/f"otls/metropolaris_city_{version}.hda").as_posix(), change_oplibraries_file=False, force_use_assets=True)
n = hou.node("/stage").createNode(f"metropolaris::city::{version}", "Edits")
n.setParms(dict(plan_source="grid", street_pattern="grid", grid_sizex=900, grid_sizey=900, tile_size=150))
m, gen, authored = n.hdaModule(), n.node("generate"), n.parm("authored")
city = n.evalParm("city_root").rstrip("/")


def sha():
    text = gen.stage().Flatten().ExportToString()
    assert not gen.errors(), gen.errors()
    return hashlib.sha256("\n".join(l for l in text.splitlines() if "timing" not in l).encode()).hexdigest()


def forget():
    for cache in (m._LOT_CACHE, m._TILE_CACHE, m._RW_CACHE):
        cache.clear()
    gen.cook(force=True)


def check(label, change, most):
    a = m.authored_load(authored.eval())
    result = change(a)
    authored.set(m.authored_dump(a))
    warm = sha()
    rebuilt = len(m.LOTS[city]["rebuilt_tiles"])
    forget()
    assert warm == sha(), label + ": the edited city differs from one built from scratch"
    total = len(m.LOTS[city]["rebuilt_tiles"])
    print(label, "rebuilt", rebuilt, "of", total)
    assert rebuilt <= most and (most > 99 or most < total), (label, rebuilt, total)
    return result


sha()
every = np.array([q for r in m.lot_index(city)["roads"] for q in r[1]])
X, Z = (every.min(0)+every.max(0))/2
def path(*pts):
    return [[x+X, z+Z, y] for x, z, y in pts]


bridge = check("bridge", lambda a: m.rw_apply(a, [m.rw_design(path((-60, 13, 0), (0, 23, 12), (60, 33, 0)), dict(kind="Bridge"))])[0], 6)
def move(a):
    m.rw_apply(a, [m.rw_design(path((-60, 15, 0), (0, 25, 9), (60, 35, 0)), dict(kind="Bridge"))], bridge)
check("move the bridge", move, 6)
street = min((r for r in m.lot_index(city)["roads"] if r[0] != bridge), key=lambda r: abs(np.mean(r[1], 0)-(X, Z)).sum())
pts = [[x, z, 0.] for x, z in street[1]]
def ramp(a):
    p, t, _ = m.rw_station(pts, .43)
    links = [m.rw_link(street[0], .43, 1), None]
    return m.rw_apply(a, [m.rw_design([p[:2]+[0.], [p[0]+70*t[0]-40*t[1], p[1]+70*t[1]+40*t[0], 6.]], dict(kind="On ramp"), "Manual", links)])[0]
check("ramp on a street", ramp, 8)
check("ordinary street", lambda a: m.authored_add_road(a, [p[:2] for p in path((-70, -31, 0), (66, -31, 0))], "residential"), 12)
def remove(a):
    a["roads"] = [r for r in a["roads"] if r["id"] != bridge]
check("remove the bridge", remove, 6)
n.setParms(dict(terrain_relief=40, terrain_scale=300))
sha()
check("bridge on hills", lambda a: m.rw_apply(a, [m.rw_design(path((-90, 13, 0), (0, 23, 12), (90, 33, 0)), dict(kind="Bridge"))]), 6)
check("bridge past the edge", lambda a: m.rw_apply(a, [m.rw_design(path((420, 13, 0), (500, 23, 12), (560, 33, 0)), dict(kind="Bridge"))]), 999)
n.destroy()

# A large plan in cells paves the same ground as one plan.
n = hou.node("/stage").createNode(f"metropolaris::city::{version}", "Cells")
m = n.hdaModule()
g = {}
exec(compile(n.node("sidewalks").parm("python").eval().replace("cook(hou.pwd())", ""), "city_paving", "exec"), g)
def rectangle(a, b, w):
    (x0, z0), (x1, z1) = a, b
    l = np.hypot(x1-x0, z1-z0)
    dx, dz = -(z1-z0)/l*w/2, (x1-x0)/l*w/2
    return [[[x0+dx, z0+dz], [x1+dx, z1+dz]], [[x0-dx, z0-dz], [x1-dx, z1-dz]]]
lines = [rectangle((v, -800), (v, 800), 10) for v in range(-800, 801, 100)] + [rectangle((-800, v), (800, v), 10) for v in range(-800, 801, 100)]
request = dict(roads=sorted(lines), width=3., bounds=[-150, -120, 160, 140], imported=True)
jobs = g["requests"](request)
assert len(jobs) > 3
cells = [p for _, p in g["layouts"](n, m, jobs)]
whole = g["layouts"](n, m, [request])[0][1]
def area(t):
    t = np.asarray(t).reshape(-1, 3, 2)
    a, b = t[:, 1]-t[:, 0], t[:, 2]-t[:, 0]
    return float(abs(a[:, 0]*b[:, 1]-a[:, 1]*b[:, 0]).sum()/2)
for part in ("proxy", "surround", "surface", "apron"):
    one, many = area(whole[part]), sum(area(p[part]) for p in cells)
    print(part, round(one, 1), round(many, 1))
    assert one > 0 and abs(one-many) < max(1., one*1e-5), part
one, many = len(whole["rectangles"])+len(whole["flags"]), sum(len(p["rectangles"])+len(p["flags"]) for p in cells)
assert abs(one-many) <= one*.01, (one, many)
near = dict(request, exclusion=[[-460, -400, -340, -390, 9]])
known = set(m._PAVE_CELLS)
g["layouts"](n, m, g["requests"](near))
fresh = len(set(m._PAVE_CELLS)-known)
print("replanned cells", fresh, "of", len(jobs))
assert 0 < fresh < len(jobs)
print("INCREMENTAL OK")
