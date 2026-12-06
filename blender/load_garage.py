# Load the garage GLB exported by the site into Blender, as white clay in daylight.
import bpy, math, json, os
from mathutils import Vector
# Project folder: bridge.py passes ROOT in when it runs a script inside Blender; run headless
# (blender -b --python <script>) it is the folder above this script.
ROOT = globals().get("ROOT") or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GLB = os.path.join(ROOT, "exports", "garage.glb")
META = os.path.join(ROOT, "exports", "sun.json")
coll = bpy.data.collections.get("Garage")
if coll:
    for o in list(coll.objects): bpy.data.objects.remove(o, do_unlink=True)
else:
    coll = bpy.data.collections.new("Garage"); bpy.context.scene.collection.children.link(coll)
for n in ("Cube", "Light"):
    o = bpy.data.objects.get(n)
    if o: bpy.data.objects.remove(o, do_unlink=True)
before = set(bpy.data.objects)
bpy.ops.import_scene.gltf(filepath=GLB, merge_vertices=False)
new = [o for o in bpy.data.objects if o not in before]
for o in new:
    for c in list(o.users_collection): c.objects.unlink(o)
    coll.objects.link(o)
# Clay materials: keep colour, matte; glass thin and clear; LED emissive.
for m in bpy.data.materials:
    if not m.use_nodes: continue
    b = m.node_tree.nodes.get("Principled BSDF")
    if not b: continue
    if m.name.startswith("Glass"):
        b.inputs["Transmission Weight"].default_value = 1.0
        b.inputs["Roughness"].default_value = 0.02
        b.inputs["Base Color"].default_value = (0.86, 0.93, 0.92, 1)
        m.surface_render_method = 'BLENDED' if hasattr(m, "surface_render_method") else None
    elif m.name.startswith("LED"):
        pass
    else:
        b.inputs["Roughness"].default_value = max(0.5, b.inputs["Roughness"].default_value)
        b.inputs["Specular IOR Level"].default_value = 0.3
sc = bpy.context.scene
# Sun from the site's settings: three (x, y, z) is Blender (x, -z, y).
meta = json.load(open(META)) if os.path.exists(META) else {"sun": [-0.6, 0.6, 0.5]}
d = Vector((meta["sun"][0], -meta["sun"][2], meta["sun"][1])).normalized()
sun = bpy.data.objects.get("Sun")
if not sun:
    sun = bpy.data.objects.new("Sun", bpy.data.lights.new("Sun", "SUN")); sc.collection.objects.link(sun)
sun.data.energy = 4.0 if d.z > 0 else 0.0
sun.data.angle = math.radians(0.6)
sun.rotation_mode = 'QUATERNION'
sun.rotation_quaternion = Vector((0, 0, 1)).rotation_difference(d)
# Sky: soft and slightly cool, as on the Mesa site.
w = sc.world or bpy.data.worlds.new("World"); sc.world = w
w.use_nodes = True
bg = w.node_tree.nodes.get("Background")
bg.inputs[0].default_value = (0.82, 0.87, 0.95, 1); bg.inputs[1].default_value = 0.9
sc.view_settings.view_transform = 'AgX'
sc.render.engine = 'BLENDER_EEVEE' if 'BLENDER_EEVEE' in [e.identifier for e in bpy.types.RenderSettings.bl_rna.properties['engine'].enum_items] else 'BLENDER_EEVEE_NEXT'
try:
    sc.eevee.use_raytracing = True
    sc.eevee.use_shadows = True
except Exception: pass
cam = bpy.data.objects.get("Camera")
cam.location = (-12.5, -17.0, 9.0)    # front-left, above, like the site's cutaway
cam.rotation_mode = 'QUATERNION'
cam.rotation_quaternion = (Vector((-1.5, 5.2, 1.6)) - cam.location).to_track_quat('-Z', 'Y')
cam.data.lens = 28
sc.camera = cam
for win in bpy.context.window_manager.windows:
    for area in win.screen.areas:
        if area.type == 'VIEW_3D':
            sp = area.spaces.active
            sp.shading.type = 'RENDERED'
            sp.region_3d.view_perspective = 'CAMERA'
            sp.overlay.show_overlays = False
print("loaded", len(new), "objects; sun", tuple(round(v, 3) for v in d))
import bpy
from mathutils import Vector
sc = bpy.context.scene
def cam(name, loc, target, lens):
    c = bpy.data.objects.get(name)
    if not c:
        c = bpy.data.objects.new(name, bpy.data.cameras.new(name)); sc.collection.objects.link(c)
    c.location = loc; c.rotation_mode = 'QUATERNION'
    c.rotation_quaternion = (Vector(target) - Vector(loc)).to_track_quat('-Z', 'Y'); c.data.lens = lens
    return c
ext = cam("Camera", (-16.0, -24.0, 11.0), (0.5, 4.0, 1.5), 30)
# Inside: the site's "Inside" view, centre aisle near the doors, looking at the storage wall.
cam("Camera Inside", (0.15, 0.45, 3.95), (-0.6, 8.6, 0.9), 18)
sc.camera = ext
