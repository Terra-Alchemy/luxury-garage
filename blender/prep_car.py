# Turn a downloaded car model into a clay GLB for the site.
#
# Run inside Blender (python blender/bridge.py code blender/prep_car.py), or headless with
# blender -b --python blender/prep_car.py. For each car in assets/cars.json whose download is in
# its src folder (a .zip is unpacked first; .glb, .gltf, .fbx or .obj is used), it:
#   1. imports it into a scene of its own, "Car <id>", leaving the garage scene alone;
#   2. bakes every transform into the meshes and drops cameras, lights, empties and animation;
#   3. turns the car so it is long in Blender Y with the nose at +Y (three.js -Z), using "yaw"
#      (degrees) from cars.json when the automatic guess is wrong;
#   4. scales it to the real length, wheels on the ground, centred;
#   5. sorts the materials into clay classes (Body, Dark, Rubber, Rim, Glass, Light) by name and
#      colour, with no textures;
#   6. gathers the tyres, rims and discs into four wheels (Wheel_FL, FR, RL, RR) with their origin at
#      the hub, so the site can spin them; everything else is one Body object;
#   7. reduces it to "tris" triangles, smooths by angle, and writes a Draco GLB to "out" with a
#      .json report beside it (size, wheel centres, triangle counts).
import bpy, bmesh, json, math, os, re, zipfile
from mathutils import Matrix, Vector

# Project folder: bridge.py passes ROOT in when it runs a script inside Blender; run headless
# (blender -b --python <script>) it is the folder above this script.
ROOT = globals().get("ROOT") or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
JOBS = json.load(open(os.path.join(ROOT, "assets", "cars.json"), encoding="utf-8"))
FORCE = globals().get("FORCE", False)
ONLY = globals().get("ONLY")

CLASSES = {  # name: (base colour, roughness, metallic)
    "Body": ((0.90, 0.89, 0.86), 0.45, 0.0),
    "Dark": ((0.56, 0.55, 0.52), 0.6, 0.0),
    "Rubber": ((0.46, 0.45, 0.43), 0.85, 0.0),
    "Rim": ((0.78, 0.77, 0.75), 0.35, 0.0),
    "Glass": ((0.38, 0.44, 0.45), 0.1, 0.0),
    "Light": ((0.72, 0.78, 0.79), 0.2, 0.0),
    "Skip": ((1.0, 0.0, 1.0), 1.0, 0.0),  # faces to cut out, never exported
}
WHEEL = re.compile(r"wheel|tire|tyre|rueda|felge|reifen|pneu|rotor|spoke|(?<![a-z])(rims?|discs?|disks?|hubs?|lugs?)(?![a-z])", re.I)
NOT_WHEEL = re.compile(r"caliper|brake_?cal|steering|arch|fender|well|suspension|spring|shock|strut|spare", re.I)


def find_source(folder):
    folder = os.path.join(ROOT, folder)
    if not os.path.isdir(folder):
        return None
    for f in os.listdir(folder):
        if f.lower().endswith(".zip"):
            dest = os.path.join(folder, "_" + os.path.splitext(f)[0])
            if not os.path.isdir(dest):
                with zipfile.ZipFile(os.path.join(folder, f)) as z:
                    z.extractall(dest)
    found = {}
    for dp, _, fs in os.walk(folder):
        for f in fs:
            ext = os.path.splitext(f)[1].lower()
            if ext in (".glb", ".gltf", ".fbx", ".obj"):
                found.setdefault(ext, os.path.join(dp, f))
    for ext in (".glb", ".gltf", ".fbx", ".obj"):
        if ext in found:
            return found[ext]
    return None


def class_of(obj_name, mat):
    n = f"{mat.name if mat else ''} {obj_name}".lower()
    # Clear-coat shells laid over the paint, and baked shadow cards: dropped.
    if mat and re.search(r"(?<![a-z])(clear_?coat|coat|shadows?|shadow_?plane|ground_?shadow)(?![a-z])", mat.name.lower()): return "Skip"
    if re.search(r"glass|window|windscreen|windshield|vidrio|cristal|scheibe", n): return "Glass"
    if re.search(r"tire|tyre|rubber|pneu|reifen", n): return "Rubber"
    if re.search(r"light|lamp|lens|headl|taill|indicator|refl|blinker", n): return "Light"
    if re.search(r"wheel|felge|rotor|chrome|caliper|(?<![a-z])(rims?|discs?|disks?)(?![a-z])", n): return "Rim"
    if re.search(r"black|dark|grille|grill|interior|seat|carpet|trim|plastic|mesh|vent|under", n): return "Dark"
    if mat is not None and mat.use_nodes:
        b = next((x for x in mat.node_tree.nodes if x.type == "BSDF_PRINCIPLED"), None)
        if b is not None:
            if b.inputs["Alpha"].default_value < 0.6 or b.inputs["Transmission Weight"].default_value > 0.5: return "Glass"
            if not b.inputs["Base Color"].is_linked:
                c = b.inputs["Base Color"].default_value
                if 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2] < 0.035: return "Dark"
    if mat is not None and getattr(mat, "blend_method", "OPAQUE") == "BLEND": return "Glass"
    return "Body"


def class_mats():
    out = {}
    for k, (col, rough, metal) in CLASSES.items():
        m = bpy.data.materials.get("Car" + k) or bpy.data.materials.new("Car" + k)
        m.use_nodes = True
        b = next(x for x in m.node_tree.nodes if x.type == "BSDF_PRINCIPLED")
        b.inputs["Base Color"].default_value = (*col, 1)
        b.inputs["Roughness"].default_value = rough
        b.inputs["Metallic"].default_value = metal
        out[k] = m
    return out


def tri_count(objs):
    return sum(sum(len(p.vertices) - 2 for p in o.data.polygons) for o in objs)


def join(objs, name):
    if not objs: return None
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs: o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    if len(objs) > 1: bpy.ops.object.join()
    o = bpy.context.view_layer.objects.active
    o.name = o.data.name = name
    return o


def prep(job):
    src = find_source(job["src"])
    out = os.path.join(ROOT, job["out"])
    if not src:
        print(f"[{job['id']}] no download in {job['src']}"); return None
    if not FORCE and os.path.exists(out) and os.path.getmtime(out) > os.path.getmtime(src) and os.path.getmtime(out) > os.path.getmtime(os.path.join(ROOT, "assets", "cars.json")):
        print(f"[{job['id']}] up to date"); return None
    print(f"[{job['id']}] importing {src}")
    name = f"Car {job['id']}"
    old = bpy.data.scenes.get(name)
    if old:
        for o in list(old.objects): bpy.data.objects.remove(o, do_unlink=True)
        bpy.data.scenes.remove(old)
    sc = bpy.data.scenes.new(name)
    win = bpy.context.window
    prev = win.scene if win else None
    if win: win.scene = sc
    ext = os.path.splitext(src)[1].lower()
    if ext in (".glb", ".gltf"): bpy.ops.import_scene.gltf(filepath=src)
    elif ext == ".fbx": bpy.ops.import_scene.fbx(filepath=src)
    else: bpy.ops.wm.obj_import(filepath=src)

    # Bake transforms and modifiers into plain meshes; drop everything else.
    dg = bpy.context.evaluated_depsgraph_get()
    meshes = []
    for o in list(sc.objects):
        if o.type == "MESH" and o.visible_get() and len(o.data.polygons):
            me = bpy.data.meshes.new_from_object(o.evaluated_get(dg), preserve_all_data_layers=False)
            me.transform(o.matrix_world)
            n = bpy.data.objects.new(o.name, me)
            sc.collection.objects.link(n)
            n["src_name"] = (o.name + " " + (o.parent.name if o.parent else "")).strip()
            meshes.append(n)
    for o in list(sc.objects):
        if o not in meshes: bpy.data.objects.remove(o, do_unlink=True)
    for a in list(bpy.data.actions):
        if a.users == 0: bpy.data.actions.remove(a)
    raw = tri_count(meshes)

    # Orientation: long in Y, then the yaw from cars.json; scale to length; wheels on the ground.
    def bounds():
        lo, hi = Vector((1e9,) * 3), Vector((-1e9,) * 3)
        for o in meshes:
            for v in o.data.vertices:
                for i in range(3): lo[i] = min(lo[i], v.co[i]); hi[i] = max(hi[i], v.co[i])
        return lo, hi
    lo, hi = bounds()
    size = hi - lo
    if size.z > size.y and size.z > size.x:  # Y-up file imported without conversion
        rot = Matrix.Rotation(math.pi / 2, 4, "X")
        for o in meshes: o.data.transform(rot)
        lo, hi = bounds(); size = hi - lo
    if size.x > size.y:
        rot = Matrix.Rotation(math.pi / 2, 4, "Z")
        for o in meshes: o.data.transform(rot)
    if job.get("yaw"):
        rot = Matrix.Rotation(math.radians(job["yaw"]), 4, "Z")
        for o in meshes: o.data.transform(rot)

    # Clay classes, one shared material each; clear-coat shells and shadow cards are cut out.
    mats = class_mats()
    for o in list(meshes):
        me = o.data
        if not me.materials: me.materials.append(None)
        for i, mt in enumerate(list(me.materials)):
            me.materials[i] = mats[class_of(o["src_name"], mt)]
        skip = {i for i, mt in enumerate(me.materials) if mt == mats["Skip"]}
        if skip:
            bm = bmesh.new(); bm.from_mesh(me)
            bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.material_index in skip], context="FACES")
            bm.to_mesh(me); bm.free()
        if not len(me.polygons):
            meshes.remove(o); bpy.data.objects.remove(o, do_unlink=True)

    # Display plinths and ground planes: a flat piece at the very bottom, as wide as the whole model.
    lo, hi = bounds(); size = hi - lo
    for o in list(meshes):
        cs = [v.co for v in o.data.vertices]
        olo = Vector([min(c[i] for c in cs) for i in range(3)]); ohi = Vector([max(c[i] for c in cs) for i in range(3)])
        if ohi.z - olo.z < 0.01 * size.y and olo.z - lo.z < 0.02 * size.y and ohi.x - olo.x > 0.95 * size.x:
            print(f"[{job['id']}] dropping ground plane {o['src_name']}")
            meshes.remove(o); bpy.data.objects.remove(o, do_unlink=True)

    lo, hi = bounds(); size = hi - lo
    s = job["length"] / size.y
    c = (lo + hi) / 2
    m = Matrix.Scale(s, 4) @ Matrix.Translation(Vector((-c.x, -c.y, -lo.z)))
    for o in meshes: o.data.transform(m)

    for o in meshes:
        me = o.data
        for layer in list(me.uv_layers): me.uv_layers.remove(layer)
        for attr in list(me.color_attributes): me.color_attributes.remove(attr)
        # Downloads are often split at every UV seam, so each triangle is loose; weld them back into
        # solid parts (and drop the imported custom normals) so smoothing, reduction and the wheel
        # search below see whole pieces.
        bm = bmesh.new(); bm.from_mesh(me)
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=0.0003)
        bm.to_mesh(me); bm.free()
        for a in [a for a in me.attributes if a.name == "custom_normal"]:
            try: me.attributes.remove(a)
            except Exception: pass

    # Wheels: wheel-named parts, or anything rubber, split into loose pieces. Each corner's hub is
    # found from its tyre (a round piece standing on the ground, outboard); a piece joins that wheel
    # only if it lies inside the tyre's cylinder, so trim, bumpers and the spare go back to the body.
    def is_wheel(o):
        n = o["src_name"]
        if NOT_WHEEL.search(n): return False
        if WHEEL.search(n): return True
        return all(mm and mm.name in ("CarRubber",) for mm in o.data.materials)
    wheel_objs = [o for o in meshes if is_wheel(o)]
    body_objs = [o for o in meshes if o not in wheel_objs]
    corners = {"FL": [], "FR": [], "RL": [], "RR": []}
    hubs = {}
    if wheel_objs:
        w = join(wheel_objs, "WheelsAll")
        bpy.ops.object.select_all(action="DESELECT"); w.select_set(True); bpy.context.view_layer.objects.active = w
        bpy.ops.object.mode_set(mode="EDIT"); bpy.ops.mesh.select_all(action="SELECT"); bpy.ops.mesh.separate(type="LOOSE"); bpy.ops.object.mode_set(mode="OBJECT")
        pieces = []
        for p in [o for o in sc.objects if o.name.startswith("WheelsAll")]:
            cs = [v.co for v in p.data.vertices]
            lo = Vector([min(c[i] for c in cs) for i in range(3)]); hi = Vector([max(c[i] for c in cs) for i in range(3)])
            pieces.append((p, lo, hi))
        corner = lambda lo, hi: ("F" if lo.y + hi.y > 0 else "R") + ("L" if lo.x + hi.x < 0 else "R")
        for p, lo, hi in pieces:
            sy, sz, sx = hi.y - lo.y, hi.z - lo.z, hi.x - lo.x
            if lo.z < 0.08 and 0.4 < sz < 1.0 and abs(sy - sz) < 0.12 * sz and abs(lo.x + hi.x) / 2 > 0.3 and sx < 0.5:
                k = corner(lo, hi)
                if k not in hubs or sz > hubs[k][1].z - hubs[k][0].z:
                    hubs[k] = (lo.copy(), hi.copy())
        for p, lo, hi in pieces:
            k = corner(lo, hi)
            h = hubs.get(k)
            if h:
                c, r = (h[0] + h[1]) / 2, (h[1].z - h[0].z) / 2 * 1.06
                if (lo.y > c.y - r and hi.y < c.y + r and lo.z > c.z - r and hi.z < c.z + r
                        and lo.x > h[0].x - 0.12 and hi.x < h[1].x + 0.12):
                    corners[k].append(p); continue
            body_objs.append(p)
    wheels = {}
    for k, objs in corners.items():
        if not objs: continue
        o = join(objs, f"Wheel_{k}")
        c = (hubs[k][0] + hubs[k][1]) / 2
        o.data.transform(Matrix.Translation(-c)); o.location = c
        wheels[k] = o
    missing = [k for k in corners if k not in wheels]
    if missing: print(f"[{job['id']}] no tyre found at {missing}: those wheels stay in the body and will not spin")
    body = join(body_objs, "Body")
    # Centre the car on its wheel track (a single door mirror otherwise pulls it to one side).
    if len(wheels) == 4:
        dx = sum(o.location.x for o in wheels.values()) / 4
        body.data.transform(Matrix.Translation((-dx, 0, 0)))
        for o in wheels.values(): o.location.x -= dx

    # Reduce to the triangle budget, the same ratio everywhere, then smooth by angle.
    parts = [body, *wheels.values()]
    total = tri_count(parts)
    ratio = min(1.0, job.get("tris", 450000) / max(1, total))
    for o in parts:
        bpy.ops.object.select_all(action="DESELECT"); o.select_set(True); bpy.context.view_layer.objects.active = o
        if ratio < 0.999:
            d = o.modifiers.new("Decimate", "DECIMATE"); d.ratio = ratio; d.use_collapse_triangulate = True
            bpy.ops.object.modifier_apply(modifier=d.name)
        try: bpy.ops.object.shade_smooth_by_angle(angle=math.radians(40))
        except Exception: bpy.ops.object.shade_smooth()
    final = tri_count(parts)

    # Export the car alone, as GLB with Draco and no textures or UVs.
    os.makedirs(os.path.dirname(out), exist_ok=True)
    bpy.ops.object.select_all(action="DESELECT")
    for o in parts: o.select_set(True)
    bpy.ops.export_scene.gltf(filepath=out, export_format="GLB", use_selection=True, export_apply=True,
                              export_texcoords=False, export_normals=True, export_materials="EXPORT",
                              export_draco_mesh_compression_enable=True, export_draco_mesh_compression_level=6,
                              export_yup=True, export_animations=False, use_active_scene=True)
    # The exporter takes selected objects from every scene unless told otherwise: check the file
    # holds exactly this car.
    import struct
    with open(out, "rb") as f:
        head = f.read(20); n = struct.unpack("<I", head[12:16])[0]; gj = json.loads(f.read(n))
    names = sorted(x.get("name", "") for x in gj["nodes"])
    if names != sorted(o.name for o in parts):
        raise RuntimeError(f"[{job['id']}] export holds {len(names)} nodes, expected {[o.name for o in parts]}")
    bpy.context.view_layer.update()
    bb = [Vector((1e9,) * 3), Vector((-1e9,) * 3)]
    for o in parts:
        for v in o.data.vertices:
            p = o.matrix_world @ v.co
            for i in range(3): bb[0][i] = min(bb[0][i], p[i]); bb[1][i] = max(bb[1][i], p[i])
    rep = {"id": job["id"], "source": os.path.relpath(src, ROOT), "tris_in": raw, "tris_out": final,
           "size_m": [round(bb[1][i] - bb[0][i], 3) for i in range(3)],
           "wheels": {k: [round(x, 3) for x in o.location] for k, o in wheels.items()},
           "no_tyre": missing, "bytes": os.path.getsize(out)}
    json.dump(rep, open(os.path.splitext(out)[0] + ".json", "w"), indent=1)
    print(json.dumps(rep))
    return rep


results = [prep(j) for j in JOBS if not ONLY or j["id"] == ONLY]
print("done", [r and r["id"] for r in results])
