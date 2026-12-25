"""1.63: a large plan paved in cells covers the same ground as one plan, and an edit replans only the cells it touches."""
from pathlib import Path
import sys
import hou
import numpy as np

root = Path(__file__).resolve().parents[1]
version = (root/"VERSION").read_text().strip()
hou.hda.installFile((root/f"otls/metropolaris_city_{version}.hda").as_posix(), change_oplibraries_file=False, force_use_assets=True)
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
# Corner pieces must not depend on the cells: bends of a centimetre beside the corners, and pieces on a cell side.
rng = np.random.default_rng(3)
def street(v, across):
    """A 10 m street with a slight bend 2 m before and after each crossing."""
    t = np.array(sorted([-850, 850] + [c+s*7.1 for c in range(-800, 801, 200) for s in (-1, 1)]))
    sides = [np.column_stack((t, np.full(len(t), v+e)+rng.uniform(-.02, .02, len(t)))) for e in (5, -5)]
    return [(s[:, ::-1] if across else s).round(4).tolist() for s in sides]
def kinds(plans):
    return [(p[0], *p[2]) for plan in plans for p in plan["pieces"]]
def lost(a, b):
    return [p for p in a if not any(p[0] == q[0] and np.hypot(p[1]-q[1], p[2]-q[2]) < .1 for q in b)]
def slabs(plans):
    ring = lambda p: abs(np.dot(p[:, 0], np.roll(p[:, 1], 1))-np.dot(p[:, 1], np.roll(p[:, 0], 1)))/2
    return sum(ring(np.asarray(p)-p[0]) for plan in plans for p in [*plan["rectangles"], *map(np.asarray, plan["flags"])])
for move in (-6, -9.6):  # a corner fan, then a grate, across the cell side at .5
    crossing = [street(v, across) for v in range(-800, 801, 200) for across in (0, 1)]
    crossing = [[(np.array(side)+move).tolist() for side in road] for road in crossing]
    town = dict(roads=sorted(crossing), width=3., bounds=[-860, -860, 860, 860], imported=True)
    split = g["requests"](town)
    assert len(split) > 3
    split = [p for _, p in g["layouts"](n, m, split)]
    once = [g["layouts"](n, m, [town])[0][1]]
    one, many = slabs(once), slabs(split)
    print("slabs", round(one, 1), round(many, 1))
    assert abs(one-many) < one*2e-4, "a gap or an overlap in the paving"
    split, once = kinds(split), kinds(once)
    print("corner pieces", len(once), "in cells", len(split))
    assert len(once) > 900 and not lost(once, split) and not lost(split, once) and len(once) == len(split), (
        move, lost(once, split)[:4], lost(split, once)[:4])
near = dict(request, exclusion=[[-460, -400, -340, -390, 9]])
known = set(m._PAVE_CELLS)
g["layouts"](n, m, g["requests"](near))
fresh = len(set(m._PAVE_CELLS)-known)
print("replanned cells", fresh, "of", len(jobs))
assert 0 < fresh < len(jobs)
print("PAVING CELLS OK")
