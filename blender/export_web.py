"""Bakes the A-frame study (exports/aframe/aframe-study.blend) for the web viewer and writes public/aframe/.

    blender -b exports/aframe/aframe-study.blend --python blender/export_web.py -- [--samples 4096] [--atlas 4096]

What it does, in order:
  1. Cameras to JSON; section labels, cutters and hidden objects out; every mesh made single-user, its
     modifiers applied and its vertices put in world space (so UVs and bakes are in metres).
  2. The heavy linear planter and the 1:18 shelf model are decimated.
  3. Materials the web cannot run (Blender procedural shader trees) have their colour baked: per object to a
     texture on UV 0 for ordinary meshes, per vertex (_alb) for dense ones. The Megascans scans get their
     colour lift applied to the pixels and their opacity packed into alpha.
  4. Lighting: Cycles bakes the diffuse light (direct + indirect, no colour) from the sun, the sky and the
     interior lights, with the scene's real materials. Ordinary meshes get lightmap atlases on UV 1 (4 x
     atlas px), dense ones (plants, cacti, cars) light per vertex (_irr). The atlases are written as sRGB
     WebP of light / scale, the scale in scene.json.
  5. Every material becomes a plain glTF one (colour, roughness, metal, emission, alpha); the GLB is
     Draco-compressed with WebP textures, with the lightmap index and flags on each node's extras.

Moving parts (the study tags them with a "move" key and stores how they move on the scene as "web_rig"):
door leaves, lift carriages, ramps and cables share one lightmap atlas ("m") but stay separate meshes;
each car and each of its wheels is lit per vertex as its own mesh. The cars are hidden while the atlases
bake, so no car shadow is left on the floor when a car drives out (the viewer draws a soft one under
each car instead). The door rams are left out: the viewer draws them to follow the leaf.
"""
import bpy, bmesh, json, math, os, sys, time
import numpy as np
from mathutils import Matrix, Vector

T0 = time.time()
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def arg(name, default, cast=str):
    a = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    return cast(a[a.index(name) + 1]) if name in a else default


SAMPLES = arg("--samples", 4096, int)        # lighting bake samples per texel / vertex
ATLAS = arg("--atlas", 4096, int)            # lightmap atlas size
ALB_D = arg("--alb", 220.0, float)           # albedo texels per metre
ALB_MAX = arg("--albmax", 2048, int)
OUT = arg("--out", os.path.join(ROOT, "public", "aframe"))
NAME = arg("--name", "aframe")
os.makedirs(OUT, exist_ok=True)


def log(*a):
    print("[web %5.0fs]" % (time.time() - T0), *a, flush=True)


SC = bpy.context.scene
VL = bpy.context.view_layer

# ------------------------------------------------------------------ cycles on the GPU
pr = bpy.context.preferences.addons["cycles"].preferences
for dt in ("OPTIX", "CUDA"):
    try:
        pr.compute_device_type = dt
        pr.get_devices()
        if any(d.type == dt for d in pr.devices):
            break
    except Exception:
        pass
for d in pr.devices:
    d.use = d.type == pr.compute_device_type
SC.render.engine = "CYCLES"
SC.cycles.device = "GPU"
SC.cycles.use_denoising = False
SC.cycles.max_bounces = 8
SC.cycles.diffuse_bounces = 5
SC.cycles.glossy_bounces = 3
SC.cycles.transparent_max_bounces = 16
SC.cycles.sample_clamp_indirect = 6.0
log("device", pr.compute_device_type, [d.name for d in pr.devices if d.use])

# ------------------------------------------------------------------ 1. cameras, clean-up, world-space meshes
Y_UP = Matrix(((1, 0, 0, 0), (0, 0, 1, 0), (0, -1, 0, 0), (0, 0, 0, 1)))   # Blender z-up -> glTF y-up


def yup(v):
    return [round(v.x, 4), round(v.z, 4), round(-v.y, 4)]


cams = []
for o in sorted((o for o in bpy.data.objects if o.type == "CAMERA"), key=lambda o: o.name):
    mw = o.matrix_world
    fwd = (mw.to_3x3() @ Vector((0, 0, -1))).normalized()
    cd = o.data
    hfov = 2 * math.atan(cd.sensor_width / 2 / cd.lens) if cd.type == "PERSP" else None
    cams.append(dict(name=o.name.replace("Cam ", "", 1), pos=yup(mw.translation), target=yup(mw.translation + fwd * 6),
                     hfov=round(math.degrees(hfov), 2) if hfov else None, ortho=cd.ortho_scale if cd.type == "ORTHO" else None))
RIG = json.loads(SC.get("web_rig", "{}") or "{}")
sun = bpy.data.objects.get("Sun")
sun_dir = yup((sun.matrix_world.to_3x3() @ Vector((0, 0, 1))).normalized()) if sun else [0.5, 0.6, 0.5]

dg = bpy.context.evaluated_depsgraph_get()
drop = set()
for c in ("Section labels", "Cutters", "Cameras"):
    col = bpy.data.collections.get(c)
    if col:
        drop |= {o for o in col.all_objects if o.type != "LIGHT"}
drop |= {o for o in bpy.data.objects if o.hide_render or o.type in ("CAMERA",)}
drop |= {o for o in bpy.data.objects if "ram" in o}          # door rams: drawn live by the viewer
for o in list(bpy.data.objects):
    if o in drop:
        continue
    if o.type in ("CURVE", "SURFACE", "META", "FONT"):        # bake to plain meshes
        me = bpy.data.meshes.new_from_object(o.evaluated_get(dg))
        n = bpy.data.objects.new(o.name + " mesh", me)
        n.matrix_world = o.matrix_world
        for c in o.users_collection:
            c.objects.link(n)
        drop.add(o)

import re
for o in bpy.data.objects:                                # the five cars, for their own GLB, each its own mesh
    p_, cid, wheel = o, None, None
    while p_:
        m_ = re.match(r"Wheel_(FL|FR|RL|RR)", p_.name)
        if m_ and not wheel:
            wheel = m_.group(1)
        if p_.name.startswith("Car "):
            cid = p_.get("car_id") or p_.name[4:]
        p_ = p_.parent
    if cid:
        o["car"] = 1
        o["move"] = "wheel:%s:%s" % (cid, wheel) if wheel else "car:%s" % cid


def wheel_parts_from_bodies():
    """The car scans keep rims (and on some, tyres) in the body, so only a plain tyre turned and the wheels
    looked still. Every loose piece lying wholly inside a wheel's drum, centred on its hub (rim, tyre, disc) or
    small and near it (lug nuts), moves to that wheel; calipers sit off the hub and stay on the body, as do
    glass and lamps."""
    import bmesh
    vols = {}
    for o in bpy.data.objects:
        mv = o.get("move", "")
        if o.type == "MESH" and mv.startswith("wheel:") and o not in drop and len(o.data.vertices):
            ws = np.array([o.matrix_world @ v.co for v in o.data.vertices])
            lo_, hi_ = ws.min(0), ws.max(0)
            cid_ = mv.split(":")[1]
            a = vols.setdefault(cid_, {}).setdefault(mv, [lo_, hi_])
            a[0], a[1] = np.minimum(a[0], lo_), np.maximum(a[1], hi_)
    for o in [o for o in bpy.data.objects if o.type == "MESH" and o.get("move", "").startswith("car:") and o not in drop]:
        cid_ = o["move"][4:]
        if cid_ not in vols:
            continue
        wv = []
        for mv, (lo_, hi_) in vols[cid_].items():
            c = (lo_ + hi_) / 2
            wv.append((mv, lo_[0] - 0.06, hi_[0] + 0.06, c[1], c[2], max(hi_[1] - lo_[1], hi_[2] - lo_[2]) / 2 * 1.04))
        rim = {i for i, s in enumerate(o.material_slots)
               if not (s.material and any(k in s.material.name.lower() for k in ("glass", "lamp")))}
        if not rim:
            continue
        bm = bmesh.new(); bm.from_mesh(o.data); bm.verts.ensure_lookup_table(); bm.faces.ensure_lookup_table()
        M = o.matrix_world
        W = [M @ v.co for v in bm.verts]
        seen, tag = set(), {}
        for f in bm.faces:
            if f.index in seen or f.material_index not in rim:
                continue
            isl, st = [], [f]; seen.add(f.index)
            while st:                                              # the loose piece, through shared vertices
                g = st.pop(); isl.append(g)
                for v in g.verts:
                    for h in v.link_faces:
                        if h.index not in seen and h.material_index in rim:
                            seen.add(h.index); st.append(h)
            vs = {v.index for g in isl for v in g.verts}
            P = np.array([W[i] for i in vs]); lo_, hi_ = P.min(0), P.max(0); ctr = (lo_ + hi_) / 2
            tyre = all(o.material_slots[g.material_index].material.name.split(".")[0] in ("Tyre", "Car wheels") for g in isl)
            for mv, x0, x1, cy, cz, r in wv:
                off = ((ctr[1] - cy) ** 2 + (ctr[2] - cz) ** 2) ** 0.5
                if not (tyre or off < 0.2 * r or (max(hi_ - lo_) < 0.08 and off < 0.6 * r)):
                    continue
                if (lo_[0] >= x0 and hi_[0] <= x1
                        and (((P[:, 1] - cy) ** 2 + (P[:, 2] - cz) ** 2) <= r * r).all()):
                    for g in isl:
                        tag[g.index] = mv
                    break
        bm.free()
        for mv in sorted(set(tag.values())):
            idx = [i for i, m in tag.items() if m == mv]
            sel = [False] * len(o.data.polygons)
            for i in idx:
                sel[i] = True
            vl = bpy.context.view_layer
            for x in vl.objects:
                x.select_set(False)
            o.select_set(True); vl.objects.active = o
            bpy.ops.object.mode_set(mode="EDIT"); bpy.ops.mesh.select_all(action="DESELECT")
            bpy.ops.object.mode_set(mode="OBJECT")
            o.data.polygons.foreach_set("select", sel)
            bpy.ops.object.mode_set(mode="EDIT"); bpy.ops.mesh.separate(type="SELECTED")
            bpy.ops.object.mode_set(mode="OBJECT")
            for n in bpy.context.selected_objects:
                if n is not o:
                    n["move"] = mv; n["car"] = 1; n.name = "Wheel part " + mv
            # face indices shift once a piece leaves: re-read the tags for the rest from scratch
            return True
    return False


for _k in range(40):                                        # one piece of one body per pass, till none is left
    if not wheel_parts_from_bodies():
        break
    log("wheel parts: moved a rim/tyre set from a body")

# meshes to export: modifiers applied, single user, world space, unparented
dg = bpy.context.evaluated_depsgraph_get()
MESHES = []
for o in list(bpy.data.objects):
    if o in drop or o.type != "MESH":
        continue
    me = bpy.data.meshes.new_from_object(o.evaluated_get(dg), preserve_all_data_layers=True, depsgraph=dg)
    mw = o.matrix_world.copy()
    MESHES.append((o, me, mw))
for o, me, mw in MESHES:
    old = o.data
    o.modifiers.clear()
    o.data = me
    for i, s in enumerate(old.materials):                 # slots linked to the object keep their materials
        pass
    me.transform(mw)
    if mw.determinant() < 0:
        me.flip_normals()
    o.parent = None
    o.matrix_world = Matrix.Identity(4)
for o in drop:
    bpy.data.objects.remove(o, do_unlink=True)
for o in [o for o in bpy.data.objects if o.type == "EMPTY"]:
    bpy.data.objects.remove(o, do_unlink=True)
MESHES = [o for o in bpy.data.objects if o.type == "MESH" and len(o.data.polygons)]
for o in [o for o in bpy.data.objects if o.type == "MESH" and not len(o.data.polygons)]:
    bpy.data.objects.remove(o, do_unlink=True)
for o in MESHES:                                          # object-linked slots -> data slots, so copies are per object
    for i, s in enumerate(o.material_slots):
        if s.link == "OBJECT":
            m = s.material
            s.link = "DATA"
            s.material = m
DEFAULT = bpy.data.materials.new("Default grey"); DEFAULT.use_nodes = True
for o in MESHES:                                          # bakes need a material on every face
    if not o.material_slots or not any(s.material for s in o.material_slots):
        o.data.materials.clear(); o.data.materials.append(DEFAULT)
    else:
        for s in o.material_slots:
            if not s.material:
                s.material = DEFAULT
log("meshes", len(MESHES))


def tris(o):
    return sum(len(p.vertices) - 2 for p in o.data.polygons)


def select_only(objs, active=None):
    for o in VL.objects:
        o.select_set(False)
    for o in objs:
        o.select_set(True)
    VL.objects.active = active or (objs[0] if objs else None)


def decimate(o, ratio):
    t0 = tris(o)
    md = o.modifiers.new("dec", "DECIMATE")
    md.ratio = ratio
    md.use_collapse_triangulate = True
    dg_ = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(o.evaluated_get(dg_), preserve_all_data_layers=True, depsgraph=dg_)
    o.modifiers.clear()
    o.data = me
    log("decimate", o.name, t0, "->", tris(o))


# ------------------------------------------------------------------ 2. decimate the heavy meshes
for o in MESHES:
    if o.name.startswith("Model "):                       # 1:18 car on the shelf: a few cm long
        decimate(o, 0.06)
    elif o.name.startswith("Linear planter"):
        decimate(o, 0.18)

# ------------------------------------------------------------------ 3. classify materials and objects
IMG_OK = {"TEX_IMAGE", "NORMAL_MAP", "BSDF_PRINCIPLED", "OUTPUT_MATERIAL"}


def out_node(m):
    for n in m.node_tree.nodes:
        if n.type == "OUTPUT_MATERIAL" and n.is_active_output:
            return n
    return next((n for n in m.node_tree.nodes if n.type == "OUTPUT_MATERIAL"), None)


def upstream(sock, seen=None):
    seen = set() if seen is None else seen
    for l in sock.links:
        n = l.from_node
        if n.name in seen:
            continue
        seen.add(n.name)
        for i in n.inputs:
            upstream(i, seen)
    return seen


def principled(m):
    return next((n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)


def kind(m):
    if not m or not m.use_nodes:
        return "const"
    if m.name.startswith("Megascans") or m.get("cutout"):     # cutout: the Leaf trees' card atlases (leaf_cards.py)
        return "ms"
    nt = m.node_tree
    types = {n.type for n in nt.nodes}
    if m.name == "Glass" or (m.surface_render_method == "BLENDED" and "BSDF_TRANSPARENT" in types):
        return "glass"
    p = principled(m)
    if p is None:
        e = next((n for n in nt.nodes if n.type == "EMISSION"), None)
        if e and e.inputs["Color"].is_linked:
            return "emitproc"
        return "emit" if e else "const"
    col = p.inputs["Base Color"]
    if not col.is_linked:
        return "const"
    up = {nt.nodes[n].type for n in upstream(col)}
    if up <= {"TEX_IMAGE", "UVMAP", "TEX_COORD", "MAPPING"} and "TEX_IMAGE" in up and not ({"TEX_COORD", "MAPPING"} & up):
        return "image"
    return "proc"


MK = {}
for o in MESHES:
    for s in o.material_slots:
        if s.material and s.material.name not in MK:
            MK[s.material.name] = kind(s.material)
log("material kinds", {k: sorted(n for n, v in MK.items() if v == k) for k in set(MK.values())})

def obj_kinds(o):
    return {MK.get(s.material.name, "const") for s in o.material_slots if s.material} or {"const"}


# A scan planted in a pot is one object (plant, pot, gravel). The scan makes it dense, so it would all be lit
# and coloured per vertex, and a pot's gravel (a disc of a few dozen vertices) would come out as radial smears.
# Split the scan from the rest, so the pot and gravel take an atlas and a baked texture of their own.
for o in list(MESHES):
    ks = obj_kinds(o)
    if "ms" in ks and ks - {"ms"} and not o.get("car"):
        select_only([o])
        bpy.ops.object.mode_set(mode="EDIT")
        bpy.ops.mesh.select_all(action="DESELECT")
        for i, s in enumerate(o.material_slots):
            if s.material and MK.get(s.material.name) == "ms":
                o.active_material_index = i
                bpy.ops.object.material_slot_select()
        bpy.ops.mesh.separate(type="SELECTED")
        bpy.ops.object.mode_set(mode="OBJECT")
        parts = list(bpy.context.selected_objects)
        bpy.ops.object.material_slot_remove_unused()
        for p in parts:
            if p not in MESHES:
                MESHES.append(p)
        log("scan split", o.name, "->", [p.name for p in parts])

AREA = {}
for o in MESHES:
    a = np.zeros(len(o.data.polygons))
    o.data.polygons.foreach_get("area", a)
    AREA[o.name] = float(a.sum())


def coll(o):
    return o.users_collection[0].name if o.users_collection else ""


GROUP = {}          # name -> "glass" | "emit" | "vertex" | atlas id (0..n)
def is_atlas(g):
    return isinstance(g, int) or g == "m"


for o in MESHES:
    ks = obj_kinds(o)
    v = len(o.data.vertices)
    if o.get("car"):
        GROUP[o.name] = "vertex"
    elif ks <= {"glass"}:
        GROUP[o.name] = "glass"
    elif ks <= {"emit", "emitproc"} and AREA[o.name] < 2:
        GROUP[o.name] = "emit"
    elif o.get("vertex_lit") or "ms" in ks or v / max(AREA[o.name], 1e-6) > 1500 or (tris(o) > 30000 and AREA[o.name] < 20):
        GROUP[o.name] = "vertex"
    elif o.name == "Ground":
        GROUP[o.name] = "ground"
    elif "move" in o:                               # door leaves, lift carriages, ramps, cables
        GROUP[o.name] = "m"
    elif coll(o) == "Roof":                         # the slatted ceiling gets an atlas of its own
        GROUP[o.name] = 3 if o.name.split(".")[0] in ("Ceiling slats", "Ceiling backing") else 2
    elif coll(o) in ("Shell", "Steel", "Site", "Glazing"):
        GROUP[o.name] = 1
    else:
        GROUP[o.name] = 0
for g in sorted(set(map(str, GROUP.values()))):
    names = [n for n, v in GROUP.items() if str(v) == g]
    log("group", g, len(names), "objects", round(sum(AREA[n] for n in names)), "m2", sum(tris(bpy.data.objects[n]) for n in names), "tris")


# Objects mixing image-textured materials with procedural ones are split, so UV 0 can be the bake UV.
def split_by_material(o):
    select_only([o])
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.mesh.separate(type="MATERIAL")
    bpy.ops.object.mode_set(mode="OBJECT")
    parts = [x for x in bpy.context.selected_objects]
    return parts


for o in list(MESHES):
    g = GROUP[o.name]
    ks = obj_kinds(o)
    if is_atlas(g) and "image" in ks and ks & {"proc", "emitproc"}:
        parts = split_by_material(o)
        for p in parts:
            GROUP[p.name] = g
            a = np.zeros(len(p.data.polygons)); p.data.polygons.foreach_get("area", a); AREA[p.name] = float(a.sum())
            if p not in MESHES:
                MESHES.append(p)
        log("split", o.name, "->", [p.name for p in parts])

# ------------------------------------------------------------------ helpers for bakes
def uv_area(me, layer):
    uv = np.zeros(len(me.loops) * 2)
    layer.data.foreach_get("uv", uv)
    uv = uv.reshape(-1, 2)
    tot = 0.0
    for p in me.polygons:
        idx = list(p.loop_indices)
        a = uv[idx]
        x, y = a[:, 0], a[:, 1]
        tot += 0.5 * abs(np.dot(x, np.roll(y, 1)) - np.dot(y, np.roll(x, 1)))
    return tot


def smart_uv(o, layer_name, margin=0.004, aspect=True):
    me = o.data
    lay = me.uv_layers.get(layer_name) or me.uv_layers.new(name=layer_name)
    me.uv_layers.active = lay
    select_only([o])
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(angle_limit=math.radians(66), island_margin=margin, area_weight=0.0,
                             correct_aspect=aspect, scale_to_bounds=False)
    bpy.ops.object.mode_set(mode="OBJECT")
    return me.uv_layers[layer_name]


def image_node(m, img):
    nt = m.node_tree
    n = nt.nodes.get("__bake") or nt.nodes.new("ShaderNodeTexImage")
    n.name = "__bake"
    n.image = img
    nt.nodes.active = n
    return n


def bake(objs, typ, target, margin=4, pass_filter=None):
    select_only(objs)
    kw = dict(type=typ, target=target, margin=margin, use_clear=True)
    if pass_filter:
        kw["pass_filter"] = pass_filter
    SC.render.bake.margin_type = "EXTEND"
    t = time.time()
    bpy.ops.object.bake(**kw)
    log("bake", typ, target, len(objs), "objects %.1fs" % (time.time() - t))


# --- the emission trick: each procedural material temporarily outputs its colour as emission
def colour_socket(nt, sock):
    """An output socket carrying the base colour of the shader at sock (an output socket), or a constant."""
    n = sock.node
    if n.type == "BSDF_PRINCIPLED":
        i = n.inputs["Base Color"]
    elif n.type in ("EMISSION", "BSDF_TRANSLUCENT", "BSDF_DIFFUSE"):
        i = n.inputs["Color"]
    elif n.type == "MIX_SHADER":
        a = n.inputs[1].links[0].from_socket if n.inputs[1].is_linked else None
        b = n.inputs[2].links[0].from_socket if n.inputs[2].is_linked else None
        weak = ("BSDF_TRANSLUCENT", "BSDF_TRANSPARENT")
        if a is None or a.node.type in weak:
            return colour_socket(nt, b) if b else (0.5, 0.5, 0.5, 1)
        if b is None or b.node.type in weak:
            return colour_socket(nt, a)
        ca, cb = colour_socket(nt, a), colour_socket(nt, b)
        mx = nt.nodes.new("ShaderNodeMix"); mx.data_type = "RGBA"; mx.name = "__bakemix"
        if n.inputs[0].is_linked:
            nt.links.new(n.inputs[0].links[0].from_socket, mx.inputs[0])
        else:
            mx.inputs[0].default_value = n.inputs[0].default_value
        for c, k in ((ca, 6), (cb, 7)):
            if isinstance(c, tuple):
                mx.inputs[k].default_value = c
            else:
                nt.links.new(c, mx.inputs[k])
        return mx.outputs[2]
    elif n.type == "ADD_SHADER":
        for k in (0, 1):
            if n.inputs[k].is_linked:
                return colour_socket(nt, n.inputs[k].links[0].from_socket)
        return (0, 0, 0, 1)
    else:
        return (0.5, 0.5, 0.5, 1)
    return i.links[0].from_socket if i.is_linked else tuple(i.default_value)


SAVED = {}


def emit_trick(m):
    nt = m.node_tree
    out = out_node(m)
    if not out.inputs[0].is_linked:
        return
    SAVED[m.name] = out.inputs[0].links[0].from_socket
    src = colour_socket(nt, SAVED[m.name])
    em = nt.nodes.new("ShaderNodeEmission"); em.name = "__bakeemit"
    em.inputs["Strength"].default_value = 1.0
    if isinstance(src, tuple):
        em.inputs["Color"].default_value = src
    else:
        nt.links.new(src, em.inputs["Color"])
    nt.links.new(em.outputs[0], out.inputs[0])


def emit_restore(m):
    nt = m.node_tree
    if m.name in SAVED:
        nt.links.new(SAVED.pop(m.name), out_node(m).inputs[0])
    for n in [n for n in nt.nodes if n.name.startswith("__bakeemit") or n.name.startswith("__bakemix")]:
        nt.nodes.remove(n)


def pixels(img):
    a = np.empty(img.size[0] * img.size[1] * 4, np.float32)
    img.pixels.foreach_get(a)
    return a.reshape(img.size[1], img.size[0], 4)


def lin2srgb(x):
    x = np.clip(x, 0, 1)
    return np.where(x <= 0.0031308, 12.92 * x, 1.055 * np.power(x, 1 / 2.4) - 0.055)


def srgb2lin(x):
    return np.where(x <= 0.04045, x / 12.92, np.power((x + 0.055) / 1.055, 2.4))


def byte_image(name, arr, alpha=False):
    """A packed 8-bit sRGB image from an h x w x 4 array of encoded (0..1) values."""
    h, w = arr.shape[:2]
    img = bpy.data.images.new(name, w, h, alpha=alpha)
    img.colorspace_settings.name = "sRGB"
    img.pixels.foreach_set(np.ascontiguousarray(arr, np.float32).ravel())
    img.pack()
    return img


# ------------------------------------------------------------------ 3a. albedo of procedural materials
# All objects hidden from render except the one being baked: an emission bake needs no scene.
for o in bpy.data.objects:
    o["__hr"] = o.hide_render
VIS = lambda objs: [setattr(o, "hide_render", o not in objs) for o in bpy.data.objects if o.type == "MESH"]

PROC = {"proc", "emitproc"}
ALB_IMG = {}            # object name -> image
PERMAT = {}             # (object name, original material name) -> per-object copy
SC.cycles.samples = 16
atlas_proc = [o for o in MESHES if is_atlas(GROUP[o.name]) and obj_kinds(o) & PROC]
for o in atlas_proc:
    me = o.data
    keep = [l.name for l in me.uv_layers]
    for n in keep:
        me.uv_layers.remove(me.uv_layers[n])
    lay = smart_uv(o, "UVMap", margin=0.006)
    me.uv_layers.active = lay
    lay.active_render = True
    a = sum(p.area for p in me.polygons if o.material_slots[p.material_index].material and MK.get(o.material_slots[p.material_index].material.name) in PROC)
    ua = max(uv_area(me, lay), 1e-6)
    side = int(min(ALB_MAX, max(64, math.sqrt(a / ua) * ALB_D)))
    side = max(64, 1 << int(round(math.log2(side))))
    img = bpy.data.images.new("alb " + o.name, side, side, alpha=False, float_buffer=False)
    ALB_IMG[o.name] = img
    for s in o.material_slots:
        m = s.material
        if m and MK.get(m.name) in PROC:
            c = m.copy(); c.name = "%s | %s" % (m.name, o.name)
            PERMAT[(o.name, m.name)] = c
            MK[c.name] = MK[m.name]
            s.material = c
    for s in o.material_slots:
        if s.material:
            image_node(s.material, img)
            if MK.get(s.material.name) in PROC:
                emit_trick(s.material)
    VIS([o])
    bake([o], "EMIT", "IMAGE_TEXTURES", margin=6)
    for s in o.material_slots:
        if s.material:
            emit_restore(s.material)
    log("albedo", o.name, side)

# dense objects: albedo per vertex
vert_proc = [o for o in MESHES if GROUP[o.name] == "vertex" and obj_kinds(o) & PROC]
for o in vert_proc:
    a = o.data.color_attributes.new("_alb", "FLOAT_COLOR", "POINT")
    o.data.color_attributes.active_color = a
    o.data.color_attributes.render_color_index = o.data.color_attributes.find("_alb")
done = set()
for o in vert_proc:
    for s in o.material_slots:
        if s.material and MK.get(s.material.name) in PROC and s.material.name not in done:
            emit_trick(s.material); done.add(s.material.name)
if vert_proc:
    VIS(vert_proc)
    # vertex bakes need an image node nowhere; materials of these objects with an active image node are ignored
    bake(vert_proc, "EMIT", "VERTEX_COLORS")
for n in done:
    emit_restore(bpy.data.materials[n])
for o in bpy.data.objects:
    o.hide_render = bool(o.get("__hr", False))

# ------------------------------------------------------------------ 3b. Megascans: lift baked into pixels
MS_IMG = {}
for name in [n for n, k in MK.items() if k == "ms"]:
    m = bpy.data.materials[name]
    nt = m.node_tree
    texs = [n for n in nt.nodes if n.type == "TEX_IMAGE" and n.image]
    if m.get("cutout"):                             # already flat colour and alpha: taken as it is
        img = texs[0].image
        MS_IMG[name] = (byte_image("ms " + name, pixels(img), alpha=True), None)
        log("cutout", name, tuple(img.size))
        continue
    def find(tag):
        return next((n.image for n in texs if tag in os.path.basename(n.image.filepath)), None)
    bc, op, nm = find("BaseColor"), find("Opacity"), find("Normal")
    g = next((n.inputs[1].default_value for n in nt.nodes if n.type == "MATH" and n.operation == "POWER"), 0.5)
    hue = next((n.inputs[1].default_value for n in nt.nodes if n.type == "MATH" and n.operation == "ADD"), 0.0)
    if not bc:
        continue
    for im in (bc, op, nm):
        if im and max(im.size) > 1024:
            im.scale(1024, 1024)
    px = pixels(bc)
    lin = srgb2lin(px[..., :3])
    mx, mn = lin.max(-1), lin.min(-1)
    d = mx - mn
    hsv_v = mx
    hsv_s = np.where(mx > 0, d / np.maximum(mx, 1e-8), 0)
    r, gg, b = lin[..., 0], lin[..., 1], lin[..., 2]
    dd = np.maximum(d, 1e-8)
    h = np.where(mx == r, ((gg - b) / dd) % 6, np.where(mx == gg, (b - r) / dd + 2, (r - gg) / dd + 4)) / 6
    h = np.where(d > 0, h, 0)
    h = (h + hue) % 1.0
    s_ = hsv_s * 0.85
    v_ = np.power(hsv_v, g)
    i = np.floor(h * 6).astype(int) % 6
    f = h * 6 - np.floor(h * 6)
    p_, q_, t_ = v_ * (1 - s_), v_ * (1 - f * s_), v_ * (1 - (1 - f) * s_)
    out = np.stack([np.choose(i, [v_, q_, p_, p_, t_, v_]), np.choose(i, [t_, v_, v_, q_, p_, p_]),
                    np.choose(i, [p_, p_, t_, v_, v_, q_])], -1)
    rgba = np.concatenate([lin2srgb(out), np.ones_like(out[..., :1])], -1)
    if op:
        o_ = pixels(op)
        if o_.shape[:2] != rgba.shape[:2]:
            op.scale(rgba.shape[1], rgba.shape[0]); o_ = pixels(op)
        rgba[..., 3] = o_[..., 0]
    MS_IMG[name] = (byte_image("ms " + name, rgba, alpha=True), nm)
    log("megascans", name, rgba.shape[:2], "lift", g, "hue", hue)

# The Leaf trees' cards (cutout) are lit per vertex, and a card's vertices are its corners, out in the clear part of
# its picture. For the light bakes each card is solid where the bake itself samples it (a camera ray, in a bake) and
# keeps its leaf's cut-out for every ray that crosses it (so the shade under a tree stays leafy); its colour is plain,
# since a diffuse bake without colour came out black with the atlas as the colour. plain() remakes these materials
# from MS_IMG for the web after the bakes.
for name in [n for n, k in MK.items() if k == "ms"]:
    m = bpy.data.materials[name]
    if not m.get("cutout"):
        continue
    nt = m.node_tree
    p = principled(m)
    t = next(n for n in nt.nodes if n.type == "TEX_IMAGE")
    for l in list(p.inputs["Base Color"].links):
        nt.links.remove(l)
    p.inputs["Base Color"].default_value = (0.3, 0.33, 0.25, 1)
    lp = nt.nodes.new("ShaderNodeLightPath")
    mx = nt.nodes.new("ShaderNodeMath"); mx.operation = "MAXIMUM"
    nt.links.new(t.outputs["Alpha"], mx.inputs[0]); nt.links.new(lp.outputs["Is Camera Ray"], mx.inputs[1])
    nt.links.new(mx.outputs[0], p.inputs["Alpha"])
    log("cutout bake material", name)

# ------------------------------------------------------------------ 4. lightmap UVs and atlases
WEIGHT = {"Roof": 0.45, "Ceiling backing": 0.3, "Apron": 0.45, "Apron border": 0.45, "Patio": 0.45,
          "Patio border": 0.45, "Garden path": 0.5}


def weight(o):
    base = o.name.split(".")[0]
    if base in WEIGHT:
        return WEIGHT[base]
    if coll(o) == "Site":
        return 0.22
    return 1.0


ATL = {}
for o in MESHES:
    g = GROUP[o.name]
    if not is_atlas(g):
        continue
    me = o.data
    if not len(me.uv_layers):                      # UV 0 placeholder for meshes with no texture
        me.uv_layers.new(name="UVMap")
    while len(me.uv_layers) > 1:
        me.uv_layers.remove(me.uv_layers[1])
    me.uv_layers[0].active_render = True
    lay = smart_uv(o, "LightUV", margin=0.01, aspect=False)   # the atlas is square, whatever the colour image's shape
    ua = max(uv_area(me, lay), 1e-9)
    k = math.sqrt(AREA[o.name] / ua) * weight(o)
    uv = np.zeros(len(me.loops) * 2); lay.data.foreach_get("uv", uv); lay.data.foreach_set("uv", uv * k)
    ATL.setdefault(g, []).append(o)
for g, objs in ATL.items():                       # all islands of an atlas in about one unit before packing
    tot = math.sqrt(sum(AREA[o.name] * weight(o) ** 2 for o in objs)) * 1.5
    for o in objs:
        lay = o.data.uv_layers["LightUV"]
        uv = np.zeros(len(o.data.loops) * 2); lay.data.foreach_get("uv", uv); lay.data.foreach_set("uv", uv / tot)
log("light UVs done")

SC.tool_settings.use_uv_select_sync = True       # UV operators act on the mesh selection (no UV editor here)
MKEYS = sorted({o["move"] for o in ATL.get("m", [])})
for o in ATL.get("m", []):                       # which moving part each face is, to split them after the bake
    a_ = o.data.attributes.new("_mk", "INT", "FACE")
    a_.data.foreach_set("value", [MKEYS.index(o["move"])] * len(o.data.polygons))
for g, objs in sorted(ATL.items(), key=lambda kv: str(kv[0])):
    # one mesh per atlas: a bake pays about a second per object, and the web draws it in fewer calls
    for o in objs:
        o.data.uv_layers[0].name = "UVMap"
    select_only(objs)
    for o in objs:
        MESHES.remove(o)
    bpy.ops.object.join()
    j = VL.objects.active
    MESHES.append(j)
    j.name = "Atlas %s" % g
    GROUP[j.name] = g
    ATL[g] = [j]
    j.data.uv_layers.active = j.data.uv_layers["LightUV"]
    select_only([j])
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.pack_islands(udim_source="CLOSEST_UDIM", rotate=True, margin_method="FRACTION", margin=3.0 / ATLAS * 2,
                            shape_method="CONCAVE")
    bpy.ops.object.mode_set(mode="OBJECT")
    lay = j.data.uv_layers["LightUV"]
    uv = np.zeros(len(j.data.loops) * 2); lay.data.foreach_get("uv", uv); uv = uv.reshape(-1, 2)
    lo, hi = uv.min(0), uv.max(0)
    ext = float((hi - lo).max())
    m_ = 2.0 / ATLAS
    if lo.min() < 0 or hi.max() > 1:                # packed, but over more than one tile: scale it down whole
        uv = (uv - lo) / ext * (1 - 2 * m_) + m_
        lay.data.foreach_set("uv", uv.ravel())
    log("packed atlas", g, len(objs), "objects, uv bounds", lo.round(3), hi.round(3), "->", uv.min(0).round(3), uv.max(0).round(3))

# ground: planar UVs over its own extent
gr = bpy.data.objects.get("Ground")
if gr and GROUP.get("Ground") == "ground":
    me = gr.data
    if not len(me.uv_layers):
        me.uv_layers.new(name="UVMap")
    while len(me.uv_layers) > 1:
        me.uv_layers.remove(me.uv_layers[1])
    lay = me.uv_layers.new(name="LightUV")
    xs = [v.co.x for v in me.vertices]; ys = [v.co.y for v in me.vertices]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    for l in me.loops:
        c = me.vertices[l.vertex_index].co
        lay.data[l.index].uv = ((c.x - x0) / (x1 - x0), (c.y - y0) / (y1 - y0))
    ATL["ground"] = [gr]

# ------------------------------------------------------------------ 5. lighting bakes
SC.cycles.samples = SAMPLES
SC.render.bake.use_selected_to_active = False
LM = {}
lm_scale = {}
for g, objs in ATL.items():
    size = 2048 if g in ("ground", "m") else ATLAS
    img = bpy.data.images.new("lm %s" % g, size, size, alpha=False, float_buffer=True)
    cars = [o for o in bpy.data.objects if o.get("car")]
    for o in cars:                                # no car shadows in the atlases: the cars drive away
        o.hide_render = True
    for o in objs:
        o.data.uv_layers.active = o.data.uv_layers["LightUV"]
        for s in o.material_slots:
            if s.material:
                image_node(s.material, img)
    bake(objs, "DIFFUSE", "IMAGE_TEXTURES", margin=8, pass_filter={"DIRECT", "INDIRECT"})
    for o in cars:
        o.hide_render = False
    px = pixels(img)[..., :3]
    lit = px[px.max(-1) > 1e-5]
    log("lightmap", g, "texels lit %.1f%%" % (100 * len(lit) / (size * size)), "max", float(px.max()))
    scale = float(np.percentile(lit, 99.7)) if len(lit) else 1.0
    scale = max(scale, 1e-3)
    enc = lin2srgb(px / scale)
    arr = np.concatenate([enc, np.ones_like(enc[..., :1])], -1)
    out = bpy.data.images.new("lmout %s" % g, size, size, alpha=False)
    out.colorspace_settings.name = "sRGB"
    out.pixels.foreach_set(np.ascontiguousarray(arr, np.float32).ravel())
    fn = "%s-lm-%s.webp" % (NAME, g)
    out.filepath_raw = os.path.join(OUT, fn)
    out.file_format = "WEBP"
    SC.render.image_settings.quality = 90
    try:
        out.save(filepath=os.path.join(OUT, fn), quality=90)
    except TypeError:
        out.save()
    LM[str(g)] = dict(file=fn, scale=round(scale, 5), size=size)
    log("lightmap", g, "scale", scale, "->", fn)
    for o in objs:
        o["lm"] = str(g)
        for s in o.material_slots:
            if s.material and "__bake" in s.material.node_tree.nodes:
                s.material.node_tree.nodes.remove(s.material.node_tree.nodes["__bake"])

# the moving-parts atlas back into one mesh per part
if "m" in ATL:
    j = ATL["m"][0]
    MESHES.remove(j)
    parts_ = []
    for idx, key in enumerate(MKEYS):
        o2 = j.copy(); o2.data = j.data.copy()
        for c_ in j.users_collection:
            c_.objects.link(o2)
        bm = bmesh.new(); bm.from_mesh(o2.data)
        lay_ = bm.faces.layers.int.get("_mk")
        bmesh.ops.delete(bm, geom=[f for f in bm.faces if f[lay_] != idx], context="FACES")
        bm.to_mesh(o2.data); bm.free()
        o2.data.attributes.remove(o2.data.attributes["_mk"])
        o2.name = "Move " + key
        for k_ in list(o2.keys()):
            del o2[k_]
        o2["move"] = key; o2["lm"] = "m"
        GROUP[o2.name] = "m"
        MESHES.append(o2); parts_.append(o2)
    bpy.data.objects.remove(j, do_unlink=True)
    ATL["m"] = parts_
    log("moving parts", len(parts_), MKEYS)

vobjs = [o for o in MESHES if GROUP[o.name] == "vertex"]
joined = []


def vkey(o):
    if o.get("car"):
        return o["move"]
    if o.get("web_part"):                           # a part heavy enough for a file of its own (the patio trees)
        return o["web_part"]
    return "landscape" if o.get("landscape") else "interior"


by_part = {}
for o in vobjs:
    by_part.setdefault(vkey(o), []).append(o)
for key, objs in sorted(by_part.items()):
    keep_uv = any(s_.material and MK.get(s_.material.name) in ("ms", "image") for o in objs for s_ in o.material_slots)
    for o in objs:                                  # matching layer names, so the join keeps one of each
        if len(o.data.uv_layers):
            o.data.uv_layers[0].name = "UVMap"
            while len(o.data.uv_layers) > 1:
                o.data.uv_layers.remove(o.data.uv_layers[1])
        elif keep_uv:
            o.data.uv_layers.new(name="UVMap")
    select_only(objs)
    for o in objs:
        MESHES.remove(o)
    bpy.ops.object.join()
    j = VL.objects.active
    MESHES.append(j)
    j.name = {"interior": "Interior", "landscape": "Landscape"}.get(key, key)
    if key.startswith(("car:", "wheel:")):
        j["car"] = 1; j["move"] = key
    elif key == "landscape":
        j["landscape"] = 1
    elif key not in ("interior",):
        j["landscape"] = 1; j["web_part"] = key
    GROUP[j.name] = "vertex"
    joined.append(j)
    log("joined", j.name, len(objs), "objects", len(j.data.vertices), "verts")
vobjs = joined
for o in vobjs:
    a = o.data.color_attributes.new("_irr", "FLOAT_COLOR", "POINT")
    o.data.color_attributes.active_color = a
    o.data.color_attributes.render_color_index = o.data.color_attributes.find("_irr")
if vobjs:
    bake(vobjs, "DIFFUSE", "VERTEX_COLORS", pass_filter={"DIRECT", "INDIRECT"})
# colour attributes -> plain float3 attributes, which the glTF exporter writes as _IRR / _ALB
for o in vobjs:
    me = o.data
    for nm in ("_irr", "_alb"):
        ca = me.color_attributes.get(nm)
        if not ca:
            continue
        c = np.zeros(len(me.vertices) * 4, np.float32)
        ca.data.foreach_get("color", c)
        me.color_attributes.remove(ca)
        v = me.attributes.new(nm, "FLOAT_VECTOR", "POINT")
        v.data.foreach_set("vector", c.reshape(-1, 4)[:, :3].ravel())
    o["vlm"] = 1
log("vertex lighting", len(vobjs), "objects", sum(len(o.data.vertices) for o in vobjs), "verts")

# ------------------------------------------------------------------ 6. plain glTF materials
def plain(m, base=None, image=None, alpha_img=False, normal=None, emit=None, emit_img=None, emit_k=1.0, flag=None):
    nt = m.node_tree
    p0 = principled(m)
    rough = p0.inputs["Roughness"].default_value if p0 and not p0.inputs["Roughness"].is_linked else 0.5
    metal = p0.inputs["Metallic"].default_value if p0 and not p0.inputs["Metallic"].is_linked else 0.0
    if p0 and p0.inputs["Metallic"].is_linked:
        metal = 0.0
    if base is None and p0 and not p0.inputs["Base Color"].is_linked:
        base = tuple(p0.inputs["Base Color"].default_value)
    if emit is None and p0 and p0.inputs["Emission Strength"].default_value > 0 and not p0.inputs["Emission Color"].is_linked:
        emit = tuple(p0.inputs["Emission Color"].default_value)[:3]
        emit_k = p0.inputs["Emission Strength"].default_value
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    p = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(p.outputs[0], out.inputs[0])
    p.inputs["Roughness"].default_value = rough
    p.inputs["Metallic"].default_value = metal
    if base:
        p.inputs["Base Color"].default_value = base[:3] + (1,) if len(base) >= 3 else base
    if image:
        t = nt.nodes.new("ShaderNodeTexImage"); t.image = image
        nt.links.new(t.outputs[0], p.inputs["Base Color"])
        if alpha_img:
            rd = nt.nodes.new("ShaderNodeMath"); rd.operation = "ROUND"
            nt.links.new(t.outputs[1], rd.inputs[0]); nt.links.new(rd.outputs[0], p.inputs["Alpha"])
    if normal:
        t = nt.nodes.new("ShaderNodeTexImage"); t.image = normal; normal.colorspace_settings.name = "Non-Color"
        nm = nt.nodes.new("ShaderNodeNormalMap"); nt.links.new(t.outputs[0], nm.inputs["Color"]); nt.links.new(nm.outputs[0], p.inputs["Normal"])
    if emit_img:
        t = nt.nodes.new("ShaderNodeTexImage"); t.image = emit_img
        nt.links.new(t.outputs[0], p.inputs["Emission Color"]); p.inputs["Emission Strength"].default_value = emit_k
        p.inputs["Base Color"].default_value = (0, 0, 0, 1)
    elif emit:
        p.inputs["Emission Color"].default_value = tuple(emit[:3]) + (1,)
        p.inputs["Emission Strength"].default_value = emit_k
    if flag:
        m[flag] = 1
    return m


for name, k in list(MK.items()):
    m = bpy.data.materials.get(name)
    if not m or not m.users:
        continue
    if k == "const":
        plain(m)
    elif k == "image":
        img = next((n.image for n in m.node_tree.nodes if n.type == "TEX_IMAGE" and n.image), None)
        if img and max(img.size) > 2048:
            img.scale(2048, 2048 * img.size[1] // img.size[0])
        plain(m, image=img)
    elif k == "ms" and name in MS_IMG:
        img, nm = MS_IMG[name]
        plain(m, image=img, alpha_img=True, normal=nm, flag="foliage")
        m.surface_render_method = "DITHERED"
    elif k == "glass":
        plain(m, base=(0.02, 0.025, 0.025, 1), flag="glass")
        m.node_tree.nodes["Principled BSDF"].inputs["Alpha"].default_value = 0.12
        m.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.03
        m.surface_render_method = "BLENDED"
    elif k == "emit":
        e = next(n for n in m.node_tree.nodes if n.type == "EMISSION")
        col, st = tuple(e.inputs["Color"].default_value)[:3], e.inputs["Strength"].default_value
        plain(m, base=(0, 0, 0, 1), emit=col, emit_k=min(st, 8.0))
    elif k in PROC:
        owner = next((on for (on, mn), c in PERMAT.items() if c.name == name), None)
        if owner:
            img = ALB_IMG[owner]
            if k == "emitproc":
                plain(m, emit_img=img, emit_k=1.0)
            else:
                p0 = principled(m)
                ek = p0.inputs["Emission Strength"].default_value if p0 else 0
                plain(m, image=img)
                if ek > 0:
                    pp = m.node_tree.nodes["Principled BSDF"]
                    t = next(n for n in m.node_tree.nodes if n.type == "TEX_IMAGE")
                    m.node_tree.links.new(t.outputs[0], pp.inputs["Emission Color"])
                    pp.inputs["Emission Strength"].default_value = min(ek, 2.0) * 0.4
        else:                                           # used by dense objects: colour comes from _alb
            plain(m, base=(1, 1, 1, 1), flag="valb")
            if k == "emitproc":
                m["vemit"] = 1
log("materials plain")

# albedo images: 8-bit sRGB, packed
for o_name, img in ALB_IMG.items():
    img.pack()

# ------------------------------------------------------------------ 7. export
def export_glb(path):
    bpy.ops.export_scene.gltf(
        filepath=path, export_format="GLB", use_selection=True, export_apply=False, export_yup=True,
        export_extras=True, export_attributes=True, export_vertex_color="NONE", export_cameras=False, export_lights=False,
        export_image_format="WEBP", export_image_quality=88, export_materials="EXPORT", export_tangents=False,
        export_draco_mesh_compression_enable=True, export_draco_mesh_compression_level=7,
        export_draco_position_quantization=15, export_draco_normal_quantization=10, export_draco_texcoord_quantization=13,
        export_draco_generic_quantization=12)


for o in bpy.data.objects:
    if "__hr" in o:
        del o["__hr"]
    o.hide_render = False
    if o.type == "MESH":
        o.hide_set(False)
for o in [o for o in bpy.data.objects if o.type != "MESH"]:
    bpy.data.objects.remove(o, do_unlink=True)
for o in MESHES:
    if GROUP.get(o.name) == "glass":
        o["glass"] = 1
def part(o):
    if o.get("web_part") and GROUP.get(o.name) == "vertex":
        return o["web_part"]
    if o.get("car"):
        return "cars"
    if o.get("landscape") and GROUP.get(o.name) == "vertex":
        return "landscape"
    return "interior" if GROUP.get(o.name) == "vertex" else "building"


for o in bpy.data.objects:                       # meshes lit per vertex with no textures need no UVs
    if o.type == "MESH" and o.get("vlm") and not any(s.material and MK.get(s.material.name) in ("ms", "image") for s in o.material_slots):
        while len(o.data.uv_layers):
            o.data.uv_layers.remove(o.data.uv_layers[0])
models = []
WEB_PARTS = sorted({o["web_part"] for o in bpy.data.objects if o.type == "MESH" and o.get("web_part")})
for pt in ["building", "interior", "landscape"] + WEB_PARTS + ["cars"]:
    objs = [o for o in bpy.data.objects if o.type == "MESH" and part(o) == pt]
    if not objs:
        continue
    select_only(objs)
    glb = os.path.join(OUT, "%s-%s.glb" % (NAME, pt))
    export_glb(glb)
    models.append(os.path.basename(glb))
    log("glb", pt, len(objs), "objects %.1f MB" % (os.path.getsize(glb) / 1e6))
    if os.path.getsize(glb) > 25 * 2 ** 20:         # Cloudflare Pages refuses larger files: split it (web_part)
        raise SystemExit("%s is over 25 MiB" % glb)


# ------------------------------------------------------------------ 8. the rig, in the viewer's (y-up) frame
def Y(p):
    return yup(Vector(p))


rig = dict(doors=[], lifts=[], cars=[])
for k, d in sorted(RIG.get("doors", {}).items(), key=lambda kv: int(kv[0])):
    rig["doors"].append(dict(key="door%s" % k, index=int(k), x=round(d["x"], 4), hinge=Y(d["hinge"]), open_deg=d["open_deg"],
                             lounge=d.get("lounge", False),
                             rams=[dict(a=Y(r["a"]), b=Y(r["b"]), bar=round(r["bar"], 4)) for r in d["rams"]]))
for b, l in sorted(RIG.get("lifts", {}).items(), key=lambda kv: int(kv[0])):
    rig["lifts"].append(dict(key="lift%s" % b, bay=int(b), x=round(l["x"], 4), top=round(l["top"], 4), drop=round(l["drop"], 4),
                             cable=dict(key=l["cable"]["key"], y_top=round(l["cable"]["z_top"], 4), y_bot=round(l["cable"]["z_bot"], 4)),
                             ramps=[dict(key=r["key"], hinge=Y(r["hinge"]), deg=r["deg"], len=r["len"]) for r in l["ramps"]]))
for c in RIG.get("cars", []):
    wheels = {}
    body = next((o for o in bpy.data.objects if o.get("move") == "car:" + c["id"]), None)
    for o in bpy.data.objects:
        mv = o.get("move", "")
        if o.type == "MESH" and mv.startswith("wheel:%s:" % c["id"]):
            vs = np.zeros(len(o.data.vertices) * 3); o.data.vertices.foreach_get("co", vs); vs = vs.reshape(-1, 3)
            lo_, hi_ = vs.min(0), vs.max(0)
            wheels[mv.split(":")[2]] = dict(key=mv, hub=Y((lo_ + hi_) / 2), r=round(float(hi_[2] - lo_[2]) / 2, 4))
    size = None
    if body:
        vs = np.zeros(len(body.data.vertices) * 3); body.data.vertices.foreach_get("co", vs); vs = vs.reshape(-1, 3)
        lo_, hi_ = vs.min(0), vs.max(0)
        size = [round(float(hi_[0] - lo_[0]), 3), round(float(hi_[1] - lo_[1]), 3)]
    front = 1
    if "FL" in wheels and "RL" in wheels:                   # +1: the nose points into the building (-z here)
        front = 1 if wheels["FL"]["hub"][2] < wheels["RL"]["hub"][2] else -1
    rig["cars"].append(dict(id=c["id"], key="car:" + c["id"], bay=c["bay"], upper=c["upper"], pos=Y((c["x"], c["y"], c["z"])),
                            size=size, front=front, wheels=wheels))
rig["door_w"], rig["door_h"] = RIG.get("door_w"), RIG.get("door_h")

meta = dict(models=models, samples=SAMPLES, atlas=ATLAS, lightmaps=LM, sun=sun_dir, cameras=cams, rig=rig,
            built=time.strftime("%Y-%m-%d %H:%M"))
with open(os.path.join(OUT, NAME + ".json"), "w") as f:
    json.dump(meta, f, indent=1)
log("done", sum(os.path.getsize(os.path.join(OUT, x)) for x in os.listdir(OUT)) / 1e6, "MB in", OUT)
