"""1.64 Water: the look and the motion of every water surface. Appended to the City PythonModule.

The generator makes flat water polygons (map water, lakes, rivers, seas). The `water` node, after everything that is expensive,
gives each one a finer mesh with shore distance, depth and flow coordinates, and a MaterialX water material. It reads only the
wt_ parameters and the stored outlines, so an edit of the look or the motion never re-cooks the city.

Waves are slopes, not geometry: twelve analytic wave trains (12 m and longer) in the shader plus two tiling spectra (ripples).
Every train moves a whole number of cycles, and every tile a whole number of tiles, in one loop: frame 1 + loop equals frame 1."""

WATER_G = 9.81
WATER_KEYS = ("shallow", "deep", "clarity", "depth", "rough", "size", "gain", "foam", "current", "wind", "winddir", "amp")
# The preset table of the Water design (clarity m, roughness, current m/s, wave amplitude m), with depth, wind and foam to match
WATER_PRESETS = {
    "harbor": ("Harbour", dict(shallow=(.034, .060, .058), deep=(.0045, .0170, .0270), clarity=3.0, depth=14.0, rough=.08, size=1.0, gain=1.0, foam=.12, current=.30, wind=6.0, winddir=125.0, amp=.25)),
    "city_river": ("City River", dict(shallow=(.050, .066, .054), deep=(.0090, .0200, .0230), clarity=1.2, depth=12.0, rough=.12, size=.8, gain=1.0, foam=.05, current=.65, wind=5.0, winddir=125.0, amp=.08)),
    "park_lake": ("Park Lake", dict(shallow=(.045, .070, .050), deep=(.0060, .0190, .0170), clarity=4.0, depth=3.5, rough=.06, size=.5, gain=.45, foam=0.0, current=0.0, wind=2.0, winddir=90.0, amp=.015)),
    "old_quay": ("Old Quay", dict(shallow=(.138, .250, .262), deep=(.009, .045, .060), clarity=2.0, depth=4.0, rough=.08, size=.5, gain=.5, foam=.01, current=.12, wind=2.5, winddir=90.0, amp=.02)),
    "sandy_coast": ("Sandy Coast", dict(shallow=(.070, .190, .180), deep=(.0040, .0270, .0480), clarity=8.0, depth=20.0, rough=.10, size=1.2, gain=1.0, foam=.55, current=.25, wind=7.0, winddir=0.0, amp=.65)),
    "marsh": ("Marsh", dict(shallow=(.070, .072, .040), deep=(.0200, .0240, .0140), clarity=.5, depth=1.0, rough=.16, size=.35, gain=.35, foam=0.0, current=.04, wind=1.5, winddir=90.0, amp=.01)),
}
WATER_TILES = {"chop": (48.0, 2.5, 16.0), "ripple": (12.0, .25, 3.5)}  # file: metres per tile, shortest and longest wave in it
WATER_TRAINS = 12
WATER_LOOPS = 60  # loops the motion is written for
WATER_OPEN = "open"  # the body id of the open water


def water_spectrum(tile, lo, hi, n=512, seed=1):
    """One tiling patch of wind waves travelling towards +u: (n, n, 3) float32 of slope u, slope v and height, scaled so that
    the total slope is 1 (rms). Phillips spectrum between the wavelengths `lo` and `hi`, so neighbouring sizes do not overlap."""
    rng = np.random.default_rng(seed)
    k = 2 * np.pi * np.fft.fftfreq(n, tile / n)
    ku, kv = np.meshgrid(k, k)  # rows are v, columns u
    kk = np.hypot(ku, kv)
    kk[0, 0] = 1.0
    band = (kk >= 2 * np.pi / hi) & (kk <= 2 * np.pi / lo)
    amp = np.where(band, kk ** -2.0 * (.12 + np.clip(ku / kk, 0, 1) ** 2), 0.0)  # sqrt(Phillips); some cross waves keep it from looking combed
    h = amp * (rng.standard_normal((n, n)) + 1j * rng.standard_normal((n, n)))
    field = lambda f: np.real(np.fft.ifft2(f))
    su, sv, z = field(1j * ku * h), field(1j * kv * h), field(h)
    s = 1.0 / np.sqrt(np.mean(su ** 2 + sv ** 2))
    return np.stack([su * s, sv * s, z / z.std()], axis=2).astype(np.float32)


def water_textures(folder):
    """{name: file} of the ripple tiles in `folder`, written once (they never change)."""
    folder = _NightPath(folder)
    out = {}
    for i, (name, (tile, lo, hi)) in enumerate(sorted(WATER_TILES.items())):
        f = folder / ("water_%s_v1.exr" % name)
        if not f.is_file():
            folder.mkdir(parents=True, exist_ok=True)
            _night_write(f, water_spectrum(tile, lo, hi, seed=11 + i))
        out[name] = f.as_posix()
    return out


def water_motion(v, loop):
    """The wave trains and tile scrolls of a look `v` (WATER_KEYS), for a loop of `loop` seconds (0: static).
    trains: (ku, kv, slope, cycles per loop, phase); scrolls: name -> (metres per tile, slope, whole tiles per loop)."""
    amp, wind, cur = max(0.0, v["amp"]), max(0.0, v["wind"]), v["current"]
    rng = np.random.default_rng(64)
    trains = []
    for i in range(WATER_TRAINS):
        lam = 12.0 * (150.0 / 12.0) ** (i / (WATER_TRAINS - 1)) * (.93 + .14 * rng.random())
        ang = (rng.random() - .5) * 1.5
        k = 2 * np.pi / lam
        a = amp * (.55 if lam > 60 else .40) * np.sqrt(2.0 / WATER_TRAINS) * min(1.0, lam / 40.0)  # crests near `amp` when trains meet
        w = np.sqrt(WATER_G * k) + k * np.cos(ang) * cur
        trains.append((float(k * np.cos(ang)), float(k * np.sin(ang)), float(a * k),
                       int(round(w * loop / (2 * np.pi))) if loop and amp > 0 else 0, float(rng.random() * 2 * np.pi)))
    total = float(np.sqrt(.003 + .00512 * wind)) * v["gain"]  # Cox and Munk: the slope of wind waves grows with the wind
    scroll = {}
    for name, share in (("chop", .55), ("ripple", .62)):
        tile = WATER_TILES[name][0] * max(.05, v["size"])
        speed = np.sqrt(WATER_G * tile / 5.0 / (2 * np.pi)) + cur if wind > 0 or cur else 0.0
        turns = max(1, int(round(speed * loop / tile))) if loop and speed else 0
        scroll[name] = (float(tile), total * share, turns)
    return trains, scroll


def _wt_node(stage, path, idn, out="float", **inputs):
    """A MaterialX node: inputs are numbers, 2/3-tuples or the output of another node. Returns its output."""
    T = Sdf.ValueTypeNames
    sh = UsdShade.Shader.Define(stage, path)
    sh.CreateIdAttr(idn)
    for k, v in inputs.items():
        if isinstance(v, UsdShade.Output):
            sh.CreateInput(k, v.GetTypeName()).ConnectToSource(v)
        elif isinstance(v, str):
            sh.CreateInput(k, T.Asset if k == "file" else T.String).Set(Sdf.AssetPath(v) if k == "file" else v)
        elif isinstance(v, tuple):
            if len(v) == 2:
                sh.CreateInput(k, T.Float2).Set(Gf.Vec2f(*v))
            elif "color" in idn or k.startswith("base_color"):
                sh.CreateInput(k, T.Color3f).Set(Gf.Vec3f(*v))
            else:
                sh.CreateInput(k, T.Vector3f).Set(Gf.Vec3f(*v))
        else:
            sh.CreateInput(k, T.Float).Set(float(v))
    return sh.CreateOutput("out", {"float": T.Float, "color3": T.Color3f, "vector2": T.Float2, "vector3": T.Vector3f, "surface": T.Token}[out])


def water_material(stage, path, v, files, loop=0.0, frames=(1.0, 240.0), clay=False):
    """The MaterialX water of the look `v`. `loop` seconds, that is frames[1] frames from frame frames[0]
    on (time samples at both ends: the motion is linear in time, and USD interpolates it); 0: static. It reads the primvars water_uv (metres along and across the wind or the
    current), water_dir (that direction in the world), depth_m and shore_dist_m; a mesh without them is deep, open water."""
    mat = UsdShade.Material.Define(stage, path)
    for c in list(mat.GetPrim().GetChildren()):
        stage.RemovePrim(c.GetPath())
    n = [0]

    def N(idn, out="float", **kw):
        n[0] += 1
        return _wt_node(stage, "%s/n%03d" % (path, n[0]), idn, out, **kw)

    def F(op, a, b):
        return N("ND_%s_float" % op, in1=a, in2=b)

    def moving(turns, phase=0.0):
        """A constant that grows by `turns` over the loop."""
        o = N("ND_constant_float", value=phase)
        if loop and turns:
            a = UsdShade.Shader(o.GetPrim()).GetInput("value").GetAttr()
            a.Clear()
            first, n_ = frames
            for r in range(-1, WATER_LOOPS):  # a saw: small numbers stay exact in the shader, however long the shot
                a.Set(float(phase), first + r * n_)
                a.Set(float(phase + turns * (1 - 1e-3 / n_)), first + (r + 1) * n_ - 1e-3)
        return o

    prim = lambda name, typ, default: N("ND_geompropvalue_" + typ, typ, geomprop=name, default=default)
    uv, wdir = prim("water_uv", "vector2", (0.0, 0.0)), prim("water_dir", "vector2", (1.0, 0.0))
    depth, shore = prim("depth_m", "float", v["depth"]), prim("shore_dist_m", "float", 1000.0)
    dot2 = lambda a, b: N("ND_dotproduct_vector2", in1=a, in2=b)
    u, w = dot2(uv, (1.0, 0.0)), dot2(uv, (0.0, 1.0))
    trains, scroll = water_motion(v, loop)
    su = sv = height = None
    add = lambda a, b: b if a is None else F("add", a, b)
    for ku, kv, slope, cycles, phase in trains:
        if slope < 1e-5:
            continue
        arg = F("add", dot2(uv, (ku, kv)), moving(-2 * math.pi * cycles, phase))
        c = F("multiply", N("ND_cos_float", **{"in": arg}), slope)
        k = math.hypot(ku, kv)
        su, sv = add(su, F("multiply", c, ku / k)), add(sv, F("multiply", c, kv / k))
        height = add(height, N("ND_sin_float", **{"in": arg}))
    # Slow patches of stronger and weaker ripples: what the wind leaves on real water, and what breaks up the tiles from the air
    gust = N("ND_noise2d_float", amplitude=.38, pivot=1.0, texcoord=N("ND_multiply_vector2FA", "vector2", in1=uv, in2=1 / 420.0))
    gust2 = N("ND_noise2d_float", amplitude=.24, pivot=0.0, texcoord=N("ND_multiply_vector2FA", "vector2", in1=uv, in2=1 / 97.0))
    gust = F("max", F("add", gust, gust2), .25)
    ru = rv = crest = None
    for name, (tile, slope, turns) in scroll.items():
        for ang, share in ((.36, .72), (-.47, .69)):  # each tile twice, crossed: no visible repeat
            ca, sa = math.cos(ang), math.sin(ang)
            q = N("ND_combine2_vector2", "vector2", in1=F("add", dot2(uv, (ca / tile, sa / tile)), moving(-turns)),
                  in2=dot2(uv, (-sa / tile, ca / tile)))
            t = N("ND_image_vector3", "vector3", file=files[name], texcoord=q, uaddressmode="periodic", vaddressmode="periodic", filtertype="linear")
            g = slope * share
            ru = add(ru, N("ND_dotproduct_vector3", in1=t, in2=(ca * g, -sa * g, 0.0)))
            rv = add(rv, N("ND_dotproduct_vector3", in1=t, in2=(sa * g, ca * g, 0.0)))
            if name == "chop":
                crest = add(crest, N("ND_dotproduct_vector3", in1=t, in2=(0.0, 0.0, .5)))
    calm = N("ND_smoothstep_float", **{"in": shore, "low": -2.0, "high": 12.0})  # waves die out against the bank
    su, sv = add(su, F("multiply", ru, gust)), add(sv, F("multiply", rv, gust))
    su, sv = F("multiply", su, calm), F("multiply", sv, calm)
    # back from the wind's frame to the world: u runs along water_dir, v to its right
    dx, dz = dot2(wdir, (1.0, 0.0)), dot2(wdir, (0.0, 1.0))
    sx = F("subtract", F("multiply", su, dx), F("multiply", sv, dz))
    sz = F("add", F("multiply", su, dz), F("multiply", sv, dx))
    normal = N("ND_normalize_vector3", "vector3", **{"in": N("ND_combine3_vector3", "vector3", in1=F("multiply", sx, -1.0), in2=1.0,
                                                            in3=F("multiply", sz, -1.0))})
    # colour: the shallow tint fades to the deep one over Clarity metres
    clear = N("ND_exp_float", **{"in": F("multiply", depth, -1.0 / max(v["clarity"], .05))})
    tint = N("ND_mix_color3", "color3", bg=tuple(v["deep"]), fg=tuple(v["shallow"]), mix=clear)
    # foam: whitecaps on the crests of the open water, and a broken line along the shore
    foam = None
    if v["foam"] > 0 and not clay:
        lace = N("ND_fractal2d_float", amplitude=1.0, lacunarity=2.1, diminish=.55,
                 texcoord=N("ND_combine2_vector2", "vector2", in1=F("add", F("multiply", u, 1 / 2.4), 0.0), in2=F("multiply", w, 1 / 1.3)))
        peak = F("add", crest, F("multiply", height, .22) if height is not None else 0.0)
        caps = N("ND_smoothstep_float", **{"in": F("add", F("multiply", peak, gust), F("multiply", lace, .55)),
                                           "low": 3.1 - 1.5 * v["foam"], "high": 3.9 - 1.5 * v["foam"]})
        reach = 1.5 + 14.0 * v["foam"] * min(1.0, .25 + v["amp"])
        edge = F("subtract", 1.0, N("ND_smoothstep_float", **{"in": shore, "low": 0.0, "high": reach}))
        surf = N("ND_smoothstep_float", **{"in": F("add", edge, F("multiply", lace, .5)), "low": .55, "high": 1.0})
        foam = N("ND_clamp_float", **{"in": F("add", F("multiply", caps, min(1.0, v["foam"] * 4)), F("multiply", surf, min(1.0, v["foam"] * 5)))})
        tint = N("ND_mix_color3", "color3", bg=tint, fg=(.72, .76, .77), mix=foam)
    rough = F("add", F("multiply", gust, v["rough"] * .8), v["rough"] * .2)
    if foam is not None:
        rough = N("ND_mix_float", bg=rough, fg=.75, mix=foam)
    surface = dict(base=1.0, base_color=(.5, .5, .5) if clay else tint, metalness=0.0, specular=1.0, specular_IOR=1.333,
                   specular_roughness=rough, normal=normal)
    s = _wt_node(stage, path + "/surface", "ND_standard_surface_surfaceshader", "surface", **surface)
    mat.CreateSurfaceOutput("mtlx").ConnectToSource(s)
    return mat


def water_shore(P, loops):
    """Distance (m) of the points `P` (n, 2) to the nearest of the closed outlines `loops`."""
    a = np.concatenate([np.asarray(r, float) for r in loops])
    b = np.concatenate([np.roll(np.asarray(r, float), -1, axis=0) for r in loops])
    d = b - a
    ll = np.maximum((d ** 2).sum(1), 1e-12)
    out = np.empty(len(P))
    for i in range(0, len(P), 2048):
        q = P[i:i + 2048, None, :] - a[None]
        t = np.clip((q * d[None]).sum(2) / ll[None], 0, 1)
        out[i:i + 2048] = np.sqrt(((q - t[..., None] * d[None]) ** 2).sum(2).min(1))
    return out


def _water_in(P, loops):
    """Even-odd test of the points `P` (n, 2) against the closed outlines `loops`."""
    out = np.zeros(len(P), bool)
    for ring in loops:
        out ^= _pip(P[:, 0], P[:, 1], ring)
    return out


def water_loops(ring):
    """The outlines of the one-piece `ring`: an island is joined to the shore by a 0.5 m slit (one ring is one polygon to the city);
    here the slit is closed, so the water runs through it without a seam and no foam lies along it."""
    a = np.asarray(ring, float)
    b = np.roll(a, -1, axis=0)
    long_ = np.flatnonzero(np.hypot(*(b - a).T) > .6)
    for i, k in enumerate(long_):
        rest = long_[i + 1:]
        near = rest[(np.hypot(*(b[rest] - a[k]).T) < .75) & (np.hypot(*(a[rest] - b[k]).T) < .75)]
        if len(near):
            m = int(near[0])
            parts = [ring[k + 1:m], ring[m + 2:] + ring[:k + 1]]  # without the doubled ends of the slit
            return [q for p in parts if len(p) > 2 for q in water_loops(p)]
    return [ring]


def water_points(loops, fine=6.0, limit=20000):
    """Points (n, 2) inside the outlines `loops`: `fine` metres apart along the shore, further and further apart away from it."""
    a = np.concatenate([np.asarray(r, float) for r in loops])
    lo, hi = a.min(0), a.max(0)
    size = float(max(hi - lo))
    step = fine * 2 ** max(0, math.ceil(math.log2(max(size, fine) / fine)))
    got = []
    C, s = np.array([[lo[0] + step / 2, lo[1] + step / 2]]), step
    while len(C):
        dist = water_shore(C, loops)
        split = (dist < s * 1.5) & (s > fine)
        keep = C[~split]
        if len(keep):
            d = dist[~split]
            keep = keep[(d > s * .35)]
            if len(keep):
                got.append(keep[_water_in(keep, loops)])
        C, s = C[split], s / 2
        C = np.concatenate([C + np.array(o) * s / 2 for o in ((-1, -1), (1, -1), (-1, 1), (1, 1))]) if len(C) else C
        if sum(map(len, got)) + len(C) > limit:  # a huge outline: stay coarse rather than slow
            fine = s * 2
    return np.concatenate(got) if got else np.zeros((0, 2))


def water_ring(points, indices):
    """The outline [(x, z), ...] of a triangulated water polygon: its edges that belong to one triangle, walked in order. None when
    they do not make one ring."""
    edges = collections.Counter()
    tri = np.asarray(indices).reshape(-1, 3).tolist()
    for a, b, c in tri:
        for e in ((a, b), (b, c), (c, a)):
            edges[e] += 1
    nxt = {a: b for a, b in edges if (b, a) not in edges}
    if not nxt:
        return None
    start = at = next(iter(nxt))
    out = []
    while True:
        out.append((float(points[at][0]), float(points[at][2])))
        at = nxt.get(at)
        if at == start:
            break
        if at is None or len(out) > len(nxt):
            return None
    return out if len(out) == len(nxt) else None


def water_mesh(loops, fine=6.0):
    """(points (n, 2), triangles (m, 3)) of the water inside the outlines `loops`, or None when Houdini cannot triangulate it."""
    import hou
    edges = []
    for ring in loops:  # the outline in pieces the interior spacing can meet
        r, out = np.asarray(ring, float), []
        for a, b in zip(r, np.roll(r, -1, axis=0)):
            k = max(1, min(400, int(math.hypot(*(b - a)) / (fine * 2))))
            out += [a + (b - a) * j / k for j in range(k)]
        edges.append(np.array(out))
    P = np.concatenate(edges + [water_points(loops, fine)])
    origin = P.mean(0)
    g = hou.Geometry()
    g.createPoints([hou.Vector3(x, 0, z) for x, z in (P - origin).tolist()])
    pts, group, i = g.points(), g.createPrimGroup("outline"), 0
    for e in edges:
        poly = g.createPolygon()
        for p in pts[i:i + len(e)]:
            poly.addVertex(p)
        group.add(poly)
        i += len(e)
    verb = hou.sopNodeTypeCategory().nodeVerb("triangulate2d::3.0")
    verb.setParms(dict(planepossrc=0, useconstrpolys=1, constrpolys="outline", removefromconstrpolys=0, restorepos=1, updatenmls=0))
    res = hou.Geometry()
    verb.execute(res, [g])
    Q = np.frombuffer(res.pointFloatAttribValuesAsString("P"), np.float32).reshape(-1, 3)[:, [0, 2]].astype(float) + origin
    tri = np.array([[v.point().number() for v in p.vertices()] for p in res.prims() if len(p.vertices()) == 3], np.int64).reshape(-1, 3)
    if not len(tri):
        return None
    tri = tri[_water_in(Q[tri].mean(1), loops)]
    a, b, c = (Q[tri[:, i]] for i in range(3))
    area = (b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0])
    tri[area > 0] = tri[area > 0][:, ::-1]  # facing up: x east, z south
    size = lambda r: abs(float((r[:, 0] * np.roll(r[:, 1], -1) - np.roll(r[:, 0], -1) * r[:, 1]).sum())) / 2
    parts = sorted((size(np.asarray(r, float)) for r in loops), reverse=True)
    want = parts[0] - sum(parts[1:])
    return (Q, tri) if abs(np.abs(area).sum() / 2 - want) < .01 * want + 1 else None


def water_flow(P, line):
    """Flow coordinates of the points `P` along the centre line `line`: ((n, 2) metres downstream and to the right, (n, 2) direction)."""
    a = np.asarray(line, float)
    d = np.diff(a, axis=0)
    ll = np.maximum(np.hypot(d[:, 0], d[:, 1]), 1e-9)
    s0 = np.concatenate([[0], np.cumsum(ll)[:-1]])
    T = d / ll[:, None]
    knots = np.concatenate([T[:1], T[:-1] + T[1:], T[-1:]])  # directions at the knots, blended along the segments
    knots /= np.maximum(np.hypot(knots[:, 0], knots[:, 1]), 1e-9)[:, None]
    uv, way = np.empty_like(P), np.empty_like(P)
    for i in range(0, len(P), 2048):
        q = P[i:i + 2048, None, :] - a[None, :-1]
        t = (q * T[None]).sum(2)
        tc = np.clip(t, 0, ll[None])
        off = q - tc[..., None] * T[None]
        k = (off ** 2).sum(2).argmin(1)
        r = np.arange(len(k))
        side = off[r, k, 1] * T[k, 0] - off[r, k, 0] * T[k, 1]
        along = np.where((k == 0) & (t[r, k] < 0) | (k == len(ll) - 1) & (t[r, k] > ll[k]), t[r, k], tc[r, k])
        uv[i:i + 2048] = np.stack([s0[k] + along, side], 1)
        f = (tc[r, k] / ll[k])[:, None]
        way[i:i + 2048] = knots[k] * (1 - f) + knots[k + 1] * f
    return uv, way / np.maximum(np.hypot(way[:, 0], way[:, 1]), 1e-9)[:, None]


def water_dress(stage, prim, v, ring, y, line=None, fine=6.0, key=None):
    """Give the water mesh `prim` its finer surface at height `y` and the primvars the material reads. An outline that cannot be
    meshed keeps the generator's polygon. Returns the point count."""
    mesh = _WATER_MESH.get(key) if key else None
    if mesh is None:
        loops = water_loops(ring)
        got = water_mesh(loops, fine)
        if got is None:
            return 0
        mesh = got + (water_shore(got[0], loops),)
        if key:
            while len(_WATER_MESH) > 64:
                _WATER_MESH.pop(next(iter(_WATER_MESH)))
            _WATER_MESH[key] = mesh
    Q, tri, dist = mesh
    g = UsdGeom.Mesh(prim)
    P3 = np.stack([Q[:, 0], np.full(len(Q), y), Q[:, 1]], 1).astype(np.float32)
    g.CreatePointsAttr(Vt.Vec3fArray.FromNumpy(P3))
    g.CreateFaceVertexCountsAttr(Vt.IntArray.FromNumpy(np.full(len(tri), 3, np.int32)))
    g.CreateFaceVertexIndicesAttr(Vt.IntArray.FromNumpy(tri.astype(np.int32).ravel()))
    g.CreateSubdivisionSchemeAttr("none")
    g.CreateExtentAttr(Vt.Vec3fArray([Gf.Vec3f(*map(float, P3.min(0))), Gf.Vec3f(*map(float, P3.max(0)))]))
    if line is not None and len(line) > 1:
        uv, way = water_flow(Q, line)
    else:
        c, s = math.cos(math.radians(v["winddir"])), math.sin(math.radians(v["winddir"]))  # degrees clockwise from east, on a map
        uv, way = np.stack([Q[:, 0] * c + Q[:, 1] * s, Q[:, 1] * c - Q[:, 0] * s], 1), np.tile([c, s], (len(Q), 1))
    bank = max(4.0, v["depth"] * 2.5)
    t = np.clip(dist / bank, 0, 1)
    api = UsdGeom.PrimvarsAPI(prim)
    for name, typ, val in (("water_uv", Sdf.ValueTypeNames.Float2Array, Vt.Vec2fArray.FromNumpy(uv.astype(np.float32))),
                           ("water_dir", Sdf.ValueTypeNames.Float2Array, Vt.Vec2fArray.FromNumpy(way.astype(np.float32))),
                           ("depth_m", Sdf.ValueTypeNames.FloatArray, Vt.FloatArray.FromNumpy((v["depth"] * t * t * (3 - 2 * t)).astype(np.float32))),
                           ("shore_dist_m", Sdf.ValueTypeNames.FloatArray, Vt.FloatArray.FromNumpy(dist.astype(np.float32)))):
        api.CreatePrimvar(name, typ, UsdGeom.Tokens.vertex).Set(val)
    return len(Q)


def water_sea(stage, path, v, level, size, centre=(0.0, 0.0)):
    """Open water round and under the whole city: one square `size` metres across at height `level`."""
    c, s, h = math.cos(math.radians(v["winddir"])), math.sin(math.radians(v["winddir"])), size / 2.0
    q = [(-h, -h), (-h, h), (h, h), (h, -h)]
    g = UsdGeom.Mesh.Define(stage, path)
    g.CreatePointsAttr([Gf.Vec3f(centre[0] + x, level, centre[1] + z) for x, z in q])
    g.CreateFaceVertexCountsAttr([4])
    g.CreateFaceVertexIndicesAttr([0, 1, 2, 3])
    g.CreateSubdivisionSchemeAttr("none")
    g.CreateExtentAttr([Gf.Vec3f(centre[0] - h, level, centre[1] - h), Gf.Vec3f(centre[0] + h, level, centre[1] + h)])
    api = UsdGeom.PrimvarsAPI(g)
    api.CreatePrimvar("water_uv", Sdf.ValueTypeNames.Float2Array, UsdGeom.Tokens.vertex).Set([Gf.Vec2f(x * c + z * s, z * c - x * s) for x, z in q])
    api.CreatePrimvar("water_dir", Sdf.ValueTypeNames.Float2Array, UsdGeom.Tokens.vertex).Set([Gf.Vec2f(c, s)] * 4)
    return g


_WATER_MESH = {}  # outline -> its mesh, so a look edit only rewrites the material


# ----- the asset: the wt_ parameters, the water node, the bodies
def water_bodies(node):
    """[{"id", "kind", "label"}] of every water the city has: drawn ones first, then the map's, then the open water."""
    n, out = collections.Counter(), []
    for r in authored_load(node.evalParm("authored"))["site"]["lakes"]:
        kind = r.get("kind", "lake")
        n[kind] += 1
        out.append({"id": r["id"], "kind": kind, "label": "%s %02d" % (kind.title(), n[kind])})
    have = {b["id"] for b in out}
    out += [{"id": i, "kind": "map", "label": i} for i in (node.cachedUserData("water_ids") or ()) if i not in have]
    if node.evalParm("wt_sea_on"):
        out.append({"id": WATER_OPEN, "kind": "open", "label": "Open Water"})
    return out


def water_body_menu(node):
    return [x for b in water_bodies(node) for x in (b["id"], b["label"])]


def water_row(node, body):
    """The 1-based row of Water Bodies that holds the own look of `body`, or 0."""
    return next((i for i in range(1, node.evalParm("wt_bodies") + 1) if node.evalParm("wt_body%d" % i) == body), 0)


def water_values(node, body=""):
    """The look and motion (WATER_KEYS) of `body`: its own row, else the city's."""
    i = water_row(node, body) if body else 0
    at = (lambda k: "wtb_%s%d" % (k, i)) if i else (lambda k: "wt_" + k)
    return {k: tuple(node.parmTuple(at(k)).eval()) if k in ("shallow", "deep") else float(node.evalParm(at(k))) for k in WATER_KEYS}


def water_apply_preset(node, i=0):
    """Preset menus: write the look and the motion of the preset; a Custom choice writes nothing. `i`: a row of Water Bodies."""
    import hou
    at = (lambda k: "wtb_%s%d" % (k, i)) if i else (lambda k: "wt_" + k)
    p = node.parm(at("preset")).evalAsString()
    if p in WATER_PRESETS:
        with hou.undos.group("Metropolaris Water Preset"):
            for k, v in WATER_PRESETS[p][1].items():
                node.parmTuple(at(k)).set(v if isinstance(v, tuple) else (v,))


def water_set(node, body, key, value):
    """The HUD's edit of one value: of the city's water, or of `body`, which gets its own row (a copy of the city's values) first."""
    import hou
    if key != "preset" and key not in WATER_KEYS:
        raise ValueError("Water has no setting %r" % key)
    with hou.undos.group("Metropolaris Water"):
        i = 0
        if body:
            i = water_row(node, body)
            if not i:
                now, i = water_values(node), node.evalParm("wt_bodies") + 1
                node.parm("wt_bodies").set(i)
                node.parm("wt_body%d" % i).set(body)
                for k, v in now.items():
                    node.parmTuple("wtb_%s%d" % (k, i)).set(v if isinstance(v, tuple) else (v,))
                node.parm("wtb_preset%d" % i).set(node.parm("wt_preset").evalAsString())
        name = "wtb_%s%d" % (key, i) if i else "wt_" + key
        if key == "preset":
            node.parm(name).set(value)
            water_apply_preset(node, i)
        else:
            node.parmTuple(name).set(tuple(value) if isinstance(value, (tuple, list)) else (value,))
            node.parm("wtb_preset%d" % i if i else "wt_preset").set("custom")


def water_forget(node, body):
    """Reset: `body` takes the city's water again."""
    import hou
    i = water_row(node, body)
    if i:
        with hou.undos.group("Metropolaris Water"):
            node.parm("wt_bodies").removeMultiParmInstance(i - 1)


def water_folder(node):
    """The Texture Folder, or a temporary one when it cannot be written."""
    import hou
    f = node.evalParm("wt_cache") or "$HIP/cache/water"
    try:
        water_textures(f)
        return f
    except OSError:
        return hou.text.expandString("$HOUDINI_TEMP_DIR") + "/metropolaris_water"


def cook_water(lop):
    """The Water node of the HDA (1.64): surface, material and motion of every water. Reads the wt_ parameters and the drawn lines."""
    import hou
    node = lop.parent()
    if not node.evalParm("wt_on"):
        return
    stage, root = lop.editableStage(), node.evalParm("city_root").rstrip("/")
    top = root.rsplit("/", 1)[0] or root
    prims = []
    tiles = stage.GetPrimAtPath(root + "/Tiles")
    for t in tiles.GetChildren() if tiles else ():
        w = t.GetChild("Water")
        prims += [p for p in w.GetChildren() if p.IsA(UsdGeom.Mesh)] if w else []
    ids = {}
    for p in prims:
        ids[p.GetPath()] = str((p.GetCustomDataByKey("metropolaris") or {}).get("id") or p.GetName())
    node.setCachedUserData("water_ids", sorted(set(ids.values()) - {"level"}))
    if not prims and not node.evalParm("wt_sea_on"):
        return
    files = water_textures(water_folder(node))
    span = max(2, node.evalParm("wt_loop"))
    loop = span / hou.fps() if node.evalParm("wt_animate") else 0.0
    frames, clay = (float(node.evalParm("wt_start")), float(span)), node.parm("look").evalAsString() == "clay"
    drawn = {r["id"]: r for r in authored_load(node.evalParm("authored"))["site"]["lakes"]}
    looks = {}

    def look(v):
        key = repr(sorted(v.items()))
        if key not in looks:
            path = "%s/Looks/Water_%d" % (root, len(looks) + 1)
            looks[key] = water_material(stage, path, v, files, loop, frames, clay)
        return looks[key]

    flat = []
    for p in prims:
        body, g = ids[p.GetPath()], UsdGeom.Mesh(p)
        v = water_values(node, "" if body == "level" else body)
        pts, idx = g.GetPointsAttr().Get(), g.GetFaceVertexIndicesAttr().Get()
        if body == "level":  # the terrain draws its shore: open water between the hills
            xz = np.array([(q[0], q[2]) for q in pts], float)
            c, s = math.cos(math.radians(v["winddir"])), math.sin(math.radians(v["winddir"]))
            uv = np.stack([xz[:, 0] * c + xz[:, 1] * s, xz[:, 1] * c - xz[:, 0] * s], 1).astype(np.float32)
            api = UsdGeom.PrimvarsAPI(p)
            api.CreatePrimvar("water_uv", Sdf.ValueTypeNames.Float2Array, UsdGeom.Tokens.vertex).Set(Vt.Vec2fArray.FromNumpy(uv))
            api.CreatePrimvar("water_dir", Sdf.ValueTypeNames.Float2Array, UsdGeom.Tokens.vertex).Set(Vt.Vec2fArray([Gf.Vec2f(c, s)] * len(pts)))
        else:
            ring, r, line = water_ring(pts, idx), drawn.get(body, {}), None
            if r.get("kind") in ("river", "canal") and r.get("line"):
                line = _smooth_line(river_line(r["line"], r["width"]), 2) if r["kind"] == "river" else river_line(r["line"], r["width"], 0)
            if ring is None or not water_dress(stage, p, v, ring, float(pts[0][1]), line, key=repr(ring)):
                flat.append(body)
        UsdShade.MaterialBindingAPI.Apply(p).Bind(look(v))
    if node.evalParm("wt_sea_on"):
        v, b = water_values(node, WATER_OPEN), stage.GetPrimAtPath(root).GetCustomDataByKey("metropolaris:bounds")
        mid = ((b[0] + b[3]) / 2, (b[2] + b[5]) / 2) if b else (0.0, 0.0)
        g = water_sea(stage, top + "/Water/OpenWater", v, node.evalParm("wt_sea_level"), node.evalParm("wt_sea_size") * 1000.0, mid)
        g.GetPrim().SetCustomDataByKey("metropolaris", {"id": WATER_OPEN, "kind": "water"})
        UsdShade.MaterialBindingAPI.Apply(g.GetPrim()).Bind(look(v))
    if flat:
        raise hou.NodeWarning("Water: %s kept a plain surface (its outline could not be meshed)." % ", ".join(flat[:5]))
