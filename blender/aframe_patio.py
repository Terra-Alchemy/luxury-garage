# The patio past the west glass gable. Run by aframe_study.py in its own namespace (MB, build, MAT, C_SITE, FT,
# PATIO_R, paved, plan_uvs ...), after the garden drifts.
#
# A 24'-0" herringbone field past the gable frame, 9'-8" wider than the building each side, so a walk wraps the
# furniture. On the gable's centre line, between two black steel tree boxes (a desert ironwood south, a palo verde
# north, each 3'-10" in from its side wall), a flush concrete display plinth with a 1976 FJ40 on it, nose to the
# glass. South of the plinth a linear gas fire between two 90" teak sofas and two lounge chairs; north of it a
# Batten 86" teak dining table with eight chairs. Round the west, south and north edges a 3 m planting band in
# rows: golden barrels, two rows of deer grass, then Mexican fence post cactus as a screen, red yucca at the ends;
# the axis walk runs on through the band as stepping stones lit by low bollards.
#
# The plants are from the Leaf library (Codex/Leaf/Plants), thinned for the web: foliage keeps a fraction of its
# leaves or blades, the bodies and wood are decimated; one mesh per plant kind, shared by every copy. The two trees
# keep every leaf, each as one textured card (blender/leaf_cards.py).
# The FJ40 is "1976 Toyota Land Cruiser FJ40" by tonielpro520 (Sketchfab), CC-BY-4.0; it lives with the other
# downloaded models in exports/aframe/models/fj40 (not in git).
import numpy as np

LEAF_LIB = os.environ.get("LEAF_LIB", r"C:\Users\jerem\Documents\Codex\Leaf\Plants")
FJ40_GLTF = os.path.join(ROOT, "exports", "aframe", "models", "fj40", "scene.gltf")
exec(compile(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "leaf_cards.py"), encoding="utf-8").read(), "leaf_cards.py", "exec"))

PX0, PX1, PY0, PY1 = PATIO_R
CY = D / 2                                           # the gable's centre line, the axis out to the garden
AX0, AX1 = CY - 0.8, CY + 0.8                        # a 5'-3" walk on it
BAND = PATIO_BAND
ZP = -0.01                                           # top of the brick
C_PAT = coll("Patio")

MAT.update(
    teak=principled("Teak", (0.30, 0.165, 0.08), 0.55),
    teak_end=principled("Teak end grain", (0.24, 0.13, 0.065), 0.7),
    cushion=principled("Outdoor cushion black", (0.028, 0.028, 0.03), 0.92),
    blk_steel=principled("Blackened steel", (0.025, 0.025, 0.027), 0.42, 0.85),
    plinth=principled("Honed concrete", (0.56, 0.54, 0.5), 0.55),
    fire_top=principled("Fire table concrete", (0.43, 0.42, 0.40), 0.8),
    beads=principled("Fire glass beads", (0.012, 0.012, 0.014), 0.12, 0.3),
    dg=principled("Decomposed granite", (0.37, 0.29, 0.21), 0.95),
    flame=emit_mat("Fire flame", (1.0, 0.33, 0.05), 6.0),
    flame_core=emit_mat("Fire flame core", (1.0, 0.66, 0.24), 8.0),
    lamp=emit_mat("Garden lamp", (1.0, 0.82, 0.56), 6.0),
)


def obj(mb, name, mat, smooth=False, weld=False):
    o = mb.obj(name, mat, C_PAT)
    if weld or smooth:
        bm = bmesh.new(); bm.from_mesh(o.data)
        if weld:
            bmesh.ops.remove_doubles(bm, verts=bm.verts[:], dist=1e-5)
        bm.to_mesh(o.data); bm.free()
    if smooth:
        o.data.polygons.foreach_set("use_smooth", [True] * len(o.data.polygons))
    return o


def soft_box(mb, x0, x1, y0, y1, z0, z1, r, n=4, f=None):
    """A box with every edge rounded to r (a cushion): a cube grid pushed out from the inner box by r."""
    c = Vector(((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2))
    h = Vector(((x1 - x0) / 2, (y1 - y0) / 2, (z1 - z0) / 2))
    r = min(r, h.x * 0.98, h.y * 0.98, h.z * 0.98)
    inn = h - Vector((r, r, r))
    # per axis: n steps round the first quarter, the flat, n steps round the last
    def ticks(hh, ii):
        a = [-ii - r * math.cos(math.pi / 2 * k / n) for k in range(n + 1)]
        return a + [-x for x in reversed(a)]
    T = [ticks(h[k], inn[k]) for k in range(3)]
    V, F = [], []
    def P(p):
        q = Vector([max(-inn[k], min(inn[k], p[k])) for k in range(3)])
        d = p - q
        out = q + (d.normalized() * r if d.length > 1e-9 else d)
        w = c + out
        return f(w) if f else tuple(w)
    for ax in range(3):
        u, v = [k for k in range(3) if k != ax]
        for sgn in (-1, 1):
            base = len(V); nu, nv = len(T[u]), len(T[v])
            for a in T[u]:
                for b in T[v]:
                    p = Vector((0.0, 0.0, 0.0)); p[ax] = sgn * h[ax]; p[u] = a; p[v] = b
                    V.append(P(p))
            for i in range(nu - 1):
                for j in range(nv - 1):
                    q = (base + i * nv + j, base + (i + 1) * nv + j, base + (i + 1) * nv + j + 1, base + i * nv + j + 1)
                    F.append(q if (sgn > 0) == ((ax == 1) == False) else q[::-1])
    mb.solid(V, F)


def frame_fn(x, y, face):
    """local (u across the seat, v front to back, z) -> world, for a piece at (x, y) facing `face` (w e s n)."""
    def f(p):
        u, v, z = p
        return {"w": (x + v, y + u, z), "e": (x - v, y - u, z), "n": (x - u, y - v, z), "s": (x + u, y + v, z)}[face]
    return f


def lbox(mb, f, u0, u1, v0, v1, z0, z1):
    a, b = f((u0, v0, z0)), f((u1, v1, z1))
    mb.box(min(a[0], b[0]), max(a[0], b[0]), min(a[1], b[1]), max(a[1], b[1]), z0, z1)


# ------------------------------------------------------------------ furniture
# Anguilla (Crate & Barrel): solid teak, wide flat arms, a slatted back, deep black cushions.
def anguilla(name, x, y, w, d, face, seats):
    f = frame_fn(x, y, face)
    T, C = MB(), MB()
    hw, hd, AW = w / 2, d / 2, 0.115
    for s_ in (-1, 1):                                             # arms: solid panels on a shadow plinth
        a0, a1 = (-hw, -hw + AW) if s_ < 0 else (hw - AW, hw)
        lbox(T, f, a0 + 0.012, a1 - 0.012, -hd + 0.03, hd - 0.03, ZP, ZP + 0.04)
        lbox(T, f, a0, a1, -hd, hd, ZP + 0.04, ZP + 0.6)
    lbox(T, f, -hw + AW, hw - AW, -hd + 0.01, -hd + 0.05, ZP + 0.1, ZP + 0.27)        # front rail
    lbox(T, f, -hw + AW, hw - AW, hd - 0.05, hd - 0.01, ZP + 0.1, ZP + 0.27)          # back rail
    for k in range(5):                                             # back slats
        z0 = ZP + 0.29 + k * 0.083
        lbox(T, f, -hw + AW, hw - AW, hd - 0.045, hd - 0.01, z0, z0 + 0.065)
    for k in range(2):                                             # back posts at the arms
        u = (-hw + AW + 0.0) if k == 0 else (hw - AW - 0.045)
        lbox(T, f, u, u + 0.045, hd - 0.06, hd - 0.01, ZP + 0.1, ZP + 0.7)
    lbox(T, f, -hw + AW, hw - AW, -hd + 0.05, hd - 0.05, ZP + 0.235, ZP + 0.27)       # seat deck
    cw = (w - 2 * AW - 0.006 * (seats - 1)) / seats
    for k in range(seats):
        u0 = -hw + AW + k * (cw + 0.006)
        soft_box(C, u0, u0 + cw, -hd - 0.01, hd - 0.2, ZP + 0.27, ZP + 0.43, 0.04, f=f)          # seat
        soft_box(C, u0 + 0.01, u0 + cw - 0.01, hd - 0.215, hd - 0.05, ZP + 0.43, ZP + 0.8, 0.05, f=f)  # back
    obj(T, name, MAT["teak"])
    obj(C, name + " cushions", MAT["cushion"], smooth=True, weld=True)


# Batten (Crate & Barrel) 86" teak dining table, plank top with open battens, and teak chairs with a slatted back.
def batten_table(cx, cy):
    L, Wd, H = 86.4 * IN, 36 * IN, 30 * IN
    T = MB()
    n = 6; g = 0.006; pw = (Wd - g * (n - 1)) / n
    for k in range(n):                                             # planks along the length
        y0 = cy - Wd / 2 + k * (pw + g)
        T.box(cx - L / 2, cx + L / 2, y0, y0 + pw, ZP + H - 0.032, ZP + H)
    for sx in (-1, 1):
        for sy in (-1, 1):                                         # 3" square legs set in from the corners
            lx, ly = cx + sx * (L / 2 - 0.12), cy + sy * (Wd / 2 - 0.08)
            T.box(lx - 0.038, lx + 0.038, ly - 0.038, ly + 0.038, ZP, ZP + H - 0.032)
    for sy in (-1, 1):                                             # aprons
        ly = cy + sy * (Wd / 2 - 0.08)
        T.box(cx - L / 2 + 0.12, cx + L / 2 - 0.12, ly - 0.02, ly + 0.02, ZP + H - 0.12, ZP + H - 0.032)
    for sx in (-1, 1):
        lx = cx + sx * (L / 2 - 0.12)
        T.box(lx - 0.02, lx + 0.02, cy - Wd / 2 + 0.08, cy + Wd / 2 - 0.08, ZP + H - 0.12, ZP + H - 0.032)
        T.box(lx - 0.02, lx + 0.02, cy - Wd / 2 + 0.08, cy + Wd / 2 - 0.08, ZP + 0.1, ZP + 0.14)   # stretcher
    obj(T, "Patio dining table", MAT["teak"])
    return L, Wd


def dining_chair(T, C, x, y, face):
    f = frame_fn(x, y, face)
    w, d, SH = 0.52, 0.56, 0.45
    hw, hd = w / 2, d / 2
    for su in (-1, 1):
        u = su * (hw - 0.02)
        lbox(T, f, u - 0.02, u + 0.02, -hd + 0.02, -hd + 0.06, ZP, ZP + SH)               # front legs
        lbox(T, f, u - 0.02, u + 0.02, hd - 0.06, hd - 0.01, ZP, ZP + 0.88)                # back posts
        lbox(T, f, u - 0.018, u + 0.018, -hd + 0.06, hd - 0.06, ZP + SH - 0.07, ZP + SH - 0.02)   # side rails
    lbox(T, f, -hw + 0.04, hw - 0.04, -hd + 0.02, -hd + 0.05, ZP + SH - 0.07, ZP + SH - 0.02)    # front rail
    for k in range(5):                                                                   # seat slats
        v0 = -hd + 0.05 + k * 0.094
        lbox(T, f, -hw + 0.02, hw - 0.02, v0, v0 + 0.08, ZP + SH - 0.02, ZP + SH)
    for k in range(3):                                                                   # back slats
        z0 = ZP + 0.58 + k * 0.1
        lbox(T, f, -hw + 0.04, hw - 0.04, hd - 0.045, hd - 0.02, z0, z0 + 0.075)
    soft_box(C, -hw + 0.03, hw - 0.03, -hd + 0.03, hd - 0.07, ZP + SH, ZP + SH + 0.05, 0.02, n=3, f=f)


def linear_fire(cx, cy, FL, FW, FH):
    """A 72" x 20" x 15" linear gas fire table: a blackened steel body on a recessed plinth, a concrete top with a
    6" burner trough of black glass beads, a row of low flames."""
    S, K, B, Fl, Fc = MB(), MB(), MB(), MB(), MB()
    S.box(cx - FL / 2 + 0.04, cx + FL / 2 - 0.04, cy - FW / 2 + 0.04, cy + FW / 2 - 0.04, ZP, ZP + 0.05)
    S.box(cx - FL / 2, cx + FL / 2, cy - FW / 2, cy + FW / 2, ZP + 0.05, ZP + FH - 0.05)
    tz0, tz1, tw = ZP + FH - 0.05, ZP + FH, 0.075                   # top, in four pieces round the trough
    K.box(cx - FL / 2 - 0.01, cx + FL / 2 + 0.01, cy - FW / 2 - 0.01, cy - tw, tz0, tz1)
    K.box(cx - FL / 2 - 0.01, cx + FL / 2 + 0.01, cy + tw, cy + FW / 2 + 0.01, tz0, tz1)
    K.box(cx - FL / 2 - 0.01, cx - FL / 2 + 0.12, cy - tw, cy + tw, tz0, tz1)
    K.box(cx + FL / 2 - 0.12, cx + FL / 2 + 0.01, cy - tw, cy + tw, tz0, tz1)
    B.box(cx - FL / 2 + 0.12, cx + FL / 2 - 0.12, cy - tw, cy + tw, tz0, tz1 - 0.012)
    rng = random.Random(3); n = 24
    for i in range(n):                                             # flat tapered tongues, overlapping, uneven
        x = cx - FL / 2 + 0.17 + i * (FL - 0.34) / (n - 1) + rng.uniform(-0.02, 0.02)
        hh = rng.uniform(0.1, 0.22)
        for mb, r, hk in ((Fl, 0.05, 1.0), (Fc, 0.028, 0.55)):
            seg = 10; zb = tz1 - 0.012; zt = zb + hh * hk
            ring = [(x + r * math.cos(2 * math.pi * k / seg), cy + 0.3 * r * math.sin(2 * math.pi * k / seg), zb) for k in range(seg)]
            mb.solid(ring + [(x, cy, zt)], [tuple(range(seg - 1, -1, -1))] + [(k, (k + 1) % seg, seg) for k in range(seg)])
    obj(S, "Fire table", MAT["blk_steel"]); obj(K, "Fire table top", MAT["fire_top"]); obj(B, "Fire table beads", MAT["beads"])
    obj(Fl, "Fire flames", MAT["flame"])["flame"] = 1          # the web viewer animates these (src/model/fire.ts)
    obj(Fc, "Fire flames core", MAT["flame_core"])["flame"] = 2


# ------------------------------------------------------------------ Leaf plants, thinned for the web
_LEAF_SRC, _LEAF_PROXY, _LEAF_JUNK = {}, {}, []      # the appended plants, their light meshes, what to delete after


def leaf_src(asset, cname):
    key = (asset, cname)
    if key not in _LEAF_SRC:
        path = os.path.join(LEAF_LIB, asset, asset + ".blend")
        before_o, before_c = set(bpy.data.objects), set(bpy.data.collections)
        with bpy.data.libraries.load(path, link=False) as (src, dst):
            dst.collections = [cname]
        c = dst.collections[0]
        c.name = "LEAF %s %s" % (asset, cname)
        try:
            bpy.ops.file.find_missing_files(directory=LEAF_LIB)
        except Exception as e:
            print("leaf textures", e)
        _LEAF_SRC[key] = c
        _LEAF_JUNK.append((set(bpy.data.objects) - before_o, set(bpy.data.collections) - before_c))
    return _LEAF_SRC[key]


def leaf_cleanup():
    """drop the appended plants (and their leaf libraries) once the light meshes are made: none is in the scene."""
    for objs, colls in _LEAF_JUNK:
        for o in objs:
            bpy.data.objects.remove(o, do_unlink=True)
        for c in colls:
            bpy.data.collections.remove(c)
    _LEAF_JUNK.clear()


def _islands(me):
    """loose-part label per vertex (min vertex index of the part)."""
    nv = len(me.vertices)
    ev = np.empty(len(me.edges) * 2, np.int64); me.edges.foreach_get("vertices", ev); ev = ev.reshape(-1, 2)
    lab = np.arange(nv)
    while True:
        m = np.minimum(lab[ev[:, 0]], lab[ev[:, 1]])
        new = lab.copy(); np.minimum.at(new, ev[:, 0], m); np.minimum.at(new, ev[:, 1], m)
        new = new[new]
        if np.array_equal(new, lab):
            return lab
        lab = new


def _thin(me, keep, grow, seed):
    """keep a fraction of the loose parts (leaves, blades, flower heads), each grown about its own centre."""
    lab = _islands(me)
    parts = np.unique(lab)
    rng = np.random.default_rng(seed)
    kept = parts[rng.random(len(parts)) < keep]
    if not len(kept):
        kept = parts[:1]
    km = np.zeros(len(me.vertices), bool); km[np.isin(lab, kept)] = True
    co = np.empty(len(me.vertices) * 3); me.vertices.foreach_get("co", co); co = co.reshape(-1, 3)
    if grow != 1.0:
        sums = np.zeros((len(me.vertices), 3)); np.add.at(sums, lab, co)
        cnt = np.bincount(lab, minlength=len(me.vertices)).astype(float)
        cen = sums[lab] / cnt[lab][:, None]
        co = cen + (co - cen) * grow
        me.vertices.foreach_set("co", co.ravel())
    bm = bmesh.new(); bm.from_mesh(me); bm.verts.ensure_lookup_table()
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not km[v.index]], context="VERTS")
    bm.to_mesh(me); bm.free()


def _decimate(me, target):
    t = sum(len(p.vertices) - 2 for p in me.polygons)
    if t <= target or t == 0:
        return
    tmp = bpy.data.objects.new("_dec", me); bpy.context.scene.collection.objects.link(tmp)
    md = tmp.modifiers.new("d", "DECIMATE"); md.ratio = max(target / t, 0.002); md.use_collapse_triangulate = True
    dg = bpy.context.evaluated_depsgraph_get()
    new = bpy.data.meshes.new_from_object(tmp.evaluated_get(dg), preserve_all_data_layers=True, depsgraph=dg)
    bpy.data.objects.remove(tmp)
    me.clear_geometry()
    bm = bmesh.new(); bm.from_mesh(new); bm.to_mesh(me); bm.free()
    bpy.data.meshes.remove(new)


def _realized(o, keep_pts=1.0, grow=1.0, seed=1):
    """the evaluated mesh of o; a point cloud instancing leaves (the trees) is thinned to keep_pts of its points,
    their scale grown, and realized."""
    sc_ = bpy.context.scene
    gn = next((m for m in o.modifiers if m.type == "NODES" and m.node_group), None)
    if gn:
        me = o.data.copy()
        n = len(me.vertices)
        rng = np.random.default_rng(seed); km = rng.random(n) < keep_pts
        if "scl" in me.attributes:
            s = np.empty(n); me.attributes["scl"].data.foreach_get("value", s); me.attributes["scl"].data.foreach_set("value", s * grow)
        bm = bmesh.new(); bm.from_mesh(me); bm.verts.ensure_lookup_table()
        bmesh.ops.delete(bm, geom=[v for v in bm.verts if not km[v.index]], context="VERTS"); bm.to_mesh(me); bm.free()
        ng = gn.node_group.copy()
        outn = next(nd for nd in ng.nodes if nd.type == "GROUP_OUTPUT")
        lk = next(l for l in ng.links if l.to_node == outn)
        rz = ng.nodes.new("GeometryNodeRealizeInstances")
        src_sock = lk.from_socket; ng.links.remove(lk)
        ng.links.new(src_sock, rz.inputs[0]); ng.links.new(rz.outputs[0], outn.inputs[0])
        tmp = bpy.data.objects.new("_gn", me); sc_.collection.objects.link(tmp)
        m2 = tmp.modifiers.new("gn", "NODES"); m2.node_group = ng
        dg = bpy.context.evaluated_depsgraph_get()
        out = bpy.data.meshes.new_from_object(tmp.evaluated_get(dg), preserve_all_data_layers=True, depsgraph=dg)
        bpy.data.objects.remove(tmp); bpy.data.node_groups.remove(ng); bpy.data.meshes.remove(me)
        return out
    dg = bpy.context.evaluated_depsgraph_get()
    return bpy.data.meshes.new_from_object(o.evaluated_get(dg), preserve_all_data_layers=True, depsgraph=dg)


# per plant: object-name keyword -> (keep fraction of loose parts, grow, triangle target per object) or None to drop
THIN = {
    # the two trees: every leaf as one card (51,591 and 66,099 cards, 103k and 132k triangles); realized leaves
    # were 1.5M and 1.1M triangles at a tenth of the leaves, too heavy for a phone
    "OT01_M": {"Wood": (1, 1, 22000), "Crotch": (1, 1, 14000), "Leaves": ("cards",)},
    "PLANT": {"Wood": (1, 1, 24000), "Crotch": (1, 1, 9000), "Leaves": ("cards",)},
    "EG01_M": {"Body": (1, 1, 2200), "CrownWool": (1, 1, 300), "Areoles": None, "Spines": None},
    "MR01_M": {"Leaves": (0.07, 1.0, 4500), "Inflorescences": (0.06, 1.0, 1100)},
    "NT01_S": {"Leaves": (0.12, 1.0, 2900), "Inflorescences": (0.1, 1.0, 1000)},
    "HP01_M": {"Leaves": (0.15, 1.0, 5500), "Fibres": None, "Inflorescences": (0.1, 1.0, 4000)},
    "BG01_S": {"Leaf": (1, 1, 260), "CrownCore": (1, 1, 200)},
    "PM01": {"Stems": (1, 1, None), "AreoleFelt": None, "Spines": None},
}


def leaf_proxy(asset, cname):
    """one light mesh for a Leaf plant, origin at its foot (a tree: the mean of its trunk bases)."""
    key = (asset, cname)
    if key in _LEAF_PROXY:
        return _LEAF_PROXY[key]
    c = leaf_src(asset, cname)
    sc_ = bpy.context.scene
    sc_.collection.children.link(c); bpy.context.view_layer.update()
    rules = THIN.get(cname) or THIN.get(cname.split("_")[0]) or {}
    mats, parts = [], []
    meshes = [o for o in c.all_objects if o.type == "MESH"]
    wood = [o for o in meshes if any(k in o.name for k in ("Wood", "Crotch"))]
    if wood:
        pts = np.array([tuple(o.matrix_world @ v.co) for o in wood for v in o.data.vertices])
        z0 = pts[:, 2].min(); b = pts[pts[:, 2] < z0 + 0.12]
        org = Vector((b[:, 0].mean(), b[:, 1].mean(), z0))
    else:
        bb = [o.matrix_world @ Vector(q) for o in meshes for q in o.bound_box]
        org = Vector(((min(p.x for p in bb) + max(p.x for p in bb)) / 2, (min(p.y for p in bb) + max(p.y for p in bb)) / 2,
                      min(p.z for p in bb)))
    for i, o in enumerate(meshes):
        rule = next((r for k, r in rules.items() if k in o.name), (1, 1, None))
        if rule is None:
            continue
        if rule[0] == "cards":
            me = leaf_cards(o, seed=7 + i); tgt = None
        elif rule[0] == "pts":
            me = _realized(o, rule[1], rule[2], seed=7 + i); tgt = rule[3]
        else:
            keep, grow, tgt = rule
            me = _realized(o)
            if keep < 1:
                _thin(me, keep, grow, 11 + i)
        me.transform(Matrix.Translation(-org) @ o.matrix_world)
        if tgt is None and cname.startswith("PM01"):              # fence post stems: 1/40, at least 400
            t = sum(len(p.vertices) - 2 for p in me.polygons); tgt = max(400, t // 40)
        if tgt:
            _decimate(me, tgt)
        idx = []
        for m in me.materials:
            if m not in mats:
                mats.append(m)
            idx.append(mats.index(m) if m else 0)
        mi = np.empty(len(me.polygons), np.int64); me.polygons.foreach_get("material_index", mi)
        if len(idx):
            mi = np.array(idx)[np.clip(mi, 0, len(idx) - 1)]
        me.polygons.foreach_set("material_index", mi)
        parts.append(me)
    bm = bmesh.new()
    for me in parts:
        bm.from_mesh(me)
        bpy.data.meshes.remove(me)
    out = bpy.data.meshes.new("Leaf %s" % cname)
    bm.to_mesh(out); bm.free()
    for m in mats:
        out.materials.append(m)
    sc_.collection.children.unlink(c)
    _LEAF_PROXY[key] = out
    print("leaf proxy", cname, "tris", sum(len(p.vertices) - 2 for p in out.polygons))
    return out


_rp = random.Random(5)


def put(asset, cname, x, y, z=-0.1, rot=None, s=1.0):
    me = leaf_proxy(asset, cname)
    o = bpy.data.objects.new("Plant %s" % cname, me)
    C_PAT.objects.link(o)
    o.location = (x, y, z); o.rotation_euler = (0, 0, _rp.uniform(0, 2 * math.pi) if rot is None else rot)
    o.scale = (s, s, s)
    o["landscape"] = 1; o["vertex_lit"] = 1
    return o


# ------------------------------------------------------------------ the layout
TW, BH, PL, CAP = 1.5, 0.61, 0.0127, 0.05                # tree box: 4'-11" square, 24" high, 1/2" plate, 2" cap
SOIL = ZP + BH - 0.04                                    # gravel 1-1/2" below the rim
TX = PX0 + 1.15                                          # the boxes toward the band, 3'-9" of brick behind them
TREES = ((TX, -WALL + 1.18), (TX, D + WALL - 1.18))     # the same distance in from each side wall

# the plinth, between the box line and the porch, on the axis
PL_L, PL_W = 16 * FT, 10 * FT
PLX = (TX + TW / 2 + (XO - 0.05)) / 2
QX0, QX1, QY0, QY1 = PLX - PL_L / 2, PLX + PL_L / 2, CY - PL_W / 2, CY + PL_W / 2
P, S, J = MB(), MB(), MB()
S.box(QX0 - 0.01, QX1 + 0.01, QY0 - 0.01, QY1 + 0.01, -0.1, ZP + 0.0005)
P.box(QX0, QX1, QY0, QY1, -0.1, ZP + 0.002)
for jx in (PLX - PL_L / 6, PLX + PL_L / 6):              # two saw cuts: three slabs
    J.box(jx - 0.003, jx + 0.003, QY0, QY1, ZP + 0.0005, ZP + 0.0025)
L_ = MB()
for sx, sy in ((QX0 + 0.25, QY0 + 0.25), (QX0 + 0.25, QY1 - 0.25), (QX1 - 0.25, QY0 + 0.25), (QX1 - 0.25, QY1 - 0.25)):
    S.cyl((sx, sy, ZP + 0.0015), 0.06, 0.003, seg=24)    # in-grade uplights at the corners
    L_.cyl((sx, sy, ZP + 0.003), 0.045, 0.002, seg=24)
obj(P, "Plinth", MAT["plinth"]); obj(S, "Plinth edge", MAT["blk_steel"]); obj(J, "Plinth joints", MAT["blk_steel"])
obj(L_, "Plinth lights", MAT["lamp"])

# the lounge, south of the axis: a linear fire between two facing 90" sofas, two lounge chairs closing the west end
LC = (32.5 * IN, 33.25 * IN)
SOFA = (90 * IN, 33.25 * IN)
FL, FW, FH = 72 * IN, 20 * IN, 15 * IN
FX, FY = TX + 4.4, TREES[0][1] - 0.65
GAPF = 0.65                                              # fire edge to the sofa fronts
anguilla("Patio sofa south", FX, FY - FW / 2 - GAPF - SOFA[1] / 2, *SOFA, "n", 3)
anguilla("Patio sofa north", FX, FY + FW / 2 + GAPF + SOFA[1] / 2, *SOFA, "s", 3)
for k_, dy in enumerate((-0.45, 0.45)):
    anguilla("Patio lounge chair %d" % (k_ + 1), FX - FL / 2 - 0.62 - LC[1] / 2, FY + dy, *LC, "e", 1)
linear_fire(FX, FY, FL, FW, FH)

# dining, north of the axis, under the palo verde: Batten 86" with eight chairs, its length along the axis
DX, DY = TX + 4.2, TREES[1][1] + 0.32
tl, tw_ = batten_table(DX, DY)
CT, CC = MB(), MB()
for k in (-1, 0, 1):
    dining_chair(CT, CC, DX + k * 0.68, DY - tw_ / 2 - 0.26, "n")
    dining_chair(CT, CC, DX + k * 0.68, DY + tw_ / 2 + 0.26, "s")
dining_chair(CT, CC, DX - tl / 2 - 0.3, DY, "e")
dining_chair(CT, CC, DX + tl / 2 + 0.3, DY, "w")
obj(CT, "Patio dining chairs", MAT["teak"]); obj(CC, "Patio dining cushions", MAT["cushion"], smooth=True, weld=True)

# tree boxes: a soldier course of brick round each, and the black steel box standing in the brick
B, RX, RY, G, U = MB(), MB(), MB(), MB(), MB()
for wx, wy in TREES:
    h = TW / 2
    for x0, x1, y0, y1 in ((wx - h, wx + h, wy - h, wy - h + PL), (wx - h, wx + h, wy + h - PL, wy + h),
                           (wx - h, wx - h + PL, wy - h, wy + h), (wx + h - PL, wx + h, wy - h, wy + h)):
        B.box(x0, x1, y0, y1, -0.1, ZP + BH - PL)
    for x0, x1, y0, y1 in ((wx - h - 0.004, wx + h + 0.004, wy - h - 0.004, wy - h + CAP), (wx - h - 0.004, wx + h + 0.004, wy + h - CAP, wy + h + 0.004),
                           (wx - h - 0.004, wx - h + CAP, wy - h + CAP, wy + h - CAP), (wx + h - CAP, wx + h + 0.004, wy - h + CAP, wy + h - CAP)):
        B.box(x0, x1, y0, y1, ZP + BH - PL, ZP + BH)
    G.box(wx - h + PL, wx + h - PL, wy - h + PL, wy + h - PL, -0.1, SOIL)
    RX.box(wx - h - PV, wx + h + PV, wy - h - PV, wy - h, -0.1, ZP + 0.0015)     # soldier course: runs along x
    RX.box(wx - h - PV, wx + h + PV, wy + h, wy + h + PV, -0.1, ZP + 0.0015)
    RY.box(wx - h - PV, wx - h, wy - h, wy + h, -0.1, ZP + 0.0015)               # and along y
    RY.box(wx + h, wx + h + PV, wy - h, wy + h, -0.1, ZP + 0.0015)
    for dx, dy in ((0.3, -0.3), (0.3, 0.3)):            # two uplights on the patio side, aimed up the trunk
        x, y = wx + dx, wy + dy
        B.box(x - 0.035, x + 0.035, y - 0.035, y + 0.035, SOIL, SOIL + 0.1)
        U.box(x - 0.028, x + 0.028, y - 0.028, y + 0.028, SOIL + 0.1, SOIL + 0.104)
obj(B, "Tree boxes", MAT["blk_steel"]); obj(G, "Tree box gravel", MAT["gravel"])
plan_uvs(obj(RX, "Tree box soldier course", MAT["paver_edge"]), lambda x, y: (x / HB_STILE[0], y / PV))
plan_uvs(obj(RY, "Tree box soldier course y", MAT["paver_edge"]), lambda x, y: (y / HB_STILE[0], x / PV))
obj(U, "Tree uplight lenses", MAT["lamp"])
for wx, wy in TREES:
    for dx, dy in ((-0.45, -0.45), (0.45, -0.45), (-0.45, 0.45), (0.45, 0.45)):       # Blue Glow agaves at the corners
        put("Agave_BlueGlow_01", "BG01_S", wx + dx, wy + dy, z=SOIL)
    for dx, dy in ((0, -0.5), (0, 0.5), (-0.5, 0), (0.5, 0)):                          # thread grass on the sides
        put("Nassella_Tenuissima_01", "NT01_S", wx + dx, wy + dy, z=SOIL)
# the trees are heavy enough to need a web file each (Cloudflare Pages takes files up to 25 MiB)
put("Olneya_Tesota_01", "OT01_M", *TREES[0], z=SOIL, rot=math.radians(225))["web_part"] = "tree-ironwood"   # low limbs out over the band, clear of the seats
put("Parkinsonia_PaloVerde_03", "PLANT", *TREES[1], z=SOIL, rot=0.6)["web_part"] = "tree-paloverde"

# the axis walk on through the band: concrete stepping stones between low bollards
ST, BL, BLL = MB(), MB(), MB()
for k in range(5):
    ST.box(PX0 - 0.95 - k * 1.1, PX0 - 0.15 - k * 1.1, AX0 + 0.15, AX1 - 0.15, -0.1, -0.05)
    xk = PX0 - 0.55 - k * 1.1
    for yk in (AX0 - 0.12, AX1 + 0.12):                  # 2-1/2" square bollards, 18" high, a warm slot under the cap
        BL.box(xk - 0.032, xk + 0.032, yk - 0.032, yk + 0.032, -0.1, 0.38)
        BL.box(xk - 0.032, xk + 0.032, yk - 0.032, yk + 0.032, 0.43, 0.45)
        BLL.box(xk - 0.026, xk + 0.026, yk - 0.026, yk + 0.026, 0.38, 0.43)
obj(ST, "Axis stepping stones", MAT["apron"]); obj(BL, "Path bollards", MAT["blk_steel"]); obj(BLL, "Path bollard lamps", MAT["lamp"])

# the planting band: rows parallel to the brick
ROWS = [(0.42, 0.6, "barrel"), (1.12, 1.1, "deer"), (1.94, 1.1, "deer"), (2.65, 0.4, "post")]
POSTS = ["PM01_P2", "PM01_M2", "PM01_P1", "PM01_M", "PM01_S3", "PM01_P2", "PM01_M2", "PM01_S"]
GAP = (XO - 2.95 - 0.2, XO - 1.25 + 0.2)                 # the garden stepping stones leave the south edge here


def band_plant(kind, x, y, i):
    if kind == "barrel":
        put("Echinocactus_Grusonii_01", "EG01_M", x, y)
    elif kind == "deer":
        put("Muhlenbergia_Rigens_01", "MR01_M", x, y)
    else:
        put("Pachycereus_Marginatus_01", POSTS[i % len(POSTS)], x, y)


def band_line(kind, sp, p0, p1, skip_first=False):
    d = p1 - p0; L = d.length; n = int(L / sp + 1e-6)
    for i in range(1 if skip_first else 0, n + 1):
        q = p0 + d * (i * sp / L)
        if q.y < PY0 and GAP[0] < q.x < GAP[1]:
            continue
        if q.x < PX0 and AX0 - 0.15 < q.y < AX1 + 0.15:
            continue
        band_plant(kind, q.x, q.y, i)


V2 = lambda x, y: Vector((x, y))
for off, sp, kind in ROWS:          # concentric rings: the west line corner to corner, then south and north
    band_line(kind, sp, V2(PX0 - off, PY0 - off), V2(PX0 - off, PY1 + off))
    band_line(kind, sp, V2(PX0 - off, PY0 - off), V2(GAP[0], PY0 - off), skip_first=True)
    band_line(kind, sp, V2(PX0 - off, PY1 + off), V2(PX1 + 0.3, PY1 + off), skip_first=True)
put("Hesperaloe_Parviflora_01", "HP01_M", GAP[0] - 0.5, PY0 - BAND + 0.7)       # red yucca ends the band each side
put("Hesperaloe_Parviflora_01", "HP01_M", PX1 + 0.2, PY1 + BAND - 0.8)
DG, E = MB(), MB()
DG.box(PX0 - BAND, PX0, PY0 - BAND, PY1 + BAND, -0.1, -0.085)
DG.box(PX0, GAP[0], PY0 - BAND, PY0, -0.1, -0.085)
DG.box(PX0, PX1 + 0.3, PY1, PY1 + BAND, -0.1, -0.085)
E.box(PX0 - BAND - 0.01, PX0 - BAND, PY0 - BAND, PY1 + BAND, -0.1, -0.06)       # steel edge on the outer line
E.box(PX0 - BAND, GAP[0] + 0.2, PY0 - BAND - 0.01, PY0 - BAND, -0.1, -0.06)
E.box(PX0 - BAND, PX1 + 0.3, PY1 + BAND, PY1 + BAND + 0.01, -0.1, -0.06)
obj(DG, "Planting band", MAT["dg"]); obj(E, "Planting band edge", MAT["blk_steel"])

leaf_cleanup()

# ------------------------------------------------------------------ the FJ40 on the plinth
FJ_FIX = (("FJ_BODYPAINT", (0.62, 0.21, 0.012), 0.3, 0.0), ("FJ_ROOFPAINT", (0.82, 0.81, 0.77), 0.32, 0.0),
          ("FRONGRILL", (0.8, 0.79, 0.75), 0.35, 0.0), ("WHEELS", (0.8, 0.79, 0.75), 0.35, 0.0),
          ("M_3XE_TIRES", (0.025, 0.025, 0.025), 0.82, 0.0), ("metal1", None, 0.22, 1.0), ("Metal_Silver", None, 0.22, 1.0),
          ("Color_002", None, 0.22, 1.0), ("Color_000", None, 0.22, 1.0), ("Color_001", None, 0.22, 1.0))


def fj40():
    if ARGS.blocks or not os.path.exists(FJ40_GLTF):
        print("no FJ40 model at", FJ40_GLTF)
        return
    new = import_glb(FJ40_GLTF, C_PAT)
    meshes = [o for o in new if o.type == "MESH"]
    bpy.context.view_layer.update()
    for o in meshes:
        for i, m in enumerate(o.data.materials):
            if not m:
                continue
            if m.name.startswith("Translucent_Glass"):
                o.data.materials[i] = MAT["glass"]; continue
            b = m.node_tree.nodes.get("Principled BSDF")
            if not b:
                continue
            fix = next((f for f in FJ_FIX if m.name.startswith(f[0])), None)
            col, rough, met = (fix[1], fix[2], fix[3]) if fix else (None, 0.6, 0.0)
            if col and not b.inputs["Base Color"].is_linked:
                b.inputs["Base Color"].default_value = (*col, 1)
            b.inputs["Roughness"].default_value = rough
            b.inputs["Metallic"].default_value = met
            if m.name.startswith(("FJ_BODYPAINT", "FJ_ROOFPAINT")):
                b.inputs["Coat Weight"].default_value = 1.0; b.inputs["Coat Roughness"].default_value = 0.04
    bb = [o.matrix_world @ Vector(q) for o in meshes for q in o.bound_box]
    ctr = Vector(((min(p.x for p in bb) + max(p.x for p in bb)) / 2, (min(p.y for p in bb) + max(p.y for p in bb)) / 2,
                  min(p.z for p in bb)))
    grill = next(o for o in meshes if any(m and m.name.startswith("FRONGRILL") for m in o.data.materials))
    g = grill.matrix_world @ (sum((Vector(q) for q in grill.bound_box), Vector()) / 8) - ctr
    M_ = (Matrix.Translation((PLX, CY, ZP + 0.002)) @ Matrix.Rotation(-math.atan2(g.y, g.x), 4, "Z") @
          Matrix.Diagonal((IN, IN, IN, 1.0)) @ Matrix.Translation(-ctr))          # inches; nose to the glass (+x)
    done = set()
    for o in meshes:
        mw = o.matrix_world.copy()
        o.parent = None
        if o.data.users > 1 or o.data in done:
            o.data = o.data.copy()
        o.data.transform(M_ @ mw); done.add(o.data)
        o.matrix_world = Matrix.Identity(4)
        o.name = "FJ40 " + o.name
        o["landscape"] = 1; o["vertex_lit"] = 1
    for o in new:
        if o.type != "MESH":
            bpy.data.objects.remove(o, do_unlink=True)


fj40()
