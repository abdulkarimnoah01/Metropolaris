"""H22. Local texture conversion, stable shot tiers, cache fallback and instancing."""
from pathlib import Path
from tempfile import TemporaryDirectory
import os
import json
import hou
import numpy as np
from pxr import Usd, UsdGeom, UsdShade, Gf, Sdf

root = Path(__file__).resolve().parents[1]
version = os.getenv("METROPOLARIS_CITY_VERSION", "1.63")
hou.hda.installFile((root/"otls"/f"metropolaris_city_{version}.hda").as_posix(),
                    change_oplibraries_file=False, force_use_assets=True)
city = hou.node("/stage").createNode("metropolaris::city::"+version)
m = city.hdaModule()
assert city.parm("gs_mode").evalAsString() == "mesh"
assert city.parm("night_pull").containingFolders()[-1] == "Night Mode"
with TemporaryDirectory() as tmp:
    folder = Path(tmp)
    file = (folder/"Tower.usda").as_posix()
    tex = folder/"basecolor.exr"
    m._night_write(tex, np.tile(np.linspace(.1,1,16)[None,:,None],(16,1,3)))
    before = tex.read_bytes()
    source = Usd.Stage.CreateNew(file)
    source.SetDefaultPrim(UsdGeom.Xform.Define(source,"/Tower").GetPrim())
    mesh = UsdGeom.Mesh.Define(source,"/Tower/WindowGlass")
    mesh.CreatePointsAttr([(-1,0,1),(1,0,1),(1,3,1),(-1,3,1),(0,0,-1)])
    mesh.CreateFaceVertexCountsAttr([4])
    mesh.CreateFaceVertexIndicesAttr([0,1,2,3])
    mesh.CreateSubdivisionSchemeAttr("none")
    UsdGeom.PrimvarsAPI(mesh).CreatePrimvar("st",Sdf.ValueTypeNames.TexCoord2fArray,
        "faceVarying").Set([(0,0),(1,0),(1,1),(0,1)])
    mat = UsdShade.Material.Define(source,"/Tower/Glass")
    sh = UsdShade.Shader.Define(source,"/Tower/Glass/basecolor")
    sh.CreateIdAttr("UsdUVTexture")
    sh.CreateInput("file",Sdf.ValueTypeNames.Asset).Set(Sdf.AssetPath(tex.as_posix()))
    UsdShade.MaterialBindingAPI.Apply(mesh.GetPrim()).Bind(mat)
    source.GetRootLayer().Save()
    panes, atlas = m.night_cache(file,tmp)
    assert len(panes["ids"])==1 and any("converted" in t for t in panes["notes"]),panes["notes"]
    assert (atlas/"Emission_Base.exr").is_file() and tex.read_bytes()==before
    stage = Usd.Stage.CreateInMemory()
    proto = stage.DefinePrim("/City/Massing/Prototypes/Tower","Xform")
    proto.GetReferences().AddReference(file)
    proto.SetCustomDataByKey("metropolaris:asset",file)
    pi = m._instancer(stage,"/City/Massing",[proto.GetPath()],[
        ("A",0,(0,0,-30),0,(1,1,1)),("B",0,(0,0,-80),.2,(1,1,1)),
        ("C",0,(0,0,-5),0,(1,1,1)),("D",0,(0,0,-75),0,(1,1,1))])
    cam = UsdGeom.Camera.Define(stage,"/Cam")
    cam.CreateFocalLengthAttr(40)
    cam.CreateHorizontalApertureAttr(36)
    cam.CreateVerticalApertureAttr(20.25)
    op = cam.AddTranslateOp()
    for f,z in [(1,20),(60,-6),(120,20)]:
        op.Set((0,1.5,z),f)
    cfg = dict(root="/City",camera="/Cam",first=1,last=120,height=900,width=1600,protected=[],
               landmark="D",pins=set(),scope=dict(center=(0,0),radius=100,limit=20))
    plan = m._gs_plan(stage,**cfg)
    assert [(r[2],r[4]) for r in plan]==[("A","detail"),("B","lite")], plan
    assert len(m._gs_plan(stage,**dict(cfg,pins={"A"})))==1
    assert not m._gs_plan(stage,**dict(cfg,protected=[m.KZRegion({"incl":[[(-5,-100),(5,-100),(5,0),(-5,0)]]})]))
    assert not m._gs_cache(folder,file,"lite",True,False)[0]
    cloud, meta = m._gs_cache(folder,file,"lite",True,True)
    assert meta["count"]==25000
    assert m._gs_cache(folder,file,"lite",True,False)[0]==cloud
    assert not m._gs_cache(folder,file,"lite",False,False)[0]
    assert not m._gs_cache(folder,file,"detail",True,False)[0]
    read = Usd.Stage.Open(cloud.as_posix())
    assert len(read.GetDefaultPrim().GetAttribute("positions").Get())==25000
    read = None
    tex.write_bytes(before+b"changed")
    assert not m._gs_cache(folder,file,"lite",True,False)[0]
    source = stage = mesh = mat = sh = None
print("OK source maps, protected lots, 120-frame projection, cache keys and native USD splats")
