"""Create the 1.63 Roads tool study in a fresh hython process: hython tools/make_road_tool_demo.py [output.hip]"""
from pathlib import Path
import sys

import hou

root = Path(__file__).resolve().parents[1]
output = Path(sys.argv[1]) if len(sys.argv) > 1 else root/"h22/Streets/metropolaris_road_tool_v001.hip"
if hou.isUIAvailable() or output.exists():
    raise RuntimeError("Use a fresh hython process and an unused output HIP path.")
hou.hda.installFile((root/"otls/metropolaris_city_1.63.hda").as_posix(), change_oplibraries_file=False, force_use_assets=True)
net = hou.node("/stage")
n = net.createNode("metropolaris::city::1.63", "Roads")
m = n.hdaModule()
n.setParms(dict(plan_source="grid", grid_sizex=900, grid_sizey=750, grid_blockx=150, grid_blocky=125, tile_size=250,
                ia_mode="road", ia_road_type="road", lamp_when="auto", infill=1, traffic_mode="off", paving_mode="basic"))
a = m.authored_load("")
# The grid lies at x 0 to 900 and z -750 to 0. The river runs east of it.
m.authored_river_add(a, [(1350, -1100), (1340, -375), (1335, 260), (1350, 800)], 240., 10.)


def draw(points, options, styles, rise=()):
    sections = [dict(style=s, rise=float(rise[i]) if i < len(rise) else 0.) for i, s in enumerate(styles)]
    return m.rw_apply(a, [m.rw_design(points, options, sections=sections)])[0]


bare = dict(barrier=False, signs=False)
bridge = draw([[900, -375, 0], [1090, -375, 11], [1190, -375, 12], [1490, -375, 12], [1590, -375, 11], [1800, -375, 0]],
              dict(kind="Highway", lanes=2, radius=90., grade=9., spacing=36.), ["Girder", "Girder", "Suspension", "Girder", "Girder"], [0, 0, 42])
arch = draw([[450, 0, 0], [450, 190, 12], [450, 330, 12], [450, 520, 0]],
            dict(bare, kind="Road", lanes=1, shoulder=2.4, grade=9.), ["Automatic", "Arch", "Automatic"])
rail = draw([[-300, 260, 0], [620, 260, 0], [1190, 260, 11], [1490, 260, 11], [1980, 260, 0]],
            dict(bare, kind="Rail", lanes=2, lane=4.4, shoulder=.8, grade=3.5, radius=150., lights=False, paint=False, rails=False, spacing=30.),
            ["Girder", "Girder", "Truss", "Girder"])
m.rw_apply(a, m.rw_junction(2220, -375, dict(preset="Cloverleaf", reach=420., radius=48.)))
n.parm("authored").set(m.authored_dump(a))
n.setComment("Press Enter over the view, choose Roads, then draw. Click a road with Edit to change it.")
n.setGenericFlag(hou.nodeFlag.DisplayComment, True)
out = net.createNode("pythonscript", "Review_Cameras")
out.setInput(0, n)
out.parm("python").set("""node = hou.pwd()
m = node.inputs()[0].hdaModule()
stage = node.editableStage()
m._camera(stage, "/World/Cameras/Suspension", (1130, 60, -120), (1330, 22, -375))
m._camera(stage, "/World/Cameras/Arch", (660, 50, 420), (455, 12, 255))
m._camera(stage, "/World/Cameras/Railway", (1130, 45, 420), (1330, 10, 260))
m._camera(stage, "/World/Cameras/Overview", (700, 900, 1350), (1050, 0, -150))
""")
out.setDisplayFlag(True)
net.layoutChildren()
n.setCurrent(True, clear_all_selected=True)
assert out.stage()
for node in (n.node("generate"), n, out):
    assert not node.errors(), (node.path(), node.errors())
made = {str(p.GetPath()).split("/Roadways/")[1] for p in n.node("generate").stage().Traverse() if "/Roadways/" in str(p.GetPath())}
for part in (bridge+"/Backstay", arch+"/Rib", rail+"/Web", rail+"/Sleepers"):
    assert part in made, part
hou.hipFile.save(output.as_posix())
print("Roads", len({p.split("/")[0] for p in made}), "buildings", len(m.lot_index()["ids"]), output)
