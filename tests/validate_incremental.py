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
auto = [dict(style="Automatic", rise=0.), dict(style="Arch", rise=0.), dict(style="Automatic", rise=0.)]
check("railway", lambda a: m.rw_apply(a, [m.rw_design(path((-80, 41, 0), (-30, 41, 6), (30, 41, 6), (80, 41, 0)), dict(
    kind="Rail", lanes=1, lane=4.4, shoulder=.6, grade=20.), sections=auto)]), 12)
n.setParms(dict(terrain_relief=40, terrain_scale=300))
sha()
check("bridge on hills", lambda a: m.rw_apply(a, [m.rw_design(path((-90, 13, 0), (0, 23, 12), (90, 33, 0)), dict(kind="Bridge"))]), 6)
check("bridge past the edge", lambda a: m.rw_apply(a, [m.rw_design(path((420, 13, 0), (500, 23, 12), (560, 33, 0)), dict(kind="Bridge"))]), 999)
print("INCREMENTAL OK")
