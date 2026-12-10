"""Leaf cards for the Leaf trees, exec'd by aframe_patio.py (needs bpy, numpy as np, os, Matrix, Vector).

A Leaf tree scatters a few small leaf meshes (its leaf library: three compound leaves, 5-10 cm, modelled flat in
their XY plane) over tens of thousands of points (geometry nodes, Instance on Points). Realized, that is 12M
triangles; even a tenth of it was too heavy for the web viewer. Here each leaf of the library is rendered once
from above, its shader's own colour as flat emission on a transparent ground, in two tones (the shader varies the
colour by Object Info random), into one atlas; every instance then becomes one square card, two triangles, placed
by the instance's own transform and mapped to its leaf's tile. The atlas material is tagged "cutout", which the
web export takes as a cut-out texture (the Megascans path, without the colour lift).
"""
import tempfile

CARD_PX = 512                  # one tile
CARD_TONES = 2


def _emission_copy(m):
    """m with its base colour sent straight to the output as emission: the leaf's colour, unlit."""
    c = m.copy(); c.name = "_tile " + m.name
    nt = c.node_tree
    p = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
    out = next(n for n in nt.nodes if n.type == "OUTPUT_MATERIAL" and n.is_active_output)
    e = nt.nodes.new("ShaderNodeEmission"); e.inputs["Strength"].default_value = 1.0
    if p and p.inputs["Base Color"].is_linked:
        nt.links.new(p.inputs["Base Color"].links[0].from_socket, e.inputs["Color"])
    elif p:
        e.inputs["Color"].default_value = p.inputs["Base Color"].default_value
    for l in list(out.inputs["Surface"].links):
        nt.links.remove(l)
    nt.links.new(e.outputs[0], out.inputs["Surface"])
    return c


def _dilate(rgba, n=12):
    """spread the colour of covered pixels into the clear ground around them, so mipmaps keep leaf colour at the edge."""
    a = rgba[..., 3] > 0.02
    rgb = rgba[..., :3].copy(); rgb[~a] = 0
    w = a.astype(np.float32)
    for _ in range(n):
        s = np.zeros_like(rgb); c = np.zeros_like(w)
        for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            s += np.roll(np.roll(rgb * w[..., None], dy, 0), dx, 1); c += np.roll(np.roll(w, dy, 0), dx, 1)
        grow = (w == 0) & (c > 0)
        rgb[grow] = s[grow] / c[grow][:, None]; w = np.where(grow, 1.0, w)
    # The rest of the clear ground takes the leaf's mean colour. Not only for mipmaps: the light bake samples a card at
    # its corners, out in the clear, and a diffuse bake without colour divides by the colour there (black reads as no light).
    if a.any():
        rgb[w == 0] = rgba[..., :3][a].mean(0)
    out = rgba.copy(); out[..., :3] = np.where(a[..., None], rgba[..., :3], rgb)
    return out


def leaf_atlas(lib, tag):
    """render the leaves of collection lib into one atlas; returns (material, {leaf name: (index, centre, side)}, columns)."""
    leaves = sorted((o for o in lib.all_objects if o.type == "MESH"), key=lambda o: o.name)
    cols, rows = len(leaves), CARD_TONES
    sc = bpy.data.scenes.new("_leaf atlas")
    sc.render.engine = "CYCLES"; sc.cycles.samples = 16; sc.cycles.use_denoising = False
    sc.render.film_transparent = True
    sc.render.resolution_x = sc.render.resolution_y = CARD_PX; sc.render.resolution_percentage = 100
    sc.render.filter_size = 1.0
    sc.view_settings.view_transform = "Standard"; sc.view_settings.look = "None"
    sc.view_settings.exposure = 0; sc.view_settings.gamma = 1
    sc.render.image_settings.file_format = "PNG"; sc.render.image_settings.color_mode = "RGBA"
    cd = bpy.data.cameras.new("_leaf cam"); cd.type = "ORTHO"; cd.clip_start = 0.01; cd.clip_end = 10
    cam = bpy.data.objects.new("_leaf cam", cd); sc.collection.objects.link(cam); sc.camera = cam
    mats = {}
    atlas = np.zeros((rows * CARD_PX, cols * CARD_PX, 4), np.float32)
    info = {}
    tmp = tempfile.mkdtemp(prefix="leafcards_")
    for i, lo in enumerate(leaves):
        co = np.array([v.co[:] for v in lo.data.vertices])
        lo_, hi_ = co.min(0), co.max(0)
        side = float(max(hi_[0] - lo_[0], hi_[1] - lo_[1])) * 1.04
        cen = Vector(((lo_[0] + hi_[0]) / 2, (lo_[1] + hi_[1]) / 2, (lo_[2] + hi_[2]) / 2))
        info[lo.name] = (i, cen, side)
        cd.ortho_scale = side
        cam.location = (cen.x, cen.y, hi_[2] + 1.0); cam.rotation_euler = (0, 0, 0)
        me = lo.data.copy()
        for k, m in enumerate(me.materials):
            if m:
                if m.name not in mats:
                    mats[m.name] = _emission_copy(m)
                me.materials[k] = mats[m.name]
        for t in range(rows):
            o = bpy.data.objects.new("_leaf tile %s %d %d" % (tag, i, t * 7 + 3), me)   # Object Info random follows the name
            sc.collection.objects.link(o)
            sc.render.filepath = os.path.join(tmp, "%s_%d_%d.png" % (tag, i, t))
            bpy.ops.render.render(write_still=True, scene=sc.name)
            img = bpy.data.images.load(sc.render.filepath)
            px = np.array(img.pixels[:], np.float32).reshape(CARD_PX, CARD_PX, 4)
            bpy.data.images.remove(img)
            atlas[t * CARD_PX:(t + 1) * CARD_PX, i * CARD_PX:(i + 1) * CARD_PX] = _dilate(px)
            bpy.data.objects.remove(o)
        bpy.data.meshes.remove(me)
    bpy.data.objects.remove(cam); bpy.data.cameras.remove(cd)
    bpy.data.scenes.remove(sc)
    for m in mats.values():
        bpy.data.materials.remove(m)
    img = bpy.data.images.new("Leaf cards %s" % tag, cols * CARD_PX, rows * CARD_PX, alpha=True)
    img.colorspace_settings.name = "sRGB"
    img.pixels.foreach_set(atlas.ravel())
    img.pack()
    m = bpy.data.materials.new("Leaf cards %s" % tag)
    m.use_nodes = True
    nt = m.node_tree
    p = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    p.inputs["Roughness"].default_value = 0.6
    t = nt.nodes.new("ShaderNodeTexImage"); t.image = img; t.interpolation = "Linear"
    nt.links.new(t.outputs["Color"], p.inputs["Base Color"]); nt.links.new(t.outputs["Alpha"], p.inputs["Alpha"])
    m.surface_render_method = "DITHERED"; m.use_backface_culling = False
    m["cutout"] = 1
    print("leaf atlas", tag, img.size[:], [lo.name for lo in leaves])
    return m, info, cols


def leaf_cards(o, keep=1.0, seed=1):
    """one card per leaf instance of o (a point cloud with an Instance on Points modifier), in o's own space."""
    gn = next(m for m in o.modifiers if m.type == "NODES" and m.node_group)
    lib = next(n.inputs[0].default_value for n in gn.node_group.nodes if n.type == "COLLECTION_INFO")
    mat, info, cols = leaf_atlas(lib, o.name.split("_")[0])
    dg = bpy.context.evaluated_depsgraph_get()
    inv = o.matrix_world.inverted()
    rng = np.random.default_rng(seed)
    Ms, idx = [], []
    for inst in dg.object_instances:
        if inst.is_instance and inst.parent and inst.parent.original == o:
            nm = inst.object.original.name
            if nm in info:
                Ms.append(np.array(inv @ inst.matrix_world)); idx.append(info[nm][0])
    Ms = np.array(Ms); idx = np.array(idx)
    if keep < 1:
        k = rng.random(len(Ms)) < keep; Ms, idx = Ms[k], idx[k]
    n = len(Ms)
    tone = rng.integers(0, CARD_TONES, n)
    byi = {v[0]: (v[1], v[2]) for v in info.values()}
    corners = np.zeros((n, 4, 4)); uv = np.zeros((n, 4, 2))
    eps = 0.5 / CARD_PX
    for i, (cen, side) in byi.items():
        sel = idx == i
        h = side / 2
        q = np.array([[cen.x - h, cen.y - h, cen.z, 1], [cen.x + h, cen.y - h, cen.z, 1],
                      [cen.x + h, cen.y + h, cen.z, 1], [cen.x - h, cen.y + h, cen.z, 1]])
        corners[sel] = q
        u0, u1 = i / cols + eps, (i + 1) / cols - eps
        uv[sel] = np.array([[u0, 0], [u1, 0], [u1, 1], [u0, 1]])
    v0 = tone[:, None] / CARD_TONES
    uv[..., 1] = v0 + uv[..., 1] * (1 / CARD_TONES - 2 * eps) + eps
    V = np.einsum("nij,nkj->nki", Ms, corners)[..., :3]
    # Each card faces out of the crown and up (the side it faces is the side its light is baked for): a card whose
    # normal points into the crown or down is wound the other way, the same picture seen from its back.
    nrm = np.cross(V[:, 1] - V[:, 0], V[:, 3] - V[:, 0])
    mid = V.mean(1)
    out = mid - mid.mean(0); out /= np.maximum(np.linalg.norm(out, axis=1, keepdims=True), 1e-6)
    out[:, 2] += 0.6
    flip = (nrm * out).sum(1) < 0
    V[flip] = V[flip][:, ::-1]; uv[flip] = uv[flip][:, ::-1]
    V = V.reshape(-1, 3)
    me = bpy.data.meshes.new("_cards")
    me.vertices.add(4 * n); me.vertices.foreach_set("co", V.ravel())
    me.loops.add(4 * n); me.loops.foreach_set("vertex_index", np.arange(4 * n))
    me.polygons.add(n); me.polygons.foreach_set("loop_start", np.arange(0, 4 * n, 4))
    me.update(calc_edges=True); me.validate()
    me.uv_layers.new(name="UVMap").data.foreach_set("uv", uv.reshape(-1, 2).ravel())
    me.materials.append(mat)
    print("leaf cards", o.name, n, "cards")
    return me
