"""Shot-local glass extraction and lighting. Appended to the City PythonModule."""
import functools
from pathlib import Path as _NightPath

NIGHT_PROFILES = {
    "residential": (.65, .75, .08, 2700, 3500),
    "office": (.55, .20, .04, 4000, 5500),
    "hotel": (.55, .80, .25, 2700, 3200),
    "commercial": (.95, .60, .10, 3500, 5000),
    "hospital": (.85, .75, .55, 4000, 6000),
    "industrial": (.35, .20, .12, 3000, 5500),
    "abandoned": (.02, .01, 0., 3000, 5000),
}


def night_curve(keys, hour):
    return float(np.interp(hour % 24, [-2, 3, 19, 22, 27],
                           [keys[1], keys[2], keys[0], keys[1], keys[2]]))


def _night_random(seed, ids):
    # Mix integers independently of USD ordering, the process and frame.
    x = (np.asarray(ids, np.uint64) + seed) & 0xffffffff
    for shift in (16, 15):
        x = ((x ^ (x >> shift)) * 0x45d9f3b) & 0xffffffff
    return (x ^ (x >> 16)) / 4294967296.


def _night_write(path, data):
    import OpenImageIO as oi
    a = np.ascontiguousarray(data, np.float32)
    a = a.reshape(a.shape[0],a.shape[1],-1)
    h, w = a.shape[:2]
    tmp = path.with_name("%s-%s.exr" % (path.stem, os.getpid()))
    out = oi.ImageOutput.create(str(tmp))
    spec = oi.ImageSpec(w, h, a.shape[2] if a.ndim == 3 else 1, oi.FLOAT)
    if not out or not out.open(str(tmp), spec):
        raise IOError("Cannot open " + str(tmp))
    try:
        if not all(out.write_scanlines(i, min(i+32,h), 0, a[i:i+32]) for i in range(0,h,32)):
            raise IOError(out.geterror())
    finally:
        out.close()
    os.replace(tmp, path)


def _night_maps(folder, ids, floors, rooms, mask, texture):
    # A second geometry-indexed UV channel, independent of stacked day UVs.
    cols = max(1, int(math.ceil(math.sqrt(len(ids)))))
    rows = max(1, (len(ids) + cols - 1) // cols)
    cell = 12
    def tiles(a):
        return np.pad(a, (0, rows*cols-len(a))).reshape(rows, cols, 1, 1)
    y, x = np.mgrid[:cell, :cell] / (cell-1)
    def pack(a):
        return a.transpose(0, 2, 1, 3).reshape(rows*cell, cols*cell)
    coverage = (x > 0) & (x < 1) & (y > 0) & (y < 1)
    v = _night_random(123, rooms)
    for key, a in (("Window_Mask", mask), ("Window_ID", ids), ("Room_ID", rooms),
                   ("Floor_ID", floors), ("Interior_Variation", v)):
        _night_write(folder/(key+".exr"), pack(tiles(a)*coverage))
    # Linear atlas with inset edge, a ceiling wash, partially closed blinds and curtains.
    f = tiles(v)
    blind = (y < .13 + .51*f) & (f < .6)
    light = (.44 + .82*(1-y)) * (.75 + .25*np.sin(math.pi*x))
    light = light * np.where(blind, .21+.13*np.cos(y*34), 1.)
    light *= np.where((f > .6) & (abs(x-.5) > .16+.18*f), .24, 1.)
    light *= np.where((f < .3) & (x > .38) & (x < .58) & (y > .6), .22, 1.)
    rgb = pack(tiles(mask)*light*coverage)[:, :, None] * np.array([1., .95, .88])
    if texture:
        # Repack each glass UV island into its own tile. Reused day UVs can now light independently.
        tiles_rgb = rgb.reshape(rows,cell,cols,cell,3).transpose(0,2,1,3,4)
        for i,patch in texture.items():
            tiles_rgb[i//cols,i%cols] *= patch
    _night_write(folder/"Emission_Base.exr", rgb)
    order = np.arange(len(ids))
    uv = np.stack((order % cols, order // cols), axis=1)[:, None, :]
    uv = (uv + np.array([[.09,.91],[.91,.91],[.91,.09],[.09,.09]])) / [cols, rows]
    uv[:, :, 1] = 1-uv[:, :, 1]
    return uv.astype(np.float32)


def _night_regions(path):
    """Conservative rectangular islands in an emissive facade map. Never guess from brightness alone."""
    import OpenImageIO as oi
    inp = oi.ImageInput.open(path)
    if not inp:
        return []
    try:
        im = inp.read_image(format=oi.FLOAT)
    finally:
        inp.close()
    im = im[:, :, :3].max(axis=2)
    h, w = im.shape
    b = im > max(.01, float(im.max())*.45)
    def runs(v):
        return np.flatnonzero(np.diff(np.r_[False, v, False])).reshape(-1, 2)
    regions = []
    for top, bot in runs(b.any(axis=1)):
        for l, r in runs(b[top:bot].any(axis=0)):
            if 4 <= (r-l)*(bot-top) < .45*w*h and b[top:bot,l:r].mean() > .85:
                regions.append((l/w, 1-bot/h, r/w, 1-top/h))
    return regions[:128]


def _night_baked(tris, st, regions):
    # Project full islands via each triangle's affine UV chart. Reject degenerate charts and outliers.
    result = []
    for pts, uv in zip(tris, st):
        a, b = uv.min(0), uv.max(0)
        if np.max(b-a) > 32:
            continue
        matrix = uv[1:]-uv[0]
        if abs(np.linalg.det(matrix)) < 1.e-7:
            continue
        inv = np.linalg.inv(matrix)
        for l, t, r, d in regions:
            for i in range(math.floor(a[0]), math.ceil(b[0])):
                for j in range(math.floor(a[1]), math.ceil(b[1])):
                    center = (np.array([(l+r)/2+i, (t+d)/2+j])-uv[0]) @ inv
                    if center.min() < -1.e-6 or center.sum() > 1.000001:
                        continue
                    q = np.array([[l,t],[r,t],[r,d],[l,d]]) + [i,j]
                    v = pts[0] + (q-uv[0]) @ inv @ (pts[1:]-pts[0])
                    if np.all(v.min(0) >= pts.min(0)-.02) and np.all(v.max(0) <= pts.max(0)+.02):
                        result.append(v)
    return result


def _night_patch(source, coords, tri, quads):
    # Invert the local planar chart at every atlas texel, preserving source streaks and tint.
    x = (np.arange(12)+.5)/12
    s,t = np.meshgrid(x,1-x)
    a = tri[:,1:]-tri[:,:1]
    inv = np.linalg.pinv(a)
    offsets = np.stack([quads[:,0]-tri[:,0],quads[:,1]-quads[:,0],quads[:,3]-quads[:,0]],1)
    chart = offsets @ inv @ (coords[:,1:]-coords[:,:1])
    st = np.stack([np.ones_like(s),s,t],2).reshape(1,-1,3) @ chart + coords[:,:1]
    color = _gs_texture(source,st.reshape(-1,2)).reshape(len(quads),12,12,-1)
    return np.clip(.64+.36*color/np.maximum(.025,color.mean((1,2,3),keepdims=True)),.55,1.55).astype(np.float32)


def _night_scan(stage, baked, notes, texture):
    cards, confidence = [], []
    for p in Usd.PrimRange(stage.GetPseudoRoot(), Usd.TraverseInstanceProxies()):
        if not p.IsA(UsdGeom.Mesh) or UsdGeom.Imageable(p).ComputePurpose() == "proxy":
            continue
        mesh = UsdGeom.Mesh(p)
        fc = np.asarray(mesh.GetFaceVertexCountsAttr().Get())
        if not fc.size or fc.ndim != 1:
            continue
        sub = [a for a in p.GetChildren() if a.IsA(UsdGeom.Subset) and
               a.GetAttribute("elementType").Get() == "face"]
        uv = UsdGeom.PrimvarsAPI(p).GetPrimvar("st")
        if not uv:
            notes.add("No st on " + str(p.GetPath()))
        offsets = np.cumsum(fc)-fc
        indices = np.asarray(mesh.GetFaceVertexIndicesAttr().Get())
        points = np.asarray(mesh.GetPointsAttr().Get())
        xf = np.array(mesh.ComputeLocalToWorldTransform(Usd.TimeCode.Default()))
        mid = (points.min(0)+points.max(0))*.5 @ xf[:3,:3]+xf[3,:3]
        for part in sub or [p]:
            mat = UsdShade.MaterialBindingAPI(part).ComputeBoundMaterial()[0]
            label = (part.GetName()+" "+(mat.GetPrim().GetName() if mat else "")).lower()
            if re.search("door|vent|roof|sign|lamp|rail|frame|neon|mirror|skylight", label):
                continue
            glass = re.search("glass|window|glaz|pane_", label)
            regions = []
            source = None
            coords = None
            if not glass and not (baked and mat and uv and re.search("facade|wall|building", label)):
                continue
            if mat:
                for sh in Usd.PrimRange(mat.GetPrim()):
                    f = sh.GetAttribute("inputs:file").Get()
                    if not isinstance(f, Sdf.AssetPath):
                        continue
                    if not f.resolvedPath:
                        notes.add("Missing texture " + os.path.basename(f.path))
                    elif glass and re.search("basecolor|base_color|diffuse|albedo", (sh.GetName()+f.path).lower()):
                        source = f.resolvedPath
                    elif not glass and "emiss" in f.path.lower():
                        regions = _night_regions(f.resolvedPath)
            if not glass and not regions:
                notes.add("Review mixed facade " + label)
                continue
            faces = np.asarray(part.GetAttribute("indices").Get()) if part != p else np.arange(len(fc))
            faces = faces[(fc[faces] >= 3) & (fc[faces] <= 4)]
            ix = offsets[faces,None]+np.arange(3)
            tri = points[indices[ix]] @ xf[:3,:3] + xf[3,:3]
            normal = np.cross(tri[:,1]-tri[:,0], tri[:,2]-tri[:,0])
            area = np.linalg.norm(normal, axis=1)
            normal /= np.maximum(area[:,None], 1.e-9)
            ok = (area > .08) & (np.abs(normal[:,1]) < .12)
            if uv:
                st = np.asarray(uv.ComputeFlattened())
                if uv.GetInterpolation() in ("faceVarying", "vertex", "varying") and len(st):
                    coords = st[ix[ok] if uv.GetInterpolation()=="faceVarying" else indices[ix[ok]]]
                    if len(np.unique(np.round(coords.mean(1),4),axis=0)) < .93*len(coords):
                        notes.add("Stacked UVs resolved by geometry IDs")
                    if not glass:
                        q = _night_baked(tri[ok], coords, regions)
                        cards.extend(q)
                        confidence.extend([False]*len(q))
                        notes.add("Review baked " + label)
                        continue
            if not glass:
                continue
            # Paired triangles of a planar rectangular bay share the same projected bounds.
            # Test the outward side of thick glass to avoid doubling front/back panes.
            if mesh.GetOrientationAttr().Get() == "leftHanded":
                normal *= -1
            front = ((tri[ok,0]-mid)*normal[ok]).sum(1)>0
            ok &= ((tri[:,0]-mid)*normal).sum(1) > 0
            t, n = tri[ok], normal[ok]
            n[:,1] = 0
            n /= np.maximum(np.linalg.norm(n,axis=1)[:,None], 1.e-9)
            right = np.cross([0.,1.,0.], n)
            u = (t*right[:,None]).sum(2)
            w, h = np.ptp(u,axis=1), np.ptp(t[:,:,1],axis=1)
            good = (w>.24)&(h>.32)&(w<13)&(h<10)&(abs(area[ok]-w*h)<.08*w*h)
            center = t[:,0] + right*((u.max(1)+u.min(1))*.5-u[:,0])[:,None]
            center[:,1] = (t[:,:,1].min(1)+t[:,:,1].max(1))*.5
            dx, dy = right*w[:,None]*.5, h[:,None]*np.array([0.,.5,0.])
            q = np.stack([center-dx-dy,center+dx-dy,center+dx+dy,center-dx+dy],1)[good]
            if source and coords is not None and len(q):
                try:
                    samples = _night_patch(source,coords[front][good], t[good], q)
                    texture.update(enumerate(samples,len(cards)))
                except (IOError,ValueError,RuntimeError) as exc:
                    notes.add("Glass texture fallback: "+str(exc))
            cards.extend(q)
            confidence.extend([True]*len(q))
    if not cards:
        return np.empty((0,4,3)), np.empty(0,bool)
    q = np.asarray(cards)
    c = q.mean(1)
    _, pick = np.unique(np.round(np.c_[c, np.ptp(q, axis=1)], 2),axis=0,return_index=True)
    q = q[pick]
    patches = {i:texture[j] for i,j in enumerate(pick) if j in texture}
    texture.clear()
    texture.update(patches)
    if patches:
        notes.add("Source glass texture converted for %d panes" % len(patches))
    n = np.cross(q[:,1]-q[:,0], q[:,3]-q[:,0])
    n *= np.where((q.mean(1)*n).sum(1)<0,-1,1)[:,None]
    q += .018*(n/np.maximum(np.linalg.norm(n,axis=1)[:,None],1.e-8))[:,None]
    return q.astype(np.float32), np.array(confidence)[pick]


def _night_signature(path):
    stat = os.stat(path)
    return [path, stat.st_size, stat.st_mtime_ns]


def night_cache(path, root, baked=True, edits=None):
    """Manifest checks include referenced meshes, shader libraries and texture files."""
    edits = edits or {}
    key = hashlib.sha256(json.dumps([7, path, baked, edits], sort_keys=True).encode()).hexdigest()[:20]
    folder = _NightPath(root)/key
    data = folder/"panes.npz"
    files = ("Window_Mask","Window_ID","Floor_ID","Room_ID","Interior_Variation","Emission_Base")
    if data.is_file() and all((folder/(k+".exr")).is_file() for k in files):
        try:
            with np.load(data, allow_pickle=False) as saved:
                deps = json.loads(str(saved["deps"]))
                if all(_night_signature(x[0]) == x for x in deps):
                    return {k:saved[k] for k in saved.files}, folder
        except (OSError, ValueError, KeyError):
            pass
    stage = Usd.Stage.Open(path)
    notes = set()
    texture = {}
    q, sure = _night_scan(stage, baked, notes, texture)
    ids = np.arange(1, len(q)+1, dtype=np.int32)
    c = q.mean(1)
    floor = np.floor(c[:,1]/3.35).astype(np.int32)+1
    room = np.unique(np.c_[np.floor(c[:,[0,2]]/4.6),floor],axis=0,return_inverse=True)[1].ravel()+1
    mask = np.ones(len(ids), bool)
    for wid, edit in edits.items():
        i = int(wid)-1
        if 0 <= i < len(q):
            mask[i] = edit.get("allow", True)
            q[i] = c[i]+(q[i]-c[i])*np.clip(edit.get("scale",1.),.5,1.35)
            sure[i] = True
    folder.mkdir(parents=True, exist_ok=True)
    uv = _night_maps(folder, ids, floor, room, mask, texture)
    paths = {l.realPath for l in stage.GetUsedLayers() if l.realPath}
    for p in stage.Traverse():
        if p.IsA(UsdShade.Shader):
            f = p.GetAttribute("inputs:file").Get()
            if isinstance(f,Sdf.AssetPath) and f.resolvedPath:
                paths.add(f.resolvedPath)
    deps = json.dumps([_night_signature(f) for f in sorted(paths)])
    result = dict(q=q, sure=sure, mask=mask, ids=ids, floor=floor, room=room, uv=uv,
                  notes=np.array(sorted(notes),dtype=str), deps=np.array(deps))
    tmp = folder/("cache_%d.npz" % os.getpid())
    np.savez_compressed(tmp, **result)
    os.replace(tmp, data)
    return result, folder


def _night_profile(zone, filename):
    text = os.path.basename(filename).lower()
    for word, value in (("hotel","hotel"), ("hospital","hospital"), ("abandon","abandoned"),
                        ("apart","residential"), ("residential","residential"), ("office","office")):
        if word in text:
            return value
    return dict(skyscraper="office", suburban="residential", farm="industrial").get(
        zone, zone if zone in NIGHT_PROFILES else "office")


def night_resolve(data, bid, zone, filename, settings):
    rules = settings["rules"]
    profile = rules.get("building:"+bid, {}).get("profile", _night_profile(zone, filename))
    schedule = NIGHT_PROFILES[profile]
    ids, room, floor = [data[k] for k in ("ids","room","floor")]
    seed = zlib.crc32(bid.encode(), settings["seed"] & 0xffffffff)
    chance = np.full(len(ids), night_curve(schedule,settings["hour"])*settings["amount"])
    gain = np.full(len(ids), float(settings["gain"]))
    temp = (schedule[3]+schedule[4])*.5
    kelvin = np.clip(temp*(1.+settings["variation"]*(2*_night_random(seed+41,room)-1)),
                     schedule[3],schedule[4])
    force = np.full(len(ids), -1.)
    for key, sel in [("city",slice(None)), ("district:"+zone,slice(None)), ("type:"+profile,slice(None)),
                     ("building:"+bid,slice(None))]+[
                         (key, (floor if key.startswith("floor:") else ids)==int(key.rsplit(":",1)[1]))
                         for kind in ("floor","window") for key in rules if key.startswith(kind+":"+bid+":")]:
        rule = rules.get(key, {})
        if "curve" in rule:
            chance[sel] = night_curve(rule["curve"],settings["hour"])*settings["amount"]
        for name, field in (("occupancy",chance), ("gain",gain), ("temperature",kelvin)):
            if name in rule:
                field[sel] = float(rule[name])
            field[sel] *= float(rule.get(name+"_mul",1.))
        if "force" in rule:
            force[sel] = int(rule["force"])
    share = _night_random(seed+1,room) < settings["cluster"]
    threshold = np.where(share, _night_random(seed+9,room), _night_random(seed+17,ids))
    if profile == "office":
        threshold = np.where(_night_random(seed+25,room)<settings["correlation"],
                             _night_random(seed+33,floor),threshold)
    width = .02 if settings["animate"] else 0.
    chance = np.clip(chance,0,1)
    level = np.clip((chance-threshold)/width+.5,0,1) if width else (chance>threshold).astype(float)
    level = np.where(chance==0,0,np.where(chance==1,1,level))
    level = np.where(force>=0,force,level) * data["mask"]
    k = np.clip(kelvin,1800,8000)
    tint = np.stack([np.minimum(1,6500/k), (.34+.66*(k-1800)/4700).clip(.28,1),
                     np.minimum(1.2,(k/6100)**2.15)],axis=1)
    rgb = tint*(gain*settings["blend"]*level*(.9+3.1*_night_random(seed+52,room)**2))[:,None]
    return rgb, level, profile, seed, chance, kelvin, gain


def _night_shader(stage, path, atlas):
    mat = UsdShade.Material.Define(stage,path)
    g = _MX(stage,path)
    T = Sdf.ValueTypeNames
    color = g.n("ND_geompropvalue_color3", T.Color3f, geomprop="mp_room_rgb")
    if atlas:
        tex = g.image(atlas, "color3", g.n("ND_texcoord_vector2",T.Float2))
        tex.sh.GetInput("file").GetAttr().SetColorSpace("raw")
        color = g.n("ND_multiply_color3",T.Color3f,in1=color,in2=tex)
    sh = UsdShade.Shader.Define(stage,path+"/surface")
    sh.CreateIdAttr("ND_standard_surface_surfaceshader")
    for name,value in (("base",0.),("specular",.05),("emission",1.)):
        sh.CreateInput(name,T.Float).Set(value)
    sh.CreateInput("emission_color",T.Color3f).ConnectToSource(color.sh.ConnectableAPI(),color.name)
    mat.CreateSurfaceOutput("mtlx").ConnectToSource(sh.ConnectableAPI(),"out")
    return mat


def _night_buildings(stage, root, settings):
    """Read the composed, post-LOD rows. Keep source instance IDs even after a merge."""
    center = np.array(settings["center"])
    dst = []
    tc = Usd.TimeCode.Default()
    for prim in Usd.PrimRange(stage.GetPrimAtPath(root)):
        if not prim.IsA(UsdGeom.PointInstancer) or prim.GetName() != "Massing":
            continue
        pi = UsdGeom.PointInstancer(prim)
        ids = prim.GetAttribute("metropolaris:instanceIds").Get()
        if not ids:
            continue
        zones = prim.GetAttribute("metropolaris:instanceZones").Get() or [""]*len(ids)
        targets = pi.GetPrototypesRel().GetTargets()
        index = pi.GetProtoIndicesAttr().Get()
        pos = np.asarray(pi.GetPositionsAttr().Get())
        xf = np.asarray(pi.ComputeLocalToWorldTransform(tc))
        dist = np.linalg.norm((pos @ xf[:3,:3]+xf[3,:3])[:,[0,2]]-center,axis=1)
        visible = pi.ComputeMaskAtTime(tc)
        nearby = np.flatnonzero(dist <= settings["radius"])
        if not len(nearby):
            continue
        matrices = pi.ComputeInstanceTransformsAtTime(tc,tc,pi.ExcludeProtoXform,pi.IgnoreMask)
        for i in nearby.tolist():
            if visible and not visible[i]:
                continue
            src = stage.GetPrimAtPath(targets[index[i]])
            path = src.GetCustomDataByKey("metropolaris:asset") if src else None
            if path and os.path.isfile(path):
                dst.append((dist[i],ids[i],zones[i],path,np.array(matrices[i])@xf,prim,i))
    return sorted(dst,key=lambda a:a[:2])[:max(0, settings["limit"])]


def _night_spill(stage, base, q, settings, landmark):
    lo, hi = q.min((0,1)), q.max((0,1))
    cx, _, cz = (lo+hi)/2
    height = hi[1]-lo[1]
    for key, approved, count in (("Crown",settings["crown"] if landmark else 0,4),
                                 ("Entrance",settings["spill"],1)):
        if approved <= 0:
            continue
        for i in range(count):
            direction = np.array([[0,0,1],[1,0,0],[0,0,-1],[-1,0,0]])[i]
            y = hi[1]-.13*height if key=="Crown" else lo[1]+1
            top = q[q[:,:,1].mean(1)>y] if key=="Crown" else q
            edge = ((top-[cx,0,cz])@direction).max()
            pos = np.array([cx,y,cz])+direction*(edge+2)
            light = UsdLux.RectLight.Define(stage,base+"/"+key+str(i))
            light.CreateWidthAttr(4.)
            light.CreateHeightAttr(.6)
            light.CreateIntensityAttr(1500.*approved*settings["blend"])
            light.CreateColorAttr(Gf.Vec3f(1,.58,.26) if key=="Crown" else Gf.Vec3f(1,.74,.46))
            light.AddTranslateOp().Set(Gf.Vec3d(*pos))
            light.AddRotateYOp().Set(90.*i)
            light.AddRotateXOp().Set(65. if key=="Crown" else -65.)


def _night_instances(prim, records):
    # Vertex interpolation on a point instancer is per building.
    n = len(prim.GetAttribute("positions").Get())
    T = Sdf.ValueTypeNames
    for j, (name,typ,default) in enumerate((
            ("mp_building_id",T.StringArray,""), ("mp_night_seed",T.Int64Array,0),
            ("mp_occupancy",T.FloatArray,0.), ("mp_temperature",T.FloatArray,0.),
            ("mp_emission_gain",T.FloatArray,0.), ("mp_building_type",T.IntArray,-1),
            ("mp_night_override",T.StringArray,""))):
        values = [default]*n
        for i, row in records.items():
            values[i] = row[j]
        pv = UsdGeom.PrimvarsAPI(prim).CreatePrimvar(name,typ,"vertex")
        if typ == T.StringArray:
            words = {v:i for i,v in enumerate(dict.fromkeys(values))}
            pv.Set(list(words))
            pv.SetIndices([words[v] for v in values])
        else:
            pv.Set(values)


def night_author(stage, root, settings):
    base = root+"/Night"
    group = UsdGeom.Scope.Define(stage,base).GetPrim()
    rows = _night_buildings(stage,root,settings)
    cache, materials, reports, records = {}, {}, {}, collections.defaultdict(dict)
    mode = settings["mode"]
    total = lit = 0
    spill_count = 0
    rows = [(*row,None) for row in rows] + _night_bands(stage,root,settings,settings["limit"]-len(rows))
    for dist,bid,zone,path,xf,prim,index,generated in rows:
        asset = os.path.basename(path)
        if generated is not None:
            generated["notes"] = ["Procedural glass bands"]
            cache[path] = generated, _NightPath()
        if path not in cache:
            cache[path] = night_cache(path,settings["cache"],settings["baked"],settings["masks"].get(asset))
        data,folder = cache[path]
        reports[asset] = dict(panes=len(data["ids"]),confirmed=int(data["sure"].sum()),
                              notes=list(map(str,data["notes"])),cache=folder.as_posix())
        if not len(data["q"]):
            continue
        rgb, level, profile, seed, chance, k, gain = night_resolve(data,bid,zone,path,settings)
        if prim:
            records[prim][index] = (bid,seed,float(chance.mean()),float(k.mean()),float(gain.mean()),
                                list(NIGHT_PROFILES).index(profile),"building:"+bid)
        total += int(data["mask"].sum())
        lit += int((level>0).sum())
        q = data["q"] @ xf[:3,:3]+xf[3,:3]
        bp = base+"/B_"+hashlib.sha1(bid.encode()).hexdigest()[:16]
        if mode=="preview" and (settings["landmark"]==bid or spill_count<settings["spill_limit"]):
            _night_spill(stage,bp,q,dict(settings,spill=settings["spill"] if spill_count<settings["spill_limit"] else 0),
                         settings["landmark"]==bid)
            spill_count += 1
        if mode in ("mask","analyze"):
            rgb = np.where(data["sure"][:,None],[.04,.95,.74],[1.,.42,.04])
            rgb[~data["mask"]] = [.38,.03,.04]
        elif mode in ("occupancy","paint"):
            rgb = np.where((level>0)[:,None],[1.,.69,.27],[.04,.09,.18])
        sel = (level>0) if mode=="preview" else np.ones(len(q),bool)
        if not sel.any():
            continue
        detail = settings["detail"]
        atlas = (folder/"Emission_Base.exr").as_posix() if generated is None and mode=="preview" and (
            detail=="atlas" or (detail=="auto" and dist<settings["distance"])) else ""
        if atlas not in materials:
            materials[atlas] = _night_shader(stage,base+"/Looks/M"+str(len(materials)),atlas)
        m = UsdGeom.Mesh.Define(stage,bp+"/Rooms")
        p = m.GetPrim()
        p.SetCustomDataByKey("mpBuilding",bid)
        p.SetCustomDataByKey("mpAsset",asset)
        p.SetCustomDataByKey("mpProfile",profile)
        pts = q[sel].reshape(-1,3).astype(np.float32)
        m.CreateSubdivisionSchemeAttr("none")
        m.CreateDoubleSidedAttr(True)
        m.CreatePointsAttr(Vt.Vec3fArray.FromNumpy(pts))
        m.CreateExtentAttr(Vt.Vec3fArray.FromNumpy(np.stack([pts.min(0),pts.max(0)])))
        m.CreateFaceVertexCountsAttr(Vt.IntArray.FromNumpy(np.full(len(pts)//4,4,np.int32)))
        m.CreateFaceVertexIndicesAttr(Vt.IntArray.FromNumpy(np.arange(len(pts),dtype=np.int32)))
        api = UsdGeom.PrimvarsAPI(p)
        T = Sdf.ValueTypeNames
        for key,field in (("mp_window_id","ids"),("mp_floor_id","floor"),("mp_room_id","room")):
            api.CreatePrimvar(key,T.IntArray,"uniform").Set(Vt.IntArray.FromNumpy(data[field][sel].astype(np.int32)))
        if atlas:
            api.CreatePrimvar("st",T.TexCoord2fArray,"vertex").Set(
                Vt.Vec2fArray.FromNumpy(data["uv"][sel].reshape(-1,2)))
        value = Vt.Vec3fArray.FromNumpy(rgb[sel].astype(np.float32))
        api.CreatePrimvar("mp_room_rgb",T.Color3fArray,"uniform").Set(value)
        m.CreateDisplayColorPrimvar("uniform").Set(value)
        UsdShade.MaterialBindingAPI.Apply(p).Bind(materials[atlas])
    for p,record in records.items():
        _night_instances(p,record)
    group.SetCustomDataByKey("mpReport",json.dumps(reports,sort_keys=True))
    for key,value in (("buildings",len(rows)),("panes",total),("occupied",lit)):
        group.SetCustomDataByKey("night:"+key,value)
    return total,lit


def cook_night(lop):
    import hou
    node = lop.parent()
    def val(key):
        return node.evalParm("night_"+key)
    def choice(key):
        return node.parm("night_"+key).evalAsString()
    if not val("on") or not node.evalParm("look_emission") or val("blend")<=0:
        return
    settings = {k:val(k) for k in ("hour","gain","amount","variation","cluster","correlation","seed",
                "animate","cache","radius","limit","baked","landmark","crown","spill","spill_limit","distance")}
    settings.update(center=node.parmTuple("night_center").eval(),mode=choice("mode"),detail=choice("detail"),
                    blend=min(1.,val("blend")),rules=json.loads(val("rules") or "{}"),
                    masks=json.loads(val("masks") or "{}"))
    if settings["animate"]:
        settings["hour"] += (hou.frame()-1)/max(1.,val("frames"))
    root = node.evalParm("city_root").rstrip("/")
    stage = lop.editableStage()
    if stage.GetPrimAtPath(root):
        # Scale existing signs separately from the new room gain.
        for key in ("sign_a","sign_b"):
            sign = stage.GetPrimAtPath(root+"/Looks/"+key+"/surface")
            if sign and sign.GetAttribute("inputs:emission"):
                attr = sign.GetAttribute("inputs:emission")
                attr.Set(attr.Get() * (1+(val("signs")-1)*settings["blend"]))
        night_author(stage,root,settings)


def night_pick(node, origin, direction):
    """Pick a real pane on the review mesh in world space, then update the HDA's undoable edit table."""
    import hou
    stage = node.stage()
    group = stage.GetPrimAtPath(node.evalParm("city_root").rstrip("/")+"/Night")
    if not group:
        return False
    hit = None
    for p in Usd.PrimRange(group):
        if not p.HasAttribute("primvars:mp_window_id"):
            continue
        q = np.asarray(p.GetAttribute("points").Get()).reshape(-1,4,3)
        xf = np.asarray(UsdGeom.Xformable(p).ComputeLocalToWorldTransform(Usd.TimeCode.Default()))
        q = q @ xf[:3,:3]+xf[3,:3]
        a, b = q[:,1]-q[:,0],q[:,3]-q[:,0]
        n = np.cross(a,b)
        den = n @ direction
        t = ((q[:,0]-origin)*n).sum(1)/np.where(abs(den)<1.e-7,np.nan,den)
        offset = origin+t[:,None]*direction-q[:,0]
        u = (np.cross(offset,b)*n).sum(1)
        v = (np.cross(a,offset)*n).sum(1)
        area = (n*n).sum(1)
        ok = np.flatnonzero((u>=0)&(v>=0)&(u<=area)&(v<=area)&(t>0))
        if len(ok):
            i = ok[np.argmin(t[ok])]
            if hit is None or t[i]<hit[0]:
                hit = t[i],p,i,q
    if hit is None:
        return False
    _,p,i,q = hit
    bid = p.GetCustomDataByKey("mpBuilding")
    ids = np.asarray(p.GetAttribute("primvars:mp_window_id").Get())
    floor = int(p.GetAttribute("primvars:mp_floor_id").Get()[int(i)])
    wid = int(ids[i])
    mask = node.parm("night_mode").evalAsString()=="mask"
    parm = node.parm("night_masks" if mask else "night_rules")
    table = json.loads(parm.eval() or "{}")
    if mask:
        edits = table.setdefault(p.GetCustomDataByKey("mpAsset"),{})
        brush = node.parm("night_brush").evalAsString()
        picked = [wid]
        if node.evalParm("night_similar"):
            dims = np.linalg.norm(q[:,[1,3]]-q[:,[0]],axis=2)
            picked = ids[np.all(np.isclose(dims,dims[i],rtol=.025),axis=1)]
        for k in picked:
            row = edits.setdefault(str(k),{})
            if brush=="reset":
                edits.pop(str(k))
            elif brush in ("add","erase"):
                row["allow"] = brush=="add"
            else:
                row["scale"] = max(.5,min(1.35,row.get("scale",1.)+(.04 if brush=="grow" else -.04)))
    else:
        scope = node.parm("night_scope").evalAsString()
        key = scope+":"+bid+(":"+str(wid if scope=="window" else floor) if scope!="building" else "")
        act = node.parm("night_force").evalAsString()
        if act=="inherit":
            table.get(key,{}).pop("force",None)
            if not table.get(key):
                table.pop(key,None)
        else:
            table.setdefault(key,{})["force"] = int(act=="on")
    with hou.undos.group("Night Mode pane"):
        parm.set(json.dumps(table,sort_keys=True,separators=(",",":")))
        node.parm("night_selected").set(bid)
    return True

def night_report(node):
    import hou
    group = node.stage().GetPrimAtPath(node.evalParm("city_root").rstrip("/")+"/Night")
    if not group:
        hou.ui.displayMessage("Enable Night Mode and Windows & Signs with a nonzero blend.")
        return
    report = json.loads(group.GetCustomDataByKey("mpReport"))
    title = "%d occupied of %d panes" % tuple(group.GetCustomDataByKey("night:"+key) for key in ("occupied","panes"))
    detail = "\n\n".join("%s   %d confirmed / %d candidates\n%s\n%s" % (
        name,r["confirmed"],r["panes"],"\n".join(r["notes"]),r["cache"]) for name,r in report.items())
    hou.ui.displayMessage(title, details=detail or "No window groups in the selected area.",details_expanded=True)


def _night_bands(stage, root, settings, available):
    """Use existing generated glass-band transforms. No new street, lot or facade generation."""
    if available < 1:
        return []
    buildings = collections.defaultdict(list)
    districts = {}
    tc = Usd.TimeCode.Default()
    for p in Usd.PrimRange(stage.GetPrimAtPath(root)):
        if p.GetName() not in ("Windows","WindowsDark","Massing") or not p.IsA(UsdGeom.PointInstancer):
            continue
        pi = UsdGeom.PointInstancer(p)
        ids = p.GetAttribute("metropolaris:instanceIds").Get()
        if not ids:
            continue
        if p.GetName()=="Massing":
            zones = p.GetAttribute("metropolaris:instanceZones").Get()
            if zones:
                districts.update(zip(ids,zones))
            continue
        matrix = np.asarray(pi.ComputeLocalToWorldTransform(tc))
        pos = np.asarray(pi.GetPositionsAttr().Get())
        distances = np.linalg.norm((pos@matrix[:3,:3]+matrix[3,:3])[:,[0,2]]-settings["center"],axis=1)
        near = np.flatnonzero(distances <= settings["radius"])
        if not len(near):
            continue
        transforms = pi.ComputeInstanceTransformsAtTime(tc,tc,pi.ExcludeProtoXform,pi.IgnoreMask)
        visible = pi.ComputeMaskAtTime(tc)
        for i in near.tolist():
            if visible and not visible[i]:
                continue
            bid = re.sub(r"_w\d+(?:_\d+)?$","",ids[i])
            buildings[bid].append((ids[i],np.array(transforms[i])@matrix,distances[i],p,i))
    result = []
    darken = collections.defaultdict(list)
    for bid,bands in sorted(buildings.items(),key=lambda kv:(kv[1][0][2],kv[0]))[:available]:
        cards = []
        for _,xf,dist,p,i in sorted(bands,key=lambda b:b[0]):
            if p.GetName()=="Windows":
                darken[p].append(i)
            for side in range(4):
                k, other = side%2*2, 2-side%2*2
                length = np.linalg.norm(xf[k,:3])
                count = max(1,min(100,int(length/2.5)))
                mid = (np.arange(count)+.5)/count-.5
                q = np.zeros((count,4,3))
                q[:,:,k] = mid[:,None]+np.array([-.38,.38,.38,-.38])/count
                q[:,:,1] = [.06,.06,.94,.94]
                q[:,:,other] = (.5+.016/max(.1,np.linalg.norm(xf[other,:3])))*(1 if side<2 else -1)
                cards.append(q@xf[:3,:3]+xf[3,:3])
        q = np.concatenate(cards)
        floor = np.unique(np.round(q.mean(1)[:,1],1),return_inverse=True)[1]+1
        ids = np.arange(1,len(q)+1,dtype=np.int32)
        data = dict(q=q,ids=ids,floor=floor,room=ids,sure=np.ones(len(q),bool),mask=np.ones(len(q),bool))
        key = "Generated_"+bid
        for wid,edit in settings["masks"].get(key,{}).items():
            i = int(wid)-1
            if 0<=i<len(q):
                data["mask"][i] = edit.get("allow",True)
                c = q[i].mean(0)
                q[i] = c+(q[i]-c)*np.clip(edit.get("scale",1.),.5,1.35)
        result.append((dist,bid,districts.get(bid,""),key,np.eye(4),None,None,data))
    # Replace just the selected lit bands by an unlit glass prototype. Keep the original
    # shader and indices everywhere else, including hero windows outside this shot.
    dark = UsdShade.Material.Get(stage,root+"/Looks/glass_dark")
    for prim, selected in darken.items():
        if not dark:
            continue
        pi = UsdGeom.PointInstancer(prim)
        rel = pi.GetPrototypesRel()
        targets = rel.GetTargets()
        path = str(prim.GetPath())+"/Prototypes/NightGlass"
        _mesh(stage,path,*_boxes([(1,0,1)]))
        UsdShade.MaterialBindingAPI.Apply(stage.GetPrimAtPath(path)).Bind(dark)
        indices = np.array(pi.GetProtoIndicesAttr().Get(),dtype=np.int32)
        indices[selected] = len(targets)
        rel.SetTargets(targets+[Sdf.Path(path)])
        pi.GetProtoIndicesAttr().Set(Vt.IntArray.FromNumpy(indices))
    return result
