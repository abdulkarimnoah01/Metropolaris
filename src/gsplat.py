"""City 1.62. Asset preparation is explicit. Shot cooks only read the published local cache."""
from pathlib import Path as _GSPath


def _gs_id(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()[:24]


def _gs_json(file, data):
    tmp = file.with_suffix(".%d.tmp" % os.getpid())
    tmp.write_text(json.dumps(data, indent=2), "utf8")
    os.replace(tmp, file)


def _gs_selection(node):
    # Same upstream source for Pull and Build. Neither reads its own output.
    stage = node.node("lighting").stage()
    root = node.evalParm("city_root").rstrip("/")
    if not stage or not stage.GetPrimAtPath(root):
        raise ValueError("Cook a city and deploy building assets first.")
    rows = _night_buildings(stage, root, dict(center=node.parmTuple("night_center").eval(),
                             radius=node.evalParm("night_radius"),limit=node.evalParm("night_limit")))
    return sorted({r[3] for r in rows})


def night_pull(node):
    """Pull the deployed shot, independent of the workstation's default gallery."""
    import hou
    paths = _gs_selection(node)
    if not paths:
        raise hou.NodeWarning("No USD buildings in Shot & Cache. Check deployment, shot center and radius.")
    cache = node.evalParm("night_cache")
    masks = json.loads(node.evalParm("night_masks") or "{}")
    results, errors = {}, []
    for path in paths:
        try:
            panes, folder = night_cache(path, cache, node.evalParm("night_baked"), masks.get(os.path.basename(path)))
            count = int(panes["mask"].sum())
            results[path] = dict(confirmed=count, candidates=len(panes["ids"]),
                                 atlas=(folder/"Emission_Base.exr").as_posix(), notes=panes["notes"].tolist())
        except Exception as exc:
            errors.append(os.path.basename(path)+"  "+str(exc))
    if not results:
        raise hou.NodeError("\n".join(errors))
    lit = sum(r["confirmed"] for r in results.values())
    review = [os.path.basename(f) for f,r in results.items() if not r["confirmed"]]
    report = _GSPath(cache)/("pull_"+_gs_id(paths)+".json")
    _gs_json(report,dict(assets=results,errors=errors))
    summary = "%d assets  |  %s panes  |  %d without glass  |  %d failed" % (
        len(results),format(lit,","),len(review),len(errors))
    with hou.undos.group("Pull Night Assets"):
        node.setParms(dict(night_summary=summary,night_on=1,night_mode="preview",look="night",look_emission=1))
        if node.evalParm("night_blend")<=0:
            node.parm("night_blend").set(1.)
    if hou.isUIAvailable():
        hou.ui.displayMessage(summary,details="\n".join([str(report)]+errors+review))
    return results


def _gs_texture(path, uv):
    import OpenImageIO as oi
    buf = oi.ImageBuf(path)
    spec = buf.spec()
    if spec.width <= 0 or spec.nchannels < 1:
        raise IOError(path)
    w,h = min(768,spec.width),min(768,spec.height)
    small = oi.ImageBufAlgo.resample(buf, True, roi=oi.ROI(0,w,0,h,0,1,0,min(3,spec.nchannels)))
    pixels = small.get_pixels(oi.FLOAT)
    if pixels is None:
        raise IOError(small.geterror())
    rgb = pixels[(h*((1.-uv[:,1])%1.)).astype(int)%h,(w*(uv[:,0]%1.)).astype(int)%w,:3]
    if path.lower().endswith((".jpg",".jpeg",".png",".tga")):
        rgb = np.maximum(rgb,0.)**2.2
    return rgb


def _gs_shade(part, uv, n, night):
    mat = UsdShade.MaterialBindingAPI(part).ComputeBoundMaterial()[0]
    label = part.GetName().lower()
    base = np.full((len(n),3),.19)
    emission = np.zeros_like(base)
    if mat:
        label += mat.GetPrim().GetName().lower()
        maps = {}
        for shader in Usd.PrimRange(mat.GetPrim()):
            if not shader.IsA(UsdShade.Shader):
                continue
            f = shader.GetAttribute("inputs:file").Get()
            if isinstance(f,Sdf.AssetPath) and f.resolvedPath:
                name = (shader.GetName()+os.path.basename(f.path)).lower()
                if re.search("basecolor|base_color|diffuse|albedo",name):
                    maps.setdefault("base",f.resolvedPath)
                if "emiss" in name:
                    maps.setdefault("light",f.resolvedPath)
            for key in ("base_color","diffuseColor"):
                color = shader.GetAttribute("inputs:"+key).Get()
                if color is not None:
                    base[:] = color
        if uv is not None and "base" in maps:
            base[:] = _gs_texture(maps["base"],uv)
        if night and uv is not None and "light" in maps:
            emission[:] = _gs_texture(maps["light"],uv)*.15
    if re.search("glass|window|glaz",label):
        base[:] = (.06,.11,.16)
    # Fixed overcast sky. Animated pane cards remain live in the Night pass.
    sky = (.055,.105,.15) if night else (.85,.89,.97)
    return base*sky*(.52+.48*np.maximum(0.,n[:,1:2]))+emission


def _gs_sample(stage, count, night):
    """Stratified surface samples, tangent ellipses and DC radiance in the original asset frame."""
    batches, areas = [], []
    for prim in Usd.PrimRange(stage.GetPseudoRoot(),Usd.TraverseInstanceProxies()):
        if not prim.IsA(UsdGeom.Mesh):
            continue
        mesh = UsdGeom.Mesh(prim)
        if mesh.ComputePurpose() in ("proxy","guide") or mesh.ComputeVisibility()=="invisible":
            continue
        fc = np.asarray(mesh.GetFaceVertexCountsAttr().Get(),dtype=int)
        if not len(fc):
            continue
        if np.any(fc<3) or np.any(fc>4):
            raise ValueError("Triangulate n-gons before sampling")
        ix = (fc.cumsum()-fc)[:,None]+np.arange(3)
        quads = np.where(fc==4)[0]
        ix = np.vstack([ix,ix[quads]+[0,1,1]])
        indices = np.asarray(mesh.GetFaceVertexIndicesAttr().Get())[ix]
        xf = np.asarray(mesh.ComputeLocalToWorldTransform(Usd.TimeCode.Default()))
        pts = np.asarray(mesh.GetPointsAttr().Get()) @ xf[:3,:3]+xf[3,:3]
        tri = pts[indices]
        normals = np.cross(tri[:,1]-tri[:,0],tri[:,2]-tri[:,0])
        if mesh.GetOrientationAttr().Get()=="leftHanded":
            normals *= -1
        area = np.linalg.norm(normals,axis=1)*.5
        normals /= np.maximum(2*area[:,None],1.e-9)
        groups = [prim]+[g for g in prim.GetChildren() if g.IsA(UsdGeom.Subset)
                        and g.GetAttribute("elementType").Get()=="face"]
        ids = np.zeros(len(fc),int)
        for j,g in enumerate(groups[1:],1):
            ids[np.asarray(g.GetAttribute("indices").Get(),int)] = j
        uv = UsdGeom.PrimvarsAPI(prim).GetPrimvar("st")
        st = None
        if uv and uv.GetInterpolation() in ("faceVarying","vertex","varying"):
            st = np.asarray(uv.ComputeFlattened())[ix if uv.GetInterpolation()=="faceVarying" else indices]
        batches.append((tri,normals,groups,np.r_[ids,ids[quads]],st))
        areas.append(area)
    cdf = np.concatenate(areas).cumsum()
    if not len(cdf) or cdf[-1]<=0:
        raise ValueError("No visible surface")
    order = np.searchsorted(cdf,(np.arange(count)+.5)*(cdf[-1]/count))
    sigma = math.sqrt(cdf[-1]/count)*.88
    xyz, normal, rgb = [], [], []
    for tri,n,parts,groups,st in batches:
        idx = order[(order>=0)&(order<len(tri))]
        order -= len(tri)
        if not len(idx):
            continue
        # A low-discrepancy sequence within each triangle, folded along the diagonal.
        values = (np.arange(len(idx))[:,None]*[.754877666,.569840291]+.37)%1.
        values = np.where(values.sum(1)[:,None]>1.,1.-values,values)
        bary = np.c_[1-values.sum(1),values]
        xyz.append(np.einsum("ij,ijk->ik",bary,tri[idx]))
        normal.append(n[idx])
        uv = np.einsum("ij,ijk->ik",bary,st[idx]) if st is not None else None
        color = np.empty((len(idx),3))
        for j in np.unique(groups[idx]):
            mask = groups[idx]==j
            color[mask] = _gs_shade(parts[j],None if uv is None else uv[mask],n[idx][mask],night)
        rgb.append(color)
    n = np.vstack(normal)
    q = np.column_stack((-n[:,1],n[:,0],np.zeros(count),1+n[:,2]))
    q[q[:,3]<1.e-7] = [1,0,0,0]
    q /= np.linalg.norm(q,axis=1)[:,None]
    return np.vstack(xyz),q,np.vstack(rgb),sigma


def _gs_cache(folder, path, tier, night, build):
    key = _gs_id(["surface-3",path,tier,night])
    manifest = folder/(key+".json")
    if manifest.exists():
        try:
            meta = json.loads(manifest.read_text("utf8"))
            file = folder/meta["file"]
            if file.is_file() and file.stat().st_size==meta["bytes"] and all(
                    _night_signature(d[0])==d for d in meta["deps"]):
                return file,meta
        except (OSError,KeyError,ValueError,TypeError):
            pass
    if not build:
        return None,{}
    stage = Usd.Stage.Open(path)
    if not stage or not stage.GetDefaultPrim():
        raise ValueError("Expected a single default USD building")
    if any(a.ValueMightBeTimeVarying() for p in stage.Traverse() for a in p.GetAuthoredAttributes()):
        raise ValueError("Animated source stays live")
    if any("mirror" in p.GetName().lower() for p in stage.Traverse()):
        raise ValueError("Mirrored material requires mesh review")
    layers,textures,missing = UsdUtils.ComputeAllDependencies(path)
    if missing:
        raise ValueError("Unresolved source dependencies")
    deps = [_night_signature(f) for f in sorted({l.realPath for l in layers if l.realPath}|set(textures))]
    count = {"detail":100000,"lite":25000}[tier]
    points,q,rgb,sigma = _gs_sample(stage,count,night)
    if not all(np.isfinite(a).all() for a in (points,q,rgb)):
        raise ValueError("Non-finite samples")
    folder.mkdir(parents=True,exist_ok=True)
    file = folder/(key+"_"+_gs_id(deps)+".usdc")
    out = Usd.Stage.CreateInMemory()
    UsdGeom.SetStageUpAxis(out,UsdGeom.GetStageUpAxis(stage))
    UsdGeom.SetStageMetersPerUnit(out,UsdGeom.GetStageMetersPerUnit(stage))
    g = out.DefinePrim("/Building","ParticleField3DGaussianSplat")
    out.SetDefaultPrim(g)
    def vec(a):
        return Vt.Vec3fArray.FromNumpy(np.ascontiguousarray(a,np.float32))
    g.GetAttribute("positions").Set(vec(points))
    g.GetAttribute("orientations").Set(Vt.QuatfArray.FromNumpy(np.ascontiguousarray(q,np.float32)))
    g.GetAttribute("opacities").Set(Vt.FloatArray(count,.96))
    g.GetAttribute("scales").Set(vec(np.tile([sigma,sigma,sigma*.17],(count,1))))
    g.GetAttribute("radiance:sphericalHarmonicsDegree").Set(0)
    # XPU decodes DC as display-referred color. Encode the overcast linear sample once.
    rgb = np.maximum(rgb,0.)
    if night:
        rgb = rgb*np.array([.44,.57,.59])+[.001,.002,.003]
    dc = np.where(rgb<.0031308,12.92*rgb,1.055*rgb**(1./2.4)-.055)
    g.GetAttribute("radiance:sphericalHarmonicsCoefficients").Set(vec((dc-.5)/.28209479177))
    g.GetAttribute("extent").Set(vec([points.min(0)-3*sigma,points.max(0)+3*sigma]))
    tmp = file.with_suffix(".%d.usdc"%os.getpid())
    if not out.GetRootLayer().Export(tmp.as_posix()):
        raise IOError("Failed to export splats")
    os.replace(tmp,file)
    meta = dict(sigma=sigma,file=file.name,source=path,tier=tier,count=count,night=night,deps=deps,bytes=file.stat().st_size)
    _gs_json(manifest,meta)
    return file,meta


def _gs_plan(stage,root,camera,first,last,height,width,protected,landmark,pins,scope):
    cam = UsdGeom.Camera.Get(stage,camera) if camera and Sdf.Path.IsValidPathString(camera) else None
    if not cam or last<first or first<0 or last-first>9999 or min(height,width)<=0:
        raise ValueError("Set a valid upstream shot camera, frame range and resolution")
    if not stage.GetPrimAtPath(root):
        return []
    # Expand aperture to the delivery aspect, matching the default USD render policy.
    matrices = []
    for frame in range(first,last+1):
        c = cam.GetCamera(frame)
        c.verticalAperture = max(c.verticalAperture,c.horizontalAperture*height/width)
        c.horizontalAperture = c.verticalAperture*width/height
        frustum = c.frustum
        matrices.append(np.array(frustum.ComputeViewMatrix()*frustum.ComputeProjectionMatrix()))
    matrices = np.unique(matrices,axis=0)
    boxes = UsdGeom.BBoxCache(Usd.TimeCode.Default(),["default","render"])
    bounds = {}
    rows = _night_buildings(stage,root,scope)
    result = []
    for dist,bid,zone,path,xf,prim,i in rows:
        pi = UsdGeom.PointInstancer(prim)
        target = pi.GetPrototypesRel().GetTargets()[pi.GetProtoIndicesAttr().Get()[i]]
        source = stage.GetPrimAtPath(target)
        if not source or source.GetCustomDataByKey("metropolaris:landmark") or bid==landmark:
            continue
        if any(z.contains(xf[3,0],xf[3,2]) for z in protected):
            continue
        if bid in pins or zone in pins:
            continue
        if target not in bounds:
            box = boxes.ComputeLocalBound(source).ComputeAlignedRange()
            if box.IsEmpty():
                continue
            bounds[target] = np.array([list(box.GetCorner(k))+[1] for k in range(8)])
        pts = bounds[target] @ xf @ matrices
        if (pts[:,:,3]<=1.e-5).any():
            continue
        uv = pts[:,:,:2]/pts[:,:,3:]
        px = float(np.ptp(uv[:,:,1],axis=1).max()*height*.5)
        if px>500 or px<40:
            continue
        if not ((uv.max(1)>-1.15).all(1)&(uv.min(1)<1.15).all(1)).any():
            continue
        tier = "detail" if px>=180 else "lite"
        triangles = source.GetCustomDataByKey("metropolaris:tris")
        if triangles and triangles <= (100000 if tier=="detail" else 25000):
            continue
        result.append((prim,i,bid,path,tier,px,target))
    return result


def _gs_config(node):
    a = authored_load(node.evalParm("authored"))
    regions = [KZRegion(b) for b in a.get("keyzones",{}).get("bounds",{}).values()]
    return dict(root=node.evalParm("city_root").rstrip("/"),camera=node.evalParm("gs_camera"),
                first=node.evalParm("gs_first"),last=node.evalParm("gs_last"),
                width=node.evalParm("kr_resolutionx"),height=node.evalParm("kr_resolutiony"),
                protected=regions,landmark=node.evalParm("night_landmark"),
                pins=set(node.evalParm("gs_mesh").replace(","," ").split()),
                scope=dict(center=node.parmTuple("night_center").eval(),radius=node.evalParm("night_radius"),
                           limit=node.evalParm("night_limit")))


def gs_build(node):
    import hou
    config = _gs_config(node)
    plan = _gs_plan(node.node("lighting").stage(),**config)
    jobs = sorted({(row[3],row[4]) for row in plan})
    if not jobs:
        raise hou.NodeWarning("No eligible buildings. Check Shot & Cache and camera. Key Zones and closeups stay mesh.")
    folder = _GSPath(node.evalParm("gs_cache"))
    night = node.parm("look").evalAsString()=="night"
    ok, errors = [], []
    for path,tier in jobs:
        try:
            _,meta = _gs_cache(folder,path,tier,night,True)
            ok.append(meta)
        except Exception as exc:
            errors.append(os.path.basename(path)+"  "+str(exc))
    if not ok:
        raise hou.NodeError("\n".join(errors))
    size = sum(m["bytes"] for m in ok)/1048576
    summary = "%d caches  |  %.1f MiB  |  %d failed" % (len(ok),size,len(errors))
    with hou.undos.group("Build Shot GSplats"):
        node.setParms(dict(gs_summary=summary,gs_revision=node.evalParm("gs_revision")+1,gs_mode="hybrid"))
    if hou.isUIAvailable():
        hou.ui.displayMessage(summary, details="\n".join(errors+[m["source"]+"  "+m["tier"] for m in ok]))
    return ok,errors


def cook_gs(lop):
    import hou
    node = lop.parent()
    if node.parm("gs_mode").evalAsString()=="mesh" or (
            node.evalParm("night_on") and node.parm("night_mode").evalAsString()!="preview"):
        return
    node.evalParm("gs_revision")
    config = _gs_config(node)
    folder = _GSPath(node.evalParm("gs_cache"))
    night = node.parm("look").evalAsString()=="night"
    stage = lop.editableStage()
    try:
        plan = _gs_plan(stage,**config)
    except ValueError as exc:
        raise hou.NodeWarning(str(exc)) from exc
    ready,groups = {},collections.defaultdict(list)
    for prim,i,bid,path,tier,px,target in plan:
        if (path,tier) not in ready:
            ready[path,tier] = _gs_cache(folder,path,tier,night,False)
        file,meta = ready[path,tier]
        if file:
            groups[prim].append((i,bid,file,tier,target,px,meta["sigma"]))
    changed = {}
    for prim,items in groups.items():
        pi = UsdGeom.PointInstancer(prim)
        targets = list(pi.GetPrototypesRel().GetTargets())
        indices = list(pi.GetProtoIndicesAttr().Get())
        scales = pi.GetScalesAttr().Get()
        for i,bid,file,tier,original,px,sigma in items:
            dest = prim.GetPath().AppendPath("Prototypes/GS_"+file.stem)
            if dest not in targets:
                src = stage.GetPrimAtPath(original)
                wrapper = UsdGeom.Xform.Define(stage,dest).GetPrim()
                ref = stage.DefinePrim(dest.AppendChild("Cloud"))
                if not ref.GetReferences().AddReference(file.as_posix()) or ref.GetTypeName()!="ParticleField3DGaussianSplat":
                    wrapper.SetActive(False)
                    continue
                proxy = src.GetChild("proxy")
                if proxy:
                    UsdGeom.Imageable(ref).CreatePurposeAttr("render")
                    cheap = stage.DefinePrim(dest.AppendChild("proxy"))
                    cheap.GetReferences().AddInternalReference(proxy.GetPath())
                    UsdGeom.Imageable(cheap).CreatePurposeAttr("proxy")
                wrapper.SetCustomDataByKey("metropolaris:asset",src.GetCustomDataByKey("metropolaris:asset"))
                wrapper.SetCustomDataByKey("gs:original",str(original))
                targets.append(dest)
            indices[i] = targets.index(dest)
            # Leave the window shader and occupancy live. Move the cards clear of the splat envelope.
            pane = stage.GetPrimAtPath(config["root"]+"/Night/B_"+hashlib.sha1(bid.encode()).hexdigest()[:16]+"/Rooms")
            if pane:
                attr = pane.GetAttribute("points")
                q = np.array(attr.Get()).reshape(-1,4,3)
                normal = np.cross(q[:,1]-q[:,0],q[:,3]-q[:,0])
                normal /= np.maximum(1.e-6,np.linalg.norm(normal,axis=1)[:,None])
                outward = q.mean(1)-q.mean((0,1))
                normal *= np.where((normal*outward).sum(1)<0,-1,1)[:,None]
                q += normal[:,None]*min(.32,sigma*(max(scales[i]) if scales else 1.)*1.1)
                attr.Set(Vt.Vec3fArray.FromNumpy(q.reshape(-1,3)))
                pane.GetAttribute("extent").Set(Vt.Vec3fArray.FromNumpy(np.stack([q.min((0,1)),q.max((0,1))])))
            changed[bid] = [tier,round(px,1),file.name]
        pi.GetPrototypesRel().SetTargets(targets)
        pi.GetProtoIndicesAttr().Set(indices)
        ext = UsdGeom.Boundable.ComputeExtentFromPlugins(pi,Usd.TimeCode.Default())
        if ext:
            pi.CreateExtentAttr().Set(ext)
    report = UsdGeom.Scope.Define(stage,config["root"]+"/GSplats").GetPrim()
    report.SetCustomDataByKey("gs:lots",json.dumps(changed,sort_keys=True))
    report.SetCustomDataByKey("gs:fallback",len(plan)-len(changed))
