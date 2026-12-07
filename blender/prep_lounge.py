# The lounge in the garage's fifth bay: the Crate & Barrel Wells sectional (frame and simulated
# cushions), with its rug and round coffee table, taken from the arch-3d-viewer townhome (living
# room, level 1). The townhome file is only read: its objects are appended into a scene of their
# own here, turned to face east (sectional back at x = 0, centred on y = 0, chaise at -y, which is
# +z toward the garage doors in three), given clay class materials, and written to
# public/furniture/wells-lounge.glb with Draco. Runs through the bridge or headless:
#   blender -b --factory-startup --python blender/prep_lounge.py
import bpy, json, os, struct
from mathutils import Matrix
CLASS = {  # (object, slot material: 'Fabric' for ClayFabric, else 'Clay') -> clay class
    ("FURN_L1_Sofa", "Fabric"): "Leather", ("FURN_L1_Sofa", "Clay"): "Legs",
    ("SOFT_L1_Sofa", "Fabric"): "Leather",
    ("FURN_L1_LivingRug", "Clay"): "Rug", ("FURN_L1_LivingRug", "Fabric"): "Rug",
    ("FURN_L1_CoffeeTable", "Clay"): "Table",
}
SOFT_RATIO = 0.45
ROOT = globals().get("ROOT") or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(os.path.dirname(ROOT), "arch-3d-viewer", "model", "source", "townhome_1unit.blend")
OUT = os.path.join(ROOT, "public", "furniture", "wells-lounge.glb")

win = bpy.context.window
if win:  # in a running Blender: a scene of its own
    old = bpy.data.scenes.get("Lounge")
    if old:
        for o in list(old.objects): bpy.data.objects.remove(o, do_unlink=True)
        bpy.data.scenes.remove(old)
    sc = bpy.data.scenes.new("Lounge")
    prev = win.scene; win.scene = sc
else:    # headless: the empty startup scene
    sc, prev = bpy.context.scene, None
    for o in list(sc.objects): bpy.data.objects.remove(o, do_unlink=True)
try:
    with bpy.data.libraries.load(SRC, link=False) as (src, dst):
        dst.objects = [n for n in dict.fromkeys(n for n, _ in CLASS) if n in src.objects]
    objs = []
    for o in dst.objects:
        if o is None or o in objs: continue
        sc.collection.objects.link(o); objs.append(o)
    names = {o.name.split(".")[0]: o for o in objs}
    sofa = names["FURN_L1_Sofa"]
    # Sectional back on x = 0 and its length centred on y = 0, seats facing +x.
    sofa_back, sofa_mid = sofa.location.x, sofa.location.y + 2.794 / 2
    fix = Matrix.Rotation(3.141592653589793, 4, "Z") @ Matrix.Translation((-sofa_back, -sofa_mid, 0))
    mats = {}
    for o in objs:
        o.data = o.data.copy()
        o.matrix_basis = fix @ o.matrix_basis
        base = o.name.split(".")[0]
        for i, slot in enumerate(o.material_slots):  # o.data is a copy: set the mesh's own slots
            kind = "Fabric" if slot.material and slot.material.name.startswith("ClayFabric") else "Clay"
            k = CLASS[(base, kind)]
            if k not in mats: mats[k] = bpy.data.materials.get(k) or bpy.data.materials.new(k)
            slot.link = "DATA"; o.data.materials[i] = mats[k]
        if base == "SOFT_L1_Sofa":
            d = o.modifiers.new("Decimate", "DECIMATE"); d.ratio = SOFT_RATIO; d.use_collapse_triangulate = True
    bpy.context.view_layer.update()
    for o in objs: o.select_set(False)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs: o.select_set(True)
    bpy.ops.export_scene.gltf(filepath=OUT, export_format="GLB", use_selection=True, export_apply=True,
                              export_texcoords=False, export_normals=True, export_materials="EXPORT",
                              export_draco_mesh_compression_enable=True, export_draco_mesh_compression_level=6,
                              export_yup=True, export_animations=False, use_active_scene=True)
    with open(OUT, "rb") as f:
        head = f.read(20); n = struct.unpack("<I", head[12:16])[0]; gj = json.loads(f.read(n))
    dg = bpy.context.evaluated_depsgraph_get()
    rep = {"nodes": sorted(x.get("name", "") for x in gj["nodes"]), "materials": [m["name"] for m in gj.get("materials", [])],
           "bytes": os.path.getsize(OUT), "objects": {}}
    for o in objs:
        e = o.evaluated_get(dg); m = e.to_mesh()
        vs = [o.matrix_world @ v.co for v in m.vertices]
        rep["objects"][o.name] = dict(tris=sum(len(p.vertices) - 2 for p in m.polygons),
            lo=[round(min(v[i] for v in vs), 3) for i in range(3)], hi=[round(max(v[i] for v in vs), 3) for i in range(3)],
            mats=[s.material.name for s in o.material_slots])
        e.to_mesh_clear()
    # Which end the chaise is on: the frame's vertices deeper than the sofa piece.
    fr = names["FURN_L1_Sofa"]; e = fr.evaluated_get(dg); m = e.to_mesh()
    ys = [(fr.matrix_world @ v.co).y for v in m.vertices if (fr.matrix_world @ v.co).x > 1.1]
    rep["chaise_y"] = [round(min(ys), 3), round(max(ys), 3)] if ys else None
    e.to_mesh_clear()
    assert len(rep["nodes"]) == len(objs), rep["nodes"]
    assert set(rep["materials"]) <= {"Leather", "Legs", "Rug", "Table"}, rep["materials"]
    json.dump(rep, open(OUT.replace(".glb", ".json"), "w"), indent=1)
    print("ok", rep["bytes"])
finally:
    if win and prev: win.scene = prev
