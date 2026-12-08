# Trace the live A-frame model for the A-101 sheet (drawings/floor_plan.py draws from what this writes).
#
#   blender -b --factory-startup --python drawings/cut_model.py -- public/aframe drawings/cut/plan-cut.json
#
# Imports the four GLBs the site loads (Blender frame: x east, y north, z up), splits every mesh by material
# (and the soft furnishings into their loose parts) so each piece can be grouped, then writes:
#  cut    - every mesh sliced at 4'-0" (1.22 m), segments keyed object|material
#  la     - Grease Pencil Line Art traces. Each pass names the pieces it draws; the rest of the model is put
#           in as occluders only, so lines are hidden by whatever is in front of them.
#             plan: below (hard pieces under the cut), plants (indoor plants whole, from above), cars,
#                   over / over_lift / over_car (the raised lifts and the car on lift 4), land (the garden)
#             elevations S, N, E, W: ext (seen directly), thru (seen through glass), land
#  ids    - flat-colour renders, one colour per piece, from the same cameras: the sheet takes the soft
#           furnishings' outlines and the masks that keep floor patterns out from under solids from these
# Coordinates: plan passes give (x, y); elevations give (u, z) with u running left to right as you face
# the wall (S: x, N: -x, E: y, W: -y).
import bpy, bmesh, json, os, sys, time, math, numpy as np
argv = sys.argv[sys.argv.index('--') + 1:]
src, out = argv[0], argv[1]
odir = os.path.dirname(os.path.abspath(out)); os.makedirs(odir, exist_ok=True)
bpy.ops.wm.read_factory_settings(use_empty=True)
for part in ('building', 'interior', 'cars', 'landscape'):
    bpy.ops.import_scene.gltf(filepath=os.path.join(src, f'aframe-{part}.glb'))
CUT = 1.22
sc = bpy.context.scene
R = dict(cut={}, la={}, ids={}, groups={})
t0 = time.time()
def lap(*a): print(*a, round(time.time() - t0, 1), 's', flush=True)

def world_co(o, me):
    co = np.empty(len(me.vertices) * 3, np.float32); me.vertices.foreach_get('co', co); co = co.reshape(-1, 3)
    mw = np.array(o.matrix_world, np.float64)
    return co @ mw[:3, :3].T + mw[:3, 3]

# ---------------------------------------------------------------- 1. section cut (exact, per material)
dg = bpy.context.evaluated_depsgraph_get()
for o in list(bpy.data.objects):
    if o.type != 'MESH' or o.name in ('Ground', 'Landscape') or o.name.startswith(('car:', 'wheel:')):
        continue
    ev = o.evaluated_get(dg); me = ev.to_mesh(); me.calc_loop_triangles()
    nt = len(me.loop_triangles)
    if not nt:
        ev.to_mesh_clear(); continue
    co = world_co(o, me)
    tri = np.empty(nt * 3, np.int32); me.loop_triangles.foreach_get('vertices', tri); tri = tri.reshape(-1, 3)
    mi = np.empty(nt, np.int32); me.loop_triangles.foreach_get('material_index', mi)
    names = [m.name if m else '-' for m in me.materials] or ['-']
    ev.to_mesh_clear()
    z = co[tri][:, :, 2] - CUT
    hit = (z.min(1) < 0) & (z.max(1) > 0)
    if not hit.any():
        continue
    P = co[tri[hit]]; Z = z[hit]; M = mi[hit]
    segs = []
    for (a, b) in ((0, 1), (1, 2), (2, 0)):
        za, zb = Z[:, a], Z[:, b]
        cross = (za < 0) != (zb < 0)
        t = np.where(cross, za / np.where(cross, za - zb, 1), 0)
        segs.append((cross, P[:, a, :2] + (P[:, b, :2] - P[:, a, :2]) * t[:, None]))
    for i in range(len(P)):
        q = [s[1][i] for s in segs if s[0][i]]
        if len(q) == 2:
            key = o.name + '|' + names[min(M[i], len(names) - 1)]
            R['cut'].setdefault(key, []).append([round(float(v), 4) for v in (q[0][0], q[0][1], q[1][0], q[1][1])])
lap('cut', sum(len(v) for v in R['cut'].values()), 'segments')

# ---------------------------------------------------------------- 2. weld, split, group
# glTF import leaves vertices split at UV and normal seams; Line Art needs welded faces to find contours
for o in bpy.data.objects:
    if o.type == 'MESH' and o.name not in ('Ground', 'Landscape'):
        bm = bmesh.new(); bm.from_mesh(o.data)
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=2e-5)
        bm.to_mesh(o.data); bm.free()
lap('weld')

def separate(o, kind):
    before = set(bpy.data.objects)
    for x in bpy.context.view_layer.objects: x.select_set(False)
    bpy.context.view_layer.objects.active = o; o.select_set(True)
    bpy.ops.object.mode_set(mode='EDIT'); bpy.ops.mesh.select_all(action='SELECT')
    bpy.ops.mesh.separate(type=kind); bpy.ops.object.mode_set(mode='OBJECT')
    return [o] + [x for x in bpy.data.objects if x not in before]

def mat_of(o):
    me = o.data
    if not me.polygons or not me.materials:
        return '-'
    m = me.materials[min(me.polygons[0].material_index, len(me.materials) - 1)]
    return m.name if m else '-'

PIECES = []                         # (object, base name, material)
for o in [x for x in bpy.data.objects if x.type == 'MESH']:
    parts = separate(o, 'MATERIAL') if len(o.data.materials) > 1 else [o]
    base = o.name
    for p in parts:
        PIECES.append((p, base, mat_of(p)))
for p, base, mat in PIECES:
    p.name = (base + '|' + mat)[:62]
lap('split', len(PIECES), 'pieces')

UPPER = ('car:911-1964', 'wheel:911-1964')
def group(o, base, mat):
    n = o.name
    if base == 'Ground' or mat.startswith(('Brick pavers', 'Terrazzo floor', 'Apron')):
        return 'floor'
    if base.startswith(('Move lift', 'Move cable', 'Move ramp')) or base.startswith(UPPER):
        return 'over'
    if base.startswith(('car:', 'wheel:')):
        return 'cars'
    if base == 'Landscape' or mat == 'Olive bark':
        return 'land'
    if base == 'Interior' and mat.startswith(('Olive', 'Megascans', 'Fence post cactus', 'Cactus areole', 'Agave', 'Dried stem')):
        return 'plants'
    if mat in ('Leather.001', 'Fillmore leather', 'Stool knit pad', 'Leather'):
        return 'soft'
    if base in ('Atlas 2', 'Atlas 3'):
        return 'roof'
    return 'hard'
G = {}
for p, base, mat in PIECES:
    G.setdefault(group(p, base, mat), []).append(p)
# soft furnishings: one piece per cushion, so each gets its own outline
soft = []
for o in G.get('soft', []):
    soft += separate(o, 'LOOSE')
G['soft'] = soft
for k, v in G.items():
    print(' ', k, len(v))
R['groups'] = {k: sorted(o.name for o in v) for k, v in G.items()}
ALL = [o for v in G.values() for o in v]
def top(o):
    return max((o.matrix_world @ v.co).z for v in o.data.vertices) if o.data.vertices else 0
TOPZ = {o.name: top(o) for o in G['hard'] + G['soft'] + G['plants']}
lap('groups')

# ---------------------------------------------------------------- 3. Line Art
cam_d = bpy.data.cameras.new('cam'); cam_d.type = 'ORTHO'
cam = bpy.data.objects.new('cam', cam_d); sc.collection.objects.link(cam); sc.camera = cam
GLASS = [m for m in bpy.data.materials if 'glass' in m.name.lower() or 'acrylic' in m.name.lower()]
def glass(see_through):
    for m in GLASS:
        m.lineart.mat_occlusion = 0 if see_through else 1
        m.lineart.use_material_mask = see_through
        m.lineart.use_material_mask_bits[0] = see_through

def frame(view, box, z=None, dist=40.0):
    """Point the camera. Plan: box (x0, y0, x1, y1), camera at height z looking down.
    Elevation S/N/E/W: box (u0, z0, u1, z1) in that view's (u, z), camera `dist` out."""
    u0, v0, u1, v1 = box
    w, h = u1 - u0, v1 - v0
    cam_d.ortho_scale = max(w, h)
    k = 4000 / max(w, h)
    sc.render.resolution_x, sc.render.resolution_y = max(4, round(w * k)), max(4, round(h * k))
    cu, cv = (u0 + u1) / 2, (v0 + v1) / 2
    if view == 'plan':
        cam.rotation_euler = (0, 0, 0); cam.location = (cu, cv, z); cam_d.clip_start = 0.001; cam_d.clip_end = 60
    else:
        rot = dict(S=(math.pi / 2, 0, 0), N=(math.pi / 2, 0, math.pi), E=(math.pi / 2, 0, math.pi / 2),
                   W=(math.pi / 2, 0, -math.pi / 2))[view]
        cam.rotation_euler = rot
        pos = dict(S=(cu, -dist, cv), N=(-cu, dist, cv), E=(dist, cu, cv), W=(-dist, -cu, cv))[view]
        cam.location = pos; cam_d.clip_start = 0.01; cam_d.clip_end = 200

def proj(view, p):
    if view == 'plan': return (round(p.x, 4), round(p.y, 4))
    u = dict(S=p.x, N=-p.x, E=p.y, W=-p.y)[view]
    return (round(u, 4), round(p.z, 4))

def la(name, view, targets, occluders=(), crease=True, material=True, mask=None, **kw):
    t = time.time()
    c = bpy.data.collections.new('c_' + name); sc.collection.children.link(c)
    tset = set(o.name for o in targets)
    for o in targets:
        c.objects.link(o); o.lineart.usage = 'INCLUDE'
    for o in occluders:
        if o.name not in tset:
            c.objects.link(o); o.lineart.usage = 'OCCLUSION_ONLY'
    gp = bpy.data.grease_pencils.new(name)
    ob = bpy.data.objects.new(name, gp); sc.collection.objects.link(ob)
    gp.layers.new('l'); mat = bpy.data.materials.new('ink_' + name)
    bpy.data.materials.create_gpencil_data(mat); gp.materials.append(mat)
    m = ob.modifiers.new('la', 'LINEART')
    m.source_type = 'COLLECTION'; m.source_collection = c
    m.target_layer = 'l'; m.target_material = mat
    m.use_contour = True; m.use_crease = crease; m.use_material = material
    m.use_intersection = False; m.use_loose = False
    m.use_clip_plane_boundaries = False; m.use_back_face_culling = False
    m.use_overlap_edge_type_support = True
    if mask == 'thru':                     # only lines seen through glass
        m.use_material_mask = True; m.use_material_mask_bits[0] = True
    elif mask == 'ext':                    # only lines not behind any glass
        m.use_material_mask = True; m.use_material_mask_match = True
        for i in range(8): m.use_material_mask_bits[i] = False
    for k, v in kw.items(): setattr(m, k, v)
    d = bpy.context.evaluated_depsgraph_get(); d.update()
    ev = ob.evaluated_get(d)
    S = []
    for L in ev.data.layers:
        for s in L.current_frame().drawing.strokes:
            p = [proj(view, q.position) for q in s.points]
            if len(p) >= 2:
                S.append(p)
    R['la'][name] = S
    lap(' la', name, len(S), 'strokes', sum(len(s) for s in S), 'pts', f'({time.time() - t:.1f} s)')
    m.show_viewport = False
    bpy.data.objects.remove(ob); bpy.data.grease_pencils.remove(gp)
    bpy.data.collections.remove(c)

def sliced(objs, z):
    """Swap each object's mesh for a copy cut at height z with everything above removed, so a plan pass can
    only see what is below the cut (the camera's own clipping lets a few members overhead through).
    Returns what restore() needs to put the whole meshes back."""
    from mathutils import Vector
    saved = []
    for o in objs:
        me = o.data.copy()
        bm = bmesh.new(); bm.from_mesh(me)
        mw = o.matrix_world
        co = mw.inverted() @ Vector((0, 0, z))
        no = (mw.to_3x3().transposed() @ Vector((0, 0, 1))).normalized()
        bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:], dist=1e-6,
                               plane_co=co, plane_no=no, clear_outer=True)
        bm.to_mesh(me); bm.free()
        saved.append((o, o.data)); o.data = me
    return saved

def restore(saved):
    for o, me in saved:
        cut_me = o.data; o.data = me
        bpy.data.meshes.remove(cut_me)

PLAN = (-21.0, -16.0, 13.0, 15.0)          # what the plan cameras see
glass(False)
low = [o for o in G['hard'] + G['soft'] if TOPZ.get(o.name, 9) < CUT + 0.05]
frame('plan', PLAN, CUT)
kept = sliced(G['hard'] + G['floor'] + G['soft'] + G['plants'], CUT)
la('below', 'plan', G['hard'] + G['floor'], G['soft'] + G['plants'])
restore(kept)
frame('plan', PLAN, 3.4); la('plants', 'plan', G['plants'], low, crease=False, material=False)
frame('plan', PLAN, 1.75); la('cars', 'plan', G['cars'])
frame('plan', PLAN, CUT)
cam.rotation_euler = (math.pi, 0, 0)
la('over', 'plan', G['over'], crease=True, material=False)
lifts = [o for o in G['over'] if o.name.startswith(('Move lift', 'Move ramp'))]
upper = [o for o in G['over'] if o.name.startswith(UPPER)]
frame('plan', PLAN, 2.6); la('over_lift', 'plan', lifts, crease=False, material=False)
frame('plan', PLAN, 3.6); la('over_car', 'plan', upper, crease=False, material=False)
frame('plan', PLAN, 12.0); cam_d.clip_end = 40; la('land', 'plan', G['land'], crease=False, material=False)

# elevations: building, interior and cars; glass is see-through, and what is seen through it is its own pass
ELEV = {'S': (-21.0, -0.6, 12.0, 8.6), 'N': (-12.0, -0.6, 21.0, 8.6),
        'E': (-2.5, -0.6, 13.5, 8.6), 'W': (-13.5, -0.6, 2.5, 8.6)}
glass(True)
bld = G['hard'] + G['soft'] + G['plants'] + G['cars'] + G['over'] + G['roof'] + G['floor']
for v, box in ELEV.items():
    frame(v, box)
    for o in G['land']:                    # the garden is drawn on its own: it must not hide the walls
        o.lineart.usage = 'EXCLUDE'
    la(f'{v}_ext', v, bld, mask='ext')
    la(f'{v}_thru', v, bld, mask='thru', crease=False)
    la(f'{v}_land', v, G['land'], crease=False, material=False)
glass(False)

# ---------------------------------------------------------------- 4. flat-colour ID renders
sc.render.engine = 'BLENDER_WORKBENCH'
sh = sc.display.shading
sh.light = 'FLAT'; sh.color_type = 'OBJECT'
for a in ('show_shadows', 'show_cavity', 'show_object_outline', 'show_specular_highlight', 'show_xray', 'show_backface_culling'):
    try: setattr(sh, a, False)
    except Exception: pass
sc.display.render_aa = 'OFF'
sc.render.film_transparent = True
sc.render.dither_intensity = 0
try: sc.view_settings.view_transform = 'Standard'
except TypeError: pass
sc.view_settings.look = 'None'; sc.view_settings.exposure = 0; sc.view_settings.gamma = 1
sc.render.image_settings.file_format = 'PNG'; sc.render.image_settings.color_mode = 'RGBA'
sc.render.image_settings.color_depth = '8'
sc.render.resolution_percentage = 100
def lin(b):
    c = b / 255
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
ID = {}
for i, o in enumerate(ALL, 1):
    ID[o.name] = i
    b = (4 + 8 * (i % 32), 4 + 8 * ((i // 32) % 32), 4 + 8 * (i // 1024))
    o.color = (lin(b[0]), lin(b[1]), lin(b[2]), 1)
R['ids']['names'] = {str(v): k for k, v in ID.items()}

def render_ids(name, view, box, objs, mpp, z=None):
    t = time.time()
    keep = set(o.name for o in objs)
    for o in bpy.data.objects:
        if o.type == 'MESH':
            o.hide_render = o.name not in keep
    frame(view, box, z)
    if view == 'plan' and z is not None and z > 6:
        cam_d.clip_end = 40
    w, h = box[2] - box[0], box[3] - box[1]
    sc.render.resolution_x, sc.render.resolution_y = round(w / mpp), round(h / mpp)
    path = os.path.join(odir, f'ids-{name}.png')
    sc.render.filepath = path
    bpy.ops.render.render(write_still=True)
    R['ids'][name] = dict(file=os.path.basename(path), view=view, box=box, mpp=mpp,
                          res=[sc.render.resolution_x, sc.render.resolution_y])
    lap(' ids', name, sc.render.resolution_x, 'x', sc.render.resolution_y, f'({time.time() - t:.1f} s)')

PBOX = (-19.6, -6.2, 10.95, 13.4)
render_ids('plan_cut', 'plan', PBOX, G['hard'] + G['soft'] + G['plants'], 0.003, CUT)
render_ids('plan_top', 'plan', PBOX, G['plants'] + G['cars'] + G['land'], 0.003, 7.0)
for v, box in ELEV.items():
    render_ids(f'{v}_bld', v, box, [o for o in bld if o not in G['floor']], 0.006)
json.dump(R, open(out, 'w'))
lap('done')
