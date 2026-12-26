"""H22. A real two-instance, stacked-UV asset and a procedural city."""
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import os
import hou
import numpy as np
from pxr import Gf, Usd, UsdGeom, Vt

root = Path(__file__).resolve().parents[1]
version = os.getenv("METROPOLARIS_CITY_VERSION","1.64")
hou.hda.installFile((root/"otls"/f"metropolaris_city_{version}.hda").as_posix(),
                    change_oplibraries_file=False, force_use_assets=True)
city = hou.node("/stage").createNode("metropolaris::city::"+version)
m = city.hdaModule()
assert "Lookdev" in city.parm("night_on").containingFolders()
assert not city.evalParm("night_on")
for curve in m.NIGHT_PROFILES.values():
    assert [m.night_curve(curve,h) for h in (19,22,3)] == list(curve[:3])
    assert abs(m.night_curve(curve,23.99999)-m.night_curve(curve,0)) < 1.e-5

with TemporaryDirectory() as tmp:
    path = (Path(tmp)/"Tower.usda").as_posix()
    s = Usd.Stage.CreateNew(path)
    s.SetDefaultPrim(UsdGeom.Xform.Define(s,"/Tower").GetPrim())
    points = []
    for y in range(8):
        for x in range(6):
            points.extend((x*2+u,y*3+v,1.) for u,v in ((0,0),(1,0),(1,2),(0,2)))
    for label in ("WindowGlass","GlassRoof","WindowFrame","GlassDoor","NeonSign"):
        mesh = UsdGeom.Mesh.Define(s,"/Tower/"+label)
        mesh.CreatePointsAttr(points+[(0.,0.,-1.)])
        mesh.CreateFaceVertexCountsAttr([4]*48)
        mesh.CreateFaceVertexIndicesAttr(list(range(192)))
        mesh.CreateSubdivisionSchemeAttr("none")
        UsdGeom.PrimvarsAPI(mesh).CreatePrimvar("st",m.Sdf.ValueTypeNames.TexCoord2fArray,
            "faceVarying").Set([(0,0),(1,0),(1,1),(0,1)]*48)
    s.GetRootLayer().Save()
    data, folder = m.night_cache(path,tmp)
    assert len(data["ids"])==48 and len(set(data["ids"]))==48
    assert len(list(folder.glob("*.exr")))==6
    before = (folder/"panes.npz").stat().st_mtime_ns
    edited,_ = m.night_cache(path,tmp,edits={"1":{"allow":False}})
    assert edited["mask"].sum()==47
    settings = dict(animate=False,hour=22,cluster=.7,correlation=.45,gain=1.,amount=1.,seed=42,
                    blend=1.,variation=.2,rules={},mode="preview",cache=tmp,center=(0.,0.),
                    distance=200,limit=4,radius=300,baked=True,detail="atlas",landmark="",crown=0.,
                    spill=0.,spill_limit=0,masks={})
    def compose(order):
        stage = Usd.Stage.CreateInMemory()
        inst = UsdGeom.PointInstancer.Define(stage,"/City/Merged/Massing")
        src = stage.DefinePrim("/City/Merged/Massing/Prototypes/Tower","Xform")
        src.GetReferences().AddReference(path)
        src.SetCustomDataByKey("metropolaris:asset",path)
        inst.CreatePrototypesRel().SetTargets([src.GetPath()])
        inst.CreateProtoIndicesAttr([0,0])
        inst.CreatePositionsAttr([(0,0,0) if i=="A" else (20,0,0) for i in order])
        inst.GetPrim().CreateAttribute("metropolaris:instanceIds",m.Sdf.ValueTypeNames.StringArray).Set(list(order))
        total,lit = m.night_author(stage,"/City",settings)
        assert total==96 and 0<lit<96
        assert list(inst.GetPrim().GetAttribute("primvars:mp_building_type").Get())==[1,1]
        return {p.GetCustomDataByKey("mpBuilding"):list(p.GetAttribute("primvars:mp_window_id").Get())
                for p in stage.Traverse() if p.GetName()=="Rooms"}
    a=compose("AB")
    assert a==compose("BA") and a["A"]!=a["B"]
    settings["rules"]={"city":{"occupancy":1.},"window:A:1":{"force":0}}
    b=compose("BA")
    assert len(b["A"])==47 and len(b["B"])==48 and 1 not in b["A"]
    settings["rules"]={"city":{"occupancy":0.},"window:A:1":{"force":1}}
    assert compose("AB")=={"A":[1]}
    assert (folder/"panes.npz").stat().st_mtime_ns==before
    city.setParms(dict(plan_source="grid",grid_sizex=240,grid_sizey=240,grid_blockx=80,grid_blocky=80,
                       look="night",night_cache=tmp,lay_facades=1,zone_mode="auto"))
    def cook():
        stage=city.stage()
        assert stage and not city.errors(), [(p.name(),p.errors()) for p in city.children() if p.errors()]
        return stage.GetPrimAtPath("/World/City/Night")
    assert not cook()
    counts=[city.node(n).cookCount() for n in ("generate","sidewalks")]
    city.parm("night_on").set(1)
    group=cook()
    assert group and group.GetCustomDataByKey("night:panes")>0
    at22=group.GetCustomDataByKey("night:occupied")
    city.parm("night_hour").set(3)
    assert cook().GetCustomDataByKey("night:occupied") < at22
    city.parm("night_limit").set(1)
    assert cook().GetCustomDataByKey("night:buildings")==1
    stage = city.stage()
    assert stage.GetPrimAtPath("/World/City/Looks/glass/surface").GetAttribute("inputs:emission").Get()>0
    assert any(p.GetName()=="NightGlass" for p in stage.Traverse())
    city.parm("night_blend").set(0)
    assert not cook() and counts==[city.node(n).cookCount() for n in ("generate","sidewalks")]
    print("OK Night Mode: schedules, masks, stacked UVs, duplicate/reorder, overrides, bypass and cook isolation")
