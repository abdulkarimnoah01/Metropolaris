"""Make the public copy of a private Manhattan Live scene: no kit paths, no local HDRIs, no assets from outside this repository.
Run with H22 hython: tools/make_manhattan_public.py <private scene.hip> <new scene in h22/Manhattan/Midtown>"""
import json
import os
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import hou
from portable_signals import write_public_demo

root = Path(__file__).resolve().parents[1]
source, target = Path(sys.argv[1]), Path(sys.argv[2]).resolve()
if hou.isUIAvailable() or target.exists():
    raise RuntimeError("Use fresh hython with an unused target.")
hou.setUpdateMode(hou.updateMode.Manual)
hou.hipFile.load(source.as_posix(), suppress_save_prompt=True, ignore_load_warnings=True)
net, city = hou.node("/stage"), hou.node("/stage/Metropolaris")
version = city.type().name().rpartition("::")[2]
shown = next(n for n in net.children() if n.isDisplayFlagSet())
up = "$HIP" + "/.." * len(target.parent.relative_to(root).parts)

# Nodes of assets that are not in this repository, and the rested lights with local HDRIs.
for n in net.children():
    d = n.type().definition()
    own = d and (root / "otls").as_posix().lower() in d.libraryFilePath().replace(os.sep, "/").lower()
    foreign = d and not own and not Path(d.libraryFilePath()).resolve().is_relative_to(Path(hou.getenv("HFS")).resolve())
    if foreign or n.isBypassed():
        assert n != shown, n.path()
        up_node = n.inputs()[0] if n.inputs() else None
        for c in n.outputConnections():
            c.outputNode().setInput(c.inputIndex(), up_node)
        print("removed", n.name(), n.type().name())
        n.destroy()

rows = json.loads(city.evalParm("deploy_assets"))
assert all("/" not in f and "\\" not in f for r in rows for f in [r["file"], *r["lods"]]), "a model row holds a path"
city.parm("gis_file").set(up + "/fixtures/manhattan.geojson")
city.parm("manhattan_kits").set("")
city.setUserData("midtown_public", "v007")  # the portable snapshot format: the rows resolve under KitBash Root
settings = net.node("karmarendersettings")
if settings and settings.parm("camera"):
    settings.parm("camera").set("/cameras/camera3")
city.setComment("MANHATTAN  /  %s\nSet KitBash Root to your licensed kits for the full models." % target.stem.rpartition("_")[2])
for d in hou.hda.definitionsInFile("Embedded") if "Embedded" in hou.hda.loadedFiles() else ():
    d.destroy()
hou.setUpdateMode(hou.updateMode.AutoUpdate)
target.parent.mkdir(parents=True, exist_ok=True)
with TemporaryDirectory() as tmp:
    f = Path(tmp) / "scene.hip"
    hou.hipFile.save(f.as_posix())
    write_public_demo(f, target, version, "Metropolaris")
raw = target.read_bytes().lower()
assert not [w for w in (b":/assets", b"/users/", b"nimbus::") if w in raw]
print("Saved", target)
sys.stdout.flush()
os._exit(0)
