# A-frame massing study of the collector's garage (exploration only; nothing here feeds the site).
#
# Style after exports/refs/aframe-glass-gable.webp: a steep (56 deg) gable roof with its ridge along
# the long axis, a black steel fascia round the gable, the west bookend (lounge end) glazed floor to
# ridge in a black mullion grid, a warm wood ceiling on steel A-frames and wood purlins, dark brick
# side walls with tall narrow black-framed openings, and dense planting up to the glass.
#
# The program is src/model/layout.ts: five 12'-6" bays along x (lounge at the west end, four car bays
# with Rotary PP9P four-post lifts), 34'-0" deep, garage doors on the long front wall.
# Frame here is Blender's: x east (= three x), y = -z of three (doors at y = 0 facing -y, back wall at
# y = D), z up.
#
# Variants of how the low A-frame eave meets the 9'-0" doors and their high-lift track (to 12'-11"):
#   A  knee walls: both eaves raised to 14'-6"
#   B  low 8'-0" eaves like the photo, and a gabled dormer over every door (eave 14'-1")
#   C  split section: 14'-6" door wall, 8'-0" back eave, ridge off centre
#
# Headless (renders go to exports/aframe/):
#   blender -b --factory-startup --python blender/aframe_study.py -- --variant B --views final --save
#   blender -b --factory-startup --python blender/aframe_study.py -- --variant A --views compare
import argparse, glob, json, math, os, random, sys
import bpy, bmesh
from mathutils import Matrix, Vector

if globals().get("ROOT"):
    pass
elif "__file__" in globals():
    ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
else:
    ROOT = os.getcwd()


def parse():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    p = argparse.ArgumentParser()
    p.add_argument("--variant", default="W", choices="WPABC")
    p.add_argument("--views", default="none")  # final | compare | none | comma list of view names
    p.add_argument("--res", type=int, default=1920)
    p.add_argument("--samples", type=int, default=96)
    p.add_argument("--save", action="store_true")
    p.add_argument("--blocks", action="store_true", help="block cars and sofa, no GLB imports")
    p.add_argument("--cladding", default="seam", choices=["seam", "corten", "stone", "fibercement", "brick"],
                   help="outside face of the walls; the inside face is always brick")
    p.add_argument("--ceiling", default="slats", choices=["slats", "slats-long", "joists"],
                   help="slats: timber battens with gaps between the frames, eave to ridge like the frames, turning down "
                        "the walls; slats-long: the same battens running along the building; joists: exposed joists and deck")
    p.add_argument("--doors", default="tilt", choices=["tilt", "sectional"],
                   help="tilt: one-piece glass doors hinged at the head, opening out and up on hydraulic arms; "
                        "sectional: full-view glass sectional doors on high-lift track")
    p.add_argument("--open", default="0,3", help="door indexes (0 = lounge, 1-4 = car bays) shown open; '' for none")
    p.add_argument("--edge", default="timber", choices=["thin", "timber", "portal"],
                   help="porch gable edge: thin (thin frame, porch ceiling tight under the deck), timber (thin frame, "
                        "ceiling build-up closed by a set-back wood end board), portal (full W16 portal frame)")
    p.add_argument("--out", default=os.path.join(ROOT, "exports", "aframe"))
    return p.parse_args(argv)


ARGS = parse()
SLATS = ARGS.ceiling.startswith("slats")
TILT = ARGS.doors == "tilt"
EDGE = ARGS.edge
DOOR_OPEN = {int(k) for k in ARGS.open.split(",") if k.strip()}
SLATS_LONG = ARGS.ceiling == "slats-long"
os.makedirs(ARGS.out, exist_ok=True)
random.seed(7)

# ------------------------------------------------------------------ dimensions (layout.ts)
FT, IN = 0.3048, 0.0254
D = 34 * FT
WALL = 0.3
BAY_W = 12.5 * FT
BAYS = [i * BAY_W for i in (-1.5, -0.5, 0.5, 1.5)]
LOUNGE_X = BAYS[0] - BAY_W
DOORS = [LOUNGE_X] + BAYS
X_E = 28 * FT
X_W = -28 * FT - BAY_W
W = X_E - X_W
X_MID = (X_E + X_W) / 2
DOOR_W, DOOR_H = 10 * FT, (10 * FT if TILT else 9 * FT)   # tilt doors: 10'-0" x 10'-0"
TRACK_TOP = 3.95
CAR_Y = 4.2
POST = 6 * IN
POST_CC = 193.125 * IN - POST
LIFT = dict(postX=109.5 * IN / 2 + POST / 2, yF=CAR_Y - POST_CC / 2, yR=CAR_Y + POST_CC / 2,
            postH=97 * IN, runC=(39 + 20) / 2 * IN, runW=20 * IN, runT=4.75 * IN, top=84 * IN)

TW, TB = 0.05, 0.20            # wood ceiling layer, black roof layer (normal thickness)
OV, ROV = 0.6, 0.35            # eave overhang, rake overhang at the gables

VARIANTS = {
    # P: the photo's proportions. 12'-0" vertical walls, then a 12:12 (45 deg) gable; the gable is
    # about as wide as it is tall (28'-0" outside x 26'-0" high), so the depth drops to 26'-0" clear;
    # no eave or rake overhang: the roof stops flush with the wall faces inside a black steel frame.
    "P": dict(name="12'-0\" walls, 12:12 gable, 26'-0\" deep, flush eaves (photo proportions)",
              eF=12 * FT, eB=12 * FT, dormers=False, pitch=45.0, depth=26 * FT, car_y=13.125 * FT, ov=0.0, rov=0.0, inset=5 * FT),
    # W: wider, lower. The client's marked-up gable: about 36' outside x 14'-9" to the eave x 25' to the
    # ridge, a 7:12 roof. 34'-0" clear depth brings back the work zone along the back wall; the lifts sit
    # with their ramps 2'-0" inside the doors.
    "W": dict(name="14'-6\" walls, 7:12 gable, 34'-0\" deep, flush eaves (wider)",
              eF=14.5 * FT, eB=14.5 * FT, dormers=False, pitch=math.degrees(math.atan(7 / 12)), depth=34 * FT,
              car_y=0.61 + 3.416, ov=0.0, rov=0.0, inset=5 * FT),
    "A": dict(name="Knee walls (both eaves 14'-6\")", eF=14.5 * FT, eB=14.5 * FT, dormers=False),
    "B": dict(name="Low 8'-0\" eaves, gabled dormer over each door", eF=8 * FT, eB=8 * FT, dormers=True,
              eD=14 * FT + 1 * IN),
    "C": dict(name="Split section (14'-6\" door wall, 8'-0\" back eave)", eF=14.5 * FT, eB=8 * FT, dormers=False),
}
V = VARIANTS[ARGS.variant]
D = V.get("depth", D)
CAR_Y = V.get("car_y", CAR_Y)
LIFT.update(yF=CAR_Y - POST_CC / 2, yR=CAR_Y + POST_CC / 2)
OV, ROV = V.get("ov", OV), V.get("rov", ROV)
# The glass sits back from the gable's outer frame, as in the photo: the walls and roof run on past
# the glass to the frame, making a covered porch at the lounge end. XO is the frame's inside face.
INSET = V.get("inset", 0.0)
XO = X_W - INSET
PITCH = math.radians(V.get("pitch", 56.0))
TAN, COS, SIN = math.tan(PITCH), math.cos(PITCH), math.sin(PITCH)
eF, eB = V["eF"], V["eB"]
YR = (eB - eF + D * TAN) / (2 * TAN)
RIDGE = eF + YR * TAN


def under(y):  # roof underside (wood ceiling) height over y, extended past the walls
    return min(eF + y * TAN, eB + (D - y) * TAN)


def chev(u0, u1, off0, off1, f, apex):
    ua, za = apex
    return [(u0, f(u0) + off0), (ua, za + off0), (u1, f(u1) + off0),
            (u1, f(u1) + off1), (ua, za + off1), (u0, f(u0) + off1)]


T_ROOF = (TW + TB) / COS       # vertical depth of the whole roof
# layout.ts has a high-lift track to 12'-11"; it has to stay under the ceiling at the door wall
TRACK_TOP = min(TRACK_TOP, round((eF + 0.15 * TAN - 0.2) / IN) * IN)
T_WOOD = TW / COS

# ------------------------------------------------------------------ scene
win = bpy.context.window if not bpy.app.background else None
if win:   # a running Blender (through the MCP bridge): rebuild in a scene of its own, reused if it exists
    SC = bpy.data.scenes.get("A-frame study") or bpy.data.scenes.new("A-frame study")
    for o in list(SC.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    win.scene = SC
else:
    SC = bpy.context.scene
    for o in list(SC.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    SC.name = "A-frame study"


def coll(name):
    c = bpy.data.collections.get(name)
    if not c:
        c = bpy.data.collections.new(name)
        SC.collection.children.link(c)
    return c


C_SHELL, C_ROOF, C_STEEL, C_GLASS, C_PROG, C_SITE, C_CAM, C_TMP = (
    coll(n) for n in ("Shell", "Roof", "Steel", "Glazing", "Program", "Site", "Cameras", "Cutters"))


# ------------------------------------------------------------------ materials
def new_mat(name):
    m = bpy.data.materials.get(name)
    if m:
        bpy.data.materials.remove(m)
    m = bpy.data.materials.new(name)
    try:
        m.use_nodes = True
    except Exception:
        pass
    nt = m.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    return m, nt, out


def principled(name, color, rough=0.6, metal=0.0):
    m, nt, out = new_mat(name)
    b = nt.nodes.new("ShaderNodeBsdfPrincipled")
    b.inputs["Base Color"].default_value = (*color, 1)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    nt.links.new(b.outputs[0], out.inputs[0])
    m.diffuse_color = (*color, 1)
    return m


def brick_mat():
    m, nt, out = new_mat("Brick")
    N, L = nt.nodes, nt.links
    geo = N.new("ShaderNodeNewGeometry")
    sep = N.new("ShaderNodeSeparateXYZ")
    add = N.new("ShaderNodeMath"); add.operation = "ADD"
    comb = N.new("ShaderNodeCombineXYZ")
    L.new(geo.outputs["Position"], sep.inputs[0])
    L.new(sep.outputs[0], add.inputs[0]); L.new(sep.outputs[1], add.inputs[1])
    L.new(add.outputs[0], comb.inputs[0]); L.new(sep.outputs[2], comb.inputs[1])
    bsdf, _ = ext_brick(N, L, comb.outputs[0], None)
    L.new(bsdf, out.inputs[0])
    m.diffuse_color = (0.06, 0.047, 0.04, 1)
    return m


# ---- walls: brick on the inside face, a choice of cladding on the outside face. A face is "outside"
# when its normal points away from the middle of the plan, so one material does both faces.
def _uv(N, L):
    geo = N.new("ShaderNodeNewGeometry")
    sep = N.new("ShaderNodeSeparateXYZ")
    add = N.new("ShaderNodeMath"); add.operation = "ADD"
    comb = N.new("ShaderNodeCombineXYZ")
    L.new(geo.outputs["Position"], sep.inputs[0])
    L.new(sep.outputs[0], add.inputs[0]); L.new(sep.outputs[1], add.inputs[1])
    L.new(add.outputs[0], comb.inputs[0]); L.new(sep.outputs[2], comb.inputs[1])
    return comb.outputs[0], add.outputs[0]


def _bricktex(N, L, uv, c1, c2, mortar, w, h, ms, offset=0.5, freq=2):
    br = N.new("ShaderNodeTexBrick")
    br.offset, br.offset_frequency = offset, freq
    br.inputs["Color1"].default_value = (*c1, 1)
    br.inputs["Color2"].default_value = (*c2, 1)
    br.inputs["Mortar"].default_value = (*mortar, 1)
    br.inputs["Scale"].default_value = 1.0
    br.inputs["Mortar Size"].default_value = ms
    br.inputs["Brick Width"].default_value = w
    br.inputs["Row Height"].default_value = h
    L.new(uv, br.inputs["Vector"])
    return br


def _bsdf(N, L, color=None, color_sock=None, rough=0.6, metal=0.0, height=None, strength=0.3, dist=0.01):
    b = N.new("ShaderNodeBsdfPrincipled")
    if color_sock is not None:
        L.new(color_sock, b.inputs["Base Color"])
    else:
        b.inputs["Base Color"].default_value = (*color, 1)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    if height is not None:
        bump = N.new("ShaderNodeBump")
        bump.inputs["Strength"].default_value = strength
        bump.inputs["Distance"].default_value = dist
        L.new(height, bump.inputs["Height"])
        L.new(bump.outputs[0], b.inputs["Normal"])
    return b.outputs[0]


def _seams(N, L, u, width, line):
    div = N.new("ShaderNodeMath"); div.operation = "DIVIDE"; div.inputs[1].default_value = width
    fr = N.new("ShaderNodeMath"); fr.operation = "FRACT"
    lt = N.new("ShaderNodeMath"); lt.operation = "LESS_THAN"; lt.inputs[1].default_value = line / width
    L.new(u, div.inputs[0]); L.new(div.outputs[0], fr.inputs[0]); L.new(fr.outputs[0], lt.inputs[0])
    return lt.outputs[0]


def _noise(N, L, scale, detail=6.0):
    n = N.new("ShaderNodeTexNoise")
    n.inputs["Scale"].default_value = scale
    n.inputs["Detail"].default_value = detail
    geo = N.new("ShaderNodeNewGeometry")
    L.new(geo.outputs["Position"], n.inputs["Vector"])
    return n


def ext_seam(N, L, uv, u):    # black standing seam, 18" pans
    return _bsdf(N, L, (0.018, 0.018, 0.02), rough=0.36, metal=0.6,
                 height=_noise(N, L, 0.6, 2.0).outputs[0], strength=0.05, dist=0.02), (0.02, 0.02, 0.022)


def ext_corten(N, L, uv, u):  # weathering steel, 24" vertical panels with a rib at each joint
    n = _noise(N, L, 2.5, 8.0)
    ramp = N.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].color = (0.10, 0.032, 0.012, 1)
    ramp.color_ramp.elements[1].color = (0.30, 0.105, 0.035, 1)
    L.new(n.outputs["Fac"], ramp.inputs[0])
    return _bsdf(N, L, color_sock=ramp.outputs[0], rough=0.85, height=_seams(N, L, u, 0.61, 0.03),
                 strength=0.8, dist=0.02), (0.2, 0.07, 0.025)


def ext_stone(N, L, uv, u):   # charcoal split-face stone in long thin courses
    br = _bricktex(N, L, uv, (0.045, 0.045, 0.045), (0.11, 0.105, 0.10), (0.025, 0.025, 0.025), 0.62, 0.15, 0.008,
                   offset=0.37, freq=3)
    br.inputs["Bias"].default_value = 0.1
    n = _noise(N, L, 18.0, 8.0)
    mix = N.new("ShaderNodeMath"); mix.operation = "ADD"
    inv = N.new("ShaderNodeMath"); inv.operation = "SUBTRACT"; inv.inputs[0].default_value = 1.0
    L.new(br.outputs["Fac"], inv.inputs[1])
    sc = N.new("ShaderNodeMath"); sc.operation = "MULTIPLY"; sc.inputs[1].default_value = 0.6
    L.new(n.outputs["Fac"], sc.inputs[0])
    L.new(inv.outputs[0], mix.inputs[0]); L.new(sc.outputs[0], mix.inputs[1])
    return _bsdf(N, L, color_sock=br.outputs["Color"], rough=0.9, height=mix.outputs[0], strength=0.7,
                 dist=0.02), (0.07, 0.07, 0.068)


def ext_fibercement(N, L, uv, u):  # charcoal fibre-cement panels, 4' x 6' stack bond, open reveals
    br = _bricktex(N, L, uv, (0.07, 0.07, 0.072), (0.085, 0.085, 0.088), (0.01, 0.01, 0.01), 1.22, 1.83, 0.012,
                   offset=0.0, freq=1)
    inv = N.new("ShaderNodeMath"); inv.operation = "SUBTRACT"; inv.inputs[0].default_value = 1.0
    L.new(br.outputs["Fac"], inv.inputs[1])
    return _bsdf(N, L, color_sock=br.outputs["Color"], rough=0.65, height=inv.outputs[0], strength=0.6,
                 dist=0.01), (0.078, 0.078, 0.08)


def _ramp(N, L, sock, stops, interp="LINEAR"):
    r = N.new("ShaderNodeValToRGB"); r.color_ramp.interpolation = interp
    el = r.color_ramp.elements
    el[0].position, el[0].color = stops[0][0], (*stops[0][1], 1)
    el[1].position, el[1].color = stops[1][0], (*stops[1][1], 1)
    for p_, c_ in stops[2:]:
        e = el.new(p_); e.color = (*c_, 1)
    L.new(sock, r.inputs[0])
    return r.outputs[0]


TEX = os.path.join(ROOT, "exports", "aframe", "textures")


def photo_pbr(N, L, vec, aid, size, box=False, tint=None, rough_add=0.0, bump=1.0, vary=0.12):
    """A photo-scanned CC0 material from ambientCG (exports/aframe/textures/<aid>): colour (with its AO and a
    tint), roughness, and height as bump, sampled at `vec` in metres over a `size` m tile. A slow noise varies
    the tone so the tile doesn't read as repeating. Returns the BSDF output, or None if the files are missing."""
    f = lambda m_: os.path.join(TEX, aid, "%s_2K-JPG_%s.jpg" % (aid, m_))
    if not os.path.exists(f("Color")):
        return None
    mp = N.new("ShaderNodeVectorMath"); mp.operation = "SCALE"; mp.inputs["Scale"].default_value = 1.0 / size
    L.new(vec, mp.inputs[0])
    def img(m_, data):
        t = N.new("ShaderNodeTexImage"); t.image = bpy.data.images.load(f(m_), check_existing=True)
        if data:
            t.image.colorspace_settings.name = "Non-Color"
        if box:
            t.projection, t.projection_blend = "BOX", 0.15
        L.new(mp.outputs[0], t.inputs[0])
        return t.outputs["Color"]
    col, ao, ro, hg = img("Color", False), img("AmbientOcclusion", True), img("Roughness", True), img("Displacement", True)
    m1 = N.new("ShaderNodeMix"); m1.data_type = "RGBA"; m1.blend_type = "MULTIPLY"; m1.inputs[0].default_value = 0.6
    L.new(col, m1.inputs[6]); L.new(ao, m1.inputs[7])
    last = m1.outputs[2]
    if tint:
        m2 = N.new("ShaderNodeMix"); m2.data_type = "RGBA"; m2.blend_type = "MULTIPLY"; m2.inputs[0].default_value = 1.0
        m2.inputs[7].default_value = (*tint, 1); L.new(last, m2.inputs[6]); last = m2.outputs[2]
    nz = N.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 0.6; nz.inputs["Detail"].default_value = 2.0
    L.new(vec, nz.inputs["Vector"])
    vr = N.new("ShaderNodeMapRange"); vr.inputs[3].default_value = 1 - vary; vr.inputs[4].default_value = 1 + vary
    L.new(nz.outputs["Fac"], vr.inputs[0])
    m3 = N.new("ShaderNodeMix"); m3.data_type = "RGBA"; m3.blend_type = "MULTIPLY"; m3.inputs[0].default_value = 1.0
    L.new(last, m3.inputs[6]); L.new(vr.outputs[0], m3.inputs[7])
    b = N.new("ShaderNodeBsdfPrincipled")
    L.new(m3.outputs[2], b.inputs["Base Color"])
    ra = N.new("ShaderNodeMath"); ra.operation = "ADD"; ra.inputs[1].default_value = rough_add; ra.use_clamp = True
    L.new(ro, ra.inputs[0]); L.new(ra.outputs[0], b.inputs["Roughness"])
    bp = N.new("ShaderNodeBump"); bp.inputs["Strength"].default_value = bump; bp.inputs["Distance"].default_value = 0.008
    L.new(hg, bp.inputs["Height"]); L.new(bp.outputs[0], b.inputs["Normal"])
    return b.outputs[0]


def ext_brick(N, L, uv, u):
    """Charcoal clay brick: each brick its own tone (two mottled colours mixed per brick), a fine grit and
    pitting on the face, slightly rounded arrises, and a sandy grey mortar raked back about 6 mm.
    Uses the photo-scanned charcoal brick (ambientCG Bricks058, 1.05 m tile) when it is in exports/aframe/textures."""
    ph = photo_pbr(N, L, uv, "Bricks058", 1.05, tint=(0.85, 0.82, 0.8), bump=1.2)
    if ph:
        return ph, (0.06, 0.047, 0.04)
    def nz(scale, detail, rough=0.6):
        n = N.new("ShaderNodeTexNoise"); n.inputs["Scale"].default_value = scale
        n.inputs["Detail"].default_value = detail; n.inputs["Roughness"].default_value = rough
        L.new(uv, n.inputs["Vector"])
        return n.outputs["Fac"]
    mott, grit, pit = nz(14.0, 6.0), nz(240.0, 3.0, 0.7), nz(90.0, 2.0)
    c1 = _ramp(N, L, mott, [(0.32, (0.026, 0.023, 0.021)), (0.68, (0.058, 0.047, 0.040))])
    c2 = _ramp(N, L, mott, [(0.32, (0.068, 0.054, 0.045)), (0.68, (0.120, 0.094, 0.076))])
    mo = _ramp(N, L, grit, [(0.30, (0.15, 0.145, 0.135)), (0.70, (0.26, 0.25, 0.235))])
    br = N.new("ShaderNodeTexBrick")
    br.offset, br.offset_frequency = 0.5, 2
    br.inputs["Scale"].default_value = 1.0
    br.inputs["Mortar Size"].default_value = 0.0095
    br.inputs["Mortar Smooth"].default_value = 0.25
    br.inputs["Bias"].default_value = -0.25
    br.inputs["Brick Width"].default_value = 0.29
    br.inputs["Row Height"].default_value = 0.072
    L.new(uv, br.inputs["Vector"])
    L.new(c1, br.inputs["Color1"]); L.new(c2, br.inputs["Color2"]); L.new(mo, br.inputs["Mortar"])
    gr = _ramp(N, L, grit, [(0.25, (0.78, 0.78, 0.78)), (0.75, (1.18, 1.18, 1.18))])
    mx = N.new("ShaderNodeMix"); mx.data_type = "RGBA"; mx.blend_type = "MULTIPLY"
    mx.inputs[0].default_value = 1.0
    L.new(br.outputs["Color"], mx.inputs[6]); L.new(gr, mx.inputs[7])
    inv = N.new("ShaderNodeMath"); inv.operation = "SUBTRACT"; inv.inputs[0].default_value = 1.0
    L.new(br.outputs["Fac"], inv.inputs[1])                            # 1 on the brick face, 0 in the joint
    face = N.new("ShaderNodeMath"); face.operation = "MULTIPLY_ADD"
    L.new(pit, face.inputs[0]); face.inputs[1].default_value = 0.08
    L.new(inv.outputs[0], face.inputs[2])
    h = N.new("ShaderNodeMath"); h.operation = "MULTIPLY_ADD"
    L.new(grit, h.inputs[0]); h.inputs[1].default_value = 0.03
    L.new(face.outputs[0], h.inputs[2])
    ro = N.new("ShaderNodeMapRange"); L.new(br.outputs["Fac"], ro.inputs[0])
    ro.inputs[3].default_value, ro.inputs[4].default_value = 0.78, 0.95
    b = N.new("ShaderNodeBsdfPrincipled")
    L.new(mx.outputs[2], b.inputs["Base Color"]); L.new(ro.outputs[0], b.inputs["Roughness"])
    bump = N.new("ShaderNodeBump"); bump.inputs["Strength"].default_value = 1.0
    bump.inputs["Distance"].default_value = 0.006
    L.new(h.outputs[0], bump.inputs["Height"]); L.new(bump.outputs[0], b.inputs["Normal"])
    return b.outputs[0], (0.06, 0.047, 0.04)


CLADDING = dict(seam=("Black standing seam", ext_seam), corten=("Corten vertical panel", ext_corten),
                stone=("Dark stone", ext_stone), fibercement=("Dark fiber cement", ext_fibercement),
                brick=("Brick", ext_brick))


def wall_mat(key):
    label, fn = CLADDING[key]
    m, nt, out = new_mat("Wall - %s outside, brick inside" % label)
    N, L = nt.nodes, nt.links
    uv, u = _uv(N, L)
    inner, _ = ext_brick(N, L, uv, u)
    outer, dc = fn(N, L, uv, u)
    geo = N.new("ShaderNodeNewGeometry")
    sub = N.new("ShaderNodeVectorMath"); sub.operation = "SUBTRACT"
    sub.inputs[1].default_value = (X_MID, D / 2, 0)
    dot = N.new("ShaderNodeVectorMath"); dot.operation = "DOT_PRODUCT"
    gt = N.new("ShaderNodeMath"); gt.operation = "GREATER_THAN"; gt.inputs[1].default_value = 0.0
    L.new(geo.outputs["Position"], sub.inputs[0])
    L.new(geo.outputs["Normal"], dot.inputs[0]); L.new(sub.outputs[0], dot.inputs[1])
    L.new(dot.outputs["Value"], gt.inputs[0])
    mix = N.new("ShaderNodeMixShader")
    L.new(gt.outputs[0], mix.inputs[0]); L.new(inner, mix.inputs[1]); L.new(outer, mix.inputs[2])
    L.new(mix.outputs[0], out.inputs[0])
    m.diffuse_color = (*dc, 1)
    m.use_fake_user = True
    return m


def wood_mat():
    """2x6 T&G plank deck: boards run down the slope across the joists, staggered end joints."""
    m, nt, out = new_mat("Wood deck")
    N, L = nt.nodes, nt.links
    geo = N.new("ShaderNodeNewGeometry")
    sep = N.new("ShaderNodeSeparateXYZ"); L.new(geo.outputs["Position"], sep.inputs[0])
    along = N.new("ShaderNodeMath"); along.operation = "DIVIDE"; along.inputs[1].default_value = max(SIN, 0.3)
    L.new(sep.outputs[2], along.inputs[0])
    vec = N.new("ShaderNodeCombineXYZ")
    L.new(along.outputs[0], vec.inputs[0]); L.new(sep.outputs[0], vec.inputs[1])
    br = N.new("ShaderNodeTexBrick")
    br.offset, br.offset_frequency = 0.37, 3
    br.inputs["Color1"].default_value = (0.38, 0.22, 0.11, 1)
    br.inputs["Color2"].default_value = (0.32, 0.18, 0.085, 1)
    br.inputs["Mortar"].default_value = (0.10, 0.06, 0.035, 1)
    br.inputs["Scale"].default_value = 1.0
    br.inputs["Mortar Size"].default_value = 0.004
    br.inputs["Brick Width"].default_value = 2.44
    br.inputs["Row Height"].default_value = 0.14
    br.inputs["Bias"].default_value = 0.0
    L.new(vec.outputs[0], br.inputs["Vector"])
    b = N.new("ShaderNodeBsdfPrincipled")
    b.inputs["Roughness"].default_value = 0.55
    L.new(br.outputs["Color"], b.inputs["Base Color"])
    L.new(b.outputs[0], out.inputs[0])
    m.diffuse_color = (0.4, 0.25, 0.14, 1)
    return m


def glulam_mat():
    """Glulam purlins: a lighter honey tone than the deck, with faint laminations."""
    m, nt, out = new_mat("Glulam")
    N, L = nt.nodes, nt.links
    geo = N.new("ShaderNodeNewGeometry")
    wave = N.new("ShaderNodeTexWave")
    wave.wave_type = "BANDS"; wave.bands_direction = "Z"
    wave.inputs["Scale"].default_value = 24.0
    wave.inputs["Distortion"].default_value = 0.6
    L.new(geo.outputs["Position"], wave.inputs["Vector"])
    ramp = N.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].color = (0.50, 0.33, 0.18, 1)
    ramp.color_ramp.elements[1].color = (0.56, 0.38, 0.21, 1)
    L.new(wave.outputs["Fac"], ramp.inputs[0])
    b = N.new("ShaderNodeBsdfPrincipled")
    b.inputs["Roughness"].default_value = 0.5
    L.new(ramp.outputs[0], b.inputs["Base Color"])
    L.new(b.outputs[0], out.inputs[0])
    m.diffuse_color = (0.53, 0.35, 0.2, 1)
    return m


def roof_mat():
    """Black standing seam roof: 18" pans, seams running down the slope."""
    m, nt, out = new_mat("Roof - black standing seam")
    N, L = nt.nodes, nt.links
    geo = N.new("ShaderNodeNewGeometry")
    sep = N.new("ShaderNodeSeparateXYZ"); L.new(geo.outputs["Position"], sep.inputs[0])
    b = _bsdf(N, L, (0.018, 0.018, 0.02), rough=0.36, metal=0.6, height=_noise(N, L, 0.6, 2.0).outputs[0],
              strength=0.05, dist=0.02)
    L.new(b, out.inputs[0])
    m.diffuse_color = (0.02, 0.02, 0.022, 1)
    return m


def glass_mat():
    m, nt, out = new_mat("Glass")
    N, L = nt.nodes, nt.links
    tr = N.new("ShaderNodeBsdfTransparent"); tr.inputs[0].default_value = (0.82, 0.87, 0.86, 1)
    gl = N.new("ShaderNodeBsdfPrincipled")
    gl.inputs["Base Color"].default_value = (0, 0, 0, 1)
    gl.inputs["Roughness"].default_value = 0.03
    add = N.new("ShaderNodeAddShader")
    L.new(tr.outputs[0], add.inputs[0]); L.new(gl.outputs[0], add.inputs[1])
    L.new(add.outputs[0], out.inputs[0])
    for attr, val in (("surface_render_method", "BLENDED"), ("blend_method", "BLEND"),
                      ("use_transparent_shadow", True), ("show_transparent_back", True),
                      ("use_backface_culling", False)):
        try:
            setattr(m, attr, val)
        except Exception:
            pass
    m.diffuse_color = (0.6, 0.7, 0.75, 0.3)
    return m


MAT = dict(
    brick=brick_mat(), wood=wood_mat(), glass=glass_mat(),
    walls={k: wall_mat(k) for k in CLADDING},
    steel=principled("Steel", (0.022, 0.022, 0.024), 0.42, 0.35),
    roof=roof_mat(), glulam=glulam_mat(),
    slab=principled("Slab", (0.52, 0.51, 0.49), 0.35),
    apron=principled("Apron", (0.60, 0.59, 0.56), 0.8),
    ground=principled("Ground", (0.40, 0.33, 0.25), 0.95),
    clay=principled("Car clay", (0.86, 0.85, 0.82), 0.45),
    tyre=principled("Tyre", (0.05, 0.05, 0.05), 0.8),
    lift=principled("Lift", (0.10, 0.105, 0.11), 0.42, 0.35),
    leather=principled("Leather", (0.30, 0.13, 0.055), 0.45),
    rug=principled("Rug", (0.62, 0.57, 0.49), 0.95),
    table=principled("Table", (0.16, 0.10, 0.06), 0.4),
    soil=principled("Soil", (0.08, 0.06, 0.045), 0.95),
    trunk=principled("Trunk", (0.18, 0.14, 0.11), 0.9),
    green=[principled("Plant %d" % i, c, 0.75) for i, c in enumerate(
        [(0.14, 0.22, 0.09), (0.20, 0.30, 0.11), (0.10, 0.17, 0.08), (0.27, 0.36, 0.15)])],
)


# ------------------------------------------------------------------ mesh builder
class MB:
    def __init__(s):
        s.v, s.f = [], []

    def solid(s, verts, faces):
        i = len(s.v)
        s.v += [tuple(p) for p in verts]
        s.f += [tuple(i + k for k in f) for f in faces]

    def poly(s, pts):
        s.solid(pts, [tuple(range(len(pts)))])

    def box(s, x0, x1, y0, y1, z0, z1):
        V = [(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
             (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)]
        s.solid(V, [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)])

    def beam(s, p0, p1, w, h, side):
        p0, p1, sd = Vector(p0), Vector(p1), Vector(side)
        ex = (p1 - p0).normalized()
        ey = (sd - ex * sd.dot(ex)).normalized()
        ez = ex.cross(ey)
        V = [a + ey * (j * w / 2) + ez * (k * h / 2) for a in (p0, p1)
             for j, k in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
        s.solid(V, [(0, 1, 2, 3), (4, 7, 6, 5), (0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0)])

    def prism(s, axis, a0, a1, prof):
        n = len(prof)
        P = (lambda a, u, z: (a, u, z)) if axis == "x" else (lambda a, u, z: (u, a, z))
        V = [P(a0, u, z) for u, z in prof] + [P(a1, u, z) for u, z in prof]
        F = [tuple(range(n)), tuple(range(2 * n - 1, n - 1, -1))] + \
            [(k, (k + 1) % n, n + (k + 1) % n, n + k) for k in range(n)]
        s.solid(V, F)

    def cyl(s, c, r, h, axis="z", seg=20):
        cx, cy, cz = c
        ring = [(math.cos(2 * math.pi * k / seg) * r, math.sin(2 * math.pi * k / seg) * r) for k in range(seg)]
        def P(a, b, t):
            return {"z": (cx + a, cy + b, cz + t), "x": (cx + t, cy + a, cz + b), "y": (cx + a, cy + t, cz + b)}[axis]
        V = [P(a, b, -h / 2) for a, b in ring] + [P(a, b, h / 2) for a, b in ring]
        F = [tuple(range(seg)), tuple(range(2 * seg - 1, seg - 1, -1))] + \
            [(k, (k + 1) % seg, seg + (k + 1) % seg, seg + k) for k in range(seg)]
        s.solid(V, F)

    def tube(s, p0, p1, r, seg=12):
        """Round bar from p0 to p1 (any direction), capped."""
        p0, p1 = Vector(p0), Vector(p1)
        ax = (p1 - p0).normalized()
        e1 = ax.orthogonal().normalized()
        e2 = ax.cross(e1)
        ring = [e1 * (math.cos(2 * math.pi * k / seg) * r) + e2 * (math.sin(2 * math.pi * k / seg) * r)
                for k in range(seg)]
        V = [p0 + d for d in ring] + [p1 + d for d in ring]
        F = [tuple(range(seg - 1, -1, -1)), tuple(range(seg, 2 * seg))] + \
            [(k, (k + 1) % seg, seg + (k + 1) % seg, seg + k) for k in range(seg)]
        s.solid(V, F)

    def obj(s, name, mat, col):
        me = bpy.data.meshes.new(name)
        me.from_pydata(s.v, [], s.f)
        me.validate()
        bm = bmesh.new(); bm.from_mesh(me)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
        bm.to_mesh(me); bm.free()
        if mat:
            me.materials.append(mat)
        ob = bpy.data.objects.new(name, me)
        col.objects.link(ob)
        return ob


def build(name, mat, col, fn):
    mb = MB(); fn(mb)
    return mb.obj(name, mat, col)


def cut(targets, cutter, op="DIFFERENCE"):
    for t in targets:
        mats = list(t.data.materials)
        m = t.modifiers.new("cut", "BOOLEAN")
        m.operation = op
        m.object = cutter
        try:
            m.solver = "EXACT"
        except Exception:
            pass
        dg = bpy.context.evaluated_depsgraph_get()
        me = bpy.data.meshes.new_from_object(t.evaluated_get(dg), preserve_all_data_layers=True, depsgraph=dg)
        t.modifiers.remove(m)
        old = t.data
        t.data = me
        bpy.data.meshes.remove(old)
        if not me.materials:
            for mt in mats:
                me.materials.append(mt)


def drop(ob):
    bpy.data.objects.remove(ob, do_unlink=True)


# ------------------------------------------------------------------ terrazzo floor
# The slab is polished terrazzo: a seamless 1.6 m tile drawn once with numpy (cellular noise on jittered grids,
# wrapped at the edges) and kept as an image, so the chips stay sharp on the web as well as in Cycles. Three
# sizes of angular marble chip (about 25, 10 and 4 mm) in the counter's stone palette, set in a warm pale
# binder with a sand speckle.
TZ_TILE = 1.6                                        # metres per tile
TZ_PX = 2048
TZ_REV = 2                                           # bump to redraw the tile


def terrazzo_tile(path):
    import numpy as np
    rng = np.random.default_rng(1964)
    n = TZ_PX
    yy, xx = np.meshgrid((np.arange(n) + 0.5) / n, (np.arange(n) + 0.5) / n, indexing="ij")
    def lin2s(c):
        c = np.clip(c, 0, 1)
        return np.where(c <= 0.0031308, c * 12.92, 1.055 * np.power(c, 1 / 2.4) - 0.055)
    # binder: warm pale grey, a fine sand speckle and a faint cloud (whole periods, so it tiles)
    cloud = sum(a * np.sin(2 * np.pi * (fx * xx + fy * yy) + ph) for a, fx, fy, ph in
                ((0.012, 1, 2, 0.4), (0.010, 3, -1, 1.9), (0.006, 5, 4, 2.6)))
    sand = rng.random((n, n))
    col = np.empty((n, n, 3), np.float32)
    col[:] = (0.66, 0.645, 0.61)
    col *= (1 + cloud)[..., None]
    col[sand > 0.93] *= 0.72
    col[sand < 0.04] = (0.30, 0.29, 0.28)
    rough = np.full((n, n), 0.24, np.float32)
    STONES = [(0.0, (0.86, 0.85, 0.81)), (0.30, (0.70, 0.69, 0.66)), (0.50, (0.46, 0.45, 0.43)),
              (0.66, (0.24, 0.24, 0.23)), (0.80, (0.07, 0.07, 0.07)), (0.92, (0.93, 0.92, 0.89)),
              (0.985, (0.42, 0.20, 0.14)), (0.995, (0.16, 0.21, 0.17))]
    edges = np.array([e for e, _ in STONES]); cols = np.array([c for _, c in STONES], np.float32)
    for cells, gap, keep in ((340, 0.13, 0.30), (130, 0.10, 0.38), (52, 0.08, 0.36)):   # small first, large on top
        jit = rng.random((cells, cells, 2)).astype(np.float32)
        pick = rng.random((cells, cells)).astype(np.float32)
        tone = rng.random((cells, cells)).astype(np.float32)
        gx, gy = xx * cells, yy * cells
        ix, iy = np.floor(gx).astype(np.int32), np.floor(gy).astype(np.int32)
        d1 = np.full((n, n), 9.0, np.float32); d2 = d1.copy(); own = np.zeros((n, n, 2), np.int32)
        for ox in (-1, 0, 1):
            for oy in (-1, 0, 1):
                cx_, cy_ = ix + ox, iy + oy
                wx, wy = cx_ % cells, cy_ % cells
                px_ = cx_ + jit[wy, wx, 0]; py_ = cy_ + jit[wy, wx, 1]
                d = np.hypot(gx - px_, gy - py_).astype(np.float32)
                closer = d < d1
                d2 = np.where(closer, d1, np.minimum(d2, d)); d1 = np.where(closer, d, d1)
                own[closer] = np.stack([wy, wx], -1)[closer]
        cy_i, cx_i = own[..., 0], own[..., 1]
        mask = ((d2 - d1) > gap) & (pick[cy_i, cx_i] < keep)
        k = np.clip(np.searchsorted(edges, tone[cy_i, cx_i], side="right") - 1, 0, len(cols) - 1)
        chip = cols[k] * (0.92 + 0.16 * sand[..., None])
        col[mask] = chip[mask]
        rough[mask] = 0.14
    rgb = (lin2s(col) * 255 + 0.5).astype(np.uint8)
    img = bpy.data.images.new("terrazzo tile", n, n, alpha=False)
    a = np.concatenate([rgb.astype(np.float32) / 255, np.ones((n, n, 1), np.float32)], -1)[::-1]
    img.pixels.foreach_set(a.ravel())
    img.filepath_raw = path; img.file_format = "PNG"; img.save()
    bpy.data.images.remove(img)


def terrazzo_floor_mat():
    path = os.path.join(ROOT, "exports", "aframe", "models", "terrazzo-floor-%d-r%d.png" % (TZ_PX, TZ_REV))
    if not os.path.exists(path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        terrazzo_tile(path)
    m, nt, out = new_mat("Terrazzo floor")
    N, L = nt.nodes, nt.links
    t = N.new("ShaderNodeTexImage"); t.image = bpy.data.images.load(path, check_existing=True)
    t.interpolation = "Cubic"
    b = N.new("ShaderNodeBsdfPrincipled")
    b.inputs["Roughness"].default_value = 0.2
    if "Coat Weight" in b.inputs:
        b.inputs["Coat Weight"].default_value = 0.3
        b.inputs["Coat Roughness"].default_value = 0.06
    L.new(t.outputs[0], b.inputs["Base Color"]); L.new(b.outputs[0], out.inputs[0])
    m.diffuse_color = (0.62, 0.61, 0.58, 1)
    return m


def tile_uvs(ob, size):
    """UV 0 in tiles of `size` metres, straight from the plan (x, y), so the texture lies flat on the floor."""
    me = ob.data
    lay = me.uv_layers.get("UVMap") or me.uv_layers.new(name="UVMap")
    for l in me.loops:
        v = me.vertices[l.vertex_index].co
        lay.data[l.index].uv = (v.x / size, v.y / size)


MAT["terrazzo_floor"] = terrazzo_floor_mat()


# ------------------------------------------------------------------ herringbone clay pavers
# The driveway apron and the patio off the glass gable (the covered porch and 14'-0" past the frame) are
# clay brick pavers, slim 2-1/4" x 8" bricks laid in a 45 deg herringbone like an old courtyard: each brick
# its own terracotta, some flashed darker, some with a lime bloom, a little moss in the sand joints. Every
# field is edged with a soldier course. Both are drawn with numpy into seamless tiles kept as images (as the
# terrazzo is), so the joints stay crisp on the web.
HB_W, HB_L, HB_J = 0.057, 0.203, 0.005       # brick face width and length, sand joint (metres)
HB_P = (HB_W + HB_J, HB_L + HB_J)            # the laying module, brick plus joint
HB_NX, HB_NY = 24, 7                          # herringbone repeats across one tile (about 2.10 x 2.06 m)
HB_TILE = (HB_NX * HB_P[0] * 2 ** 0.5, HB_NY * HB_P[1] * 2 ** 0.5)
HB_SN = 36                                    # soldier bricks along one border tile (2.23 m)
HB_STILE = (HB_SN * HB_P[0], HB_P[1])
HB_PX = 2048
HB_REV = 1                                    # bump to redraw the tiles


def _pnoise(rng, ny, nx, cells):
    """Smooth value noise that wraps at the tile edges: a cells x cells random grid, eased bilinear."""
    import numpy as np
    g = rng.random((cells, cells)).astype(np.float32)
    def axis(n):
        t = (np.arange(n) + 0.5) / n * cells
        i0 = np.floor(t).astype(int) % cells
        f = (t - np.floor(t)).astype(np.float32)
        return i0, (i0 + 1) % cells, f * f * (3 - 2 * f)
    y0, y1, fy = axis(ny); x0, x1, fx = axis(nx)
    a = g[y0][:, x0] * (1 - fx) + g[y0][:, x1] * fx
    b = g[y1][:, x0] * (1 - fx) + g[y1][:, x1] * fx
    return a * (1 - fy)[:, None] + b * fy[:, None]


def _paver_shade(rng, key, edge, nb):
    """Colour (linear) and height (0..1) of laid bricks, given each pixel's brick (key) and its distance in
    metres inside that brick's face (edge < 0 in the joints)."""
    import numpy as np
    ny, nx = key.shape
    base = np.array([0.44, 0.12, 0.05], np.float32)
    tone = rng.normal(1.0, 0.13, nb).astype(np.float32)
    hue = rng.normal(0.0, 0.10, nb).astype(np.float32)
    dark = rng.random(nb) < 0.16
    bloom = np.where(rng.random(nb) < 0.35, rng.uniform(0.15, 0.42, nb), rng.uniform(0.0, 0.1, nb)).astype(np.float32)
    lift = rng.normal(0.0, 0.004, nb).astype(np.float32)          # each brick a touch proud or sunk
    bcol = base[None, :] * tone[:, None]
    bcol[:, 1] *= 1 + hue; bcol[:, 2] *= 1 + hue * 1.4
    bcol[dark] *= np.array([0.58, 0.55, 0.62], np.float32)
    k = np.maximum(key, 0)
    col = bcol[k]
    cloud = _pnoise(rng, ny, nx, 24) * 0.7 + _pnoise(rng, ny, nx, 90) * 0.3
    bl = np.clip(bloom[k] * np.clip((cloud - 0.25) * 2.0, 0, 1.0), 0, 0.45)
    col = col * (1 - bl[..., None]) + np.array([0.62, 0.59, 0.54], np.float32) * bl[..., None]
    grit = rng.random((ny, nx)).astype(np.float32)
    col *= (0.9 + 0.2 * grit)[..., None]
    col[grit > 0.985] *= 0.55
    e = np.clip(edge / 0.003, 0, 1)                                 # worn arrises: darker, rounded over
    col *= (0.82 + 0.18 * e)[..., None]
    joint = (edge < 0) | (key < 0)
    jc = np.array([0.36, 0.33, 0.28], np.float32) * (0.75 + 0.5 * _pnoise(rng, ny, nx, 96))[..., None]
    moss = (_pnoise(rng, ny, nx, 30) * 0.8 + _pnoise(rng, ny, nx, 220) * 0.2) > 0.72
    jc[moss] = np.array([0.07, 0.10, 0.035], np.float32)
    col[joint] = jc[joint]
    h = np.where(joint, 0.0, 0.55 + 0.45 * np.sqrt(e) + lift[k] * 20 + (grit - 0.5) * 0.06)
    return col, np.clip(h, 0, 1).astype(np.float32)


def herringbone_tile(n):
    """One seamless tile of 45 deg herringbone, row 0 at v = 0. In the pattern's own frame a brick lies along
    x at s*a + t*b (a = (w, w), b = (l, -l)) and its partner stands along y beside it; turned 45 deg, a and b
    fall on the tile's axes, so whole numbers of each make the tile seamless, and (s mod NX, t mod NY, which)
    names every brick in it. The herringbone's spines run along v."""
    import numpy as np
    rng = np.random.default_rng(1907)
    w, l = HB_P
    X = ((np.arange(n) + 0.5) / n * HB_TILE[0])[None, :].repeat(n, 0)
    Y = ((np.arange(n) + 0.5) / n * HB_TILE[1])[:, None].repeat(n, 1)
    s, t = X / (2 ** 0.5 * w), -Y / (2 ** 0.5 * l)
    px, py = s * w + t * l, s * w - t * l
    s0, t0 = np.floor(s).astype(int), np.floor(t).astype(int)
    key = np.full((n, n), -1, np.int64); edge = np.full((n, n), -1.0, np.float32)
    for ds in range(-1, 4):
        for dt in range(-2, 2):
            si, ti = s0 - ds, t0 - dt
            qx, qy = px - (si * w + ti * l), py - (si * w - ti * l)
            for which, (x0, x1, y0, y1) in enumerate(((0, l, 0, w), (l, l + w, w - l, w))):
                inside = (qx >= x0) & (qx < x1) & (qy >= y0) & (qy < y1)
                d = np.minimum(np.minimum(qx - x0, x1 - qx), np.minimum(qy - y0, y1 - qy)) - HB_J / 2
                k = ((si % HB_NX) * HB_NY + (ti % HB_NY)) * 2 + which
                key = np.where(inside, k, key); edge = np.where(inside, d, edge)
    return _paver_shade(rng, key, edge, HB_NX * HB_NY * 2)


def soldier_tile(n):
    """A soldier course: bricks side by side along u, each running the full width across v."""
    import numpy as np
    rng = np.random.default_rng(1908)
    nv = max(8, round(n * HB_STILE[1] / HB_STILE[0]))
    u = ((np.arange(n) + 0.5) / n * HB_STILE[0])[None, :].repeat(nv, 0)
    v = ((np.arange(nv) + 0.5) / nv * HB_STILE[1])[:, None].repeat(n, 1)
    i = np.floor(u / HB_P[0])
    qu, qv = u - i * HB_P[0], v
    edge = np.minimum(np.minimum(qu, HB_P[0] - qu), np.minimum(qv, HB_P[1] - qv)) - HB_J / 2
    return _paver_shade(rng, i.astype(np.int64) % HB_SN, edge.astype(np.float32), HB_SN)


def _save_tile(path, rgb_lin, h):
    import numpy as np
    ny, nx = h.shape
    c = np.clip(rgb_lin, 0, 1)
    srgb = np.where(c <= 0.0031308, c * 12.92, 1.055 * np.power(c, 1 / 2.4) - 0.055)
    for p_, arr in ((path, srgb), (path.replace(".png", "-height.png"), np.repeat(h[..., None], 3, -1))):
        img = bpy.data.images.new("paver tile", nx, ny, alpha=False)
        a = np.concatenate([np.round(arr * 255) / 255, np.ones((ny, nx, 1))], -1).astype(np.float32)
        img.pixels.foreach_set(a.ravel())
        img.filepath_raw = p_; img.file_format = "PNG"; img.save()
        bpy.data.images.remove(img)


def paver_mat(kind):
    """Clay paver material from the drawn tile: colour on Base Color (the web keeps it), height as bump."""
    path = os.path.join(ROOT, "exports", "aframe", "models", "paver-%s-%d-r%d.png" % (kind, HB_PX, HB_REV))
    if not os.path.exists(path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        _save_tile(path, *(herringbone_tile if kind == "herringbone" else soldier_tile)(HB_PX))
    m, nt, out = new_mat("Brick pavers %s" % kind)
    N, L = nt.nodes, nt.links
    t = N.new("ShaderNodeTexImage"); t.image = bpy.data.images.load(path, check_existing=True)
    t.interpolation = "Cubic"
    th = N.new("ShaderNodeTexImage"); th.image = bpy.data.images.load(path.replace(".png", "-height.png"), check_existing=True)
    th.image.colorspace_settings.name = "Non-Color"
    b = N.new("ShaderNodeBsdfPrincipled")
    b.inputs["Roughness"].default_value = 0.85
    bp = N.new("ShaderNodeBump"); bp.inputs["Strength"].default_value = 0.6; bp.inputs["Distance"].default_value = 0.004
    L.new(th.outputs[0], bp.inputs["Height"]); L.new(bp.outputs[0], b.inputs["Normal"])
    L.new(t.outputs[0], b.inputs["Base Color"]); L.new(b.outputs[0], out.inputs[0])
    m.diffuse_color = (0.5, 0.2, 0.12, 1)
    return m


MAT["paver"] = paver_mat("herringbone")
MAT["paver_edge"] = paver_mat("soldier")
PV = HB_P[1]                                  # the soldier course is one brick long


def plan_uvs(ob, fn):
    """UV 0 straight from the plan: fn(x, y) -> (u, v). The side faces sample 3 cm in from their edge, so the
    exposed edge of the paving shows the bricks' ends rather than a smear of joint."""
    me = ob.data
    lay = me.uv_layers.get("UVMap") or me.uv_layers.new(name="UVMap")
    for f in me.polygons:
        n = f.normal if abs(f.normal.z) < 0.5 else Vector((0, 0, 0))
        for li in f.loop_indices:
            v = me.vertices[me.loops[li].vertex_index].co
            lay.data[li].uv = fn(v.x - n.x * 0.03, v.y - n.y * 0.03)


def paved(name, x0, x1, y0, y1, z1, edges, along="y"):
    """A herringbone field (its spines along `along`) edged by a soldier course on the named sides (w e s n);
    the w and e courses run the full depth, the s and n ones fit between them. Plain boxes, one per piece:
    they unwrap and pack into the lightmap atlas cleanly."""
    fx0, fx1 = x0 + PV * ("w" in edges), x1 - PV * ("e" in edges)
    fy0, fy1 = y0 + PV * ("s" in edges), y1 - PV * ("n" in edges)
    TX, TY = HB_TILE
    SL = HB_STILE[0]
    f = build(name, MAT["paver"], C_SITE, lambda m: m.box(fx0, fx1, fy0, fy1, -0.1, z1))
    plan_uvs(f, (lambda x, y: (x / TX, y / TY)) if along == "y" else (lambda x, y: (y / TX, x / TY)))
    for e in edges:
        if e in "we":
            xa = x0 if e == "w" else x1 - PV
            o = build("%s border" % name, MAT["paver_edge"], C_SITE, lambda m: m.box(xa, xa + PV, y0, y1, -0.1, z1))
            plan_uvs(o, lambda x, y, xa=xa: (y / SL, (x - xa) / PV))
        else:
            ya = y0 if e == "s" else y1 - PV
            o = build("%s border" % name, MAT["paver_edge"], C_SITE, lambda m: m.box(fx0, fx1, ya, ya + PV, -0.1, z1))
            plan_uvs(o, lambda x, y, ya=ya: (x / SL, (y - ya) / PV))
    return f


# ------------------------------------------------------------------ site and slab
def site(mb):
    pass


ground = build("Ground", MAT["ground"], C_SITE, lambda m: m.poly(
    [(-150, -150, -0.1), (150, -150, -0.1), (150, 150, -0.1), (-150, 150, -0.1)]))
tile_uvs(build("Slab", MAT["terrazzo_floor"], C_SHELL, lambda m: m.box(X_W - WALL, X_E + WALL, -WALL, D + WALL, -0.1, 0)), TZ_TILE)
# the driveway apron; the patio: the covered porch and PATIO on past the gable frame, PATIO_SIDE wider than the
# building each side (so a walk wraps the furniture), in a PATIO_BAND planting band (aframe_patio.py). The south
# strip stops at the apron.
PATIO, PATIO_SIDE, PATIO_BAND = 24 * FT, 2.96, 3.0
APRON = (XO - WALL - 1.0, X_E + WALL + 1.0, -14, -WALL)
PATIO_R = (XO - WALL - PATIO, X_W - WALL, -WALL - PATIO_SIDE, D + WALL + PATIO_SIDE)
paved("Apron", *APRON, -0.03, "wesn")
paved("Patio", PATIO_R[0], PATIO_R[1], -WALL, PATIO_R[3], -0.01, "wn", along="x")
paved("Patio south", PATIO_R[0], APRON[0], PATIO_R[2], -WALL, -0.01, "ws", along="x")


def west_path(m):  # stepping stones from the patio's south edge, through the band, into the south-west garden
    for k in range(7):
        y1 = PATIO_R[2] - 0.35 - k * 0.9
        m.box(XO - 2.75, XO - 1.45, y1 - 0.6, y1, -0.1, -0.05)
build("Garden path", MAT["apron"], C_SITE, west_path)

# ------------------------------------------------------------------ roof
X0R, X1R = XO - WALL - ROV, X_E + WALL + ROV
Y0R, Y1R = -WALL - OV, D + WALL + OV
if OV == 0:   # no eave: the roof stops just inside the wall face and the cladding runs up to the roof surface
    Y0R, Y1R = -WALL + 0.01, D + WALL - 0.01
TOPUP = T_ROOF if OV == 0 else 0.0
roof_wood = build("Roof wood ceiling", MAT["wood"], C_ROOF,
                  lambda m: m.prism("x", X0R, X1R, chev(Y0R, Y1R, 0, T_WOOD, under, (YR, RIDGE))))
roof_black = build("Roof", MAT["roof"], C_ROOF,
                   lambda m: m.prism("x", X0R, X1R, chev(Y0R, Y1R, T_WOOD, T_ROOF, under, (YR, RIDGE))))


def fascias(m):
    for x0, x1 in ((X0R - 0.02, XO if ROV == 0 else X0R + 0.28), (X1R - 0.28, X1R + 0.02)):
        m.prism("x", x0, x1, chev(Y0R - 0.02, Y1R + 0.02, -0.03 if ROV == 0 else -0.16, T_ROOF + 0.02, under, (YR, RIDGE)))
build("Gable fascias", MAT["steel"], C_STEEL, fascias)

BAY_LINES = [LOUNGE_X - BAY_W / 2 + k * BAY_W for k in range(6)]


# ---- structure: steel rigid frames (about W12, constant depth: columns on the inside faces of the long
# walls, moment-connected knees, bolted ridge) on the bay lines, with end frames just inside the glass
# wall and the east wall. Between the frames, closely spaced wood joists (3x10 at 24" along the slope)
# span frame to frame, hung on the frames with their tops flush with the steel, so the steel reads as
# continuous black lines with the wood infilling each bay. The 2x6 T&G deck runs down the slope on top.
FD, FB, TF, TWEB = 0.406, 0.20, 0.016, 0.012  # frame depth (W16), flange width, flange and web thickness
CD = 0.26                                       # column depth (along y)
RW, RD = 0.075, 0.24                             # wood joist, 3x10
J_OC = 0.61                                      # joist spacing along the slope, 24"
ES_W, ES_D = 0.20, 0.25                          # steel eave strut (C10 class): width along the slope, depth
SL_W, SL_D, SL_OC = 0.042, 0.07, 0.067           # slat ceiling battens: width, depth, spacing
SL_U = RD + SL_D                                 # slat undersides, measured down from the deck: right under the joists
REVEAL = FD - SL_U                               # the slats sit this far up inside the frame depth (3-3/4")
FRAMES = sorted([X_W + 0.15] + [b for b in BAY_LINES if X_W + 1.5 < b < X_E - 1.5] + [X_E - 0.15])


def rt(y):  # top of the steel: right under the deck, flush with the joists
    return under(y)


def rb(y):  # frame rafter underside
    return rt(y) - FD / COS


def frame(m, x):
    ridge_t = RIDGE
    out = [(0.0, 0.0), (0.0, rt(0.0)), (YR, ridge_t), (D, rt(D)), (D, 0.0)]
    # inside corner of each knee: where the column's inside face meets the rafter's underside
    inn = [(D - CD, 0.0), (D - CD, rb(D - CD)), (YR, ridge_t - FD / COS), (CD, rb(CD)), (CD, 0.0)]
    m.prism("x", x - TWEB / 2, x + TWEB / 2, out + inn)                       # web
    for path in (out, inn):
        for (y0, z0), (y1, z1) in zip(path, path[1:]):
            m.beam((x, y0, z0), (x, y1, z1), FB, TF, (1, 0, 0))               # flanges
    for y in (CD / 2, D - CD / 2):
        m.box(x - 0.18, x + 0.18, y - 0.2, y + 0.2, 0, 0.025)                 # base plates
    m.box(x - FB / 2 - 0.01, x + FB / 2 + 0.01, YR - 0.02, YR + 0.02, ridge_t - FD / COS - 0.05, ridge_t - 0.01)  # ridge splice
rafter_obj = build("Steel rigid frames", MAT["steel"], C_STEEL, lambda m: [frame(m, x) for x in FRAMES])


def slope(side):
    """(eave height, eave y, slope length, up-slope tangent, inward normal) for side 1 (front) or -1 (back)."""
    e, y_e = (eF, 0.0) if side == 1 else (eB, D)
    run = (YR if side == 1 else D - YR) / COS
    return e, y_e, run, Vector((0, side * COS, SIN)), Vector((0, side * SIN, -COS))


def joist_stations(run):
    st, s = [], ES_W + 0.25
    while s < run - 0.12:
        st.append(s); s += J_OC
    return st


# joist spans: porch gable frame (XO) -> glass-end frame -> bay frames -> east-end frame -> east wall
SPANS = []
EB_T = 0.045                          # timber end board thickness
_lines = [(XO, EB_T + 0.002 if EDGE == "timber" else 0.0)] + [(x, FB / 2 + 0.005) for x in FRAMES] + [(X_E, 0.0)]
for (a, ha), (b, hb) in zip(_lines, _lines[1:]):
    if b - a > 0.3:
        SPANS.append((a + ha, b - hb))

# skylights: one per car bay, 4'-0" x 8'-0", centred in the bay, low on the north (back) slope over the
# work zone behind the lifts, washing the storage wall with light.
# Three joists are cut and hang on doubled trimmers that run down the slope at the sides of the opening.
SKY_W = 4 * FT
ST_B = joist_stations(slope(-1)[2])
SKY_K = next((k for k, st in enumerate(ST_B) if st >= 1.0), len(ST_B))   # low on the slope: over the work zone
SKY_S = (ST_B[SKY_K] + RW / 2, ST_B[SKY_K + 4] - RW / 2) if SKY_K + 4 < len(ST_B) else None
SKY_X = [(c - SKY_W / 2, c + SKY_W / 2) for c in BAYS] if SKY_S and not V["dormers"] else []


def segments(x0, x1, holes):
    segs = [(x0, x1)]
    for a, b in holes:
        nxt = []
        for s0, s1 in segs:
            if b <= s0 or a >= s1:
                nxt.append((s0, s1)); continue
            if a > s0: nxt.append((s0, a))
            if b < s1: nxt.append((b, s1))
        segs = nxt
    return segs


def joists(m, side):
    # with the slats, the joists stop 4 mm short of the slat tops, inside the black backing (no shared face)
    JD = RD - 0.004 if ARGS.ceiling.startswith("slats") else RD
    e, y_e, run, t, n = slope(side)
    sts = joist_stations(run)
    for k, s in enumerate(sts):
        p = Vector((0, y_e, e)) + t * s + n * (JD / 2)
        holes = [(a - RW, b + RW) for a, b in SKY_X] if side == -1 and SKY_X and SKY_K < k < SKY_K + 4 else []
        for x0, x1 in SPANS:
            if EDGE == "thin" and x0 < X_W - 0.01:
                continue          # porch bay: 3x6 T&G deck spans gable frame to glass frame, no joists
            for a, b in segments(x0, x1, holes):
                if b - a > 0.05:
                    m.beam((a, p.y, p.z), (b, p.y, p.z), RW, JD, t)
    if side == -1:   # doubled trimmers either side of each skylight, joist to joist
        for a, b in SKY_X:
            for xx in (a - RW, b + RW):
                p0 = Vector((xx, y_e, e)) + t * (sts[SKY_K] + RW / 2) + n * (JD / 2)
                p1 = Vector((xx, y_e, e)) + t * (sts[SKY_K + 4] - RW / 2) + n * (JD / 2)
                m.beam(p0, p1, 2 * RW, JD, (1, 0, 0))
def eave_struts(m):
    """Steel eave strut on each side, frame to frame, where the wall stops and the roof starts: it carries
    the bottom edge of the deck and the top of the wall back to the frames, and is the compression strut
    of the roof bracing. Top flush with the frames and joists; outside it hides behind the cladding."""
    for side in (1, -1):
        e, y_e, run, t, n = slope(side)
        p0 = Vector((0, y_e, e)) + t * (ES_W / 2) + n * (ES_D / 2)
        for a, b in zip(FRAMES, FRAMES[1:]):
            m.beam((a + FB / 2, p0.y, p0.z), (b - FB / 2, p0.y, p0.z), ES_W, ES_D, t)
        if EDGE != "thin":
            a0 = SPANS[0][0]   # the porch bay, out to the gable frame
            m.beam((a0, p0.y, p0.z), (FRAMES[0] - FB / 2, p0.y, p0.z), ES_W, ES_D, t)
build("Steel eave struts", MAT["steel"], C_STEEL, eave_struts)
purlin_front = build("Joists front", MAT["glulam"], C_ROOF, lambda m: joists(m, 1))
purlin_back = build("Joists back", MAT["glulam"], C_ROOF, lambda m: joists(m, -1))


def bracing(m):
    """Tension-rod X-bracing in two bays of the front (south) roof slope, in front of the ceiling: with the
    slats it runs in the reveal between the slat undersides and the frame undersides. The back slope, with
    the skylights, is braced by its plywood sheathing (under the standing seam) acting as a diaphragm."""
    pairs = [(FRAMES[i], FRAMES[i + 1]) for i in (1, len(FRAMES) - 3) if 0 < i < len(FRAMES) - 1]
    for side in (1,):
        e, y_e, run, t, n = slope(side)
        for x0, x1 in pairs:
            off = SL_U + REVEAL / 2 if SLATS else RD + 0.03
            a = Vector((0, y_e, e)) + t * 0.4 + n * off
            b = Vector((0, y_e, e)) + t * (run - 0.3) + n * off
            m.beam((x0 + 0.12, a.y, a.z), (x1 - 0.12, b.y, b.z), 0.022, 0.022, n)
            a2, b2 = a + n * 0.024, b + n * 0.024
            m.beam((x0 + 0.12, b2.y, b2.z), (x1 - 0.12, a2.y, a2.z), 0.022, 0.022, n)
build("Roof bracing rods", MAT["steel"], C_STEEL, bracing)

# ---- wood trim: skylight well linings and casings, window and door reveal liners, the datum band.
# Same timber as the slats; 3/4" boards.
MAT["trim"] = principled("Trim timber", (0.42, 0.24, 0.12), 0.45)
TRIM = MB()
TT = 0.019
SLU = SL_U if SLATS else 0.0     # ceiling underside below the deck, at the skylight wells

# ---- skylights: curb-mounted fixed units, 4'-0" x 8'-0": an insulated glass unit in a slim black aluminium
# frame with one cross bar, on a black steel curb; inside, a wood-lined well square to the roof from the curb
# down to the ceiling, and a 3-1/2" wood casing round it at the ceiling.
if SKY_X:
    e, y_e, run, t, n = slope(-1)
    up = -n
    s0, s1 = SKY_S
    sc, sk = MB(), MB()
    for a, b in SKY_X:
        xm = (a + b) / 2
        def P(s, off):
            return Vector((xm, y_e, e)) + t * s + up * off
        sc.beam(P(s0, 0.2), P(s1, 0.2), b - a, 0.8, (1, 0, 0))          # opening through deck and roof
        top = TW + TB                                                      # roof surface, normal offset
        cw, ch = 0.07, 0.14                                                # curb
        for xx in (a - cw / 2, b + cw / 2):
            p0, p1 = P(s0 - cw, top + ch / 2), P(s1 + cw, top + ch / 2)
            sk.beam((xx, p0.y, p0.z), (xx, p1.y, p1.z), cw, ch, (1, 0, 0))
        for ss in (s0 - cw / 2, s1 + cw / 2):
            q = P(ss, top + ch / 2)
            sk.beam((a, q.y, q.z), (b, q.y, q.z), cw, ch, t)
        zg = top + ch + 0.035                                              # glass, in its frame
        g = [P(s0 - 0.03, zg), P(s1 + 0.03, zg)]
        GLS = [(a - 0.03, g[0].y, g[0].z), (b + 0.03, g[0].y, g[0].z), (b + 0.03, g[1].y, g[1].z), (a - 0.03, g[1].y, g[1].z)]
        SKY_GLASS = globals().setdefault("SKY_GLASS", [])
        SKY_GLASS.append(GLS)
        zc = top + ch + 0.04                                               # black frame and cross bar
        for ss in (s0 - 0.045, s1 + 0.045):
            q = P(ss, zc)
            sk.beam((a - 0.075, q.y, q.z), (b + 0.075, q.y, q.z), 0.06, 0.05, t)
        q = P((s0 + s1) / 2, zc - 0.005)
        sk.beam((a - 0.03, q.y, q.z), (b + 0.03, q.y, q.z), 0.04, 0.04, t)
        for xx in (a - 0.045, b + 0.045):
            p0, p1 = P(s0 - 0.075, zc), P(s1 + 0.075, zc)
            sk.beam((xx, p0.y, p0.z), (xx, p1.y, p1.z), 0.06, 0.05, (1, 0, 0))
        dep = top + ch + SLU                                               # wood well lining, curb top to ceiling
        mid = (top + ch - SLU) / 2
        for xx in (a + TT / 2, b - TT / 2):
            p0, p1 = P(s0, mid), P(s1, mid)
            TRIM.beam((xx, p0.y, p0.z), (xx, p1.y, p1.z), TT, dep, (1, 0, 0))
        for ss in (s0 + TT / 2, s1 - TT / 2):
            q = P(ss, mid)
            TRIM.beam((a, q.y, q.z), (b, q.y, q.z), TT, dep, t)
        if SLATS:                                                          # casing at the ceiling
            cwd, zc2 = 0.09, -SLU - TT / 2
            for ss in (s0 - cwd / 2, s1 + cwd / 2):
                q = P(ss, zc2)
                TRIM.beam((a - cwd, q.y, q.z), (b + cwd, q.y, q.z), cwd, TT, t)
            for xx in (a - cwd / 2, b + cwd / 2):
                p0, p1 = P(s0, zc2), P(s1, zc2)
                TRIM.beam((xx, p0.y, p0.z), (xx, p1.y, p1.z), cwd, TT, (1, 0, 0))
    skc = sc.obj("cut skylights", None, C_TMP)
    cut([roof_wood, roof_black], skc)
    drop(skc)
    sk.obj("Skylight curbs", MAT["steel"], C_STEEL)


# ---- alternate ceiling: timber battens between the frames, after the client's reference. 1-5/8" x 2-3/4"
# battens at 2-5/8" (a 1" gap) run eave to ridge, parallel to the frames, fixed under the joists over a black
# acoustic backing that hides the joists and eave struts. The W16 frames drop 3-3/4" below them, so the
# lining sits recessed between the frames and the bracing rods run in that reveal, in front of it. Each
# batten follows the frame's profile: down the wall (set back the same 3-3/4" from the column faces) to a
# datum over the windows, round the knee and up the slope.
# slat datum: on the garage door heads (10'-0"), so the doors, the brick and the slats share one line
DATUM = DOOR_H if ARGS.ceiling.startswith("slats") else max(DOOR_H + 0.3, min(eF, eB) - 1.2)
# high windows on the back wall, one per bay: with the slats they sit in the slatted band over the datum
WIN_X = [(c - 1.54, c + 1.54) for c in DOORS]
WIN_SH = (DATUM + 0.1, min(4.0, eB - 0.42)) if ARGS.ceiling.startswith("slats") else None
if SLATS:
    MAT["slat"] = principled("Slat timber", (0.42, 0.24, 0.12), 0.5)
    MAT["acoustic"] = principled("Acoustic black", (0.012, 0.012, 0.012), 0.9)

    SLU_P = SL_U if EDGE != "thin" else SL_D + 0.02     # porch: battens tight under the deck with the thin edge
    XG0 = X_W - WALL / 2 - 0.1                            # the glass wall's head, where the porch ceiling stops
    XP0 = XO + (EB_T + 0.002 if EDGE == "timber" else 0.0)
    WF_P = SL_D + 0.012                                   # porch walls: battens on a black backing on the wall face
    # (spans, ceiling depth under the deck, wall-band face in from the wall, band bottom): inside the band
    # stops at the datum over the brick; on the porch it runs down the walls to the paving
    GROUPS = [([sp for sp in SPANS if sp[0] >= X_W - 0.01], SL_U, CD - REVEAL, DATUM),
              ([(XP0, XG0)], SLU_P, WF_P, 0.0)]

    def slat_ceiling(ms, mb):
        for side in (1, -1):
            e, y_e, run, t, n = slope(side)
            base = Vector((0, y_e, e))
            for spans, slu, wf, zb in GROUPS:
                band = zb is not None
                s_k = (wf - slu * SIN) / COS                               # knee: slat planes meet
                s_r = ((YR if side == 1 else D - YR) - slu * SIN) / COS    # ridge
                z_k = e + s_k * SIN - slu * COS
                sky = side == -1 and SKY_X and SKY_S and zb == DATUM
                if SLATS_LONG:   # battens along the building, frame to frame, stepping up the slope
                    s = s_k + SL_W / 2 + 0.006
                    while s < s_r - SL_W / 2:
                        c = base + t * s + n * (slu - SL_D / 2)
                        holes = SKY_X if sky and SKY_S[0] - 0.02 < s < SKY_S[1] + 0.02 else []
                        for x0, x1 in spans:
                            for a, b in segments(x0, x1, holes):
                                if b - a > 0.05:
                                    ms.beam((a, c.y, c.z), (b, c.y, c.z), SL_W, SL_D, t)
                        s += SL_OC
                # battens down the slope, eave to ridge, spaced along the building; split round the skylights
                for x0, x1 in ([] if SLATS_LONG else spans):
                    n_sl = max(1, int((x1 - x0 - 0.02) / SL_OC))
                    pad = (x1 - x0 - n_sl * SL_OC) / 2
                    for i in range(n_sl):
                        x = x0 + pad + (i + 0.5) * SL_OC
                        holes = [SKY_S] if sky and any(ha - SL_W / 2 < x < hb + SL_W / 2 for ha, hb in SKY_X) else []
                        for s0, s1 in segments(s_k, s_r, holes):
                            p0 = base + t * s0 + n * (slu - SL_D / 2)
                            p1 = base + t * s1 + n * (slu - SL_D / 2)
                            ms.beam((x, p0.y, p0.z), (x, p1.y, p1.z), SL_W, SL_D, (1, 0, 0))
                for x0, x1 in spans:                                       # backing on the slope
                    pieces = [(a, b, s_k, s_r) for a, b in segments(x0, x1, SKY_X if sky else [])]
                    if sky:
                        for ha, hb in SKY_X:
                            a, b = max(ha, x0), min(hb, x1)
                            if b > a:
                                pieces += [(a, b, s_k, SKY_S[0]), (a, b, SKY_S[1], s_r)]
                    for a, b, s0, s1 in pieces:
                        c = base + t * ((s0 + s1) / 2) + n * (slu - SL_D - 0.005)
                        mb.beam((a, c.y, c.z), (b, c.y, c.z), s1 - s0, 0.01, t)
                if not band:
                    continue
                face = y_e + side * wf                                     # the turn-down, set back from the wall face
                win = side == -1 and zb == DATUM and WIN_SH                # battens and backing stop round the windows
                for x0, x1 in spans:
                    if SLATS_LONG:
                        z = zb + SL_W / 2
                        while z < z_k - SL_W / 2:
                            hx = WIN_X if win and WIN_SH[0] - SL_W / 2 < z < WIN_SH[1] + SL_W / 2 else []
                            for a, b in segments(x0, x1, hx):
                                if b - a > 0.03:
                                    ms.box(a, b, *sorted((face, face - side * SL_D)), z - SL_W / 2, z + SL_W / 2)
                            z += SL_OC
                    n_sl = max(1, int((x1 - x0 - 0.02) / SL_OC))   # the same battens, straight down the wall
                    pad = (x1 - x0 - n_sl * SL_OC) / 2
                    for i in (range(0) if SLATS_LONG else range(n_sl)):
                        x = x0 + pad + (i + 0.5) * SL_OC
                        zs = [(zb, z_k + SL_D * SIN)]
                        if win and any(a - SL_W / 2 < x < b + SL_W / 2 for a, b in WIN_X):
                            zs = [(zb, WIN_SH[0]), (WIN_SH[1], z_k + SL_D * SIN)]
                        for za, zc in zs:
                            ms.box(x - SL_W / 2, x + SL_W / 2, *sorted((face, face - side * SL_D)), za, zc)
                    yb_ = sorted((face - side * (SL_D + 0.01), face - side * SL_D))
                    for a, b in segments(x0, x1, WIN_X if win else []):
                        mb.box(a, b, *yb_, zb, z_k + 0.1)
                    for a, b in (WIN_X if win else []):
                        a, b = max(a, x0), min(b, x1)
                        if b > a:
                            mb.box(a, b, *yb_, zb, WIN_SH[0]); mb.box(a, b, *yb_, WIN_SH[1], z_k + 0.1)
    sl, bk = MB(), MB()
    slat_ceiling(sl, bk)
    sl.obj("Ceiling slats", MAT["slat"], C_ROOF)
    bk.obj("Ceiling backing", MAT["acoustic"], C_ROOF)


# ---- furred walls: the inside face of both long walls is built out flush with the frame columns (the
# flanges stay 2 mm proud), so the columns read as black lines in the brick and the cabinetry runs
# unbroken in front of them. With the slats, the furring stops at the datum and the battens carry on.
def furring(side, cutters):
    y0, y1 = (0.0, CD - 0.002) if side == 1 else (D - CD + 0.002, D)
    if SLATS:
        prof = [(y0, 0), (y1, 0), (y1, DATUM), (y0, DATUM)]
    else:
        prof = [(y0, 0), (y1, 0), (y1, under(y1) - 0.002), (y0, under(y0) - 0.002)]
    f = build("Furred wall " + ("front" if side == 1 else "back"), MAT["walls"][ARGS.cladding], C_SHELL,
              lambda m: m.prism("x", X_W, X_E, prof))
    if cutters.v:
        c = cutters.obj("cut furring", None, C_TMP)
        cut([f], c); drop(c)
    return f


# ------------------------------------------------------------------ openings, doors, windows
GL, FR = MB(), MB()   # all glass, all black frames (built into objects at the end)
for q in globals().get("SKY_GLASS", []):
    GL.poly(q)


def opening_x_wall(cutters, y0, y1, x0, x1, z0, z1, transom=None):
    """Tall narrow black-framed opening in a wall running along x (y0..y1 thick)."""
    cutters.box(x0, x1, y0 - 0.2, y1 + 0.2, z0, z1)
    ym, t = (y0 + y1) / 2, 0.06
    for (a0, a1, b0, b1) in ((x0, x1, z0, z0 + t), (x0, x1, z1 - t, z1), (x0, x0 + t, z0, z1), (x1 - t, x1, z0, z1)):
        FR.box(a0, a1, y0 - 0.01, y1 + 0.01, b0, b1)
    for zt in (transom or []):
        FR.box(x0, x1, ym - 0.05, ym + 0.05, zt - 0.03, zt + 0.03)
    GL.poly([(x0, ym, z0), (x1, ym, z0), (x1, ym, z1), (x0, ym, z1)])


DOOR_RIG = {}          # door index -> how it moves, for the web export (Blender coordinates)
DOOR_OPEN_DEG = 95.0


def tilt_door(c, opened):
    """One-piece hydraulic glass door, 10'-0" x 10'-0": a black steel frame with three mullions, hinged at the
    head and lifted out and up on a hydraulic arm each side, so when open it is a glass canopy over the apron.
    No track inside, so nothing runs back under the ceiling over the lifts. The leaf (glass, and frame with
    its ram brackets) is built closed as its own object pivoting on the head, and turned open; the rams are
    their own object too, so the web viewer can move the leaf and draw the rams to follow."""
    GAP = 0.12                                                          # jamb to leaf: room for the ram
    L, R = c - DOOR_W / 2 + GAP, c + DOOR_W / 2 - GAP
    yh, zh = -WALL / 2, DOOR_H
    k = DOORS.index(c)
    def frame(th):
        dv = Vector((0, -math.sin(th), -math.cos(th)))                  # hinge -> bottom edge
        nv = Vector((0, math.cos(th), -math.sin(th)))                   # leaf's inner face (underside when open)
        return dv, nv
    th = math.radians(DOOR_OPEN_DEG if opened else 0.0)
    d0, n0 = frame(0.0)
    dvec, nvec = frame(th)
    def P(u, v, d=d0):
        return Vector((u, yh + d.y * v, zh + d.z * v))
    LG, LF, RM = MB(), MB(), MB()
    H = DOOR_H - 0.01
    LG.poly([P(L, 0.0), P(R, 0.0), P(R, H), P(L, H)])
    for v in (0.04, H - 0.04):
        LF.beam(P(L, v), P(R, v), 0.08, 0.09, d0)
    for i in range(5):
        u = min(max(L + i * (R - L) / 4, L + 0.04), R - 0.04)
        LF.beam(P(u, 0.0), P(u, H), 0.08, 0.09, (1, 0, 0))
    # Hydraulic rams: one each side, in the 120 mm gap between the steel jamb and the leaf, so they sit
    # inside the opening. As in the client's reference, they lie shallow under the open canopy: the barrel
    # pivots high on the jamb (7/10 of the door height) and the rod's clevis is on a bracket off the leaf's
    # side stile just past halfway out, so open, the ram runs at about 35 deg up to the canopy's underside.
    VA, ZB, NB = 0.55 * DOOR_H, 0.7 * DOOR_H, 0.07
    yb = -0.07
    def top(xs, d, n):
        return P(xs, VA, d) + n * NB
    rams = []
    for sgn in (-1, 1):
        jf = c + sgn * (DOOR_W / 2 - 0.02)                              # jamb inner face
        xs = c + sgn * (DOOR_W / 2 - 0.07)                              # ram centreline
        xl = c + sgn * (DOOR_W / 2 - GAP)                               # leaf edge
        a = Vector((xs, yb, ZB))
        b0 = top(xs, d0, n0)                                            # clevis, door closed
        b = top(xs, dvec, nvec)
        lc = (b0 - a).length                                            # closed length sets the barrel
        u = (b - a).normalized()
        lt = (b - a).length
        bar = lc - 0.14
        RM.tube(a, a + u * bar, 0.035)                                  # barrel
        if lt - bar > 0.30:
            st = min(bar - 0.10, lt - bar - 0.12)
            RM.tube(a + u * (bar - 0.06), a + u * (bar + st), 0.025)    # second stage
            RM.tube(a + u * (bar + st - 0.05), b, 0.014)                # chrome rod
        else:
            RM.tube(a + u * (bar - 0.06), b, 0.014)
        RM.tube(a - u * 0.05, a, 0.022)                                 # base eye
        lo, hi = sorted((jf, xs + sgn * 0.045))
        FR.box(lo, hi, yb - 0.05, yb + 0.05, ZB - 0.09, ZB + 0.09)      # pivot plate on the jamb
        FR.tube(Vector((jf, yb, ZB)), Vector((xs + sgn * 0.05, yb, ZB)), 0.011)
        LF.beam(P(xs + sgn * 0.04, VA) + n0 * 0.045, P(xl - sgn * 0.02, VA) + n0 * 0.045,
                0.10, 0.09, d0)                                         # clevis bracket off the stile
        LF.tube(Vector((b0.x + sgn * 0.045, b0.y, b0.z)), Vector((b0.x - sgn * 0.045, b0.y, b0.z)), 0.011)
        rams.append(dict(a=list(a), b=list(b0), bar=bar))
    hinge = Vector((c, yh, zh))
    for mb, nm, mat, col in ((LG, "glass", MAT["glass"], C_GLASS), (LF, "frame", MAT["steel"], C_STEEL)):
        o = mb.obj("Door %d %s" % (k, nm), mat, col)
        o.data.transform(Matrix.Translation(-hinge))
        o.location = hinge
        o.rotation_euler = (-th, 0, 0)
        o["move"] = "door%d" % k
    RM.obj("Door %d rams" % k, MAT["steel"], C_STEEL)["ram"] = k
    DOOR_RIG[k] = dict(x=c, hinge=list(hinge), open_deg=DOOR_OPEN_DEG, rams=rams, lounge=(k == 0))


def door(c):
    """Full-view glass sectional door, closed, 10'-0" x 9'-0", in the front wall plane."""
    if TILT:
        return tilt_door(c, DOORS.index(c) in DOOR_OPEN)
    L, R, y, t = c - DOOR_W / 2, c + DOOR_W / 2, -WALL / 2, 0.07
    GL.poly([(L, y, 0), (R, y, 0), (R, y, DOOR_H), (L, y, DOOR_H)])
    for k in range(5):
        z = k * DOOR_H / 4
        FR.box(L, R, y - 0.05, y + 0.05, max(0, z - t / 2), min(DOOR_H, z + t / 2))
        x = L + k * DOOR_W / 4
        FR.box(max(L, x - t / 2), min(R, x + t / 2), y - 0.05, y + 0.05, 0, DOOR_H)
    for x in (L + 0.03, R - 0.03):   # high-lift track: vertical to 12'-11", then back under the roof
        FR.box(x - 0.03, x + 0.03, CD + 0.02, CD + 0.1, DOOR_H, TRACK_TOP)
        FR.box(x - 0.03, x + 0.03, CD + 0.02, CD + DOOR_H + 0.4, TRACK_TOP - 0.06, TRACK_TOP)


def glazing(polypts, plane_y, verticals, top_fn, z0, transoms, xr):
    """Glass polygon in the plane y = plane_y, black mullions at x in verticals up to top_fn(x)."""
    GL.poly([(x, plane_y, z) for x, z in polypts])
    for x in verticals:
        FR.box(x - 0.035, x + 0.035, plane_y - 0.08, plane_y + 0.08, z0, top_fn(x))
    for h in transoms:
        xs = [xr[0] + (xr[1] - xr[0]) * k / 400 for k in range(401)]
        inside = [x for x in xs if top_fn(x) > h + 0.05]
        if inside:
            FR.box(inside[0], inside[-1], plane_y - 0.08, plane_y + 0.08, h - 0.035, h + 0.035)


# ---- west glass gable (the bookend)
xg = X_W - WALL / 2
GT = 0.25  # depth of the steel rake frame below the roof
GF = 0.03 if INSET else GT  # as in the photo, the outer frame is no deeper than the roof edge (about 10")
FG = 0.03 if ROV == 0 else 0.0   # the gable fascia's drop below the roof underside; the frame sits under it
build("West frame", MAT["steel"], C_STEEL, lambda m: (
    m.prism("x", XO - WALL - 0.02, XO, [(-WALL - 0.01, 0), (0, 0), (0, eF - FG), (-WALL - 0.01, eF - (WALL + 0.01) * TAN - FG)]),
    m.prism("x", XO - WALL - 0.02, XO, [(D, 0), (D + WALL + 0.01, 0), (D + WALL + 0.01, eB - (WALL + 0.01) * TAN - FG), (D, eB - FG)]),
    m.prism("x", XO - WALL - 0.02, XO, chev(0, D, -GF, -FG, under, (YR, RIDGE))) if GF > FG + 0.005 else None,
    m.box(XO - WALL - 0.02, XO, 0, D, 0, 0.14) if not INSET else None))
if INSET and EDGE == "portal":   # the porch gable frame drops to the full W16 portal profile, the same as the frames inside, so it
    # closes off the end of the ceiling build-up (deck, joists, backing, slats) with one clean steel edge
    def porch_portal(m):
        out = [(0.0, 0.0), (0.0, rt(0.0)), (YR, RIDGE), (D, rt(D)), (D, 0.0)]
        inn = [(D - CD, 0.0), (D - CD, rb(D - CD)), (YR, RIDGE - FD / COS), (CD, rb(CD)), (CD, 0.0)]
        m.prism("x", XO - WALL - 0.02, XO, out + inn)
    build("West frame portal", MAT["steel"], C_STEEL, porch_portal)
BU = (SL_U if SLATS else RD) / COS          # depth of the ceiling build-up under the deck, measured vertically
def end_board_profile():
    if not SLATS:
        return chev(0, D, -BU, -0.005, under, (YR, RIDGE))
    w = WF_P + 0.004
    return [(0, 0), (0, eF - 0.005), (YR, RIDGE - 0.005), (D, eB - 0.005), (D, 0), (D - w, 0),
            (D - w, under(D - w) - BU), (YR, RIDGE - BU), (w, under(w) - BU), (w, 0)]


if INSET and EDGE == "timber":   # thin frame; a wood end board, set back behind it, closes the build-up
    build("Gable end board", MAT["slat"] if SLATS else MAT["glulam"], C_ROOF,
          lambda m: m.prism("x", XO, XO + EB_T, end_board_profile()))
if INSET:   # the glass wall's head drops to just under the inside ceiling and closes the step to the porch soffit
    GT = BU + 0.08
NDIV, GK = 10, 7           # gable mullion panels; the door fills panel GK (0-based from the front)
GDOOR = (D * GK / NDIV, D * (GK + 1) / NDIV)   # glass pivot door: porch to lounge, one panel in from the bar
if INSET:   # the glass wall's own steel perimeter: sill, jambs at the side walls, rake under the roof
    build("Glass wall frame", MAT["steel"], C_STEEL, lambda m: (
        m.box(xg - 0.1, xg + 0.1, 0, GDOOR[0], 0, 0.14), m.box(xg - 0.1, xg + 0.1, GDOOR[1], D, 0, 0.14),
        m.box(xg - 0.1, xg + 0.1, 0, 0.12, 0, eF), m.box(xg - 0.1, xg + 0.1, D - 0.12, D, 0, eB),
        m.prism("x", xg - 0.1, max(xg + 0.1, FRAMES[0] - FB / 2), chev(0, D, -GT, 0.02, under, (YR, RIDGE)))))
GL.poly([(xg, 0, 0.14), (xg, GDOOR[0], 0.14), (xg, GDOOR[0], DOOR_H), (xg, GDOOR[1], DOOR_H), (xg, GDOOR[1], 0.14),
         (xg, D, 0.14), (xg, D, eB - GT), (xg, YR, RIDGE - GT), (xg, 0, eF - GT)])
for k in range(1, NDIV):
    y = D * k / NDIV
    FR.box(xg - 0.08, xg + 0.08, y - 0.035, y + 0.035, 0.0 if k in (GK, GK + 1) else 0.14, under(y) - GT + 0.01)
# the door: a 10'-0" full-height glass leaf in a slim black frame, pivoting under the transom, long pulls
ya, yb = GDOOR[0] + 0.045, GDOOR[1] - 0.045
GL.poly([(xg + 0.02, ya + 0.05, 0.06), (xg + 0.02, yb - 0.05, 0.06), (xg + 0.02, yb - 0.05, DOOR_H - 0.09),
         (xg + 0.02, ya + 0.05, DOOR_H - 0.09)])
for (p0, p1, q0, q1) in ((ya, yb, 0.01, 0.06), (ya, yb, DOOR_H - 0.09, DOOR_H - 0.04),
                         (ya, ya + 0.05, 0.01, DOOR_H - 0.04), (yb - 0.05, yb, 0.01, DOOR_H - 0.04)):
    FR.box(xg - 0.01, xg + 0.05, p0, p1, q0, q1)
for xh in (xg - 0.07, xg + 0.11):                                      # pulls both faces, latch side
    FR.box(xh - 0.012, xh + 0.012, yb - 0.17, yb - 0.145, 0.55, 1.95)
    for zz in (0.75, 1.75):
        FR.box(min(xh, xg) - 0.005, max(xh, xg + 0.04) + 0.005, yb - 0.163, yb - 0.152, zz - 0.01, zz + 0.01)
for h in (DOOR_H, 5.9, 9.0):
    if h < max(eF, eB) - GT:
        ya, yb = 0, D
    else:
        ya, yb = max(0, (h - eF + GT) / TAN), min(D, D - (h - eB + GT) / TAN)
    if yb - ya > 0.3:
        FR.box(xg - 0.08, xg + 0.08, ya, yb, h - 0.035, h + 0.035)

# ---- east gable: brick, with one tall slot under the ridge
east = build("East gable wall", MAT["walls"][ARGS.cladding], C_SHELL, lambda m: m.prism(
    "x", X_E, X_E + WALL, [(0, 0), (D, 0), (D, eB), (YR, RIDGE), (0, eF)]))
ec = MB()
ec.box(X_E - 0.2, X_E + WALL + 0.2, YR - 0.3, YR + 0.3, 0.0, RIDGE - 2.2)
t = 0.06
for (a0, a1, b0, b1) in ((YR - 0.3, YR + 0.3, 0, t), (YR - 0.3, YR + 0.3, RIDGE - 2.2 - t, RIDGE - 2.2),
                         (YR - 0.3, YR - 0.3 + t, 0, RIDGE - 2.2), (YR + 0.3 - t, YR + 0.3, 0, RIDGE - 2.2)):
    FR.box(X_E - 0.01, X_E + WALL + 0.01, a0, a1, b0, b1)
for zt in (DOOR_H, 5.9):
    FR.box(X_E + WALL / 2 - 0.05, X_E + WALL / 2 + 0.05, YR - 0.3, YR + 0.3, zt - 0.03, zt + 0.03)
GL.poly([(X_E + WALL / 2, YR - 0.3, 0), (X_E + WALL / 2, YR + 0.3, 0),
         (X_E + WALL / 2, YR + 0.3, RIDGE - 2.2), (X_E + WALL / 2, YR - 0.3, RIDGE - 2.2)])
ecut = ec.obj("cut east", None, C_TMP)
cut([east], ecut); drop(ecut)

# ---- back wall: high windows over the cabinetry
back = build("Back wall", MAT["walls"][ARGS.cladding], C_SHELL, lambda m: m.prism(
    "x", XO, X_E + WALL, [(D, 0), (D + WALL, 0), (D + WALL, eB - WALL * TAN + TOPUP), (D, eB)]))
bc = MB()
head = min(eB - WALL * TAN - 0.12, 3.9)
# high windows over the storage wall, one per bay between the frame columns: one opening of three lites
# split by two single mullions, sill above
# the 8'-0" cabinets
sill = 2.44 + 0.3
if SLATS:   # a ribbon in the slatted band, over the datum; the brick runs unbroken under it
    sill, head = WIN_SH
bf = MB()
if head - sill > 0.35:
    for c, (x0w, x1w) in zip(DOORS, WIN_X):   # one opening per bay, three lites split by two single mullions
        if True:
            opening_x_wall(bc, D, D + WALL, x0w, x1w, sill, head)
            for xm in (c - 0.513, c + 0.513):
                FR.box(xm - 0.03, xm + 0.03, D - 0.01, D + WALL + 0.01, sill + 0.06, head - 0.06)
            if not SLATS:
                bf.box(x0w, x1w, D - CD - 0.1, D + 0.1, sill - 0.03, head)
            yi = D - (CD - REVEAL) if SLATS else D - CD + 0.002           # wood liners from the slat (or brick) face
            yo = D - 0.005
            TRIM.box(x0w, x0w + TT, yi, yo, sill, head); TRIM.box(x1w - TT, x1w, yi, yo, sill, head)
            TRIM.box(x0w, x1w, yi, yo, head - TT, head)
            TRIM.box(x0w - 0.02, x1w + 0.02, yi - 0.035, yo, sill - 0.03, sill)          # sill with a nose
bcut = bc.obj("cut back", None, C_TMP)
cut([back], bcut); drop(bcut)
furring(-1, bf)

# ---- front wall and doors
for c in DOORS:
    door(c)

if not V["dormers"]:
    front = build("Front wall", MAT["walls"][ARGS.cladding], C_SHELL, lambda m: m.prism(
        "x", XO, X_E + WALL, [(-WALL, 0), (0, 0), (0, eF), (-WALL, eF - WALL * TAN + TOPUP)]))
    fc, ff = MB(), MB()
    top = DATUM if SLATS else eF - WALL * TAN - 0.15     # with the slats: the opening stops at the datum, no transoms
    for c in DOORS:
        L, R = c - DOOR_W / 2, c + DOOR_W / 2
        fc.box(L, R, -WALL - 0.2, 0.2, 0, top)
        ff.box(L, R, -0.1, CD + 0.1, 0, top)
        TRIM.box(L, L + TT, 0.01, CD - 0.002, 0, top); TRIM.box(R - TT, R, 0.01, CD - 0.002, 0, top)
        TRIM.box(L, R, 0.01, CD - 0.002, top - TT, top)
        FR.box(L - 0.04, R + 0.04, -WALL - 0.01, 0.01, DOOR_H, DOOR_H + 0.22)   # steel head
        for (a0, a1) in ((L - 0.04, L + 0.02), (R - 0.02, R + 0.04)):
            FR.box(a0, a1, -WALL - 0.01, 0.01, 0, top)
        if top > DOOR_H + 0.4:
            FR.box(L - 0.04, R + 0.04, -WALL - 0.01, 0.01, top - 0.06, top)
            glazing([(L, DOOR_H + 0.22), (R, DOOR_H + 0.22), (R, top), (L, top)], -WALL / 2,
                    [L + DOOR_W * k / 4 for k in (1, 2, 3)], lambda x: top, DOOR_H + 0.22, [], (L, R))
    fcut = fc.obj("cut front", None, C_TMP)
    cut([front], fcut); drop(fcut)
    furring(1, ff)
else:
    eD = V["eD"]
    wd = BAY_W - 0.2
    AD = eD + wd / 2 * TAN
    first_l, last_r = DOORS[0] - wd / 2, DOORS[-1] + wd / 2
    # front brick: piers between the doors to the dormer eave, the main wall at the two ends
    def front(m):
        edges = [X_W] + [x for c in DOORS for x in (c - DOOR_W / 2, c + DOOR_W / 2)] + [X_E + WALL]
        for k in range(0, len(edges), 2):
            a, b = edges[k], edges[k + 1]
            lo, hi = max(a, first_l), min(b, last_r)
            if hi > lo:
                m.box(lo, hi, -WALL, 0, 0, eD)
            if a < first_l:
                m.prism("x", a, first_l, [(-WALL, 0), (0, 0), (0, eF), (-WALL, eF - WALL * TAN)])
            if b > last_r:
                m.prism("x", last_r, b, [(-WALL, 0), (0, 0), (0, eF), (-WALL, eF - WALL * TAN)])
    build("Front wall", MAT["walls"][ARGS.cladding], C_SHELL, front)

    y_e = (eD - eF) / TAN                       # where the main ceiling reaches the dormer eave
    y_end = (AD + T_ROOF - eF) / TAN + 0.4      # dormer ridge runs into the main roof
    Y0D, ROVd = -WALL - 0.45, 0.16
    dw_wood, dw_roof, dw_fas, cheeks, dcut = MB(), MB(), MB(), MB(), MB()
    for c in DOORS:
        du = lambda x, c=c: eD + (wd / 2 - abs(x - c)) * TAN
        xa, xb = c - wd / 2 - ROVd, c + wd / 2 + ROVd
        dw_wood.prism("y", Y0D, y_end, chev(xa, xb, 0, T_WOOD, du, (c, AD)))
        dw_roof.prism("y", Y0D, y_end, chev(xa, xb, T_WOOD, T_ROOF, du, (c, AD)))
        dw_fas.prism("y", Y0D - 0.02, Y0D + 0.24, chev(xa - 0.02, xb + 0.02, -0.16, T_ROOF + 0.04, du, (c, AD)))
        dcut.prism("y", -4, D / 2, [(c - wd / 2, -1), (c + wd / 2, -1), (c + wd / 2, eD), (c, AD), (c - wd / 2, eD)])
        for x0 in (c - wd / 2, c + wd / 2 - 0.12):
            cheeks.prism("x", x0, x0 + 0.12, [(-WALL, under(-WALL) - 0.05), (y_e + 0.05, eD), (-WALL, eD)])
        # gable glazing over the door, and its steel frame
        L, R = c - DOOR_W / 2, c + DOOR_W / 2
        FR.prism("y", -WALL, 0, chev(c - wd / 2, c + wd / 2, -0.2, 0.02, du, (c, AD)))
        FR.box(L - 0.04, R + 0.04, -WALL - 0.01, 0.01, DOOR_H, DOOR_H + 0.2)
        FR.box(c - wd / 2, c + wd / 2, -WALL / 2 - 0.08, -WALL / 2 + 0.08, eD - 0.04, eD + 0.04)
        top = lambda x, du=du: du(x) - 0.19
        glazing([(L, DOOR_H + 0.2), (R, DOOR_H + 0.2), (R, eD), (c + wd / 2, eD), (c, AD - 0.2),
                 (c - wd / 2, eD), (L, eD)], -WALL / 2,
                [L + DOOR_W * k / 4 for k in range(5)], top, DOOR_H + 0.2, [], (L, R))
    dwood = dw_wood.obj("Dormer wood ceilings", MAT["wood"], C_ROOF)
    droof = dw_roof.obj("Dormer roofs", MAT["roof"], C_ROOF)
    dfas = dw_fas.obj("Dormer fascias", MAT["steel"], C_STEEL)
    cheeks.obj("Dormer cheeks", MAT["walls"][ARGS.cladding], C_SHELL)
    # cut the main roof open under each dormer, and trim the dormer roofs where they pass into it
    dc = dcut.obj("cut dormers", None, C_TMP)
    fcb = build("cut front eave", None, C_TMP, lambda m: m.box(first_l, last_r, -6, 0, -2, eD + 0.01))
    cut([roof_wood, roof_black, purlin_front], dc)
    cut([roof_wood, roof_black, purlin_front], fcb)
    interior = build("cut interior", None, C_TMP, lambda m: m.prism(
        "x", X_W - 5, X_E + 5, [(-6, -20), (D + 6, -20), (D + 6, under(D + 6)), (YR, RIDGE), (-6, under(-6))]))
    cut([dwood, droof, dfas], interior)
    for o in (dc, fcb, interior):
        drop(o)

if SLATS:   # wood datum band where the brick stops and the slats turn down, between the frame columns
    for y0d, y1d in ((CD - 0.002, CD + 0.035), (D - CD - 0.035, D - CD + 0.002)):
        cols = [(f - FB / 2 - 0.005, f + FB / 2 + 0.005) for f in FRAMES]
        if y0d > D / 2:   # back wall: the built-ins run up to the datum from the planter to the east wall
            cols.append((X_W + 0.75 - 0.01, X_E))
        for a, b in segments(X_W, X_E, cols):
            if b - a > 0.05:
                TRIM.box(a, b, y0d, y1d, DATUM - 0.05, DATUM)
TRIM.obj("Wood trim", MAT["trim"], C_PROG)
GL.obj("Glass", MAT["glass"], C_GLASS)
FR.obj("Mullions and frames", MAT["steel"], C_STEEL)


# ---- standing seams, modelled: 1-3/8" x 9/16" ribs at 18-3/4" (eight pans to a 12'-6" bay, set out from
# the bay lines so the seams line up with the frames and doors). Long walls and the east gable from the
# ground to the roof, stopping at the openings; the roof from eave to ridge, round the skylights; a ridge cap.
if ARGS.cladding == "seam" and not V["dormers"]:
    MAT["seam rib"] = principled("Standing seam rib", (0.02, 0.02, 0.022), 0.32, 0.6)
    SM = MB()
    PAN, RH, RW_ = BAY_W / 8, 0.035, 0.014
    xs = []
    k0 = math.ceil((XO + 0.12 - BAY_LINES[0]) / PAN)
    x = BAY_LINES[0] + k0 * PAN
    while x < X_E + WALL - 0.1:
        xs.append(x); x += PAN

    def wall_ribs(y_face, sgn, ztop, holes):
        """Vertical ribs on a long wall's outside face; holes: (x0, x1, z0, z1) openings to stop at."""
        for x in xs:
            spans = [(0.0, ztop)]
            for a, b, z0, z1 in holes:
                if a - RW_ < x < b + RW_:
                    spans = [(p, q) for p0, q0 in spans for p, q in ((p0, min(q0, z0)), (max(p0, z1), q0)) if q - p > 0.02]
            for z0, z1 in spans:
                SM.box(x - RW_ / 2, x + RW_ / 2, *sorted((y_face, y_face + sgn * RH)), z0, z1)

    holes_f = [(c - DOOR_W / 2 - 0.04, c + DOOR_W / 2 + 0.04, 0.0, top + 0.01) for c in DOORS]
    EV_D = 0.10                                  # eave trim drop below the roof edge; the wall ribs stop under it
    wall_ribs(-WALL, -1, eF - WALL * TAN + TOPUP - EV_D + 0.005, holes_f)
    holes_b = [(c - 1.55, c + 1.55, sill - 0.01, head + 0.01) for c in DOORS] if head - sill > 0.35 else []
    wall_ribs(D + WALL, 1, eB - WALL * TAN + TOPUP - EV_D + 0.005, holes_b)

    def eave_trim(m):
        """Black eave trim along each long wall: it caps the roof rib ends and the wall rib tops in one line."""
        for side in (1, -1):
            yw = -WALL if side == 1 else D + WALL                  # wall outside face
            yo, yi = yw - side * (RH + 0.012), yw + side * 0.06
            zt = under(yw) + T_ROOF
            ztop = lambda y: under(y) + T_ROOF + RH / COS + 0.012
            prof = [(yo, zt - EV_D), (yw, zt - EV_D), (yw, zt), (yi, under(yi) + T_ROOF), (yi, ztop(yi)), (yo, ztop(yo))]
            m.prism("x", XO - WALL - 0.025, X1R + 0.025, prof if side == 1 else prof[::-1])
    build("Eave trim", MAT["seam rib"], C_ROOF, eave_trim)
    # east gable: ribs along y, up to the underside of the fascia, round the tall slot
    ny = int((D - 0.3) / PAN / 2)
    for k in range(-ny, ny + 1):
        y = YR + k * PAN
        zt = under(y) - 0.03
        spans = [(0.0, zt)] if abs(y - YR) > 0.3 + RW_ else [(RIDGE - 2.2 + 0.01, zt)]
        for z0, z1 in spans:
            if z1 - z0 > 0.05:
                SM.box(X_E + WALL, X_E + WALL + RH, y - RW_ / 2, y + RW_ / 2, z0, z1)
    # roof: ribs down both slopes between the gable fascias, split round the skylight curbs
    sky_y = []
    if SKY_X:
        e_, ye_, r_, t_, n_ = slope(-1)
        ya, yb = (ye_ + t_.y * SKY_S[0], ye_ + t_.y * SKY_S[1])
        sky_y = [(min(ya, yb) - 0.2, max(ya, yb) + 0.2)]
    oz = T_ROOF + (RH / 2) / COS                 # rib centre line, measured vertically over the roof underside
    for x in xs:
        if not (XO + 0.02 < x < X1R - 0.3):
            continue
        for y0, y1 in ((Y0R, YR - 0.08), (YR + 0.08, Y1R)):
            segs_ = [(y0, y1)]
            if y0 > YR - 0.01 and any(a - 0.2 < x < b + 0.2 for a, b in SKY_X):
                segs_ = segments(y0, y1, sky_y)
            for a, b in segs_:
                if b - a > 0.05:
                    SM.beam((x, a, under(a) + oz), (x, b, under(b) + oz), RW_, RH, (1, 0, 0))
    build("Ridge cap", MAT["seam rib"], C_ROOF, lambda m: m.prism(
        "x", XO, X1R - 0.28, chev(YR - 0.16, YR + 0.16, T_ROOF + 0.002, T_ROOF + 0.045, under, (YR, RIDGE))))
    SM.obj("Standing seams", MAT["seam rib"], C_SHELL)

# ------------------------------------------------------------------ lifts and cars
def diamond_mat():
    """Aluminium-look diamond tread plate on the runway decks: raised lenses on a 1-1/4" grid, alternating
    direction cell to cell, in the lift's grey."""
    m, nt, out = new_mat("Lift diamond plate")
    N, L = nt.nodes, nt.links
    geo = N.new("ShaderNodeNewGeometry")
    sep = N.new("ShaderNodeSeparateXYZ"); L.new(geo.outputs["Position"], sep.inputs[0])
    def M(op, a, b=None, v=None):
        n = N.new("ShaderNodeMath"); n.operation = op
        L.new(a, n.inputs[0]) if not isinstance(a, float) else n.inputs[0].__setattr__("default_value", a)
        if b is not None:
            L.new(b, n.inputs[1])
        elif v is not None:
            n.inputs[1].default_value = v
        return n.outputs[0]
    u = M("MULTIPLY", sep.outputs[0], v=1 / 0.032)
    w = M("MULTIPLY", sep.outputs[1], v=1 / 0.032)
    fu, fv = M("SUBTRACT", M("FRACT", u), v=0.5), M("SUBTRACT", M("FRACT", w), v=0.5)
    chk = M("MODULO", M("ADD", M("FLOOR", u), M("FLOOR", w)), v=2.0)
    chk = M("ABSOLUTE", chk)
    s1, t1 = M("ADD", fu, fv), M("SUBTRACT", fu, fv)
    along = M("ADD", M("MULTIPLY", s1, M("SUBTRACT", 1.0, chk)), M("MULTIPLY", t1, chk))
    across = M("ADD", M("MULTIPLY", t1, M("SUBTRACT", 1.0, chk)), M("MULTIPLY", s1, chk))
    d = M("ADD", M("DIVIDE", M("ABSOLUTE", along), v=0.42), M("DIVIDE", M("ABSOLUTE", across), v=0.11))
    lens = M("GREATER_THAN", M("SUBTRACT", 1.0, d), v=0.0)
    b = N.new("ShaderNodeBsdfPrincipled")
    b.inputs["Base Color"].default_value = (0.30, 0.31, 0.32, 1)
    b.inputs["Metallic"].default_value = 0.8; b.inputs["Roughness"].default_value = 0.42
    bump = N.new("ShaderNodeBump"); bump.inputs["Strength"].default_value = 0.8
    bump.inputs["Distance"].default_value = 0.0025
    L.new(lens, bump.inputs["Height"]); L.new(bump.outputs[0], b.inputs["Normal"])
    L.new(b.outputs[0], out.inputs[0])
    m.diffuse_color = (0.42, 0.43, 0.44, 1)
    return m


# The four-post storage lifts, after the Rotary PP9P, built from their parts: formed-steel posts (a channel open
# to the inside, with the slotted lock ladder inside) on anchored base plates, top caps with the cable anchors;
# two box-section crossbeams on carriages that ride in the posts, with lock latches, sheaves and the four lift
# cables up to the caps; two channel runways with diamond-plate decks, raised tyre-guide edges, jack-rail lips,
# underside ribs, rear wheel stops and front approach ramps hanging from their hinges; the hydraulic cylinder
# in the driver's runway; the power unit (reservoir, pump, motor, push button) on the front driver's post with
# its hose up to the cylinder; three black drip trays between the runways; safety labels. All raised to 7'-0".
MAT.update(diamond=diamond_mat(),
           lift_k=principled("Lift black", (0.025, 0.025, 0.027), 0.45, 0.4),
           lift_ch=principled("Lift chrome", (0.8, 0.8, 0.82), 0.12, 1.0),
           lift_tray=principled("Lift drip tray", (0.02, 0.02, 0.022), 0.6),
           lift_dec=principled("Lift safety label", (0.85, 0.62, 0.02), 0.5),
           lift_res=principled("Lift reservoir", (0.75, 0.74, 0.70), 0.35))
LM = {k: MB() for k in ("lift", "lift_k", "lift_ch", "diamond", "lift_tray", "lift_dec", "lift_res")}


def _B(mb, x0, x1, y0, y1, z0, z1):
    mb.box(min(x0, x1), max(x0, x1), min(y0, y1), max(y0, y1), min(z0, z1), max(z0, z1))


RAMPS = []
LIFT_RIG = {}          # bay -> how its carriage, ramps and cables move, for the web export


def lift(c):
    """One Pro Park 9 Plus. The posts, power unit and labels are fixed (LM); the carriage (crossbeams, runways,
    drip trays, cylinder) is its own object per bay so it can come down, the front ramps hang on their own
    hinges, and the four cables run from the carriage to the post tops."""
    P, px, top, H = POST, LIFT["postX"], LIFT["top"], LIFT["postH"]
    yF, yR, rT, rC, rW = LIFT["yF"], LIFT["yR"], LIFT["runT"], LIFT["runC"], LIFT["runW"]
    bay = BAYS.index(c) + 1
    CM = {k: MB() for k in LM}                                        # the carriage, by material
    CB = MB()                                                          # cables
    sP, sK = LM["lift"], LM["lift_k"]
    LP, LK, LC, LD = CM["lift"], CM["lift_k"], CM["lift_ch"], CM["diamond"]
    zc1 = top - rT                    # crossbeam top, runway underside
    zc0 = zc1 - 0.19
    for sx in (-1, 1):
        xo, xi, xm = c + sx * (px + P / 2), c + sx * (px - P / 2), c + sx * px
        for yy in (yF, yR):
            _B(sP, xo - sx * 0.008, xo, yy - P / 2, yy + P / 2, 0.016, H)                    # post web
            for sy in (-1, 1):
                _B(sP, xi, xo, yy + sy * (P / 2 - 0.006), yy + sy * P / 2, 0.016, H)         # flanges
                _B(sP, xi, xi + sx * 0.006, yy + sy * (P / 2 - 0.028), yy + sy * P / 2, 0.016, H)   # return lips
            z = 0.40
            while z < H - 0.2:                                                             # slotted lock ladder
                _B(sK, xo - sx * 0.015, xo - sx * 0.008, yy - 0.03, yy + 0.03, z, z + 0.07)
                z += 0.10
            _B(sP, xm - 0.13, xm + 0.13, yy - 0.11, yy + 0.11, 0, 0.016)                       # base plate
            for ax_, ay_ in ((-1, -1), (-1, 1), (1, -1), (1, 1)):
                sK.cyl((xm + ax_ * 0.1, yy + ay_ * 0.08, 0.028), 0.011, 0.024, "z", 12)        # anchor nuts
            _B(sP, xi, xo, yy - P / 2 - 0.004, yy + P / 2 + 0.004, H, H + 0.012)               # top cap
            sK.cyl((xm - sx * 0.02, yy + 0.035, H + 0.03), 0.014, 0.036, "z", 12)             # cable anchor nut
            _B(LP, xi + sx * 0.012, xo - sx * 0.02, yy - (P / 2 - 0.012), yy + (P / 2 - 0.012),
               zc0 - 0.1, zc1 + 0.06)                                                          # carriage
            for sy in (-1, 1):                                                                 # UHMW slide pads
                _B(CM["lift_tray"], xi + sx * 0.02, xo - sx * 0.03, yy + sy * (P / 2 - 0.012),
                   yy + sy * (P / 2 - 0.007), zc0 - 0.08, zc0 - 0.02)
            _B(LK, xi, xi - sx * 0.09, yy - 0.055, yy + 0.055, zc1, zc1 + 0.10)                # lock latch housing
            LK.cyl((xi - sx * 0.05, yy - 0.103, (zc0 + zc1) / 2), 0.07, 0.016, "y", 28)       # cable sheave
            CB.cyl((xm - sx * 0.02, yy + 0.035, (zc1 + 0.06 + H) / 2), 0.0045, H - zc1 - 0.06, "z", 8)   # cable
        for yy in (yF, yR):
            pass
    for yy in (yF, yR):                                                                       # box crossbeams
        x0b, x1b = c - (px - P / 2) - 0.012, c + (px - P / 2) + 0.012
        for sy in (-1, 1):
            _B(LP, x0b, x1b, yy + sy * 0.094, yy + sy * 0.10, zc0, zc1)
        _B(LP, x0b, x1b, yy - 0.10, yy + 0.10, zc1 - 0.008, zc1)
        _B(LP, x0b, x1b, yy - 0.10, yy + 0.10, zc0, zc0 + 0.008)
    ry0, ry1 = yF - 0.16, yR + 0.16
    for sx in (-1, 1):                                                                        # runways
        xr = c + sx * rC
        xa, xb = xr - rW / 2, xr + rW / 2
        inner = xa if sx > 0 else xb
        _B(LD, xa, xb, ry0, ry1, top - 0.006, top)                                            # tread deck
        for xw in (xa, xb):
            k = 1 if xw == xa else -1
            _B(LP, xw, xw + k * 0.008, ry0, ry1, zc1, top + 0.032)                            # side walls, tyre guides
            _B(LP, xw, xw + k * 0.045, ry0, ry1, zc1, zc1 + 0.008)                            # bottom flanges
        _B(LP, inner, inner - sx * 0.035, ry0, ry1, top - 0.056, top - 0.048)                 # jack-rail / tray lip
        y = ry0 + 0.35
        while y < ry1 - 0.2:
            _B(LP, xa + 0.008, xb - 0.008, y - 0.004, y + 0.004, top - 0.05, top - 0.006)     # underside ribs
            y += 0.55
        _B(LP, xa, xb, ry1 - 0.008, ry1, zc1, top + 0.032)                                    # rear end plate
        _B(LP, xa + 0.01, xb - 0.01, ry1 - 0.11, ry1 - 0.098, top, top + 0.09)               # rear wheel stop
        _B(LP, xa + 0.01, xb - 0.01, ry1 - 0.16, ry1 - 0.11, top, top + 0.012)
        hz = top - 0.016                                                                      # front ramp, hanging
        LK.cyl((xr, ry0 - 0.012, hz), 0.017, rW - 0.01, "x", 16)                              # hinge
        dv = Vector((0, -math.cos(math.radians(84)), -math.sin(math.radians(84))))   # hanging close to plumb
        h0 = Vector((xr, ry0 - 0.012, hz))
        RD, RP = MB(), MB()
        RD.beam(h0, h0 + dv * 0.94, rW - 0.04, 0.012, (1, 0, 0))
        for xs_ in (xa + 0.016, xb - 0.016):
            RP.beam(Vector((xs_, h0.y, h0.z)), Vector((xs_, h0.y, h0.z)) + dv * 0.92, 0.008, 0.045, (1, 0, 0))
        rk = "ramp%d%s" % (bay, "L" if sx < 0 else "R")
        for mb_, mk_ in ((RD, "diamond"), (RP, "lift")):
            o_ = mb_.obj("Lift %d ramp %s %s" % (bay, "L" if sx < 0 else "R", mk_), MAT[mk_], C_PROG)
            o_.data.transform(Matrix.Translation(-h0)); o_.location = h0
            o_["move"] = rk
        RAMPS.append(dict(key=rk, hinge=list(h0), deg=84.0, len=0.94))
    # drip trays between the runways, sitting on the jack-rail lips
    ga, gb = c - (rC - rW / 2) + 0.004, c + (rC - rW / 2) - 0.004
    for yc in (CAR_Y - 1.42, CAR_Y, CAR_Y + 1.42):
        y0_, y1_ = yc - 0.68, yc + 0.68
        _B(CM["lift_tray"], ga + 0.03, gb - 0.03, y0_ + 0.03, y1_ - 0.03, top - 0.085, top - 0.079)
        for a0, a1, b0, b1 in ((ga, gb, y0_, y0_ + 0.03), (ga, gb, y1_ - 0.03, y1_),
                               (ga, ga + 0.03, y0_, y1_), (gb - 0.03, gb, y0_, y1_)):
            _B(CM["lift_tray"], a0, a1, b0, b1, top - 0.085, top - 0.044)
    # hydraulic cylinder in the driver's (west) runway, rod forward, with its sheave block
    xr = c - rC; zcy = zc1 + 0.05
    LK.tube((xr, yF + 0.5, zcy), (xr, yF + 2.2, zcy), 0.044, 28)
    LK.cyl((xr, yF + 0.5, zcy), 0.05, 0.05, "y", 28); LK.cyl((xr, yF + 2.2, zcy), 0.05, 0.05, "y", 28)
    LC.tube((xr, yF + 2.2, zcy), (xr, yF + 2.85, zcy), 0.019, 20)                              # chrome rod
    _B(LK, xr - 0.06, xr + 0.06, yF + 2.85, yF + 2.95, zcy - 0.045, zcy + 0.04)               # sheave block
    LK.cyl((xr, yF + 2.95, zcy), 0.055, 0.022, "z", 24)
    # power unit on the front face of the front driver's post
    xm, yfp = c - px, yF - P / 2
    _B(sP, xm - 0.09, xm + 0.09, yfp - 0.008, yfp, 0.98, 1.58)                                 # mounting plate
    _B(LM["lift_res"], xm - 0.08, xm + 0.08, yfp - 0.15, yfp - 0.008, 1.0, 1.30)              # reservoir
    sK.cyl((xm + 0.05, yfp - 0.12, 1.31), 0.016, 0.03, "z", 12)                                # filler cap
    _B(sK, xm - 0.065, xm + 0.065, yfp - 0.14, yfp - 0.01, 1.30, 1.37)                         # pump manifold
    sK.cyl((xm, yfp - 0.075, 1.50), 0.07, 0.26, "z", 32)                                       # motor
    sK.cyl((xm, yfp - 0.075, 1.635), 0.062, 0.012, "z", 32)
    for k in range(8):                                                                         # cooling fins
        sK.cyl((xm, yfp - 0.075, 1.40 + k * 0.025), 0.073, 0.006, "z", 32)
    _B(sK, xm + 0.045, xm + 0.10, yfp - 0.06, yfp - 0.008, 1.62, 1.74)                        # push-button station
    LM["lift_ch"].cyl((xm + 0.072, yfp - 0.064, 1.70), 0.011, 0.01, "y", 16)
    LM["lift_ch"].tube((xm - 0.065, yfp - 0.12, 1.335), (xm - 0.13, yfp - 0.16, 1.36), 0.006, 10)        # lowering lever
    _B(LM["lift_dec"], xm - 0.13, xm - 0.11, yfp - 0.17, yfp - 0.15, 1.35, 1.37)
    hose = [Vector((xm - 0.03, yfp - 0.12, 1.37)), Vector((xm - 0.03, yfp - 0.12, zc0 - 0.06)),
            Vector((xr, yfp - 0.12, zc0 - 0.06)), Vector((xr, yF + 0.3, zc0 - 0.06)), Vector((xr, yF + 0.45, zcy - 0.03))]
    sK.tube(hose[0], hose[1], 0.009, 12)                                                       # riser: fixed
    for h0_, h1_ in zip(hose[1:], hose[2:]):
        LK.tube(h0_, h1_, 0.009, 12)
    for sx in (-1, 1):                                                                        # safety labels
        _B(LM["lift_dec"], c + sx * px - 0.045, c + sx * px + 0.045, yfp - 0.0015, yfp - 0.0003, 1.75, 1.87)
    LC.tube((c - px + 0.30, yF - 0.10, zc0 + 0.05), (c - px + 0.30, yF - 0.22, zc0 + 0.05), 0.008, 10)   # lock release
    LC.tube((c - px + 0.30, yF - 0.22, zc0 + 0.05), (c - px + 0.45, yF - 0.22, zc0 + 0.05), 0.008, 10)
    _B(CM["lift_dec"], c - px + 0.38, c - px + 0.46, yF - 0.235, yF - 0.205, zc0 + 0.035, zc0 + 0.065)
    for k_, mb_ in CM.items():
        if mb_.v:
            mb_.obj("Lift %d carriage %s" % (bay, k_), MAT[k_], C_PROG)["move"] = "lift%d" % bay
    cb = CB.obj("Lift %d cables" % bay, MAT["lift_ch"], C_PROG)
    cb.data.transform(Matrix.Translation((0, 0, -H))); cb.location = (0, 0, H)
    cb["move"] = "cable%d" % bay
    LIFT_RIG[bay] = dict(x=c, top=top, drop=zc0 - 0.03, cable=dict(key="cable%d" % bay, z_top=H, z_bot=zc1 + 0.06),
                         ramps=RAMPS[:])
    RAMPS.clear()


for c in BAYS:
    lift(c)
for k, mb in LM.items():
    if mb.v:
        mb.obj("Lift " + k, MAT[k], C_PROG)

CARS = [("gt3-992", BAYS[0], 0.0), ("911-singer", BAYS[1], 0.0), ("930-turbo", BAYS[2], 0.0),
        ("911-classic", BAYS[3], 0.0), ("911-1964", BAYS[3], LIFT["top"])]


def block_car(name, cx, z0):
    def body(m):
        m.box(cx - 0.9, cx + 0.9, CAR_Y - 2.15, CAR_Y + 2.15, z0 + 0.2, z0 + 0.8)
        m.box(cx - 0.7, cx + 0.7, CAR_Y - 1.05, CAR_Y + 0.75, z0 + 0.8, z0 + 1.28)
    ob = build(name, MAT["clay"], C_PROG, body)
    bv = ob.modifiers.new("bevel", "BEVEL"); bv.width = 0.1; bv.segments = 3
    build(name + " wheels", MAT["tyre"], C_PROG, lambda m: [
        m.cyl((cx + sx * 0.72, CAR_Y + sy * 1.15, z0 + 0.32), 0.32, 0.24, "x") for sx in (-1, 1) for sy in (-1, 1)])


def import_glb(path, col):
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=path)
    new = [o for o in bpy.data.objects if o not in before]
    for o in new:
        for c in list(o.users_collection):
            c.objects.unlink(o)
        col.objects.link(o)
    return new


def place(objs, loc, rot_z=0.0, mat_fn=None):
    roots = [o for o in objs if o.parent is None or o.parent not in objs]
    pivot = bpy.data.objects.new("pivot", None)
    C_PROG.objects.link(pivot)
    for o in roots:
        o.parent = pivot
    pivot.location = loc
    pivot.rotation_euler = (0, 0, rot_z)
    for o in objs:
        if o.type == "MESH" and mat_fn:
            for i, s in enumerate(o.material_slots):
                nm = mat_fn(o, s.material)
                if nm:
                    o.material_slots[i].material = nm
    return pivot


def origin_to_foot(o):
    """Moves an object's origin to the middle of its footprint at its lowest point, leaving the object where it
    is (parent kept), so its gizmo sits on it rather than at the scene or file origin."""
    if o.type != "MESH" or o.data.users > 1 or not len(o.data.vertices):
        return
    bpy.context.view_layer.update()
    ws = [o.matrix_world @ Vector(c) for c in o.bound_box]
    pw = Vector(((min(c.x for c in ws) + max(c.x for c in ws)) / 2, (min(c.y for c in ws) + max(c.y for c in ws)) / 2,
                 min(c.z for c in ws)))
    pl = o.matrix_world.inverted() @ pw
    o.data.transform(Matrix.Translation(-pl))
    o.matrix_world = o.matrix_world @ Matrix.Translation(pl)


# Paint, one colour per car (the prepared GLBs name their materials by part: CarBody, CarDark, CarRim, CarGlass,
# CarLight, CarRubber), each over a clear coat.
PAINT = {"gt3-992": ("Guards red", (0.42, 0.014, 0.012), 0.0, 0.32),
         "911-singer": ("Oak green metallic", (0.035, 0.075, 0.05), 0.55, 0.3),
         "930-turbo": ("Black", (0.012, 0.012, 0.014), 0.0, 0.25),
         "911-classic": ("Slate grey metallic", (0.16, 0.17, 0.18), 0.6, 0.32),
         "911-1964": ("Bahama yellow", (0.72, 0.43, 0.05), 0.0, 0.32)}


def paint_mat(cid):
    name, col, metal, rough = PAINT.get(cid, ("Paint", (0.5, 0.5, 0.5), 0.0, 0.3))
    m = principled("Paint %s (%s)" % (name, cid), col, rough, metal)
    b = m.node_tree.nodes["Principled BSDF"]
    if "Coat Weight" in b.inputs:
        b.inputs["Coat Weight"].default_value = 1.0
        b.inputs["Coat Roughness"].default_value = 0.03
    return m


MAT.update(car_trim=principled("Car trim", (0.02, 0.02, 0.022), 0.5),
           car_rim=principled("Car wheels", (0.62, 0.62, 0.64), 0.28, 1.0),
           car_glass=principled("Car glass", (0.01, 0.012, 0.014), 0.05),
           car_lens=principled("Car lamps", (0.78, 0.78, 0.76), 0.12))


def car_mats(cid):
    body = paint_mat(cid)
    def f(o, m):
        n = (m.name if m else "").split(".")[0]
        return {"CarBody": body, "CarDark": MAT["car_trim"], "CarRim": MAT["car_rim"], "CarGlass": MAT["car_glass"],
                "CarLight": MAT["car_lens"], "CarRubber": MAT["tyre"]}.get(n)
    return f


IMPORTED = {}
for cid, cx, z0 in CARS:
    path = os.path.join(ROOT, "public", "cars", cid + ".glb")
    ok = False
    if not ARGS.blocks and os.path.exists(path):
        try:
            objs = import_glb(path, C_PROG)
            if objs:
                p = place(objs, (cx, CAR_Y, z0), 0.0, car_mats(cid))
                p.name = "Car " + cid
                p["car_id"] = cid
                ok = True
        except Exception as e:
            print("car import failed", cid, e)
    if not ok:
        block_car("Car " + cid, cx, z0)
    IMPORTED[cid] = ok

# ------------------------------------------------------------------ lounge: sectional facing the glass
LX_BACK = X_W + 3.65   # back of the sectional, toward the cars; it faces west, out to the garden
LY = D / 2 + 0.3
lounge_ok = False
lp = os.path.join(ROOT, "public", "furniture", "wells-lounge.glb")
if not ARGS.blocks and os.path.exists(lp):
    try:
        objs = import_glb(lp, C_PROG)
        if objs:
            def lm(o, m):
                n = (m.name if m else "")
                return {"Leather": MAT["leather"], "Rug": MAT["rug"], "Table": MAT["table"], "Legs": MAT["steel"]}.get(
                    n.split(".")[0])
            p = place(objs, (LX_BACK, LY, 0), math.pi, lm)
            p.name = "Wells lounge"
            for o in objs:
                origin_to_foot(o)                  # rug, sectional, etc.: gizmos on the pieces, not the file origin
            for _n, _dx in (("FURN_L1_Sofa", 0.475), ("SOFT_L1_Sofa", 0.475), ("FURN_L1_LivingRug", 0.409)):   # as the client set them
                _o = bpy.data.objects.get(_n)
                if _o:
                    _o.matrix_world = Matrix.Translation((_dx, 0, 0)) @ _o.matrix_world
            # the sectional is a frame and its cushions: hang the cushions on the frame so they move as one
            _fr, _cu = bpy.data.objects.get("FURN_L1_Sofa"), bpy.data.objects.get("SOFT_L1_Sofa")
            if _fr and _cu:
                bpy.context.view_layer.update()
                _mw = _cu.matrix_world.copy(); _cu.parent = _fr; _cu.matrix_world = _mw
                _fr.name = "Sectional"; _cu.name = "Sectional cushions"
            lounge_ok = True
    except Exception as e:
        print("lounge import failed", e)
if not lounge_ok:
    def sofa(m):
        m.box(LX_BACK - 0.88, LX_BACK, LY - 1.4, LY + 1.4, 0.08, 0.42)
        m.box(LX_BACK - 0.22, LX_BACK, LY - 1.4, LY + 1.4, 0.42, 0.72)
        m.box(LX_BACK - 1.55, LX_BACK - 0.88, LY + 0.46, LY + 1.4, 0.08, 0.42)
    build("Sectional (block)", MAT["leather"], C_PROG, sofa)
    build("Rug", MAT["rug"], C_PROG, lambda m: m.box(LX_BACK - 2.8, LX_BACK - 1.0, LY - 1.3, LY + 0.9, 0, 0.012))
    build("Coffee table", MAT["table"], C_PROG, lambda m: m.cyl((LX_BACK - 2.0, LY - 0.4, 0.2), 0.45, 0.4))

# CB2 Enyo 55" coffee table (VUUE), in place of the lounge model's table: a 55" x 36" x 12" black forest
# marble slab, 8-1/2" thick, on two plinth legs set in under its ends, its long side parallel to the sofa.
def forest_marble():
    """Polished black forest marble: near-black ground, drifting smoky clouds, bold white and gold veins."""
    m, nt, out = new_mat("Black forest marble")
    N, L = nt.nodes, nt.links
    tc = N.new("ShaderNodeTexCoord")
    wp = N.new("ShaderNodeTexNoise"); wp.inputs["Scale"].default_value = 1.6; wp.inputs["Detail"].default_value = 6.0
    L.new(tc.outputs["Object"], wp.inputs["Vector"])
    mx = N.new("ShaderNodeMix"); mx.data_type = "VECTOR"; mx.inputs[0].default_value = 0.25
    L.new(tc.outputs["Object"], mx.inputs[4]); L.new(wp.outputs["Color"], mx.inputs[5])
    def veins(scale, thr, rot, stretch):
        """Thin flowing vein lines: the ridges of a warped noise, drawn out along a diagonal."""
        mp = N.new("ShaderNodeMapping"); mp.inputs["Rotation"].default_value = rot
        mp.inputs["Scale"].default_value = (1.0, stretch, 1.0)
        L.new(mx.outputs[1], mp.inputs[0])
        n = N.new("ShaderNodeTexNoise"); n.inputs["Scale"].default_value = scale; n.inputs["Detail"].default_value = 10.0
        n.inputs["Roughness"].default_value = 0.62; n.inputs["Distortion"].default_value = 1.2
        L.new(mp.outputs[0], n.inputs["Vector"])
        d = N.new("ShaderNodeMath"); d.operation = "SUBTRACT"; d.inputs[1].default_value = 0.5
        L.new(n.outputs["Fac"], d.inputs[0])
        a = N.new("ShaderNodeMath"); a.operation = "ABSOLUTE"; L.new(d.outputs[0], a.inputs[0])
        r = N.new("ShaderNodeMapRange"); r.inputs[1].default_value = 0.0; r.inputs[2].default_value = thr
        r.inputs[3].default_value = 1.0; r.inputs[4].default_value = 0.0
        L.new(a.outputs[0], r.inputs[0])
        return r.outputs[0]
    v_white = veins(2.4, 0.010, (0.4, 0.3, 0.7), 3.5)
    v_gold = veins(1.5, 0.018, (0.3, 0.5, 0.75), 3.0)
    cl = N.new("ShaderNodeTexNoise"); cl.inputs["Scale"].default_value = 3.0; cl.inputs["Detail"].default_value = 8.0
    L.new(mx.outputs[1], cl.inputs["Vector"])
    base = N.new("ShaderNodeMix"); base.data_type = "RGBA"
    base.inputs[6].default_value = (0.010, 0.010, 0.011, 1); base.inputs[7].default_value = (0.055, 0.052, 0.05, 1)
    cr = N.new("ShaderNodeMapRange"); cr.inputs[1].default_value = 0.45; cr.inputs[2].default_value = 0.75
    L.new(cl.outputs["Fac"], cr.inputs[0]); L.new(cr.outputs[0], base.inputs[0])
    g = N.new("ShaderNodeMix"); g.data_type = "RGBA"; g.inputs[7].default_value = (0.50, 0.38, 0.22, 1)
    L.new(v_gold, g.inputs[0]); L.new(base.outputs[2], g.inputs[6])
    w = N.new("ShaderNodeMix"); w.data_type = "RGBA"; w.inputs[7].default_value = (0.78, 0.76, 0.72, 1)
    L.new(v_white, w.inputs[0]); L.new(g.outputs[2], w.inputs[6])
    b = N.new("ShaderNodeBsdfPrincipled"); b.inputs["Roughness"].default_value = 0.1
    b.inputs["Coat Weight"].default_value = 0.4
    L.new(w.outputs[2], b.inputs["Base Color"]); L.new(b.outputs[0], out.inputs[0])
    m.diffuse_color = (0.02, 0.02, 0.022, 1)
    return m


_old = bpy.data.objects.get("FURN_L1_CoffeeTable")
if _old:
    bpy.data.objects.remove(_old, do_unlink=True)
MAT["forest"] = forest_marble()
CT_C = (-10.56, 4.95) if lounge_ok else (LX_BACK - 2.0, LY - 0.4)
CT_L, CT_W, CT_H, CT_T = 55 * 0.0254, 36 * 0.0254, 12 * 0.0254, 8.5 * 0.0254
_ct = MB()
CT_DX = 0.508                                               # the client moved the table 1'-8" east, with the sofa
cx_, cy_ = CT_C[0] + CT_DX, CT_C[1]
_ct.box(cx_ - CT_W / 2, cx_ + CT_W / 2, cy_ - CT_L / 2, cy_ + CT_L / 2, CT_H - CT_T, CT_H)          # the slab
for sy in (-1, 1):                                                                                 # plinth legs
    yl = cy_ + sy * (CT_L / 2 - 0.13 - 0.1)
    _ct.box(cx_ - CT_W / 2 + 0.09, cx_ + CT_W / 2 - 0.09, yl - 0.1, yl + 0.1, 0, CT_H - CT_T)
_cto = _ct.obj("Enyo coffee table", MAT["forest"], C_PROG)
_bv = _cto.modifiers.new("Eased arris", "BEVEL"); _bv.width = 0.0025; _bv.segments = 2
origin_to_foot(_cto)

# Two West Elm Fillmore leather swivel chairs (34.6" w x 37.25" d x 37.1" h, seat 17", arms 21"): a fat,
# fully upholstered pod, an egg-shaped shell with a broad rounded back, soft rolled edges that fall in a
# smooth S from the back to low level arms and lower again at the front, a plump bullnosed seat cushion
# sitting proud of the front lip, a short dark column and a wide grey cone disc. They sit on the open
# south side of the table, turned in towards it.
def fillmore(mb_l, mb_b, mb_k, cx, cy, face):
    """Shell and cushion (mb_l leather), base (mb_b) and column (mb_k), at (cx, cy) facing `face`."""
    phi_ = math.atan2(face[0] - cx, -(face[1] - cy))
    R_ = Matrix.Rotation(phi_, 3, "Z"); T_ = Vector((cx, cy, 0))
    W_ = lambda p: tuple(T_ + R_ @ Vector(p))
    # outer body: a superellipsoid (rounded-square in plan, egg in section), sheared so the back reclines
    # below the equator a full round bowl, above it broad square shoulders, so the back is cut while the
    # shell is still wide and its top reads as a broad rounded arch, not a point
    A, B, ZC, Y0, SH = 0.44, 0.43, 0.56, 0.06, 0.13
    CB, CT, NB, NT = 0.35, 0.47, 2.4, 4.2            # bowl depth / back height, and their squareness
    NH, T = 2.6, 0.075                                # plan squareness, shell thickness
    def se(c, n):
        return math.copysign(abs(c) ** (2 / n), c)
    def S(th, ph):
        lo = math.cos(ph) >= 0
        n_, c_ = (NB, CB) if lo else (NT, CT)
        s = se(math.sin(ph), n_)
        z = ZC - c_ * se(math.cos(ph), n_)
        return Vector((A * s * se(math.sin(th), NH), Y0 + B * s * se(math.cos(th), NH) + SH * (z - ZC), z))
    def sm(a, b, x):
        t = min(1.0, max(0.0, (x - a) / (b - a))); return t * t * (3 - 2 * t)
    def H(th):                                         # rim height round the plan: back, arms, front
        u = abs(math.atan2(math.sin(th), math.cos(th)))
        return 0.94 - 0.43 * sm(0.0, 1.3, u) - 0.035 * sm(1.2, 2.2, u) - 0.12 * sm(2.2, math.pi, u)
    def ph_at(z):                                      # the section angle at height z
        n_, c_ = (NB, CB) if z <= ZC else (NT, CT)
        q = (ZC - z) / c_
        return math.acos(max(-1.0, min(1.0, math.copysign(abs(q) ** (n_ / 2), q))))
    E = 1e-3
    def frame(th, ph):
        p = S(th, ph)
        dth = S(th + E, ph) - S(th - E, ph); dph = S(th, ph + E) - S(th, ph - E)
        n = dth.cross(dph).normalized()
        if n.dot(p - Vector((0, Y0 + SH * (p.z - ZC), ZC))) < 0:
            n = -n
        tau = (dph - n * dph.dot(n)).normalized()
        return p, n, tau
    NU, NV, NL, PH0 = 112, 40, 10, 0.06
    ths = [2 * math.pi * i / NU for i in range(NU)]
    rows = []                                          # each row: one point per th
    rim = [frame(th, ph_at(H(th))) for th in ths]
    grid = [[frame(th, PH0 + (ph_at(H(th)) - PH0) * (j / (NV - 1))) for th in ths] for j in range(NV)]
    rows += [[g[0] for g in row] for row in grid]                                          # outside, up
    for k in range(1, NL):                                                                 # rolled lip
        a = math.pi * k / NL
        rows.append([p - n * (T / 2) + (n * math.cos(a) + tau * math.sin(a)) * (T / 2) for p, n, tau in rim])
    rows += [[p - n * T for p, n, tau in row] for row in reversed(grid)]                   # inside, down
    V, F = [], []
    for r in rows:
        V += [W_(p) for p in r]
    for r in range(len(rows) - 1):
        for i in range(NU):
            i2 = (i + 1) % NU
            F.append((r * NU + i, r * NU + i2, (r + 1) * NU + i2, (r + 1) * NU + i))
    pole = S(0, 0); po, pi_ = len(V), len(V) + 1
    V += [W_(pole), W_(pole + Vector((0, 0, T)))]
    last = (len(rows) - 1) * NU
    for i in range(NU):
        i2 = (i + 1) % NU
        F.append((i2, i, po)); F.append((last + i, last + i2, pi_))
    mb_l.solid(V, F)
    # seat cushion: a plump pad following the shell's inside at seat height, its bullnose standing proud
    # of the low front lip
    ZS = 0.40
    def cush_ring(th, scale, z):
        p = S(th, ph_at(ZS)); c = Vector((0, Y0 + SH * (ZS - ZC) - 0.01, 0))
        u = abs(math.atan2(math.sin(th), math.cos(th)))
        inset = T + 0.012 - 0.05 * sm(1.9, math.pi, u)     # tucked in at the back, proud at the front
        d = Vector((p.x - c.x, p.y - c.y, 0)); L = d.length
        d = d * ((L - inset) / L) * scale
        return (c.x + d.x, c.y + d.y, z)
    prof = [(0.80, 0.30), (0.93, 0.335), (0.985, 0.365), (1.0, 0.395), (0.99, 0.418), (0.955, 0.436),
            (0.88, 0.452), (0.70, 0.462), (0.40, 0.467)]
    V2, F2 = [], []
    for sc, z in prof:
        V2 += [W_(cush_ring(th, sc, z)) for th in ths]
    for r_ in range(len(prof) - 1):
        for i in range(NU):
            i2 = (i + 1) % NU
            F2.append((r_ * NU + i, r_ * NU + i2, (r_ + 1) * NU + i2, (r_ + 1) * NU + i))
    cc = Vector((0, Y0 + SH * (ZS - ZC) - 0.01, 0))
    c0, c1 = len(V2), len(V2) + 1
    V2 += [W_((cc.x, cc.y, 0.30)), W_((cc.x, cc.y, 0.468))]
    top = (len(prof) - 1) * NU
    for i in range(NU):
        i2 = (i + 1) % NU
        F2.append((i2, i, c0)); F2.append((top + i, top + i2, c1))
    mb_l.solid(V2, F2)
    # swivel: mounting plate under the shell, a short dark column and a wide grey cone disc
    bx, by = pole.x, pole.y
    zb = pole.z
    def lath(mb, prof_, seg=48):
        Vv, idx = [], []
        for r, z in prof_:
            if r < 1e-6:
                idx.append([len(Vv)]); Vv.append(W_((bx, by, z)))
            else:
                idx.append(list(range(len(Vv), len(Vv) + seg)))
                Vv += [W_((bx + r * math.cos(2 * math.pi * k / seg), by + r * math.sin(2 * math.pi * k / seg), z))
                       for k in range(seg)]
        Ff = []
        for a, b in zip(idx, idx[1:]):
            if len(a) == 1 and len(b) > 1:
                Ff += [(a[0], b[(k + 1) % seg], b[k]) for k in range(seg)]
            elif len(b) == 1 and len(a) > 1:
                Ff += [(a[k], a[(k + 1) % seg], b[0]) for k in range(seg)]
            elif len(a) > 1:
                Ff += [(a[k], a[(k + 1) % seg], b[(k + 1) % seg], b[k]) for k in range(seg)]
        mb.solid(Vv, Ff)
    lath(mb_k, [(0, zb - 0.02), (0.09, zb - 0.02), (0.10, zb - 0.01), (0.10, zb + 0.01), (0, zb + 0.01)])
    lath(mb_k, [(0, 0.05), (0.03, 0.05), (0.03, zb - 0.02), (0, zb - 0.02)], 32)
    lath(mb_b, [(0, 0.0), (0.335, 0.0), (0.34, 0.005), (0.335, 0.012), (0.25, 0.024), (0.12, 0.042),
                (0.055, 0.058), (0.04, 0.064), (0, 0.064)], 96)


def chair_leather():
    """Sesame aniline leather: warm tan with a darker mottle, fine pebble grain and a soft waxy sheen."""
    m, nt, out = new_mat("Fillmore leather")
    N, L = nt.nodes, nt.links
    b = N.new("ShaderNodeBsdfPrincipled")
    b.inputs["Sheen Weight"].default_value = 0.15; b.inputs["Coat Weight"].default_value = 0.12
    b.inputs["Coat Roughness"].default_value = 0.35
    tc = N.new("ShaderNodeTexCoord")
    nz = N.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 3.5; nz.inputs["Detail"].default_value = 4.0
    L.new(tc.outputs["Object"], nz.inputs["Vector"])
    mx = N.new("ShaderNodeMix"); mx.data_type = "RGBA"
    mx.inputs[6].default_value = (0.42, 0.20, 0.085, 1); mx.inputs[7].default_value = (0.29, 0.125, 0.05, 1)
    L.new(nz.outputs["Fac"], mx.inputs[0]); L.new(mx.outputs[2], b.inputs["Base Color"])
    rg = N.new("ShaderNodeMapRange"); rg.inputs[3].default_value = 0.34; rg.inputs[4].default_value = 0.52
    L.new(nz.outputs["Fac"], rg.inputs[0]); L.new(rg.outputs[0], b.inputs["Roughness"])
    vo = N.new("ShaderNodeTexVoronoi"); vo.inputs["Scale"].default_value = 900.0
    L.new(tc.outputs["Object"], vo.inputs["Vector"])
    bp = N.new("ShaderNodeBump"); bp.inputs["Strength"].default_value = 0.12; bp.inputs["Distance"].default_value = 0.0004
    L.new(vo.outputs["Distance"], bp.inputs["Height"]); L.new(bp.outputs[0], b.inputs["Normal"])
    L.new(b.outputs[0], out.inputs[0])
    m.diffuse_color = (0.38, 0.17, 0.07, 1)
    return m


MAT["chairleather"] = chair_leather()
MAT["chairbase"] = principled("Chair base grey", (0.30, 0.30, 0.30), 0.5, 0.3)
MAT["chaircol"] = principled("Chair column", (0.03, 0.03, 0.032), 0.4, 0.6)
_tc = (CT_C[0], CT_C[1])
_CHAIRS = []                                    # each chair is joined into one object once potted() exists, below
for _cx, _side in ((CT_C[0] - 0.55, "west"), (CT_C[0] + 0.55, "east")):
    _fl, _fb, _fk = MB(), MB(), MB(); _cy = CT_C[1] - CT_L / 2 - 0.9
    fillmore(_fl, _fb, _fk, _cx, _cy, _tc)
    _parts = []
    for _mb, _nm, _mk in ((_fl, "chair", "chairleather"), (_fb, "base", "chairbase"), (_fk, "column", "chaircol")):
        _o = _mb.obj("_fillmore " + _nm, MAT[_mk], C_PROG)
        _o.data.polygons.foreach_set("use_smooth", [True] * len(_o.data.polygons))
        try:
            _o.data.set_sharp_from_angle(angle=math.radians(50))
        except Exception:
            pass
        _o.data.update(); _parts.append(_o)
    _CHAIRS.append(("Fillmore chair (%s)" % _side, (_cx, _cy, 0.0), _parts))

# ------------------------------------------------------------------ storage walls
# The working garage's fit-out, from the site model's storage wall, re-laid for this building: the
# back wall is one 24"-deep cabinet run per bay, between the steel frame columns (now buried in the furred wall), running clean to
# dirty from the lounge east (bar and display, detailing, workbench, lockers and tall storage, car
# care); the wheel and tire rack, battery tenders and panel are on the east wall; an EV charger is
# on each frame column between the doors. Walnut fronts on black carcasses (the reveals read black),
# light stone tops, black steel slatwall, and LED strips.
def emit_mat(name, color, strength):
    m, nt, out = new_mat(name)
    e = nt.nodes.new("ShaderNodeEmission")
    e.inputs[0].default_value = (*color, 1); e.inputs[1].default_value = strength
    nt.links.new(e.outputs[0], out.inputs[0])
    return m


MAT.update(
    walnut=principled("Cabinet walnut", (0.20, 0.115, 0.06), 0.45),
    carcass=principled("Cabinet carcass", (0.018, 0.018, 0.02), 0.6),
    stone=principled("Stone top", (0.72, 0.70, 0.66), 0.25),
    graphite=principled("Graphite metal", (0.07, 0.072, 0.078), 0.35, 0.6),
    chrome=principled("Chrome", (0.8, 0.8, 0.8), 0.12, 1.0),
    hose=principled("Hose red", (0.35, 0.03, 0.02), 0.5),
    led=emit_mat("LED strip", (1.0, 0.82, 0.62), 12.0),
    screen=emit_mat("TV screen", (0.05, 0.08, 0.12), 0.8),
    fridge=emit_mat("Fridge light", (0.9, 0.92, 1.0), 2.5),
    towel=principled("Towels", (0.78, 0.76, 0.72), 0.95),
)
DB = D - CD                           # cabinet backs: the furred wall face, flush with the columns
CS_D, UP_D, TALL, CTR, TOE = 0.61, 0.35, 2.44, 0.914, 0.10
if SLATS:
    TALL = DATUM          # the built-ins rise to the slat datum (10'-0"), so they share its line
YF = DB - CS_D                         # cabinet face
SB = {k: MB() for k in ("walnut", "carcass", "stone", "graphite", "chrome", "hose", "led", "screen", "fridge",
                        "towel", "steel", "glass", "tyre")}


def cab(x0, x1, z0, z1, depth=CS_D, doors=2, toe=True, drawers=None, handle="v"):
    """Black carcass, walnut slab fronts with 6 mm reveals, black bar handles. drawers: row heights."""
    yf = DB - depth
    zb = z0 + (TOE if toe else 0)
    if toe:
        SB["carcass"].box(x0 + 0.03, x1 - 0.03, yf + 0.07, DB, z0, zb)
    SB["carcass"].box(x0, x1, yf + 0.02, DB, zb, z1)
    for xa in (x0, x1 - 0.019):                                           # walnut end panels
        SB["walnut"].box(xa, xa + 0.019, yf, DB, zb, z1)
    g = 0.003
    if drawers:
        z = zb
        for h in drawers:
            h = min(h, z1 - z)
            SB["walnut"].box(x0 + 0.019 + g, x1 - 0.019 - g, yf, yf + 0.02, z + g, z + h - g)
            SB["steel"].box((x0 + x1) / 2 - 0.15, (x0 + x1) / 2 + 0.15, yf - 0.025, yf, z + h - 0.06, z + h - 0.045)
            z += h
        return
    w = (x1 - x0 - 0.038) / doors
    for i in range(doors):
        a, b = x0 + 0.019 + i * w, x0 + 0.019 + (i + 1) * w
        SB["walnut"].box(a + g, b - g, yf, yf + 0.02, zb + g, z1 - g)
        hx = b - 0.05 if i % 2 == 0 else a + 0.05
        if handle == "v":
            hz0 = z1 - 0.45 if z1 - zb > 1.2 else (zb + 0.05 if zb > 1.0 else z1 - 0.3)
            SB["steel"].box(hx - 0.008, hx + 0.008, yf - 0.025, yf, hz0, hz0 + 0.25)


def stone_top(x0, x1, z=CTR, depth=CS_D, splash=0.0):
    SB["stone"].box(x0, x1, DB - depth - 0.025, DB, z - 0.03, z)
    if splash:
        SB["stone"].box(x0, x1, DB - 0.02, DB, z, z + splash)


def slatwall(x0, x1, z0, z1):
    SB["carcass"].box(x0, x1, DB - 0.01, DB, z0, z1)
    z = z0
    while z + 0.076 <= z1 + 0.001:
        SB["steel"].box(x0, x1, DB - 0.022, DB - 0.01, z + 0.006, z + 0.076)
        z += 0.0826


def led(x0, x1, y, z):
    SB["led"].box(x0, x1, y - 0.02, y, z - 0.008, z)


# one unbroken run from the lounge planter to the east wall, its modules changing on the column lines
_b = [X_W + 0.75] + FRAMES[1:-1] + [X_E]
segs = list(zip(_b, _b[1:]))
STORE = dict(zip(("bar", "detail", "bench", "storage", "care"), segs))

def lathe(mb, cx, cy, prof, seg=32):
    """Turned solid about a vertical axis at (cx, cy): prof is a closed (r, z) profile from axis to axis."""
    V, idx = [], []
    for r, z in prof:
        if r < 1e-6:
            idx.append([len(V)]); V.append((cx, cy, z))
        else:
            idx.append(list(range(len(V), len(V) + seg)))
            V += [(cx + r * math.cos(2 * math.pi * k / seg), cy + r * math.sin(2 * math.pi * k / seg), z) for k in range(seg)]
    F = []
    for a, b in zip(idx, idx[1:]):
        if len(a) == 1 and len(b) == 1:
            continue
        if len(a) == 1:
            F += [(a[0], b[(k + 1) % seg], b[k]) for k in range(seg)]
        elif len(b) == 1:
            F += [(a[k], a[(k + 1) % seg], b[0]) for k in range(seg)]
        else:
            F += [(a[k], a[(k + 1) % seg], b[(k + 1) % seg], b[k]) for k in range(seg)]
    mb.solid(V, F)


def sweep(mb, pts, r, seg=16):
    """A round tube along a polyline, rings set square to the path (ends capped)."""
    P = [Vector(p) for p in pts]; n = len(P)
    T = [((P[min(i + 1, n - 1)] - P[max(i - 1, 0)]).normalized()) for i in range(n)]
    ref = Vector((1, 0, 0)) if abs(T[0].x) < 0.9 else Vector((0, 1, 0))
    V = []
    e1 = (ref - T[0] * ref.dot(T[0])).normalized()
    for i in range(n):
        e1 = (e1 - T[i] * e1.dot(T[i])).normalized(); e2 = T[i].cross(e1)
        V += [P[i] + e1 * (r * math.cos(2 * math.pi * k / seg)) + e2 * (r * math.sin(2 * math.pi * k / seg)) for k in range(seg)]
    F = [tuple(range(seg - 1, -1, -1)), tuple(range((n - 1) * seg, n * seg))]
    F += [(i * seg + k, i * seg + (k + 1) % seg, (i + 1) * seg + (k + 1) % seg, (i + 1) * seg + k)
          for i in range(n - 1) for k in range(seg)]
    mb.solid(V, F)


# Photo-scanned plants (Quixel Megascans, free on Fab): each variant's LOD0 FBX is imported once, baked to metres,
# centred on its footprint with its base at z = 0, and given a material from the scan's own maps (colour,
# opacity, normal, roughness, a little translucency). The models live in exports/aframe/models/megascans.
MS_DIR = os.path.join(ROOT, "exports", "aframe", "models", "megascans")
_MS, _MSMAT, _MSH = {}, {}, {}


# gamma on V per scan = ln(0.12) / ln(mean leaf V), from the masked BaseColor means
MS_LIFT = dict(money_plant=0.44, bird_of_paradise=0.44, broadleaf_lady_palm=0.46, dragon_tree=0.66,
               snake_plant=0.53, taro=0.47, zz_plant=0.47)
MS_HUE = dict(zz_plant=0.22)       # this ZZ scan was shot bronze-leaved; turned to a glossy deep green (hue ~20 -> ~100 deg)


def ms_material(folder):
    if folder in _MSMAT:
        return _MSMAT[folder]
    m, nt, out = new_mat("Megascans " + folder.replace("_", " "))
    N, L = nt.nodes, nt.links
    def tex(kind, data=False):
        fs = sorted(f for f in glob.glob(os.path.join(MS_DIR, folder, "*_%s.jpg" % kind)) if "Billboard" not in f)
        if not fs:
            return None
        t = N.new("ShaderNodeTexImage"); t.image = bpy.data.images.load(fs[0], check_existing=True)
        if data:
            t.image.colorspace_settings.name = "Non-Color"
        return t
    b = N.new("ShaderNodeBsdfPrincipled"); b.inputs["Roughness"].default_value = 0.55
    bc, op, ro, nm, tr = tex("BaseColor"), tex("Opacity", True), tex("Roughness", True), tex("Normal", True), tex("Translucency")
    if bc:
        # Quixel shoot their plants very dark (leaf albedo near sRGB 15,24,2), tuned for game-engine exposure;
        # here they read as dead. Lift the value with a gamma on V (hue kept, the variegation kept, the baked
        # shadow eased) so each plant's mean leaf comes up to a living ~0.12, and take the saturation back a touch.
        g = MS_LIFT.get(folder, 0.5)
        hs = N.new("ShaderNodeSeparateColor"); hs.mode = "HSV"; L.new(bc.outputs[0], hs.inputs[0])
        pw = N.new("ShaderNodeMath"); pw.operation = "POWER"; L.new(hs.outputs[2], pw.inputs[0]); pw.inputs[1].default_value = g
        sat = N.new("ShaderNodeMath"); sat.operation = "MULTIPLY"; L.new(hs.outputs[1], sat.inputs[0]); sat.inputs[1].default_value = 0.85
        hu = N.new("ShaderNodeMath"); hu.operation = "ADD"; L.new(hs.outputs[0], hu.inputs[0])
        hu.inputs[1].default_value = MS_HUE.get(folder, 0.0)
        hf = N.new("ShaderNodeMath"); hf.operation = "FRACT"; L.new(hu.outputs[0], hf.inputs[0])
        hc = N.new("ShaderNodeCombineColor"); hc.mode = "HSV"
        L.new(hf.outputs[0], hc.inputs[0]); L.new(sat.outputs[0], hc.inputs[1]); L.new(pw.outputs[0], hc.inputs[2])
        L.new(hc.outputs[0], b.inputs["Base Color"])
    def red(t):                                          # Megascans pack the masks in the red channel
        sp = N.new("ShaderNodeSeparateColor"); L.new(t.outputs[0], sp.inputs[0]); return sp.outputs[0]
    if ro:
        L.new(red(ro), b.inputs["Roughness"])
    if nm:
        nmap = N.new("ShaderNodeNormalMap"); L.new(nm.outputs[0], nmap.inputs["Color"]); L.new(nmap.outputs[0], b.inputs["Normal"])
    sh = b.outputs[0]
    if tr:
        tl = N.new("ShaderNodeBsdfTranslucent"); L.new(tr.outputs[0], tl.inputs["Color"])
        mx = N.new("ShaderNodeMixShader"); mx.inputs[0].default_value = 0.25
        L.new(sh, mx.inputs[1]); L.new(tl.outputs[0], mx.inputs[2]); sh = mx.outputs[0]
    if op:
        tp = N.new("ShaderNodeBsdfTransparent"); mx2 = N.new("ShaderNodeMixShader")
        L.new(red(op), mx2.inputs[0]); L.new(tp.outputs[0], mx2.inputs[1]); L.new(sh, mx2.inputs[2]); sh = mx2.outputs[0]
    L.new(sh, out.inputs[0])
    m.diffuse_color = (0.16, 0.24, 0.10, 1)
    _MSMAT[folder] = m
    return m


def ms_mesh(folder, var):
    """The baked, centred mesh of one scan variant (None if the files are not there)."""
    key = (folder, var)
    if key in _MS:
        return _MS[key]
    fs = glob.glob(os.path.join(MS_DIR, folder, "*_Var%s_LOD0.fbx" % var))
    if not fs:
        _MS[key] = None
        return None
    before = set(bpy.data.objects)
    bpy.ops.import_scene.fbx(filepath=fs[0], use_image_search=False)
    new = [o for o in bpy.data.objects if o not in before]
    bpy.context.view_layer.update()
    src = next(o for o in new if o.type == "MESH")
    me = src.data.copy(); me.transform(src.matrix_world)
    stale = [mt for mt in me.materials if mt]
    me.materials.clear(); me.materials.append(ms_material(folder))
    for o in new:
        bpy.data.objects.remove(o, do_unlink=True)
    for mt in stale:
        if mt.users == 0:
            bpy.data.materials.remove(mt)
    xs = [v.co.x for v in me.vertices]; ys = [v.co.y for v in me.vertices]; zs_ = [v.co.z for v in me.vertices]
    z0_, zb_ = min(zs_), min(zs_) + 0.06 * (max(zs_) - min(zs_))      # centred on its stems where they leave
    base = [(x, y) for x, y, z in zip(xs, ys, zs_) if z <= zb_]          # the soil, not on the spread of its leaves
    bx_, by_ = sum(p[0] for p in base) / len(base), sum(p[1] for p in base) / len(base)
    me.transform(Matrix.Translation((-bx_, -by_, -z0_)))
    me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
    me.name = "Megascans %s %s" % (folder, var)
    _MS[key] = me; _MSH[key] = max(zs_) - min(zs_)
    return me


def ms_place(folder, var, loc, height=None, scale=1.0, rot=0.0):
    """An instance of a scan variant standing at loc, scaled to `height` (or by `scale`), turned by rot."""
    me = ms_mesh(folder, var)
    if me is None:
        return None
    s = scale if height is None else height / _MSH[(folder, var)]
    o = bpy.data.objects.new("Plant " + folder.replace("_", " "), me); C_PROG.objects.link(o)
    o.location = loc; o.rotation_euler = (0, 0, rot); o.scale = (s, s, s)
    return o


def ms_drape(folder, var, c, zr, zf, R, ang, s, rb=0.035, amax=1.35):
    """A trailing vine laid across a pot of rim radius R at rim height zr. Beyond the rim each vine bends over
    a radius rb and hangs (at amax from level), its lengths kept, so leaves turn with it instead of stretching;
    whatever reaches the shelf (zf) lies along it."""
    me0 = ms_mesh(folder, var)
    if me0 is None:
        return None
    me = me0.copy(); ca, sa = math.cos(ang), math.sin(ang); s0 = rb * amax
    for v in me.vertices:
        x, y, z = v.co.x * s, v.co.y * s, v.co.z * s
        x, y = x * ca - y * sa, x * sa + y * ca
        d = math.hypot(x, y)
        if d <= R:
            v.co = (c[0] + x, c[1] + y, zr + z); continue
        ux, uy = x / d, y / d; t = d - R
        if t <= s0:
            a = t / rb; out, dn = rb * math.sin(a), rb * (1 - math.cos(a))
        else:
            a = amax; out = rb * math.sin(amax) + (t - s0) * math.cos(amax); dn = rb * (1 - math.cos(amax)) + (t - s0) * math.sin(amax)
        rr = R + out + z * math.sin(a); zz = zr - dn + z * math.cos(a)
        if zz < zf:
            rr += (zf - zz); zz = zf + z * 0.3
        v.co = (c[0] + ux * rr, c[1] + uy * rr, zz)
    o = bpy.data.objects.new("Plant " + folder.replace("_", " "), me); C_PROG.objects.link(o)
    return o


def potted(name, origin, parts, col=None):
    """Joins a plant, its pot and its soil into one object whose origin sits at the pot's foot, so each potted
    plant selects, moves and turns as a single piece. parts: objects, or (MB, material, smooth) tuples."""
    col = col or C_PROG
    inv = Matrix.Translation(Vector(origin)).inverted()
    shared = set(_MS.values())
    mats, bm = [], bmesh.new()
    for p in parts:
        if p is None:
            continue
        if isinstance(p, tuple):
            mb, mat, smooth = p
            if not mb.f:
                continue
            p = mb.obj("_potted", mat, col)
            if smooth:
                p.data.polygons.foreach_set("use_smooth", [True] * len(p.data.polygons))
        me = p.data.copy(); me.transform(inv @ p.matrix_basis)          # unparented, and matrix_world is stale until an update
        while len(me.uv_layers) > 1:
            me.uv_layers.remove(me.uv_layers[-1])
        if me.uv_layers:
            me.uv_layers[0].name = "UVMap"
        else:
            me.uv_layers.new(name="UVMap")        # every part carries the layer, or the scan's UVs are dropped
        remap = []
        for m in me.materials:
            if m not in mats:
                mats.append(m)
            remap.append(mats.index(m))
        if remap:
            idx = [0] * len(me.polygons); me.polygons.foreach_get("material_index", idx)
            me.polygons.foreach_set("material_index", [remap[min(i, len(remap) - 1)] for i in idx])
        bm.from_mesh(me); bpy.data.meshes.remove(me)
        src = p.data; bpy.data.objects.remove(p, do_unlink=True)
        if src not in shared and src.users == 0:
            bpy.data.meshes.remove(src)
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    for m in mats:
        me.materials.append(m)
    ob = bpy.data.objects.new(name, me); col.objects.link(ob); ob.location = origin
    return ob


def gravel_mat():
    """Pea gravel top-dressing (about 3/8"): rounded stones in mixed warm greys, tans and a few near-blacks, each
    its own colour, domed, with dark gaps between. Laid on the soil surface of every pot and the planter."""
    m, nt, out = new_mat("Pea gravel")
    N, L = nt.nodes, nt.links
    tc = N.new("ShaderNodeTexCoord")
    vc = N.new("ShaderNodeTexVoronoi"); vc.inputs["Scale"].default_value = 95.0; vc.inputs["Randomness"].default_value = 0.9
    ve = N.new("ShaderNodeTexVoronoi"); ve.feature = "DISTANCE_TO_EDGE"; ve.inputs["Scale"].default_value = 95.0
    ve.inputs["Randomness"].default_value = 0.9
    for v in (vc, ve):
        L.new(tc.outputs["Object"], v.inputs["Vector"])
    sp = N.new("ShaderNodeSeparateColor"); L.new(vc.outputs["Color"], sp.inputs[0])
    r = N.new("ShaderNodeValToRGB"); L.new(sp.outputs[0], r.inputs[0]); cr = r.color_ramp
    cr.elements[0].position = 0.0; cr.elements[0].color = (0.04, 0.038, 0.036, 1)
    cr.elements[1].position = 1.0; cr.elements[1].color = (0.5, 0.44, 0.36, 1)
    for pos, col in ((0.18, (0.16, 0.15, 0.14, 1)), (0.45, (0.3, 0.28, 0.25, 1)), (0.75, (0.38, 0.33, 0.26, 1))):
        e = cr.elements.new(pos); e.color = col
    gap = N.new("ShaderNodeMapRange"); L.new(ve.outputs["Distance"], gap.inputs[0])
    gap.inputs[1].default_value = 0.0; gap.inputs[2].default_value = 0.12
    dk = N.new("ShaderNodeMix"); dk.data_type = "RGBA"; L.new(gap.outputs[0], dk.inputs[0])
    dk.inputs[6].default_value = (0.012, 0.01, 0.008, 1); L.new(r.outputs[0], dk.inputs[7])
    dome = N.new("ShaderNodeMath"); dome.operation = "SQRT"; L.new(gap.outputs[0], dome.inputs[0])
    bp = N.new("ShaderNodeBump"); bp.inputs["Strength"].default_value = 0.9; bp.inputs["Distance"].default_value = 0.004
    L.new(dome.outputs[0], bp.inputs["Height"])
    b = N.new("ShaderNodeBsdfPrincipled"); b.inputs["Roughness"].default_value = 0.6
    L.new(dk.outputs[2], b.inputs["Base Color"]); L.new(bp.outputs[0], b.inputs["Normal"]); L.new(b.outputs[0], out.inputs[0])
    m.diffuse_color = (0.3, 0.28, 0.25, 1)
    return m


def stones_mat():
    """Loose stones on the gravel: the same mix, one colour per stone (random per island)."""
    m, nt, out = new_mat("Gravel stones")
    N, L = nt.nodes, nt.links
    g = N.new("ShaderNodeNewGeometry")
    r = N.new("ShaderNodeValToRGB"); L.new(g.outputs["Random Per Island"], r.inputs[0]); cr = r.color_ramp
    cr.elements[0].color = (0.035, 0.033, 0.032, 1); cr.elements[1].color = (0.52, 0.46, 0.38, 1)
    for pos, col in ((0.2, (0.15, 0.14, 0.13, 1)), (0.5, (0.3, 0.28, 0.25, 1)), (0.78, (0.4, 0.35, 0.28, 1))):
        e = cr.elements.new(pos); e.color = col
    b = N.new("ShaderNodeBsdfPrincipled"); b.inputs["Roughness"].default_value = 0.45
    L.new(r.outputs[0], b.inputs["Base Color"]); L.new(b.outputs[0], out.inputs[0])
    return m


MAT.update(gravel=gravel_mat(), stones=stones_mat())
_CHAIR_SET = {"Fillmore chair (west)": ((-10.743, 6.314), -2.009),      # where the client set them in the model
              "Fillmore chair (east)": ((-10.01, 3.352), -1.042)}
for _nm, _org, _parts in _CHAIRS:               # each lounge chair one object, origin at the centre of its base
    _o = potted(_nm, _org, _parts)
    if _nm in _CHAIR_SET:
        (_x, _y), _r = _CHAIR_SET[_nm]; _o.location = (_x, _y, 0.0); _o.rotation_euler = (0, 0, _r)


# A. Library, in the lounge bay, after the client's reference: one oak wall, oak backs, continuous stiles on a
#    2'-7" module. Doored cabinets at the bottom (3'-1") and the top, three rows of open cubbies between, styled
#    sparsely: a few books upright and stacked, vases, a sculpture, a small lamp. Up to the wood datum band.
MAT.update(oak=principled("Library oak", (0.44, 0.29, 0.17), 0.5),
           book_w=principled("Book white", (0.72, 0.70, 0.66), 0.8),
           book_k=principled("Book black", (0.02, 0.02, 0.022), 0.6),
           book_t=principled("Book terracotta", (0.42, 0.12, 0.07), 0.7),
           vase=principled("Vase glaze", (0.16, 0.07, 0.04), 0.2),
           vase_g=principled("Vase green", (0.10, 0.22, 0.06), 0.15),
           lamp=emit_mat("Lamp glow", (1.0, 0.75, 0.5), 6.0))
for k in ("oak", "book_w", "book_k", "book_t", "vase", "vase_g", "lamp"):
    SB[k] = MB()
x0, x1 = STORE["bar"]
x1 -= 0.003
LB_D, ST, SH = CS_D, 0.022, 0.022             # depth (the lowers' 2'-0", flush with the kitchen), stile and shelf
ZL = TALL                                     # top: the slat datum (or 8'-0" with the joist ceiling)
Z_B, Z_T = 0.95, ZL - 0.72                    # top of the base doors, underside of the top doors
nmod = max(2, round((x1 - x0) / 0.79))
mw = (x1 - x0) / nmod
yL = DB - LB_D
SB["oak"].box(x0, x1, DB - 0.012, DB, 0, ZL)                                   # oak back
SB["carcass"].box(x0 + 0.02, x1 - 0.02, yL + 0.06, DB, 0, TOE)                 # toe kick
for k in range(nmod + 1):                                                      # continuous stiles
    xx = min(max(x0 + k * mw, x0 + ST / 2), x1 - ST / 2)
    SB["oak"].box(xx - ST / 2, xx + ST / 2, yL, DB, 0, ZL)
rows = [Z_B + (Z_T - Z_B) * j / 3 for j in range(4)]
XP = x0 + (nmod - 1) * mw                                                      # the last bay holds a picture
for z in [TOE] + rows + [ZL - SH]:                                             # shelves and carcass decks
    SB["oak"].box(x0, XP if z in rows[1:3] else x1, yL + 0.01, DB, z, z + SH)
for k in range(nmod):
    a, b = x0 + k * mw + ST / 2, x0 + (k + 1) * mw - ST / 2
    for z0, z1 in ((TOE + SH, Z_B), (Z_T + SH, ZL)):                           # doors, push-to-open
        SB["oak"].box(a + 0.003, b - 0.003, yL - 0.002, yL + 0.018, z0 + 0.003, z1 - 0.003)
# The client's motorsport library: twenty books at their real sizes (approx.), with covers and spines from
# exports/aframe/art/book-atlas.png (typographic stand-ins, made by make_book_covers.py there). Most stand
# spine-out in short runs against a black bookend; five key titles face out at eye level on small black
# stands, cover to the room; Le Mans Panoramic lies flat. Vases, a sculpture and lamps fill the gaps.
_BK = json.load(open(os.path.join(ROOT, "exports", "aframe", "art", "book-atlas.json"), encoding="utf-8"))
BV, BF, BU = [], [], []


def book(bid, M, o):
    """One book; local x = thickness (front cover at x = T), y = spine (0) to fore-edge, z = height."""
    b = _BK["books"][str(bid)]; T, W, H, uv = b["T"], b["W"], b["H"], b["uv"]
    def face(org, a, c, r):
        i = len(BV)
        for p_, (u, v) in ((org, (r[0], r[1])), (org + a, (r[2], r[1])), (org + a + c, (r[2], r[3])), (org + c, (r[0], r[3]))):
            BV.append(Vector(o) + M @ p_); BU.append((u, v))
        BF.append((i, i + 1, i + 2, i + 3))
    X, Y, Z, O = Vector((T, 0, 0)), Vector((0, W, 0)), Vector((0, 0, H)), Vector((0, 0, 0))
    face(O, X, Z, uv["spine"]); face(X, Y, Z, uv["cover"]); face(Y, -Y, Z, uv["back"])
    face(Z, X, Y, uv["pages"]); face(Y, X, -Y, uv["pages"]); face(X + Y, -X, Z, uv["pages"])
    return T, W, H


_IDN = Matrix.Identity(3)
_FACE = Matrix.Rotation(math.radians(-12), 3, "X") @ Matrix.Rotation(-math.pi / 2, 3, "Z")
_FLAT = Matrix.Rotation(-math.pi / 2, 3, "Y")
YB = yL + 0.03                                                   # spines, 1-1/4" back from the stiles


def run(ids, a, b, side):
    """Spine-out books from one end of the cubby, a black bookend at the other."""
    tw = sum(_BK["books"][str(i)]["T"] for i in ids) + 0.003 * len(ids)
    xx = a + 0.004 if side == "L" else b - 0.004 - tw
    for i in ids:
        T = book(i, _IDN, (xx, YB, zs))[0]; xx += T + 0.003
    xe = xx + 0.002 if side == "L" else b - tw - 0.006                        # bookend: an L of black plate
    SB["graphite"].box(xe, xe + 0.004, YB + 0.05, YB + 0.20, zs, zs + 0.17)
    SB["graphite"].box(xe - 0.09 if side == "L" else xe, xe + 0.004 if side == "L" else xe + 0.094,
                       YB + 0.05, YB + 0.20, zs, zs + 0.003)


def face_out(bid, xc):
    """A key title cover to the room, leaning back 12 deg on a black display stand."""
    b = _BK["books"][str(bid)]; T, W, H = b["T"], b["W"], b["H"]
    yf = yL + 0.10
    book(bid, _FACE, (xc - W / 2, yf + T, zs + 0.006))
    SB["graphite"].box(xc - W / 2 + 0.03, xc + W / 2 - 0.03, yf - 0.012, yf + 0.004, zs, zs + 0.02)   # front lip
    SB["graphite"].box(xc - 0.07, xc + 0.07, yf - 0.012, yf + 0.16, zs, zs + 0.004)                 # base plate
    zt_ = zs + 0.55 * H
    SB["graphite"].tube((xc, yf + 0.16, zs + 0.004), (xc, yf + T + 0.55 * H * math.tan(math.radians(12)) + 0.004, zt_),
                        0.0035, 8)                                                                    # back strut


def flat(bid, xc):
    b = _BK["books"][str(bid)]
    book(bid, _FLAT, (xc + b["H"] / 2, YB, zs))


# Library decor, in place of the old block placeholders: turned and glazed ceramics, a table lamp with a
# linen shade, a vintage open-face racing helmet on Le Mans Panoramic, a silver trophy on a walnut plinth, a
# 1:18 model of one of the client's cars in an acrylic case, a bronze ribbon sculpture on travertine, a
# potted plant and a walnut keepsake box.
def glaze_mat(name, col, rough, speck=None, crackle=False):
    m, nt, out = new_mat(name)
    N, L = nt.nodes, nt.links
    b = N.new("ShaderNodeBsdfPrincipled"); b.inputs["Roughness"].default_value = rough
    b.inputs["Coat Weight"].default_value = 0.0 if rough > 0.5 else 0.6
    tc = N.new("ShaderNodeTexCoord")
    nz = N.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 22.0; nz.inputs["Detail"].default_value = 6.0
    L.new(tc.outputs["Object"], nz.inputs["Vector"])
    mx = N.new("ShaderNodeMix"); mx.data_type = "RGBA"; mx.inputs[0].default_value = 0.25
    mx.inputs[6].default_value = (*col, 1); mx.inputs[7].default_value = (*[c * 0.72 for c in col], 1)
    L.new(nz.outputs["Fac"], mx.inputs[0])
    last = mx.outputs[2]
    if speck:                                                   # iron speckle in a stoneware body
        vo = N.new("ShaderNodeTexVoronoi"); vo.inputs["Scale"].default_value = 420.0
        L.new(tc.outputs["Object"], vo.inputs["Vector"])
        st = N.new("ShaderNodeMath"); st.operation = "LESS_THAN"; st.inputs[1].default_value = 0.07
        L.new(vo.outputs["Distance"], st.inputs[0])
        m2 = N.new("ShaderNodeMix"); m2.data_type = "RGBA"; m2.inputs[7].default_value = (*speck, 1)
        L.new(st.outputs[0], m2.inputs[0]); L.new(last, m2.inputs[6]); last = m2.outputs[2]
    if crackle:                                                 # fine crackle lines in a celadon glaze
        vo = N.new("ShaderNodeTexVoronoi"); vo.feature = "DISTANCE_TO_EDGE"; vo.inputs["Scale"].default_value = 60.0
        L.new(tc.outputs["Object"], vo.inputs["Vector"])
        st = N.new("ShaderNodeMath"); st.operation = "LESS_THAN"; st.inputs[1].default_value = 0.02
        L.new(vo.outputs["Distance"], st.inputs[0])
        m2 = N.new("ShaderNodeMix"); m2.data_type = "RGBA"; m2.inputs[7].default_value = (*[c * 0.55 for c in col], 1)
        L.new(st.outputs[0], m2.inputs[0]); L.new(last, m2.inputs[6]); last = m2.outputs[2]
    L.new(last, b.inputs["Base Color"]); L.new(b.outputs[0], out.inputs[0])
    m.diffuse_color = (*col, 1)
    return m


MAT.update(cer_cream=glaze_mat("Stoneware cream", (0.80, 0.75, 0.66), 0.75, speck=(0.22, 0.15, 0.10)),
           cer_terra=glaze_mat("Stoneware terracotta", (0.50, 0.22, 0.12), 0.85, speck=(0.18, 0.08, 0.05)),
           cer_green=glaze_mat("Celadon glaze", (0.30, 0.42, 0.33), 0.12, crackle=True),
           cer_black=glaze_mat("Black glaze", (0.03, 0.03, 0.03), 0.18),
           dbrass=principled("Deco brass", (0.78, 0.55, 0.24), 0.25, 1.0),
           silver=principled("Trophy silver", (0.86, 0.86, 0.85), 0.08, 1.0),
           bronze=principled("Patinated bronze", (0.30, 0.17, 0.08), 0.38, 1.0),
           travertine=glaze_mat("Travertine", (0.78, 0.71, 0.60), 0.8, speck=(0.60, 0.52, 0.42)),
           leaf=principled("Leaf", (0.06, 0.20, 0.05), 0.45),
           stem=principled("Dried stem", (0.42, 0.33, 0.20), 0.8),
           soil=principled("Soil", (0.06, 0.045, 0.035), 0.95),
           dwalnut=principled("Deco walnut", (0.20, 0.11, 0.06), 0.45),
           acrylic=MAT["glass"])
_ln, _lnt, _lout = new_mat("Linen shade")                     # linen that glows a little with the lamp on
_lb = _lnt.nodes.new("ShaderNodeBsdfPrincipled"); _lb.inputs["Base Color"].default_value = (0.86, 0.81, 0.70, 1)
_lb.inputs["Roughness"].default_value = 0.9; _lb.inputs["Emission Color"].default_value = (1.0, 0.80, 0.55, 1)
_lb.inputs["Emission Strength"].default_value = 0.6
_lnt.links.new(_lb.outputs[0], _lout.inputs[0]); MAT["linen"] = _ln
for k in ("cer_cream", "cer_terra", "cer_green", "cer_black", "dbrass", "silver", "bronze", "travertine", "leaf",
          "stem", "soil", "dwalnut", "acrylic", "linen"):
    SB[k] = MB()
YD = DB - 0.24                                                 # decor sits towards the back of the cubby


def bottle_vase(xc, glaze="cer_cream", sc=1.0):
    P = [(0, 0), (0.042, 0), (0.046, 0.006), (0.066, 0.04), (0.075, 0.085), (0.071, 0.12), (0.052, 0.155),
         (0.026, 0.185), (0.017, 0.21), (0.016, 0.245), (0.022, 0.262), (0.019, 0.266), (0.012, 0.25), (0, 0.25)]
    lathe(SB[glaze], xc, YD, [(r * sc, zs + z * sc) for r, z in P], 40)


def moon_jar(xc, glaze="cer_cream", sc=1.0):
    P = [(0, 0), (0.048, 0), (0.05, 0.008)] + \
        [(0.088 * math.sin(math.radians(a)), 0.088 - 0.088 * math.cos(math.radians(a)) + 0.004) for a in range(40, 161, 12)] + \
        [(0.036, 0.176), (0.04, 0.184), (0.036, 0.186), (0.03, 0.17), (0, 0.17)]
    lathe(SB[glaze], xc, YD, [(r * sc, zs + z * sc) for r, z in P], 40)


def tall_vessel(xc, glaze="cer_black"):
    """A tall cylinder vase holding a few dried grass stems with seed heads."""
    lathe(SB[glaze], xc, YD, [(0, zs), (0.05, zs), (0.054, zs + 0.01), (0.056, zs + 0.29), (0.05, zs + 0.3),
                               (0.045, zs + 0.28), (0, zs + 0.28)], 36)
    rnd = random.Random(int(xc * 1000))
    for k in range(9):
        ang = rnd.uniform(0, 2 * math.pi); lean = rnd.uniform(0.05, 0.35); ln = rnd.uniform(0.22, 0.38)
        top = Vector((xc + math.cos(ang) * lean * ln, YD + math.sin(ang) * lean * ln, zs + 0.28 + ln))
        mid = Vector((xc + math.cos(ang) * lean * ln * 0.4, YD + math.sin(ang) * lean * ln * 0.4, zs + 0.28 + ln * 0.55))
        sweep(SB["stem"], [(xc + math.cos(ang) * 0.01, YD + math.sin(ang) * 0.01, zs + 0.2), mid, top], 0.0016, 5)
        SB["stem"].tube(top, top + (top - mid).normalized() * 0.05, 0.005, 6)               # seed head


def table_lamp(xc):
    """Gourd ceramic base, brass neck, linen drum shade, warm bulb."""
    lathe(SB["cer_green"], xc, YD, [(0, zs), (0.05, zs), (0.07, zs + 0.05), (0.072, zs + 0.08), (0.055, zs + 0.12),
                                     (0.032, zs + 0.15), (0.03, zs + 0.17), (0, zs + 0.17)], 40)
    SB["dbrass"].cyl((xc, YD, zs + 0.2), 0.008, 0.06, "z", 16)
    SB["dbrass"].cyl((xc, YD, zs + 0.232), 0.016, 0.012, "z", 16)
    zb_, zt_ = zs + 0.19, zs + 0.33
    # an open drum: outer and inner skins closed at the rims
    seg = 48; V = []
    for r, z in ((0.11, zb_), (0.088, zt_), (0.085, zt_), (0.107, zb_)):
        V += [(xc + r * math.cos(2 * math.pi * k / seg), YD + r * math.sin(2 * math.pi * k / seg), z) for k in range(seg)]
    F = [(i * seg + k, i * seg + (k + 1) % seg, ((i + 1) % 4) * seg + (k + 1) % seg, ((i + 1) % 4) * seg + k)
         for i in range(4) for k in range(seg)]
    SB["linen"].solid(V, F)
    SB["lamp"].cyl((xc, YD, zs + 0.255), 0.022, 0.035, "z", 16)
    lt = bpy.data.lights.new("Shelf lamp", "POINT"); lt.energy, lt.color, lt.shadow_soft_size = 5.0, (1.0, 0.78, 0.52), 0.02
    o = bpy.data.objects.new("Shelf lamp", lt); o.location = (xc, YD, zs + 0.255); C_PROG.objects.link(o)


def trophy(xc):
    """A silver coupe on a turned stem, two loop handles, on a walnut plinth with a brass plate."""
    yc = YD + 0.02
    SB["dwalnut"].box(xc - 0.055, xc + 0.055, yc - 0.055, yc + 0.055, zs, zs + 0.06)
    SB["dbrass"].box(xc - 0.035, xc + 0.035, yc - 0.0562, yc - 0.055, zs + 0.018, zs + 0.042)
    z0 = zs + 0.06
    P = [(0, z0), (0.042, z0), (0.042, z0 + 0.008), (0.03, z0 + 0.014), (0.012, z0 + 0.03), (0.009, z0 + 0.07),
         (0.016, z0 + 0.08), (0.011, z0 + 0.09)]
    P += [(0.012 + 0.075 * math.sin(math.radians(a)), z0 + 0.09 + 0.06 * (1 - math.cos(math.radians(a)))) for a in range(10, 91, 10)]
    P += [(0.09, z0 + 0.165), (0.084, z0 + 0.165)]
    P += [(0.004 + 0.08 * math.sin(math.radians(a)), z0 + 0.096 + 0.06 * (1 - math.cos(math.radians(a)))) for a in range(85, 0, -15)]
    P += [(0, z0 + 0.096)]
    lathe(SB["silver"], xc, yc, P, 48)
    for sx in (-1, 1):
        pts = [(xc + sx * (0.08 + 0.035 * math.sin(t)), yc, z0 + 0.12 + 0.035 * math.cos(t)) for t in
               [k * math.pi / 10 for k in range(11)]]
        sweep(SB["silver"], pts, 0.0035, 10)


def bronze_ribbon(xc):
    """A half-twisted bronze ribbon loop standing on a travertine block."""
    yc = YD
    SB["travertine"].box(xc - 0.06, xc + 0.06, yc - 0.05, yc + 0.05, zs, zs + 0.07)
    R, w, h, n = 0.085, 0.034, 0.008, 96
    cz = zs + 0.07 + R + 0.004
    V = []
    for i in range(n):
        t = 2 * math.pi * i / n
        rad = Vector((math.sin(t), 0, -math.cos(t))); yv = Vector((0, 1, 0))
        c = Vector((xc, yc, cz)) + rad * R * (1 + 0.18 * math.sin(2 * t))
        a = t / 2
        u = rad * math.cos(a) + yv * math.sin(a); v = -rad * math.sin(a) + yv * math.cos(a)
        V += [c + u * (sx * w / 2) + v * (sy * h / 2) for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    F = []
    for i in range(n):
        j = (i + 1) % n; sh = 2 if j == 0 else 0                           # the half twist closes on corner + 2
        for k in range(4):
            F.append((i * 4 + k, i * 4 + (k + 1) % 4, j * 4 + (k + 1 + sh) % 4, j * 4 + (k + sh) % 4))
    SB["bronze"].solid(V, F)


def plant(xc):
    """A pothos in a matte stoneware pot: a scanned crown, its vines spilling over the rim onto the shelf."""
    pot, soil = MB(), MB()
    lathe(pot, xc, YD, [(0, zs), (0.05, zs), (0.07, zs + 0.11), (0.074, zs + 0.12), (0.066, zs + 0.12),
                        (0.062, zs + 0.1), (0, zs + 0.1)], 36)
    soil.cyl((xc, YD, zs + 0.1), 0.063, 0.006, "z", 24)
    zr = zs + 0.104
    parts = [(pot, MAT["cer_cream"], True), (soil, MAT["gravel"], False),
             ms_place("money_plant", "C", (xc, YD, zr - 0.012), height=0.22, rot=0.4),
             ms_place("money_plant", "F", (xc + 0.012, YD - 0.008, zr - 0.012), height=0.13, rot=2.2),
             ms_place("money_plant", "E", (xc - 0.012, YD + 0.006, zr - 0.012), height=0.11, rot=4.4)]
    for var, ang, s in (("D", -1.9, 1.0), ("D", 0.9, 0.9), ("E", 2.7, 1.05), ("D", 4.0, 0.8)):
        parts.append(ms_drape("money_plant", var, (xc, YD), zr, zs + 0.004, 0.07, ang, s))
    potted("Potted pothos (library)", (xc, YD, zs), parts)


def keep_box(xc):
    SB["dwalnut"].box(xc - 0.09, xc + 0.09, YD - 0.06, YD + 0.06, zs, zs + 0.075)
    SB["dwalnut"].box(xc - 0.092, xc + 0.092, YD - 0.062, YD + 0.062, zs + 0.075, zs + 0.088)
    SB["dbrass"].box(xc - 0.012, xc + 0.012, YD - 0.0625, YD - 0.061, zs + 0.06, zs + 0.072)


def helmet(xc, z_):
    """Vintage open-face racing helmet: a white shell with a red stripe, black liner, peak and goggle strap."""
    bm = bmesh.new(); bmesh.ops.create_uvsphere(bm, u_segments=40, v_segments=24, radius=1.0)
    kill = [f for f in bm.faces if (f.calc_center_median().y < -0.25 and -0.62 < f.calc_center_median().z < 0.28)
            or f.calc_center_median().z < -0.55]
    bmesh.ops.delete(bm, geom=kill, context="FACES")
    me = bpy.data.meshes.new("Library helmet"); bm.to_mesh(me); bm.free()
    for pg in me.polygons:
        pg.use_smooth = True
    o = bpy.data.objects.new("Library helmet", me)
    o.scale = (0.118, 0.135, 0.13); o.location = (xc, YD + 0.03, z_ + 0.13 * 0.55)
    sol = o.modifiers.new("Shell", "SOLIDIFY"); sol.thickness = -0.06; sol.material_offset = 1; sol.material_offset_rim = 1
    m, nt, out = new_mat("Helmet shell")
    N, L = nt.nodes, nt.links
    tc = N.new("ShaderNodeTexCoord"); sp = N.new("ShaderNodeSeparateXYZ"); L.new(tc.outputs["Object"], sp.inputs[0])
    ab = N.new("ShaderNodeMath"); ab.operation = "ABSOLUTE"; L.new(sp.outputs[0], ab.inputs[0])
    lt_ = N.new("ShaderNodeMath"); lt_.operation = "LESS_THAN"; lt_.inputs[1].default_value = 0.16; L.new(ab.outputs[0], lt_.inputs[0])
    mx = N.new("ShaderNodeMix"); mx.data_type = "RGBA"
    mx.inputs[6].default_value = (0.86, 0.85, 0.80, 1); mx.inputs[7].default_value = (0.62, 0.05, 0.04, 1)
    L.new(lt_.outputs[0], mx.inputs[0])
    b = N.new("ShaderNodeBsdfPrincipled"); b.inputs["Roughness"].default_value = 0.22
    b.inputs["Coat Weight"].default_value = 0.8
    L.new(mx.outputs[2], b.inputs["Base Color"]); L.new(b.outputs[0], out.inputs[0])
    o.data.materials.append(m); o.data.materials.append(principled("Helmet liner", (0.03, 0.025, 0.022), 0.9))
    C_PROG.objects.link(o)
    hz = z_ + 0.13 * 0.55                                                  # peak and goggle strap
    SB["cer_black"].solid([(xc - 0.07, YD + 0.03 - 0.118, hz + 0.045), (xc + 0.07, YD + 0.03 - 0.118, hz + 0.045),
                           (xc + 0.06, YD + 0.03 - 0.17, hz + 0.03), (xc - 0.06, YD + 0.03 - 0.17, hz + 0.03)], [(0, 1, 2, 3)])
    for sx in (-1, 1):
        SB["dbrass"].cyl((xc + sx * 0.06, YD + 0.03 - 0.085, hz + 0.02), 0.025, 0.012, "y", 20)   # goggle lenses
        SB["acrylic"].cyl((xc + sx * 0.06, YD + 0.03 - 0.092, hz + 0.02), 0.021, 0.004, "y", 20)


def model_car(xc, cid):
    """A 1:18 model of one of the client's cars, angled in an acrylic case on a black glazed base."""
    yc = YD + 0.03
    SB["cer_black"].box(xc - 0.17, xc + 0.17, yc - 0.09, yc + 0.09, zs, zs + 0.025)
    for (x0_, x1_, y0_, y1_) in ((xc - 0.165, xc + 0.165, yc - 0.085, yc - 0.082), (xc - 0.165, xc + 0.165, yc + 0.082, yc + 0.085),
                                 (xc - 0.165, xc - 0.162, yc - 0.085, yc + 0.085), (xc + 0.162, xc + 0.165, yc - 0.085, yc + 0.085)):
        SB["acrylic"].box(x0_, x1_, y0_, y1_, zs + 0.025, zs + 0.13)
    SB["acrylic"].box(xc - 0.165, xc + 0.165, yc - 0.085, yc + 0.085, zs + 0.127, zs + 0.13)
    piv = bpy.data.objects.get("Car " + cid)
    if not piv or not IMPORTED.get(cid):
        return
    bpy.context.view_layer.update()
    inv = piv.matrix_world.inverted()
    T = Matrix.Translation((xc, yc, zs + 0.025)) @ Matrix.Rotation(math.radians(-62), 4, "Z") @ Matrix.Scale(1 / 18, 4)
    for ob in piv.children_recursive:
        if ob.type == "MESH":
            n = ob.copy(); n.parent = None; n.name = "Model " + ob.name
            n.matrix_world = T @ inv @ ob.matrix_world
            C_PROG.objects.link(n)


# (row, bay): what goes in it; rows count up from the base cabinets, bays from the west
SHELF = {(0, 0): [("run", [37, "36a", "36b", 10, 3, 4, 20], "L"), ("plant", 0.84)],
         (0, 1): [("flat", 18, 0.25), ("helmet", 0.25, 18), ("run", [23, 24, 25, 26, 27], "R")],
         (0, 2): [("face", 19, 0.24), ("run", [50, 12, 13], "R")],
         (0, 3): [("run", [14, 48, 15, 47], "L"), ("lamp", 0.80)],
         (1, 0): [("face", 5, 0.2), ("run", [22, 6, 2, 39], "R")],
         (1, 1): [("face", 1, 0.27), ("car", 0.74, "911-singer")],
         (1, 2): [("face", 7, 0.33), ("bottle", 0.86, "cer_green", 0.9)],
         (1, 3): [("face", 16, 0.2), ("run", [17, 38], "R")],
         (2, 0): [("run", [8, 9, 11, 40, 41, 43, 44], "L"), ("ribbon", 0.82)],
         (2, 1): [("run", [21, "21b", "21c", "21d", 28, 29, 30, 31, 32], "L"), ("moon", 0.86, "cer_terra", 0.85)],
         (2, 2): [("run", [33, 34, 35, 42, 49], "L"), ("vessel", 0.72)],
         (2, 3): [("run", [45, "46a", "46b", "46c", "46d"], "L"), ("trophy", 0.74)]}
for j in range(3):
    zs = rows[j] + SH
    for k in range(nmod - 1):
        a, b = x0 + k * mw + ST / 2 + 0.02, x0 + (k + 1) * mw - ST / 2 - 0.02
        for it in SHELF.get((j, k), []):
            kind = it[0]; fx = lambda f: a + (b - a) * f                     # a fraction across the cubby
            if kind == "run":
                run(it[1], a, b, it[2])
            elif kind == "face":
                face_out(it[1], fx(it[2]))
            elif kind == "flat":
                flat(it[1], fx(it[2]))
            elif kind == "helmet":
                helmet(fx(it[1]), zs + _BK["books"][str(it[2])]["T"])
            elif kind == "plant":
                plant(fx(it[1]))
            elif kind == "lamp":
                table_lamp(fx(it[1]))
            elif kind == "trophy":
                trophy(fx(it[1]))
            elif kind == "bottle":
                bottle_vase(fx(it[1]), *it[2:])
            elif kind == "moon":
                moon_jar(fx(it[1]), *it[2:])
            elif kind == "vessel":
                tall_vessel(fx(it[1]))
            elif kind == "ribbon":
                bronze_ribbon(fx(it[1]))
            elif kind == "box":
                keep_box(fx(it[1]))
            elif kind == "car":
                model_car(fx(it[1]), it[2])
if BV:
    _me = bpy.data.meshes.new("Library books")
    _me.from_pydata([tuple(v) for v in BV], [], BF)
    _uvl = _me.uv_layers.new(name="UVMap")
    for li, lp in enumerate(_me.loops):
        _uvl.data[li].uv = BU[lp.vertex_index]
    _m, _nt, _out = new_mat("Book covers")
    _bs = _nt.nodes.new("ShaderNodeBsdfPrincipled"); _bs.inputs["Roughness"].default_value = 0.42
    _nt.links.new(_bs.outputs[0], _out.inputs[0])
    _ap = os.path.join(ROOT, "exports", "aframe", "art", "book-atlas.png")
    if os.path.exists(_ap):
        _tx = _nt.nodes.new("ShaderNodeTexImage"); _tx.image = bpy.data.images.load(_ap, check_existing=True)
        _tx.image.reload()                                   # a live session may hold an older atlas
        _tx.interpolation = "Cubic"
        _nt.links.new(_tx.outputs["Color"], _bs.inputs["Base Color"])
    _me.materials.append(_m)
    C_PROG.objects.link(bpy.data.objects.new("Library books", _me))
# The east bay: no cubby shelves; a built-in picture frame fills it between the base and top cabinets. An oak
# frame flush with the stiles, a cream mat set 1-3/8" back, the print floated on it (for now the client's BMW
# M1 Procar poster, exports/aframe/art).
PF_W, PF_D = 0.045, 0.035
yF = yL + 0.0762                                                # frame face, 3" back from the stiles
fa, fb = XP + ST / 2, x1 - ST                                    # the bay's clear opening
fz0, fz1 = rows[0] + SH, rows[3]
for bx in ((fa, fa + PF_W, fz0, fz1), (fb - PF_W, fb, fz0, fz1), (fa, fb, fz0, fz0 + PF_W), (fa, fb, fz1 - PF_W, fz1)):
    SB["oak"].box(bx[0], bx[1], yF, yF + PF_D, bx[2], bx[3])
MAT["mat"] = principled("Picture mat", (0.80, 0.73, 0.63), 0.85)
SB["mat"] = MB()
SB["mat"].box(fa + PF_W, fb - PF_W, yF + PF_D, yF + PF_D + 0.008, fz0 + PF_W, fz1 - PF_W)
pw = (fb - fa) - 2 * PF_W - 0.07
ph = pw / 0.7
pc = (fa + fb) / 2, (fz0 + fz1) / 2 + 0.03
SB["graphite"].box(pc[0] - pw / 2 - 0.006, pc[0] + pw / 2 + 0.006, yF + PF_D - 0.004, yF + PF_D,
                   pc[1] - ph / 2 - 0.006, pc[1] + ph / 2 + 0.006)               # thin black float frame
def poster(path, x0_, x1_, z0_, z1_, y_):
    me = bpy.data.meshes.new("Poster")
    me.from_pydata([(x0_, y_, z0_), (x1_, y_, z0_), (x1_, y_, z1_), (x0_, y_, z1_)], [], [(0, 1, 2, 3)])
    uv = me.uv_layers.new(name="UVMap")
    for li, co in zip(range(4), ((0, 0), (1, 0), (1, 1), (0, 1))):
        uv.data[li].uv = co
    m, nt, out = new_mat("Poster print")
    N, L = nt.nodes, nt.links
    bs = N.new("ShaderNodeBsdfPrincipled"); bs.inputs["Roughness"].default_value = 0.55
    L.new(bs.outputs[0], out.inputs[0])
    if os.path.exists(path):
        tx = N.new("ShaderNodeTexImage")
        tx.image = bpy.data.images.load(path, check_existing=True)
        L.new(tx.outputs["Color"], bs.inputs["Base Color"])
    me.materials.append(m)
    o = bpy.data.objects.new("Library picture", me)
    C_PROG.objects.link(o)
poster(os.path.join(ROOT, "exports", "aframe", "art", "m1-procar-poster.jpg"),
       pc[0] - pw / 2, pc[0] + pw / 2, pc[1] - ph / 2, pc[1] + ph / 2, yF + PF_D - 0.005)
# picture light: a slim black bar on two swan arms off the frame's top rail, washing down onto the print
plz, ply = fz1 - PF_W - 0.035, yF - 0.10
SB["graphite"].box(pc[0] - 0.08, pc[0] + 0.08, yF - 0.004, yF, fz1 - PF_W + 0.005, fz1 - 0.008)          # back plate
for sx_ in (-0.13, 0.13):
    SB["graphite"].tube((pc[0] + sx_, yF - 0.002, fz1 - PF_W / 2), (pc[0] + sx_, ply + 0.02, plz + 0.03), 0.005, 8)
SB["graphite"].tube((pc[0] - 0.24, ply, plz), (pc[0] + 0.24, ply, plz), 0.019, 20)                     # shade
SB["lamp"].box(pc[0] - 0.22, pc[0] + 0.22, ply + 0.004, ply + 0.016, plz - 0.019, plz - 0.017)          # diffuser
_pl = bpy.data.lights.new("Picture light", "AREA")
_pl.shape, _pl.size, _pl.size_y = "RECTANGLE", 0.42, 0.02
_pl.energy, _pl.color = 18.0, (1.0, 0.84, 0.68)
_po = bpy.data.objects.new("Picture light", _pl)
_po.location = (pc[0], ply + 0.01, plz - 0.025)
_po.rotation_euler = (Vector((pc[0], yF + PF_D, pc[1] + 0.05)) - Vector(_po.location)).to_track_quat("-Z", "Y").to_euler()
C_PROG.objects.link(_po)
# The sliding library ladder, after the reference: a 1" black steel rail along the top doors on a stand-off
# bracket at every stile, and a slim black ladder hooked over it on two rollers, leaning out to wheels on the
# floor at a steep 6 deg (its foot 1' out from the cabinets, clear of the walkway), so it rolls the length of the wall.
ZR, YR_ = ZL - 0.12, yL - 0.06                                   # rail centre
SB["steel"].tube((x0 + 0.04, YR_, ZR), (x1 - 0.04, YR_, ZR), 0.0127, 16)
for xx in (x0 + 0.04, x1 - 0.04):                                # end caps turn back to the wall
    SB["steel"].tube((xx, YR_, ZR), (xx, yL, ZR), 0.0127, 16)
for k in range(1, nmod):
    xx = x0 + k * mw
    SB["steel"].box(xx - 0.008, xx + 0.008, YR_, yL, ZR - 0.02, ZR + 0.012)
    SB["steel"].cyl((xx, yL - 0.003, ZR - 0.004), 0.025, 0.006, "y", 16)          # rosette on the stile
xlc, LW, LEAN = x0 + 1.5 * mw, 0.48, math.radians(6)       # steep, to keep the walkway clear
ytop = YR_ - 0.035                                               # ladder rails pass just in front of the rail
ztop = ZR - 0.03
ybot = ytop - (ztop - 0.07) * math.tan(LEAN)
for sx in (-1, 1):
    xr = xlc + sx * (LW / 2 - 0.007)
    SB["steel"].beam((xr, ybot, 0.07), (xr, ytop, ztop), 0.014, 0.055, (1, 0, 0))  # flat-bar stringer
    SB["steel"].beam((xr, ytop, ztop - 0.02), (xr, ytop, ZR + 0.06), 0.014, 0.04, (1, 0, 0))   # hook riser
    SB["steel"].beam((xr, ytop - 0.02, ZR + 0.06), (xr, YR_ + 0.02, ZR + 0.06), 0.014, 0.025, (1, 0, 0))
    SB["steel"].cyl((xr, YR_, ZR + 0.0127 + 0.02), 0.02, 0.03, "x", 16)          # roller on the rail
    SB["graphite"].cyl((xr, ybot, 0.035), 0.035, 0.022, "x", 18)                  # floor wheel
    SB["steel"].beam((xr, ybot, 0.035), (xr, ybot, 0.09), 0.014, 0.05, (1, 0, 0))
n_r = int((ztop - 0.35) / 0.30) + 1
for i in range(n_r):                                             # round rungs every 12"
    z = 0.32 + i * 0.30
    t = (z - 0.07) / (ztop - 0.07)
    yy = ybot + (ytop - ybot) * t
    SB["steel"].tube((xlc - LW / 2 + 0.014, yy, z), (xlc + LW / 2 - 0.014, yy, z), 0.012, 12)
HELMETS = []

def butcher_mat():
    """Edge-grain maple butcher block: 1-1/2" staves along the run, each its own tone, glued with staggered
    end joints; straight grain lines wandering along each stave, a little figure; oiled, satin."""
    m, nt, out = new_mat("Butcher block")
    N, L = nt.nodes, nt.links
    _g = N.new("ShaderNodeNewGeometry")                      # photo-scanned edge-grain block (ambientCG Wood090A)
    ph = photo_pbr(N, L, _g.outputs["Position"], "Wood090A", 1.40, box=True, tint=(1.0, 0.9, 0.76), rough_add=0.05,
                   bump=0.4, vary=0.06)
    if ph:
        L.new(ph, out.inputs[0]); m.diffuse_color = (0.62, 0.45, 0.28, 1)
        return m
    geo = N.new("ShaderNodeNewGeometry")
    sep = N.new("ShaderNodeSeparateXYZ"); L.new(geo.outputs["Position"], sep.inputs[0])
    yz = N.new("ShaderNodeMath"); yz.operation = "ADD"
    L.new(sep.outputs[1], yz.inputs[0]); L.new(sep.outputs[2], yz.inputs[1])
    uv = N.new("ShaderNodeCombineXYZ"); L.new(sep.outputs[0], uv.inputs[0]); L.new(yz.outputs[0], uv.inputs[1])
    br = N.new("ShaderNodeTexBrick")
    br.offset, br.offset_frequency = 0.37, 1
    br.inputs["Scale"].default_value = 1.0
    br.inputs["Mortar Size"].default_value = 0.0006
    br.inputs["Brick Width"].default_value = 0.92
    br.inputs["Row Height"].default_value = 0.038
    br.inputs["Color1"].default_value = (0.0, 0.0, 0.0, 1)
    br.inputs["Color2"].default_value = (1.0, 1.0, 1.0, 1)
    br.inputs["Mortar"].default_value = (0.5, 0.5, 0.5, 1)
    L.new(uv.outputs[0], br.inputs["Vector"])
    bw = N.new("ShaderNodeRGBToBW"); L.new(br.outputs["Color"], bw.inputs[0])       # a random value per stave
    tone = _ramp(N, L, bw.outputs[0], [(0.0, (0.40, 0.235, 0.105)), (0.35, (0.53, 0.33, 0.16)),
                                       (0.7, (0.60, 0.40, 0.21)), (1.0, (0.47, 0.28, 0.13))])
    # grain: bands across the stave, wandering along it, phase shifted per stave
    sh = N.new("ShaderNodeMath"); sh.operation = "MULTIPLY_ADD"
    L.new(bw.outputs[0], sh.inputs[0]); sh.inputs[1].default_value = 0.37; L.new(yz.outputs[0], sh.inputs[2])
    gv = N.new("ShaderNodeCombineXYZ"); L.new(sep.outputs[0], gv.inputs[0]); L.new(sh.outputs[0], gv.inputs[1])
    wv = N.new("ShaderNodeTexWave"); wv.wave_type = "BANDS"; wv.bands_direction = "Y"
    wv.inputs["Scale"].default_value = 40.0; wv.inputs["Distortion"].default_value = 3.5
    wv.inputs["Detail"].default_value = 3.0; wv.inputs["Detail Scale"].default_value = 0.6
    L.new(gv.outputs[0], wv.inputs["Vector"])
    st = N.new("ShaderNodeVectorMath"); st.operation = "MULTIPLY"; st.inputs[1].default_value = (2.0, 70.0, 70.0)
    L.new(gv.outputs[0], st.inputs[0])
    fig = N.new("ShaderNodeTexNoise"); fig.inputs["Scale"].default_value = 3.0; fig.inputs["Detail"].default_value = 6.0
    L.new(st.outputs[0], fig.inputs["Vector"])
    g = _ramp(N, L, wv.outputs["Fac"], [(0.0, (0.80, 0.80, 0.80)), (0.45, (1.0, 1.0, 1.0)), (1.0, (1.06, 1.06, 1.06))])
    f = _ramp(N, L, fig.outputs["Fac"], [(0.3, (0.88, 0.88, 0.88)), (0.7, (1.08, 1.08, 1.08))])
    m1 = N.new("ShaderNodeMix"); m1.data_type = "RGBA"; m1.blend_type = "MULTIPLY"; m1.inputs[0].default_value = 1.0
    L.new(tone, m1.inputs[6]); L.new(g, m1.inputs[7])
    m2 = N.new("ShaderNodeMix"); m2.data_type = "RGBA"; m2.blend_type = "MULTIPLY"; m2.inputs[0].default_value = 1.0
    L.new(m1.outputs[2], m2.inputs[6]); L.new(f, m2.inputs[7])
    glue = N.new("ShaderNodeMix"); glue.data_type = "RGBA"
    L.new(br.outputs["Fac"], glue.inputs[0]); L.new(m2.outputs[2], glue.inputs[6])
    glue.inputs[7].default_value = (0.16, 0.09, 0.04, 1)
    b = N.new("ShaderNodeBsdfPrincipled")
    L.new(glue.outputs[2], b.inputs["Base Color"])
    ro = N.new("ShaderNodeMapRange"); L.new(fig.outputs["Fac"], ro.inputs[0])
    ro.inputs[3].default_value, ro.inputs[4].default_value = 0.30, 0.42
    L.new(ro.outputs[0], b.inputs["Roughness"])
    hh = N.new("ShaderNodeMath"); hh.operation = "MULTIPLY_ADD"
    L.new(wv.outputs["Fac"], hh.inputs[0]); hh.inputs[1].default_value = 0.15; L.new(br.outputs["Fac"], hh.inputs[2])
    bump = N.new("ShaderNodeBump"); bump.inputs["Strength"].default_value = 0.15
    bump.inputs["Distance"].default_value = 0.0006
    L.new(hh.outputs[0], bump.inputs["Height"]); L.new(bump.outputs[0], b.inputs["Normal"])
    L.new(b.outputs[0], out.inputs[0])
    m.diffuse_color = (0.53, 0.33, 0.16, 1)
    return m


def pegboard_mat():
    """Black steel pegboard: 1/4" holes on 1" centres (from world x and z, for boards facing along y)."""
    m, nt, out = new_mat("Pegboard black")
    N, L = nt.nodes, nt.links
    geo = N.new("ShaderNodeNewGeometry")
    sep = N.new("ShaderNodeSeparateXYZ"); L.new(geo.outputs["Position"], sep.inputs[0])
    def hole_axis(sock):
        mu = N.new("ShaderNodeMath"); mu.operation = "MULTIPLY"; mu.inputs[1].default_value = 1 / 0.0254
        fr = N.new("ShaderNodeMath"); fr.operation = "FRACT"
        sb = N.new("ShaderNodeMath"); sb.operation = "SUBTRACT"; sb.inputs[1].default_value = 0.5
        ab = N.new("ShaderNodeMath"); ab.operation = "ABSOLUTE"
        lt = N.new("ShaderNodeMath"); lt.operation = "LESS_THAN"; lt.inputs[1].default_value = 0.13
        L.new(sock, mu.inputs[0]); L.new(mu.outputs[0], fr.inputs[0]); L.new(fr.outputs[0], sb.inputs[0])
        L.new(sb.outputs[0], ab.inputs[0]); L.new(ab.outputs[0], lt.inputs[0])
        return lt.outputs[0]
    hm = N.new("ShaderNodeMath"); hm.operation = "MULTIPLY"
    L.new(hole_axis(sep.outputs[0]), hm.inputs[0]); L.new(hole_axis(sep.outputs[2]), hm.inputs[1])
    ramp = N.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].color = (0.035, 0.035, 0.038, 1)
    ramp.color_ramp.elements[1].color = (0.002, 0.002, 0.002, 1)
    L.new(hm.outputs[0], ramp.inputs[0])
    b = _bsdf(N, L, color_sock=ramp.outputs[0], rough=0.55, metal=0.3, height=hm.outputs[0], strength=0.4, dist=0.003)
    L.new(b, out.inputs[0])
    m.diffuse_color = (0.03, 0.03, 0.033, 1)
    return m


# B–E. The tool wall: one built-in run across car bays 2-4, after the client's reference. Sage fronts (salmon
#    uppers), the kitchen's colours, on black carcasses, one butcher-block worktop end to end, a recessed toe kick, one top line at
#    8'-0". West to east: full-height cabinets | upper cabinets over a sink and drawers | a hung-tool wall
#    (pegboard, with an open shelf hutch for bins above) over tool-chest drawer banks, with an open bench
#    in the middle | upper cabinets over drawers | full-height cabinets.
MAT.update(sage=principled("Cabinet sage", (0.085, 0.11, 0.085), 0.55),
           salmon=principled("Cabinet salmon", (0.55, 0.13, 0.075), 0.55),
           butcher=butcher_mat(),
           kraft=principled("Kraft boxes", (0.46, 0.33, 0.19), 0.85),
           peg=None)
MAT["peg"] = pegboard_mat()
MAT["front"] = MAT["sage"]           # the kitchen's colours throughout: sage lowers and talls, salmon uppers
for k in ("front", "butcher", "kraft", "peg", "sage", "salmon"):
    SB[k] = MB()
G3, FT_ = 0.003, 0.02                       # reveal between fronts, front thickness
TOP_T, UP_Z = 0.045, 1.42                   # worktop thickness, underside of the uppers (20" over the top)
HUT_Z = 1.78                                # underside of the open hutch over the pegboard


def carcass(x0, x1, z0, z1, depth, toe):
    yf = DB - depth
    zb = z0 + (TOE if toe else 0)
    if toe:                                                       # recessed toe kick, continuous
        SB["carcass"].box(x0, x1, yf + 0.075, DB, z0, zb)
    SB["carcass"].box(x0, x1, yf + FT_, DB, zb, z1)
    return yf, zb


# Hardware throughout the sage and salmon cabinetry: satin black edge pulls on the doors (on the bottom edge of
# uppers, the top edge of lowers, and on the latch edge at mid-height of talls) and routed finger pulls on every
# drawer. A door or drawer is given by its face: x a..b, z z0..z1, front plane yf, d = -1 if it faces -y.
EP_L, EP_LT = 0.16, 0.30                     # edge pull lengths: doors 6-1/4", talls 12"


def edge_pull(a, b, z0, z1, yf, edge, c=None, d=-1):
    """Black edge pull: a thin cap over the door edge, a 12 mm leg on the face and a lip standing out 16 mm."""
    m = SB["graphite"]
    def Y(t0, t1):                           # t measured out from the face (positive in front of it)
        return tuple(sorted((yf + d * t0, yf + d * t1)))
    back = Y(0.0, -FT_)
    if edge in ("top", "bottom"):
        c = (a + b) / 2 if c is None else c
        s0, s1 = c - EP_L / 2, c + EP_L / 2
        e, k = (z0, 1) if edge == "bottom" else (z1, -1)          # the edge, and the way into the door
        Z = lambda u0, u1: tuple(sorted((e + k * u0, e + k * u1)))
        m.box(s0, s1, *back, *Z(-0.0025, 0.0))
        m.box(s0, s1, *Y(0.0, 0.003), *Z(-0.0025, 0.012))
        m.box(s0, s1, *Y(0.003, 0.016), *Z(-0.0025, 0.001))
    else:
        c = (z0 + z1) / 2 if c is None else c
        s0, s1 = c - EP_LT / 2, c + EP_LT / 2
        e, k = (b, -1) if edge == "b" else (a, 1)
        X = lambda u0, u1: tuple(sorted((e + k * u0, e + k * u1)))
        m.box(*X(-0.0025, 0.0), *back, s0, s1)
        m.box(*X(-0.0025, 0.012), *Y(0.0, 0.003), s0, s1)
        m.box(*X(-0.0025, 0.001), *Y(0.003, 0.016), s0, s1)


def door_front(mat, a, b, z0, z1, yf, pull, latch=None, d=-1):
    """Slab door with an edge pull. pull: top | bottom (near the latch edge, or centred) | side (latch edge)."""
    SB[mat].box(a, b, *sorted((yf, yf - d * FT_)), z0, z1)
    if pull == "side":
        edge_pull(a, b, z0, z1, yf, latch or "b", d=d)
    elif pull in ("top", "bottom"):
        c = None if latch is None else (b - 0.035 - EP_L / 2 if latch == "b" else a + 0.035 + EP_L / 2)
        edge_pull(a, b, z0, z1, yf, pull, c, d)


def finger_front(mat, a, b, z0, z1, yf, d=-1):
    """Drawer front with a routed finger pull: a cove 24 mm down and 13 mm into the top edge, centred."""
    L = min(0.30, 0.6 * (b - a)); c = (a + b) / 2
    gz, gy = 0.024, 0.013
    full = tuple(sorted((yf, yf - d * FT_)))
    SB[mat].box(a, b, *full, z0, z1 - gz)
    SB[mat].box(a, c - L / 2, *full, z1 - gz, z1)
    SB[mat].box(c + L / 2, b, *full, z1 - gz, z1)
    SB[mat].box(c - L / 2, c + L / 2, *sorted((yf - d * gy, yf - d * FT_)), z1 - gz, z1)


def fronts_drawers(x0, x1, zb, z1, yf, rows):
    z = zb
    for h in rows:
        h = min(h, z1 - z)
        finger_front("front", x0 + G3, x1 - G3, z + G3, z + h - G3, yf)
        z += h


def fronts_doors(x0, x1, zb, z1, yf, n, pull, mat="front"):
    """n doors in pairs, latches meeting; pull: top (lowers), bottom (uppers) or side (talls)."""
    w = (x1 - x0) / n
    for i in range(n):
        a, b = x0 + i * w, x0 + (i + 1) * w
        door_front(mat, a + G3, b - G3, zb + G3, z1 - G3, yf, pull, "b" if i % 2 == 0 else "a")


TOOL_ROWS = [0.09, 0.09, 0.09, 0.11, 0.14]   # tool-chest drawers, shallow at the top


def base_unit(x0, x1, kind="drawers"):
    yf, zb = carcass(x0, x1, 0, CTR - TOP_T, CS_D, True)
    if kind == "drawers":
        rows = TOOL_ROWS + [CTR - TOP_T - TOE - sum(TOOL_ROWS)]
        fronts_drawers(x0, x1, zb, CTR - TOP_T, yf, rows)
    else:
        fronts_doors(x0, x1, zb, CTR - TOP_T, yf, 2, "top")


def upper_run(x0, x1, n, split=None):
    """Salmon uppers; with split, stacked in two tiers (the top tier for long-term storage)."""
    w = (x1 - x0) / n
    tiers = [(UP_Z, split), (split, TALL)] if split else [(UP_Z, TALL)]
    for i in range(n):
        a, b = x0 + i * w, x0 + (i + 1) * w
        for k, (z0, z1) in enumerate(tiers):
            yf, zb = carcass(a, b, z0, z1, UP_D, False)
            fronts_doors(a, b, zb + (0.003 if k else 0), z1, yf, 2, "bottom", "salmon")
    led(x0 + 0.02, x1 - 0.02, DB - UP_D + 0.05, UP_Z - 0.001)


EP = 0.019                                   # finished end panel (3/4"): full height, flush with the fronts


def end_panel(x0, x1, yf, z1=None, mat="front"):
    """A full-height trim end panel on an exposed end, floor to top, front face flush with the doors."""
    SB[mat].box(x0, x1, yf, DB, 0, TALL if z1 is None else z1)


def tall_run(x0, x1, n, ends=""):
    """Full-height cabinets; ends: "a" and/or "b" put a finished end panel on that exposed end."""
    if "a" in ends:
        end_panel(x0, x0 + EP, DB - CS_D); x0 += EP
    if "b" in ends:
        end_panel(x1 - EP, x1, DB - CS_D); x1 -= EP
    w = (x1 - x0) / n
    for i in range(n):
        a, b = x0 + i * w, x0 + (i + 1) * w
        yf, zb = carcass(a, b, 0, TALL, CS_D, True)
        fronts_doors(a, b, zb, TALL, yf, 2, "side")


def worktop(x0, x1):
    SB["butcher"].box(x0, x1, DB - CS_D - 0.025, DB, CTR - TOP_T, CTR)


W0, W1 = FRAMES[2] + 0.003, X_E - 0.003   # the tool wall: bays 2-4 (bay 1 is the kitchen)
T1 = (W0, W0 + 1.37)                      # west end: the kitchen's fridge and microwave columns (built below)
HT = (T1[1], FRAMES[4])                   # hung tools, the rest of bay 2 and bay 3
T2 = (W1 - 1.22, W1)                      # full height, east end
U2 = (HT[1], T2[0])                       # uppers, bay 4

tall_run(*T2, 2, ends="a")
worktop(T1[1], T2[0])

# Bay 1: a kitchen, after the client's references: matte sage-green lowers and tall units, salmon uppers,
# grey terrazzo counter and backsplash (counter to the datum), black edge pulls and routed finger pulls. The
# counter run fills bay 1 (drawers, doors, sink centred on the island, dishwasher, beverage fridge, drawers);
# the fridge column and a tall unit with a built-in microwave stand at the west end of bay 2.
def terrazzo_mat():
    """Polished terrazzo, procedural so it holds up at any distance: three sizes of angular marble chips
    (packed Voronoi cells with a binder gap, a random share of cells kept), each chip a colour from a stone
    palette (white, greys, charcoal, black, the odd salmon and sage chip), in a warm grey binder with a
    fine sand speckle; polished, with the chips a touch glossier than the binder."""
    m, nt, out = new_mat("Terrazzo grey")
    N, L = nt.nodes, nt.links
    geo = N.new("ShaderNodeNewGeometry")
    gps = N.new("ShaderNodeVectorMath"); gps.operation = "SCALE"
    gps.inputs["Scale"].default_value = 1 / 0.85                         # chips 15% smaller than first drawn
    L.new(geo.outputs["Position"], gps.inputs[0]); GP = gps.outputs[0]
    warp = N.new("ShaderNodeTexNoise"); warp.inputs["Scale"].default_value = 30.0
    warp.inputs["Detail"].default_value = 2.0
    L.new(GP, warp.inputs["Vector"])
    wc = N.new("ShaderNodeVectorMath"); wc.operation = "SUBTRACT"
    wc.inputs[1].default_value = (0.5, 0.5, 0.5)
    L.new(warp.outputs["Color"], wc.inputs[0])
    ws = N.new("ShaderNodeVectorMath"); ws.operation = "SCALE"; ws.inputs["Scale"].default_value = 0.006
    L.new(wc.outputs[0], ws.inputs[0])
    pos = N.new("ShaderNodeVectorMath"); pos.operation = "ADD"
    L.new(GP, pos.inputs[0]); L.new(ws.outputs[0], pos.inputs[1])
    P = pos.outputs[0]

    def mathn(op, a, b=None, v=None):
        n = N.new("ShaderNodeMath"); n.operation = op
        L.new(a, n.inputs[0])
        if b is not None:
            L.new(b, n.inputs[1])
        elif v is not None:
            n.inputs[1].default_value = v
        return n.outputs[0]

    def palette(sock, stops):
        r = N.new("ShaderNodeValToRGB"); r.color_ramp.interpolation = "CONSTANT"
        el = r.color_ramp.elements
        el[0].position, el[0].color = stops[0][0], (*stops[0][1], 1)
        el[1].position, el[1].color = stops[1][0], (*stops[1][1], 1)
        for pos_, col in stops[2:]:
            e = el.new(pos_); e.color = (*col, 1)
        L.new(sock, r.inputs[0])
        return r.outputs[0]

    def mix(fac, a, b):
        n = N.new("ShaderNodeMix"); n.data_type = "RGBA"
        L.new(fac, n.inputs[0]); L.new(a, n.inputs[6]); L.new(b, n.inputs[7])
        return n.outputs[2]

    STONES = [(0.0, (0.86, 0.85, 0.81)), (0.30, (0.70, 0.69, 0.66)), (0.50, (0.46, 0.45, 0.43)),
              (0.66, (0.24, 0.24, 0.23)), (0.80, (0.07, 0.07, 0.07)), (0.92, (0.93, 0.92, 0.89)),
              (0.955, (0.50, 0.17, 0.10)), (0.98, (0.14, 0.21, 0.15))]

    def chips(scale, gap, keep, seed):
        ve = N.new("ShaderNodeTexVoronoi"); ve.feature = "DISTANCE_TO_EDGE"
        ve.inputs["Scale"].default_value = scale
        vc = N.new("ShaderNodeTexVoronoi"); vc.feature = "F1"
        vc.inputs["Scale"].default_value = scale
        for v in (ve, vc):
            L.new(P, v.inputs["Vector"])
            if "W" in v.inputs:
                v.inputs["W"].default_value = seed
        sep = N.new("ShaderNodeSeparateColor"); L.new(vc.outputs["Color"], sep.inputs[0])
        inside = mathn("GREATER_THAN", ve.outputs["Distance"], v=gap)
        chosen = mathn("LESS_THAN", sep.outputs[0], v=keep)
        mask = mathn("MULTIPLY", inside, chosen)
        return mask, palette(sep.outputs[1], STONES), ve.outputs["Distance"]

    # binder: warm pale grey with a fine sand speckle
    sand = N.new("ShaderNodeTexNoise"); sand.inputs["Scale"].default_value = 900.0
    sand.inputs["Detail"].default_value = 1.0
    L.new(GP, sand.inputs["Vector"])
    binder = palette(sand.outputs["Fac"], [(0.0, (0.52, 0.51, 0.48)), (0.30, (0.74, 0.73, 0.70)),
                                           (0.72, (0.80, 0.79, 0.76)), (0.80, (0.36, 0.35, 0.33))])
    col = binder
    gloss = None
    for scale, gap, keep, seed in ((160.0, 0.12, 0.30, 4.1), (55.0, 0.09, 0.40, 1.7), (18.0, 0.07, 0.42, 0.3)):   # small first, large on top
        mask, c, _ = chips(scale, gap, keep, seed)
        col = mix(mask, col, c)
        gloss = mask if gloss is None else mathn("MAXIMUM", gloss, mask)
    rough = N.new("ShaderNodeMapRange")
    L.new(gloss, rough.inputs[0])
    rough.inputs[3].default_value, rough.inputs[4].default_value = 0.30, 0.16
    b = N.new("ShaderNodeBsdfPrincipled")
    L.new(col, b.inputs["Base Color"]); L.new(rough.outputs[0], b.inputs["Roughness"])
    if "Coat Weight" in b.inputs:
        b.inputs["Coat Weight"].default_value = 0.35
        b.inputs["Coat Roughness"].default_value = 0.08
    bump = N.new("ShaderNodeBump"); bump.inputs["Strength"].default_value = 0.04
    bump.inputs["Distance"].default_value = 0.0005
    L.new(gloss, bump.inputs["Height"]); L.new(bump.outputs[0], b.inputs["Normal"])
    L.new(b.outputs[0], out.inputs[0])
    m.diffuse_color = (0.66, 0.65, 0.62, 1)
    return m


MAT.update(terrazzo=terrazzo_mat(),
           blackglass=principled("Black glass", (0.008, 0.008, 0.01), 0.06))
for k in ("terrazzo", "blackglass"):
    SB[k] = MB()
K0, K1 = FRAMES[1] + 0.003, FRAMES[2]
KT = 0.03                                    # terrazzo counter
GP = 0.028                                   # handle-less finger reveal


def sage_front(a, b, z0, z1, yf, pull="none", latch=None):
    """Sage slab front: finger (a drawer, routed finger pull), top / bottom / side (a door, black edge pull)."""
    if pull == "finger":
        finger_front("sage", a + G3, b - G3, z0 + G3, z1 - G3, yf)
    else:
        door_front("sage", a + G3, b - G3, z0 + G3, z1 - G3, yf, pull, latch)


# fridge column (30"): a panelled fridge to 6'-7", a cabinet over it; hinged on the east, so it opens to the counter
a, b = T1[0], T1[0] + 0.76
end_panel(a, a + EP, DB - CS_D, mat="sage"); a += EP                       # end panel over the counter's end
yf, zb = carcass(a, b, 0, TALL, CS_D, True)
sage_front(a, b, zb, 2.0, yf, "none"); sage_front(a, b, 2.0, TALL, yf, "bottom", "a")
for zz in (0.75, 1.85):                                                    # long black vertical bar pull
    SB["graphite"].box(a + 0.06, a + 0.075, yf - 0.045, yf, zz - 0.012, zz + 0.012)
SB["graphite"].cyl((a + 0.0675, yf - 0.05, 1.3), 0.0125, 1.2, "z", 12)
# microwave column (24"): two drawers, the microwave at eye level, a cabinet over
a, b = T1[0] + 0.76, T1[1]
end_panel(b - EP, b, DB - CS_D, mat="sage"); b -= EP                       # end panel over the workbench
yf, zb = carcass(a, b, 0, TALL, CS_D, True)
sage_front(a, b, zb, 0.62, yf, "finger"); sage_front(a, b, 0.62, 1.2, yf, "finger")
SB["blackglass"].box(a + 0.012, b - 0.012, yf - 0.004, yf + FT_, 1.2 + G3, 1.68 - G3)        # built-in microwave
SB["graphite"].box(a + 0.03, b - 0.03, yf - 0.006, yf - 0.004, 1.61, 1.65)                  # control strip
SB["led"].box(b - 0.12, b - 0.06, yf - 0.007, yf - 0.006, 1.623, 1.637)
sage_front(a, b, 1.68, TALL, yf, "bottom", "b")
# counter run, the full bay: drawers (24"), doors (33"), sink (36", centred on the island), dishwasher (24"),
# beverage fridge (18"), drawers
R0 = K0
_sc = (K0 + K1) / 2
units = [(K0, K0 + 0.61, "drawers"), (K0 + 0.61, _sc - 0.455, "doors"), (_sc - 0.455, _sc + 0.455, "sink"),
         (_sc + 0.455, _sc + 1.065, "dw"), (_sc + 1.065, _sc + 1.525, "bev"), (_sc + 1.525, K1, "drawers")]
for a, b, kind in units:
    if kind == "sink":                                                     # open box: room for the bowl and trap
        yf, zb = DB - CS_D, TOE
        SB["carcass"].box(a, b, yf + 0.075, DB, 0, zb)
        for xa, xb in ((a, a + 0.019), (b - 0.019, b)):
            SB["carcass"].box(xa, xb, yf + FT_, DB, zb, CTR - KT)
        SB["carcass"].box(a, b, yf + FT_, DB, zb, zb + 0.019)
        SB["carcass"].box(a, b, DB - 0.012, DB, zb, CTR - KT)
        SB["carcass"].box(a, b, yf + FT_, yf + FT_ + 0.012, CTR - KT - 0.1, CTR - KT)        # front rail, clear of the bowl
    else:
        yf, zb = carcass(a, b, 0, CTR - KT, CS_D, True)
    top = CTR - KT
    if kind in ("sink", "doors"):
        sage_front(a, (a + b) / 2, zb, top, yf, "top", "b"); sage_front((a + b) / 2, b, zb, top, yf, "top", "a")
    elif kind == "dw":
        sage_front(a, b, zb, top, yf, "top")
    elif kind == "bev":                                                    # 18" under-counter beverage fridge
        SB["carcass"].box(a + G3, b - G3, yf - 0.002, yf + FT_, zb + G3, top - G3)
        SB["glass"].box(a + 0.04, b - 0.04, yf - 0.004, yf - 0.002, zb + 0.04, top - GP - 0.04)
        SB["fridge"].box(a + 0.04, b - 0.04, DB - 0.05, DB - 0.04, zb + 0.05, top - GP - 0.05)
        for zz in (zb + 0.2, zb + 0.4, zb + 0.6):
            SB["chrome"].box(a + 0.04, b - 0.04, yf + 0.04, DB - 0.06, zz, zz + 0.006)
            for i in range(5):                                             # bottles lying on the racks
                SB["glass"].cyl((a + 0.08 + i * 0.075, yf + 0.25, zz + 0.04), 0.035, 0.4, "y", 10)
        edge_pull(a + G3, b - G3, zb + G3, top - G3, yf - 0.002, "top")
    else:
        h = (top - zb) / 3
        for i in range(3):
            sage_front(a, b, zb + i * h, zb + (i + 1) * h, yf, "finger")
# The sink: a 30" x 16" x 10" deep matte black (PVD steel) single bowl, undermounted, its 3/8"-radius corners
# matched by the cut-out in the terrazzo, which overhangs the bowl by 1/8" (a positive reveal). The cut-out
# sits 3" back from the counter edge. A matte black pull-down faucet with a side lever on the deck behind;
# underneath, a basket strainer, a chrome tailpiece and P-trap to the wall, and braided supplies on angle stops.
xs_ = _sc
SK_W, SK_D, SK_H, SK_R = 0.762, 0.406, 0.254, 0.0095
cy0 = DB - CS_D - 0.02 + 0.076; cy1 = cy0 + SK_D                       # cut-out, front and back
cx0, cx1 = xs_ - SK_W / 2, xs_ + SK_W / 2
ZU = CTR - KT                                                          # counter underside
T_ = SB["terrazzo"]
T_.box(R0, K1, DB - CS_D - 0.02, cy0, ZU, CTR)                         # front strip
T_.box(R0, K1, cy1, DB, ZU, CTR)                                       # back strip
T_.box(R0, cx0, cy0, cy1, ZU, CTR); T_.box(cx1, K1, cy0, cy1, ZU, CTR)
for (qx, qy, sx, sy) in ((cx0, cy0, 1, 1), (cx1, cy0, -1, 1), (cx1, cy1, -1, -1), (cx0, cy1, 1, -1)):
    cxr, cyr = qx + sx * SK_R, qy + sy * SK_R                          # filled corners round the cut-out
    arc_ = [(cxr - sx * SK_R * math.cos(t), cyr - sy * SK_R * math.sin(t)) for t in
            [k * math.pi / 2 / 8 for k in range(9)]]
    for (p0x, p0y), (p1x, p1y) in zip(arc_, arc_[1:]):
        T_.solid([(qx, qy, ZU), (p0x, p0y, ZU), (p1x, p1y, ZU), (qx, qy, CTR), (p0x, p0y, CTR), (p1x, p1y, CTR)],
                 [(0, 2, 1), (3, 4, 5), (1, 2, 5, 4), (0, 1, 4, 3), (2, 0, 3, 5)])


def sink_bowl(name, cx, cy, w, d, h, r, z_top):
    """Undermount bowl: a box open at the top, beveled corners and floor cove, a flange, solidified."""
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        v.co = Vector((cx + v.co.x * w, cy + v.co.y * d, z_top - h / 2 + v.co.z * h))
    bm.faces.ensure_lookup_table()
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.normal.z > 0.5], context="FACES_ONLY")
    vert_e = [e for e in bm.edges if abs(e.verts[0].co.z - e.verts[1].co.z) > h * 0.5]
    bmesh.ops.bevel(bm, geom=vert_e, offset=r, segments=6, affect="EDGES", profile=0.5)
    floor_e = [e for e in bm.edges if e.verts[0].co.z < z_top - h + 1e-4 and e.verts[1].co.z < z_top - h + 1e-4
               and not e.is_wire and len(e.link_faces) == 2 and any(f.normal.z < -0.5 for f in e.link_faces)
               and any(abs(f.normal.z) < 0.5 for f in e.link_faces)]
    bmesh.ops.bevel(bm, geom=floor_e, offset=0.016, segments=4, affect="EDGES", profile=0.5)
    rim = [e for e in bm.edges if e.is_boundary]
    ext = bmesh.ops.extrude_edge_only(bm, edges=rim)
    for v in [g for g in ext["geom"] if isinstance(g, bmesh.types.BMVert)]:
        v.co.x = cx + (v.co.x - cx) * (w / 2 + 0.025) / (w / 2)
        v.co.y = cy + (v.co.y - cy) * (d / 2 + 0.025) / (d / 2)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    for pg in me.polygons:
        pg.use_smooth = True
    try:
        me.set_sharp_from_angle(angle=math.radians(35))
    except Exception:
        pass
    o = bpy.data.objects.new(name, me)
    so = o.modifiers.new("Wall", "SOLIDIFY"); so.thickness = 0.0012; so.offset = 1.0
    o.data.materials.append(MAT["stainless"])
    C_PROG.objects.link(o)
    return o


MAT["stainless"] = principled("Black sink", (0.055, 0.055, 0.058), 0.42, 0.6)    # matte black PVD steel
MAT["tapblack"] = principled("Matte black tap", (0.016, 0.016, 0.017), 0.42, 0.4)
MAT["pvc"] = principled("Chrome trap", (0.78, 0.78, 0.78), 0.15, 1.0)
for k in ("tapblack", "pvc"):
    SB[k] = MB()
zf = ZU - SK_H                                                          # bowl floor
sink_bowl("Kitchen sink", xs_, (cy0 + cy1) / 2, SK_W + 0.006, SK_D + 0.006, SK_H, SK_R + 0.003, ZU)
yd = (cy0 + cy1) / 2 + 0.06                                             # drain, towards the back
SB["tapblack"].cyl((xs_, yd, zf + 0.0015), 0.056, 0.003, "z", 32)      # strainer flange
SB["chrome"].cyl((xs_, yd, zf + 0.0025), 0.042, 0.003, "z", 32)        # basket
SB["tapblack"].cyl((xs_, yd, zf + 0.004), 0.012, 0.004, "z", 16)       # post
# faucet: deck plate, body, lever, gooseneck to a pull-down spray head over the drain
yfa = cy1 + (DB - 0.02 - cy1) / 2
SB["tapblack"].cyl((xs_, yfa, CTR + 0.003), 0.032, 0.006, "z", 32)
SB["tapblack"].cyl((xs_, yfa, CTR + 0.11), 0.023, 0.21, "z", 32)
SB["tapblack"].cyl((xs_, yfa, CTR + 0.219), 0.019, 0.008, "z", 32)
SB["tapblack"].cyl((xs_ + 0.03, yfa, CTR + 0.16), 0.014, 0.018, "x", 24)   # lever hub
SB["tapblack"].tube((xs_ + 0.035, yfa, CTR + 0.165), (xs_ + 0.05, yfa + 0.02, CTR + 0.24), 0.0045, 12)
RG = (yfa - yd) / 2
z0g = CTR + 0.26
gpts = [(xs_, yfa, CTR + 0.21), (xs_, yfa, z0g - 0.02)]
gpts += [(xs_, yfa - RG + RG * math.cos(t), z0g + RG * math.sin(t)) for t in [k * math.pi / 28 for k in range(29)]]
sweep(SB["tapblack"], gpts, 0.0115, 20)                                 # gooseneck
SB["tapblack"].cyl((xs_, yd, z0g - 0.045), 0.0185, 0.085, "z", 28)      # spray head
SB["graphite"].cyl((xs_, yd, z0g - 0.0885), 0.014, 0.002, "z", 24)     # aerator
# under the bowl: tailpiece, P-trap and trap arm to the back panel; hot and cold supplies on angle stops
ztl = zf - 0.15
SB["pvc"].cyl((xs_, yd, (zf + ztl) / 2), 0.019, zf - ztl, "z", 20)     # tailpiece
SB["pvc"].cyl((xs_, yd, zf - 0.012), 0.03, 0.02, "z", 20)               # basket nut
_tr = [(xs_, yd, ztl)] + [(xs_, yd + 0.05 - 0.05 * math.cos(t), ztl - 0.05 * math.sin(t))
                          for t in [k * math.pi / 12 for k in range(13)]]
_tr += [(xs_, yd + 0.10, ztl + 0.02), (xs_, DB - 0.012, ztl + 0.02)]
sweep(SB["pvc"], _tr, 0.019, 20)                                       # P-trap and arm
SB["pvc"].cyl((xs_, DB - 0.017, ztl + 0.02), 0.035, 0.008, "y", 24)     # escutcheon
for sx in (-1, 1):                                                      # angle stops and braided supplies
    xa = xs_ + sx * 0.12; zs_ = TOE + 0.24
    SB["pvc"].cyl((xa, DB - 0.03, zs_), 0.009, 0.036, "y", 12)
    SB["pvc"].cyl((xa, DB - 0.045, zs_ + 0.015), 0.009, 0.03, "z", 12)
    SB["pvc"].cyl((xa, DB - 0.045, zs_ - 0.015), 0.012, 0.016, "z", 6)  # handle
    sweep(SB["chrome"], [(xa, DB - 0.045, zs_ + 0.03), (xa, DB - 0.045, zs_ + 0.15),
                         (xs_ + sx * 0.012, yfa, ZU - 0.12), (xs_ + sx * 0.012, yfa, ZU - 0.02)], 0.005, 10)
SB["chrome"].cyl((xs_, yfa, ZU - 0.05), 0.016, 0.1, "z", 16)            # faucet shank and nut

# Coffee station, on the counter west of the sink under the uppers (20" clear): a La Marzocco Linea Mini
# (14" x 17-3/4" x 15", stainless) on its own, a single-dose grinder with a walnut lid to its left and coffee
# canisters behind; to the right a knock box, a tamping mat with a walnut tamper, a dosing scale and two
# milk pitchers; espresso cups warming on the machine's top rail.
def rprism(mb, cx, cy, w, d, z0, z1, r, n=6):
    """A rounded-rectangle block (vertical sides), corners of radius r."""
    pts = []
    for qx, qy, a0 in ((1, 1, 0), (-1, 1, 90), (-1, -1, 180), (1, -1, 270)):
        ox, oy = cx + qx * (w / 2 - r), cy + qy * (d / 2 - r)
        pts += [(ox + r * math.cos(math.radians(a0 + 90 * k / n)), oy + r * math.sin(math.radians(a0 + 90 * k / n)))
                for k in range(n + 1)]
    m_ = len(pts)
    V = [(x, y, z0) for x, y in pts] + [(x, y, z1) for x, y in pts]
    F = [tuple(range(m_ - 1, -1, -1)), tuple(range(m_, 2 * m_))] + \
        [(k, (k + 1) % m_, m_ + (k + 1) % m_, m_ + k) for k in range(m_)]
    mb.solid(V, F)


def lathe_ax(mb, base, axis, prof, seg=32):
    """A closed (r, t) profile turned about an arbitrary axis from `base`; r = 0 collapses to the axis."""
    base = Vector(base); ax = Vector(axis).normalized()
    u = ax.orthogonal().normalized(); v = ax.cross(u)
    Vv, idx = [], []
    for r, t in prof:
        c = base + ax * t
        if r < 1e-7:
            idx.append([len(Vv)]); Vv.append(tuple(c))
        else:
            idx.append(list(range(len(Vv), len(Vv) + seg)))
            Vv += [tuple(c + (u * math.cos(2 * math.pi * k / seg) + v * math.sin(2 * math.pi * k / seg)) * r)
                   for k in range(seg)]
    Ff = []
    for a, b in zip(idx, idx[1:]):
        if len(a) == 1 and len(b) > 1:
            Ff += [(a[0], b[(k + 1) % seg], b[k]) for k in range(seg)]
        elif len(b) == 1 and len(a) > 1:
            Ff += [(a[k], a[(k + 1) % seg], b[0]) for k in range(seg)]
        elif len(a) > 1:
            Ff += [(a[k], a[(k + 1) % seg], b[(k + 1) % seg], b[k]) for k in range(seg)]
    mb.solid(Vv, Ff)


def brushed_steel():
    """Brushed stainless: a light steel with a fine directional grain and a soft, wide highlight."""
    m, nt, out = new_mat("Brushed stainless")
    N, L = nt.nodes, nt.links
    b = N.new("ShaderNodeBsdfPrincipled")
    b.inputs["Base Color"].default_value = (0.80, 0.80, 0.79, 1); b.inputs["Metallic"].default_value = 1.0
    b.inputs["Roughness"].default_value = 0.26
    try:
        b.inputs["Anisotropic"].default_value = 0.55
    except KeyError:
        pass
    tc = N.new("ShaderNodeTexCoord")
    mp = N.new("ShaderNodeMapping"); mp.inputs["Scale"].default_value = (1.0, 1.0, 900.0)
    L.new(tc.outputs["Object"], mp.inputs["Vector"])
    nz = N.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 3.0; nz.inputs["Detail"].default_value = 8.0
    L.new(mp.outputs[0], nz.inputs["Vector"])
    rg = N.new("ShaderNodeMapRange"); rg.inputs[3].default_value = 0.2; rg.inputs[4].default_value = 0.32
    L.new(nz.outputs["Fac"], rg.inputs[0]); L.new(rg.outputs[0], b.inputs["Roughness"])
    L.new(b.outputs[0], out.inputs[0])
    m.diffuse_color = (0.8, 0.8, 0.79, 1)
    return m


MAT.update(lmsteel=brushed_steel(),
           porcelain=principled("Cup porcelain", (0.90, 0.89, 0.86), 0.12),
           rubber=principled("Black rubber", (0.025, 0.025, 0.025), 0.85),
           mattblk=principled("Matte black powder coat", (0.022, 0.022, 0.024), 0.55),
           lmred=principled("La Marzocco red", (0.55, 0.03, 0.03), 0.3))
for k in ("lmsteel", "porcelain", "rubber"):
    SB[k] = MB()
_lmb, _gbd = MB(), MB()                     # bevelled panels: the machine's steel, the grinder's black body
Z0 = CTR
xm = K0 + 0.72; ymb = DB - 0.035                                       # machine centre line, back face
LMW, LMD, LMH = 0.357, 0.453, 0.377
ymf = ymb - LMD                                                         # front of the drip tray
ybf = ymb - 0.33                                                        # front face of the upper body
ZT = Z0 + 0.02                                                          # underside, on its feet
for sx in (-1, 1):                                                      # chrome feet
    for yy in (ymb - 0.03, ymf + 0.03):
        lathe(SB["chrome"], xm + sx * 0.155, yy, [(0, Z0), (0.013, Z0), (0.015, Z0 + 0.012), (0.011, ZT), (0, ZT)], 20)
# the body: one steel box over the tray, its side panels running forward and down to frame the drip tray
rprism(_lmb, xm, (ymb + ybf) / 2, LMW, ymb - ybf, ZT + 0.05, Z0 + LMH, 0.014, 4)
rprism(_lmb, xm, (ymb + ybf) / 2, LMW, ymb - ybf, ZT, ZT + 0.05, 0.014, 4)
for sx in (-1, 1):
    rprism(_lmb, xm + sx * (LMW / 2 - 0.012), (ybf + ymf) / 2 + 0.003, 0.024, ybf - ymf + 0.006, ZT, ZT + 0.085, 0.01, 4)
# drip tray: a steel pan between the side arms with a slotted steel grate over a dark well
rprism(_lmb, xm, (ybf + ymf) / 2, LMW - 0.05, ybf - ymf, ZT, ZT + 0.03, 0.008, 3)
SB["graphite"].box(xm - LMW / 2 + 0.03, xm + LMW / 2 - 0.03, ymf + 0.008, ybf, ZT + 0.03, ZT + 0.031)
for i in range(15):
    gx = xm - 0.14 + i * 0.02
    _lmb.box(gx - 0.0065, gx + 0.0065, ymf + 0.012, ybf - 0.004, ZT + 0.031, ZT + 0.034)
_lmb.box(xm - LMW / 2 + 0.03, xm + LMW / 2 - 0.03, ymf + 0.004, ymf + 0.012, ZT + 0.031, ZT + 0.034)
# top: a raised cup tray with a polished rail all round
_lmb.box(xm - LMW / 2 + 0.03, xm + LMW / 2 - 0.03, ybf + 0.03, ymb - 0.03, Z0 + LMH, Z0 + LMH + 0.004)
for sx in (-1, 1):
    SB["chrome"].tube((xm + sx * (LMW / 2 - 0.02), ymb - 0.03, Z0 + LMH + 0.028),
                      (xm + sx * (LMW / 2 - 0.02), ybf + 0.03, Z0 + LMH + 0.028), 0.0045, 12)
    for yy in (ymb - 0.03, ybf + 0.03):
        SB["chrome"].cyl((xm + sx * (LMW / 2 - 0.02), yy, Z0 + LMH + 0.013), 0.0045, 0.03, "z", 10)
        lathe(SB["chrome"], xm + sx * (LMW / 2 - 0.02), yy, [(0, Z0 + LMH + 0.024), (0.007, Z0 + LMH + 0.024),
              (0.0075, Z0 + LMH + 0.028), (0.007, Z0 + LMH + 0.032), (0, Z0 + LMH + 0.032)], 14)
for yy in (ymb - 0.03, ybf + 0.03):
    SB["chrome"].tube((xm - LMW / 2 + 0.02, yy, Z0 + LMH + 0.028), (xm + LMW / 2 - 0.02, yy, Z0 + LMH + 0.028), 0.0045, 12)
# front: the La Marzocco nameplate, a slim black plate with a red rule
rprism(SB["graphite"], xm, ybf - 0.0015, 0.15, 0.003, Z0 + 0.322, Z0 + 0.346, 0.0012, 2)
_lmb.box(xm - 0.05, xm + 0.05, ybf - 0.0035, ybf - 0.003, Z0 + 0.332, Z0 + 0.336)
SB["chrome"].box(xm - 0.05, xm + 0.05, ybf - 0.0036, ybf - 0.0032, Z0 + 0.332, Z0 + 0.336)
MB_red = MB(); MB_red.box(xm - 0.06, xm - 0.052, ybf - 0.0036, ybf - 0.003, Z0 + 0.328, Z0 + 0.340)
# the saturated group: a domed chrome nose out of the face, the group ring and shower below it
lathe_ax(SB["chrome"], (xm, ybf, Z0 + 0.245), (0, -1, 0),
         [(0, 0), (0.05, 0), (0.05, 0.01), (0.047, 0.022), (0.039, 0.032), (0.025, 0.037), (0, 0.039)], 48)
yg = ybf - 0.045
lathe(SB["chrome"], xm, yg, [(0, Z0 + 0.226), (0.047, Z0 + 0.226), (0.049, Z0 + 0.218), (0.049, Z0 + 0.2),
                             (0.045, Z0 + 0.194), (0, Z0 + 0.194)], 48)
# portafilter: basket body with ears and a double spout, a chrome neck and a turned walnut handle
lathe(SB["chrome"], xm, yg, [(0, Z0 + 0.193), (0.044, Z0 + 0.193), (0.043, Z0 + 0.185), (0.036, Z0 + 0.163),
                             (0.024, Z0 + 0.152), (0, Z0 + 0.15)], 40)
for sx in (-1, 1):
    SB["chrome"].box(xm + sx * 0.044 - 0.006, xm + sx * 0.044 + 0.006, yg - 0.008, yg + 0.008, Z0 + 0.186, Z0 + 0.192)
lathe(SB["chrome"], xm, yg, [(0, Z0 + 0.152), (0.012, Z0 + 0.152), (0.012, Z0 + 0.144), (0, Z0 + 0.142)], 20)
for sx in (-1, 1):
    sweep(SB["chrome"], [(xm, yg, Z0 + 0.146), (xm + sx * 0.012, yg, Z0 + 0.14), (xm + sx * 0.02, yg, Z0 + 0.125)], 0.0045, 10)
_hd = Vector((0, -0.97, -0.24)).normalized()
_h0 = Vector((xm, yg - 0.038, Z0 + 0.178))
lathe_ax(SB["chrome"], _h0, _hd, [(0, -0.006), (0.009, -0.006), (0.011, 0.0), (0.01, 0.045), (0.013, 0.05), (0, 0.052)], 20)
lathe_ax(SB["dwalnut"], _h0 + _hd * 0.05, _hd, [(0, 0), (0.0135, 0), (0.0155, 0.02), (0.0175, 0.07), (0.0165, 0.1),
                                               (0.012, 0.112), (0, 0.114)], 28)
# brew paddle on the group head, walnut
lathe_ax(SB["chrome"], (xm + 0.035, ybf - 0.01, Z0 + 0.296), (0, -1, 0), [(0, 0), (0.011, 0), (0.011, 0.014), (0, 0.016)], 18)
lathe_ax(SB["dwalnut"], (xm + 0.035, ybf - 0.022, Z0 + 0.296), Vector((0.35, -0.85, 0.38)).normalized(),
         [(0, 0), (0.0075, 0), (0.0095, 0.03), (0.0085, 0.052), (0, 0.056)], 18)
# hot water (left) and steam (right): chrome bosses, walnut knobs, the steam joystick and a jointed wand
for sx in (-1, 1):
    kx = xm + sx * 0.128
    lathe_ax(SB["chrome"], (kx, ybf, Z0 + 0.285), (0, -1, 0),
             [(0, 0), (0.024, 0), (0.024, 0.006), (0.02, 0.012), (0.014, 0.016), (0, 0.016)], 32)
    lathe_ax(SB["dwalnut"], (kx, ybf - 0.016, Z0 + 0.285), (0, -1, 0),
             [(0, 0), (0.017, 0), (0.019, 0.012), (0.018, 0.024), (0.013, 0.032), (0, 0.034)], 32)
    lathe_ax(SB["chrome"], (kx, ybf, Z0 + 0.225), (0, -1, 0),
             [(0, 0), (0.016, 0), (0.016, 0.01), (0.012, 0.02), (0, 0.022)], 24)               # wand ball joint
    if sx > 0:                                                                                   # steam wand
        sweep(SB["chrome"], [(kx, ybf - 0.018, Z0 + 0.225), (kx + 0.004, ybf - 0.04, Z0 + 0.215),
                             (kx + 0.012, ybf - 0.065, Z0 + 0.17), (kx + 0.018, ybf - 0.075, Z0 + 0.1)], 0.0052, 14)
        lathe(SB["chrome"], kx + 0.018, ybf - 0.075, [(0, Z0 + 0.105), (0.0065, Z0 + 0.105), (0.0065, Z0 + 0.088),
                                                      (0.004, Z0 + 0.083), (0, Z0 + 0.083)], 16)
    else:                                                                                        # hot-water spout
        sweep(SB["chrome"], [(kx, ybf - 0.018, Z0 + 0.225), (kx, ybf - 0.04, Z0 + 0.215), (kx, ybf - 0.048, Z0 + 0.17)], 0.0055, 14)
_o = _lmb.obj("Linea Mini body", MAT["lmsteel"], C_PROG)
_o.data.polygons.foreach_set("use_smooth", [True] * len(_o.data.polygons))
_bv = _o.modifiers.new("Soft arris", "BEVEL"); _bv.width = 0.0025; _bv.segments = 3; _bv.limit_method = "ANGLE"
_bv.harden_normals = True
MB_red.obj("Linea Mini badge", MAT["lmred"], C_PROG)
# espresso cups warming on the top, upside down
for i, (cx_, cy_) in enumerate(((-0.1, -0.05), (-0.03, -0.05), (0.04, -0.05), (0.11, -0.05), (-0.065, -0.14), (0.005, -0.14))):
    zc = Z0 + LMH + 0.004
    lathe(SB["porcelain"], xm + cx_, ymb + cy_ - 0.06, [(0, zc + 0.058), (0.029, zc + 0.058), (0.031, zc + 0.054),
          (0.033, zc + 0.035), (0.031, zc + 0.016), (0.027, zc + 0.006), (0.0225, zc), (0, zc)], 32)
# grinder: a single-dose conical grinder, a rounded matte black body on a forward plinth, a walnut hopper lid,
# a chrome chute and dial, and a steel dosing cup with a walnut handle
xg = K0 + 0.33; yg_ = DB - 0.15
rprism(_gbd, xg, yg_ - 0.02, 0.135, 0.23, Z0, Z0 + 0.025, 0.03, 6)                          # plinth
rprism(_gbd, xg, yg_ + 0.03, 0.125, 0.15, Z0 + 0.025, Z0 + 0.29, 0.05, 8)                     # body
lathe(SB["dwalnut"], xg, yg_ + 0.03, [(0, Z0 + 0.29), (0.056, Z0 + 0.29), (0.058, Z0 + 0.3), (0.056, Z0 + 0.318),
                                      (0.045, Z0 + 0.328), (0, Z0 + 0.331)], 40)
lathe_ax(SB["chrome"], (xg, yg_ - 0.045, Z0 + 0.155), (0, -1, 0),
         [(0, 0), (0.016, 0), (0.016, 0.02), (0.013, 0.028), (0, 0.028)], 24)                    # chute
lathe_ax(SB["chrome"], (xg + 0.0626, yg_ + 0.03, Z0 + 0.22), (1, 0, 0),
         [(0, 0), (0.02, 0), (0.021, 0.008), (0.018, 0.014), (0, 0.015)], 32)                    # grind dial
lathe(SB["lmsteel"], xg, yg_ - 0.085, [(0, Z0 + 0.025), (0.031, Z0 + 0.025), (0.033, Z0 + 0.075), (0.035, Z0 + 0.082),
                                       (0.031, Z0 + 0.082), (0.029, Z0 + 0.03), (0, Z0 + 0.03)], 32)
lathe_ax(SB["dwalnut"], (xg - 0.033, yg_ - 0.085, Z0 + 0.06), (-1, 0, 0),
         [(0, 0), (0.0065, 0), (0.0075, 0.03), (0.006, 0.038), (0, 0.04)], 14)
# coffee canisters against the splash: vacuum canisters with steel lids and knobs
for i, (cxo, h, mat) in enumerate(((K0 + 0.12, 0.19, "cer_black"), (K0 + 0.205, 0.15, "cer_cream"))):
    lathe(SB[mat], cxo, DB - 0.08, [(0, Z0), (0.043, Z0), (0.046, Z0 + 0.006), (0.046, Z0 + h - 0.006),
                                    (0.044, Z0 + h), (0, Z0 + h)], 40)
    lathe(SB["lmsteel"], cxo, DB - 0.08, [(0, Z0 + h), (0.046, Z0 + h), (0.047, Z0 + h + 0.008), (0.044, Z0 + h + 0.014),
                                          (0.012, Z0 + h + 0.016), (0.011, Z0 + h + 0.03), (0.0, Z0 + h + 0.031)], 40)
# right of the machine: knock box, tamping mat and tamper, scale, milk pitchers
xk = xm + 0.31
rprism(_gbd, xk, DB - 0.25, 0.12, 0.16, Z0, Z0 + 0.11, 0.025, 6)
SB["graphite"].box(xk - 0.05, xk + 0.05, DB - 0.31, DB - 0.19, Z0 + 0.108, Z0 + 0.111)
SB["rubber"].tube((xk - 0.053, DB - 0.25, Z0 + 0.1), (xk + 0.053, DB - 0.25, Z0 + 0.1), 0.009, 16)
xt = xm + 0.5
rprism(SB["rubber"], xt, DB - 0.33, 0.16, 0.2, Z0, Z0 + 0.012, 0.015)                     # tamping mat
lathe(SB["lmsteel"], xt - 0.03, DB - 0.36, [(0, Z0 + 0.012), (0.029, Z0 + 0.012), (0.029, Z0 + 0.03), (0.01, Z0 + 0.034), (0, Z0 + 0.034)], 28)
lathe(SB["dwalnut"], xt - 0.03, DB - 0.36, [(0, Z0 + 0.034), (0.011, Z0 + 0.034), (0.016, Z0 + 0.06), (0.022, Z0 + 0.085),
                                            (0.02, Z0 + 0.1), (0, Z0 + 0.102)], 24)
rprism(_gbd, xt + 0.03, DB - 0.26, 0.07, 0.07, Z0 + 0.0, Z0 + 0.016, 0.008, 4)               # dosing scale
SB["lamp"].box(xt + 0.015, xt + 0.045, DB - 0.2955, DB - 0.295, Z0 + 0.006, Z0 + 0.012)
for i, (dx, sc) in enumerate(((0.0, 1.0), (0.09, 0.82))):                                  # milk pitchers
    px_ = xt + 0.13 + dx; py_ = DB - 0.13
    lathe(SB["lmsteel"], px_, py_, [(0, Z0), (0.04 * sc, Z0), (0.042 * sc, Z0 + 0.06 * sc), (0.034 * sc, Z0 + 0.11 * sc),
                                    (0.036 * sc, Z0 + 0.12 * sc), (0.032 * sc, Z0 + 0.118 * sc), (0.03 * sc, Z0 + 0.012),
                                    (0, Z0 + 0.012)], 40)
    SB["lmsteel"].solid([(px_ - 0.012 * sc, py_ - 0.03 * sc, Z0 + 0.118 * sc), (px_ + 0.012 * sc, py_ - 0.03 * sc, Z0 + 0.118 * sc),
                         (px_, py_ - 0.055 * sc, Z0 + 0.125 * sc)], [(0, 1, 2)])           # spout
    sweep(SB["lmsteel"], [(px_, py_ + 0.038 * sc, Z0 + 0.1 * sc), (px_, py_ + 0.065 * sc, Z0 + 0.085 * sc),
                          (px_, py_ + 0.06 * sc, Z0 + 0.04 * sc), (px_, py_ + 0.04 * sc, Z0 + 0.03 * sc)], 0.004, 8)
_o = _gbd.obj("Coffee bar black bodies", MAT["mattblk"], C_PROG)
_o.data.polygons.foreach_set("use_smooth", [True] * len(_o.data.polygons))
_bv = _o.modifiers.new("Soft arris", "BEVEL"); _bv.width = 0.004; _bv.segments = 3; _bv.limit_method = "ANGLE"
_bv.harden_normals = True
# salmon uppers over the run, black edge pulls on the bottom edge
yu, _ = carcass(R0, K1, UP_Z, TALL, UP_D, False)
NU = 5
for i in range(NU):
    a = R0 + i * (K1 - R0) / NU; b = R0 + (i + 1) * (K1 - R0) / NU
    door_front("salmon", a + G3, b - G3, UP_Z + G3, TALL - G3, yu, "bottom", "b" if i % 2 == 0 else "a")
led(R0 + 0.02, K1 - 0.02, DB - UP_D + 0.05, UP_Z - 0.001)
# Counter stools after the Herman Miller Zeph: a one-piece contoured monoshell (seat flowing up into a wrapped
# back), a removable 3D-knit seat pad, a gas-lift column, a footring and a four-star base, the whole stool
# dipped in one colour (here the uppers' salmon, the pad a shade deeper). Seat 25" for the 36" counter.
MAT["knit"] = principled("Stool knit pad", (0.40, 0.085, 0.05), 0.95)
MAT["stool"] = MAT["salmon"]
MAT["stoolchrome"], MAT["caster"] = MAT["chrome"], MAT["tyre"]
SB["knit"], SB["stool"], SB["stoolchrome"], SB["caster"] = MB(), MB(), MB(), MB()   # shaded smooth after they are built
_ZP = [(0.215, -0.040), (0.212, -0.012), (0.180, 0.000), (0.090, -0.012), (-0.010, -0.017), (-0.100, -0.010),
       (-0.160, 0.012), (-0.195, 0.070), (-0.212, 0.150), (-0.222, 0.230), (-0.228, 0.300), (-0.230, 0.345)]
_ZW = [0.200, 0.212, 0.222, 0.226, 0.226, 0.218, 0.200, 0.182, 0.184, 0.196, 0.204, 0.198]


def _shell(mb, P, nu, nv, t):
    """A thick surface from a parametric P(i, j) -> Vector (i across, j along): top and bottom skins and edges."""
    G = [[P(i, j) for i in range(nu)] for j in range(nv)]
    def nrm(i, j):
        pu = G[j][min(i + 1, nu - 1)] - G[j][max(i - 1, 0)]
        pv = G[min(j + 1, nv - 1)][i] - G[max(j - 1, 0)][i]
        n = pv.cross(pu)
        return n.normalized() if n.length > 1e-9 else Vector((0, 0, 1))
    V = [G[j][i] + nrm(i, j) * (t / 2) for j in range(nv) for i in range(nu)] + \
        [G[j][i] - nrm(i, j) * (t / 2) for j in range(nv) for i in range(nu)]
    o = nu * nv
    ix = lambda i, j: j * nu + i
    F = []
    for j in range(nv - 1):
        for i in range(nu - 1):
            a, b, c, d = ix(i, j), ix(i + 1, j), ix(i + 1, j + 1), ix(i, j + 1)
            F += [(a, d, c, b), (o + a, o + b, o + c, o + d)]
    ring = [ix(i, 0) for i in range(nu)] + [ix(nu - 1, j) for j in range(1, nv)] + \
           [ix(i, nv - 1) for i in range(nu - 2, -1, -1)] + [ix(0, j) for j in range(nv - 2, 0, -1)]
    for k in range(len(ring)):
        a, b = ring[k], ring[(k + 1) % len(ring)]
        F.append((a, b, o + b, o + a))
    mb.solid(V, F)


def _crs(pts, t):
    """Catmull-Rom through pts (floats or tuples) at parameter t in [0, len - 1]."""
    n = len(pts) - 1
    k = min(int(t), n - 1); f = t - k
    p0, p1, p2, p3 = (pts[max(k - 1, 0)], pts[k], pts[k + 1], pts[min(k + 2, n)])
    def one(a, b, c, d):
        return 0.5 * (2 * b + (c - a) * f + (2 * a - 5 * b + 4 * c - d) * f * f + (3 * b - a - 3 * c + d) * f ** 3)
    if isinstance(p1, tuple):
        return tuple(one(*q) for q in zip(p0, p1, p2, p3))
    return one(p0, p1, p2, p3)


def _torus(mb, c, R, r, nu=48, nv=12):
    cx, cy, cz = c
    V = [(cx + (R + r * math.cos(b)) * math.cos(a), cy + (R + r * math.cos(b)) * math.sin(a), cz + r * math.sin(b))
         for a in (2 * math.pi * i / nu for i in range(nu)) for b in (2 * math.pi * j / nv for j in range(nv))]
    F = [(i * nv + j, i * nv + (j + 1) % nv, ((i + 1) % nu) * nv + (j + 1) % nv, ((i + 1) % nu) * nv + j)
         for i in range(nu) for j in range(nv)]
    mb.solid(V, F)


def zeph_stool(cx, cy, H=0.64):
    oz = H + 0.017
    NU, NV = 29, 34
    tmax = len(_ZP) - 1
    def P(i, j, pad=False, nv=NV, t0=0.0, t1=tmax):
        u = -1 + 2 * i / (NU - 1)
        t = t0 + (t1 - t0) * j / (nv - 1)
        yy, zz = _crs(_ZP, t)
        bk = min(1.0, max(0.0, (t - 5.0) / 3.0)); bk = bk * bk * (3 - 2 * bk)
        w = _crs(_ZW, t) * (0.88 if pad else 1.0)
        zz += 0.014 * u ** 4 * (1 - bk)                                  # seat gently dished, edges rolled
        yy += 0.07 * u ** 2 * bk                                         # back wrapped round the hips
        return Vector((cx + u * w, cy + yy, oz + zz + (0.0115 if pad else 0.0)))
    _shell(SB["stool"], P, NU, NV, 0.011)
    _shell(SB["knit"], lambda i, j: P(i, j, True, 12, 1.15, 5.3), NU, 12, 0.012)   # knit pad on the seat
    SB["stool"].cyl((cx, cy - 0.02, H - 0.045), 0.085, 0.05, "z", 40)  # seat plate and lift mechanism
    ZH = 0.135                                                           # top of the base hub
    SB["stoolchrome"].cyl((cx, cy, H - 0.073), 0.027, 0.012, "z", 40)   # chrome collar under the plate
    SB["stoolchrome"].cyl((cx, cy, (0.37 + H - 0.075) / 2), 0.019, H - 0.075 - 0.37, "z", 40)   # chrome column
    SB["stool"].cyl((cx, cy, (ZH + 0.37) / 2), 0.031, 0.37 - ZH, "z", 40)                    # salmon gas-lift sleeve
    SB["stool"].cyl((cx, cy, 0.37 - 0.006), 0.033, 0.012, "z", 40)                           # sleeve lip
    hx = (cx + 0.05, cy - 0.01, H - 0.058)                               # height-adjust lever, chrome rod
    SB["stoolchrome"].tube(hx, (cx + 0.19, cy - 0.01, H - 0.062), 0.0045, 12)
    SB["stoolchrome"].tube((cx + 0.19, cy - 0.01, H - 0.062), (cx + 0.215, cy + 0.025, H - 0.072), 0.0045, 12)
    SB["stoolchrome"].cyl((cx + 0.215, cy + 0.025, H - 0.072), 0.0065, 0.008, "z", 12)
    _torus(SB["stool"], (cx, cy, 0.30), 0.19, 0.0105, 64, 16)           # footring at 11-3/4", round
    for k in range(3):
        a = 2 * math.pi * k / 3 + math.pi / 2
        SB["stool"].tube((cx + 0.02 * math.cos(a), cy + 0.02 * math.sin(a), 0.30),
                         (cx + 0.183 * math.cos(a), cy + 0.183 * math.sin(a), 0.30), 0.0075, 16)
    SB["stool"].cyl((cx, cy, 0.30), 0.036, 0.03, "z", 40)                # footring clamp
    SB["stool"].cyl((cx, cy, ZH - 0.025), 0.05, 0.05, "z", 40)           # hub
    for k in range(5):                                                   # five-star base on twin-wheel casters
        a = 2 * math.pi * k / 5 + math.pi / 2
        ca, sa = math.cos(a), math.sin(a)
        R0, R1 = 0.04, 0.265
        prev = None
        for f in [i / 6 for i in range(7)]:                              # leg tapering and dropping to the tip
            r = R0 + (R1 - R0) * f
            q = Vector((cx + r * ca, cy + r * sa, ZH - 0.02 - 0.03 * f * f))
            if prev is not None:
                SB["stool"].beam(prev[0], q, 0.040 - 0.012 * f, 0.03 - 0.008 * f, (-sa, ca, 0))
            prev = (q, f)
        tip = Vector((cx + R1 * ca, cy + R1 * sa, 0))
        SB["stool"].cyl((tip.x, tip.y, 0.09), 0.019, 0.05, "z", 32)    # caster housing
        wc = tip + Vector((ca, sa, 0)) * 0.018 + Vector((0, 0, 0.032))
        ax = Vector((-sa, ca, 0))
        for side in (-1, 1):                                             # twin wheels either side of the fork
            c0 = wc + ax * (side * 0.006); c1 = wc + ax * (side * 0.022)
            SB["caster"].tube(c0, c1, 0.032, 32)
            SB["stoolchrome"].tube(c1, c1 + ax * (side * 0.0015), 0.012, 20)       # hub cap
        SB["stool"].beam(Vector((tip.x, tip.y, 0.068)), wc, 0.010, 0.012, (ca, sa, 0))   # fork


def alabaster_mat():
    """Natural alabaster: warm translucent white with drifting amber veins, glowing from the lamp inside."""
    m, nt, out = new_mat("Alabaster")
    N, L = nt.nodes, nt.links
    tc = N.new("ShaderNodeTexCoord")
    warp = N.new("ShaderNodeTexNoise"); warp.inputs["Scale"].default_value = 9.0; warp.inputs["Detail"].default_value = 4.0
    L.new(tc.outputs["Object"], warp.inputs["Vector"])
    mix = N.new("ShaderNodeMix"); mix.data_type = "VECTOR"; mix.inputs[0].default_value = 0.35
    L.new(tc.outputs["Object"], mix.inputs[4]); L.new(warp.outputs["Color"], mix.inputs[5])
    nz = N.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 6.0; nz.inputs["Detail"].default_value = 6.0
    nz.inputs["Roughness"].default_value = 0.62
    L.new(mix.outputs[1], nz.inputs["Vector"])
    dv = N.new("ShaderNodeMath"); dv.operation = "SUBTRACT"; dv.inputs[1].default_value = 0.5
    L.new(nz.outputs["Fac"], dv.inputs[0])
    ab = N.new("ShaderNodeMath"); ab.operation = "ABSOLUTE"; L.new(dv.outputs[0], ab.inputs[0])
    vein = N.new("ShaderNodeMapRange"); vein.inputs[1].default_value = 0.0; vein.inputs[2].default_value = 0.022
    vein.inputs[3].default_value = 1.0; vein.inputs[4].default_value = 0.0
    L.new(ab.outputs[0], vein.inputs[0])                                       # 1 on a vein, 0 in the clear stone
    cloud = N.new("ShaderNodeTexNoise"); cloud.inputs["Scale"].default_value = 4.0; cloud.inputs["Detail"].default_value = 3.0
    L.new(tc.outputs["Object"], cloud.inputs["Vector"])
    base = N.new("ShaderNodeMix"); base.data_type = "RGBA"
    base.inputs[6].default_value = (0.93, 0.89, 0.81, 1); base.inputs[7].default_value = (0.84, 0.64, 0.42, 1)
    cr = N.new("ShaderNodeMapRange"); cr.inputs[1].default_value = 0.48; cr.inputs[2].default_value = 0.68
    L.new(cloud.outputs["Fac"], cr.inputs[0]); L.new(cr.outputs[0], base.inputs[0])     # soft amber clouds
    col = N.new("ShaderNodeMix"); col.data_type = "RGBA"; col.inputs[7].default_value = (0.58, 0.36, 0.18, 1)
    L.new(vein.outputs[0], col.inputs[0]); L.new(base.outputs[2], col.inputs[6])
    b = N.new("ShaderNodeBsdfPrincipled")
    L.new(col.outputs[2], b.inputs["Base Color"])
    b.inputs["Roughness"].default_value = 0.38
    b.inputs["Subsurface Weight"].default_value = 0.6
    b.inputs["Subsurface Radius"].default_value = (0.02, 0.012, 0.006)
    glow = N.new("ShaderNodeMix"); glow.data_type = "RGBA"
    glow.inputs[6].default_value = (1.0, 0.74, 0.46, 1); glow.inputs[7].default_value = (0.50, 0.24, 0.08, 1)
    L.new(vein.outputs[0], glow.inputs[0])
    L.new(glow.outputs[2], b.inputs["Emission Color"])
    b.inputs["Emission Strength"].default_value = 2.6
    L.new(b.outputs[0], out.inputs[0])
    m.diffuse_color = (0.93, 0.88, 0.80, 1)
    return m


MAT.update(alabaster=alabaster_mat(), brass=principled("Polished brass", (0.78, 0.53, 0.22), 0.22, 1.0))
for k in ("alabaster", "brass"):
    SB[k] = MB()


# the bar: a terrazzo waterfall island in the work zone, facing the kitchen across a 3'-6" aisle; sage storage
# on the kitchen side, a 12" overhang and five salmon counter stools on the lift side, five alabaster pendants.
# It runs the length of the kitchen counter, end to end with it.
IS_D, IS_OV = 0.76, 0.30
ix0, ix1 = K0, K1
IS_L = ix1 - ix0
iyk = YF - 1.07                                  # kitchen-side face of the island
iys = iyk - IS_D                                 # seating edge of the top
for xa in (ix0, ix1 - 0.04):                                               # waterfall ends
    SB["terrazzo"].box(xa, xa + 0.04, iys, iyk, 0, CTR)
SB["terrazzo"].box(ix0, ix1, iys, iyk, CTR - 0.04, CTR)                    # top
SB["carcass"].box(ix0 + 0.04, ix1 - 0.04, iys + IS_OV, iyk - 0.07, 0, TOE)
SB["carcass"].box(ix0 + 0.04, ix1 - 0.04, iys + IS_OV, iyk - FT_, TOE, CTR - 0.04)
SB["sage"].box(ix0 + 0.04, ix1 - 0.04, iys + IS_OV - 0.012, iys + IS_OV, TOE, CTR - 0.04)   # seating-side panel
nf = 5
for i in range(nf):                                                        # kitchen side: doors and drawers
    a = ix0 + 0.04 + i * (IS_L - 0.08) / nf; b = a + (IS_L - 0.08) / nf
    if i in (1, 3):
        for z0, z1 in ((TOE, 0.42), (0.42, CTR - 0.04)):
            finger_front("sage", a + G3, b - G3, z0 + G3, z1 - G3, iyk, d=1)
    else:
        door_front("sage", a + G3, b - G3, TOE + G3, CTR - 0.04 - G3, iyk, "top", {0: "b", 2: None, 4: "a"}[i], d=1)
for i in range(5):                                                         # counter stools
    zeph_stool(ix0 + IS_L * (i + 0.5) / 5, iys - 0.10)
# Odyssey alabaster pendants (Vakker, single head, brass & white): a 5.9" x 3.5" drum of natural alabaster,
# open underneath, on a polished brass socket cup and a slim brass rod to a brass canopy. Four of them, a pair
# either side of the 4'-0" skylight over the island's centre (none hangs in the skylight well), the drums' undersides 34" above the counter; a warm 3000 K lamp in each lights the stone and the top.
for px in ((ix0 + ix1) / 2 + d_ for d_ in (-1.5, -0.9, 0.9, 1.5)):   # two pairs, clear of the skylight well over the centre
    yc = iys + IS_D / 2
    ztop = under(yc) - (SL_U if SLATS else RD) / COS
    zb = CTR + 0.864; H, R, rr, t = 0.09, 0.075, 0.007, 0.007; zt = zb + H
    arc = lambda r0, z0, a0, a1, n=5: [(r0 + rr * math.cos(math.radians(a0 + (a1 - a0) * k / n)),
                                         z0 + rr * math.sin(math.radians(a0 + (a1 - a0) * k / n))) for k in range(n + 1)]
    lathe(SB["alabaster"], px, yc, [(0, zt)] + arc(R - rr, zt - rr, 90, 0) + arc(R - rr, zb + rr, 0, -90)
          + [(R - t, zb), (R - t, zt - 0.012), (0, zt - 0.012)], 40)                          # the stone drum
    cup = [(0, zt - 0.001), (0.025, zt - 0.001), (0.025, zt + 0.003), (0.019, zt + 0.006), (0.019, zt + 0.034)]
    cup += [(0.0045 + 0.0145 * math.cos(math.radians(a)), zt + 0.034 + 0.022 * math.sin(math.radians(a)))
            for a in range(15, 91, 15)]
    cup += [(0.0045, zt + 0.064), (0.006, zt + 0.066), (0.006, zt + 0.072), (0, zt + 0.072)]
    lathe(SB["brass"], px, yc, cup, 32)                                                  # socket cup
    SB["brass"].cyl((px, yc, (zt + 0.072 + ztop - 0.02) / 2), 0.0032, ztop - 0.02 - zt - 0.072, "z", 12)   # rod
    lathe(SB["brass"], px, yc, [(0, ztop), (0.055, ztop), (0.055, ztop - 0.012), (0.048, ztop - 0.02),
                                (0.009, ztop - 0.022), (0, ztop - 0.022)], 32)          # canopy
    lathe(SB["led"], px, yc, [(0, zt - 0.014)] + [(0.026 * math.sin(math.radians(a)), zt - 0.04 - 0.026 * math.cos(math.radians(a)))
                                                   for a in range(170, -1, -30)] + [(0, zt - 0.066)], 16)   # globe lamp
    _lt = bpy.data.lights.new("Odyssey pendant", "POINT")
    _lt.energy, _lt.color, _lt.shadow_soft_size = 22.0, (1.0, 0.78, 0.55), 0.03
    _lo = bpy.data.objects.new("Odyssey pendant light", _lt)
    _lo.location = (px, yc, zb + 0.03)
    C_PROG.objects.link(_lo)
# terrazzo backsplash, counter to the datum band, round the uppers
SB["terrazzo"].box(R0, K1, DB - 0.02, DB, CTR, UP_Z)
if DATUM - 0.05 - TALL > 0.05:
    SB["terrazzo"].box(R0, K1, DB - 0.02, DB, TALL, DATUM - 0.05)

# bay 4: drawer banks under four upper cabinets
x0, x1 = U2
w = (x1 - x0) / 4
for i in range(4):
    base_unit(x0 + i * w, x0 + (i + 1) * w, "doors" if i == 1 else "drawers")
upper_run(x0, x1, 4, split=2.30 if TALL > 2.7 else None)

# Bays 2-3: the working wall, in two zones on the column line between them.
#   Bay 2, the workbench: a tool-chest drawer bank, then an open bench (knee space) with a bench vise on the
#   front edge and a rolling shop stool; on the pegboard above, F-clamps on a rail and a cordless-tool station
#   (a slotted steel shelf: drill, impact driver, impact wrench, angle grinder, batteries below, charger).
#   Bay 3, the hand tools: tool-chest drawer banks under the worktop; on the pegboard, metric and SAE
#   combination-wrench racks, a ratchet and socket rails, a screwdriver rack, pliers hung by their jaws,
#   hammers, a torque wrench, a level and a tape. A power strip runs along both, over the worktop.
#   Above both: an open hutch with labelled scoop-front bins and a few boxes, LED under it.
MAT["tool_y"] = principled("Tool yellow", (0.75, 0.48, 0.02), 0.5)
MAT["grip"] = principled("Tool grips red", (0.45, 0.03, 0.02), 0.6)
for k in ("tool_y", "grip"):
    SB[k] = MB()
x0, x1 = HT
xb = FRAMES[3]                                                      # column line between bays 2 and 3
yp = DB - 0.02                                                      # pegboard face
YT = yp - 0.012                                                     # tool centre plane, just off the board

# ---- base: bay 2 = drawer bank + open bench; bay 3 = four drawer banks
XK0 = x0 + 0.99                                                     # open bench from here to the column line
base_unit(x0, XK0)
SB["carcass"].box(XK0, xb, DB - 0.02, DB, 0, CTR - TOP_T)           # knee space: black back
SB["front"].box(xb - 0.02, xb, DB - CS_D, DB, 0, CTR - TOP_T)       # end panel at the column line
nb3 = 4
for i in range(nb3):
    base_unit(xb + i * (x1 - xb) / nb3, xb + (i + 1) * (x1 - xb) / nb3)

# bench vise on the front edge, over the drawer bank's end (for a solid mount)
vx, yfe = XK0 + 0.16, DB - CS_D - 0.025
SB["graphite"].cyl((vx, yfe + 0.12, CTR + 0.02), 0.075, 0.04, "z", 20)                     # swivel base
SB["graphite"].box(vx - 0.055, vx + 0.055, yfe - 0.02, yfe + 0.19, CTR + 0.04, CTR + 0.12)  # body
SB["graphite"].box(vx - 0.08, vx + 0.08, yfe - 0.005, yfe + 0.035, CTR + 0.10, CTR + 0.18)  # fixed jaw
SB["graphite"].box(vx - 0.08, vx + 0.08, yfe - 0.075, yfe - 0.035, CTR + 0.10, CTR + 0.18)  # moving jaw
SB["chrome"].box(vx - 0.078, vx + 0.078, yfe - 0.036, yfe - 0.034, CTR + 0.125, CTR + 0.178)  # jaw plates
SB["chrome"].box(vx - 0.078, vx + 0.078, yfe - 0.006, yfe - 0.004, CTR + 0.125, CTR + 0.178)
SB["graphite"].box(vx - 0.03, vx + 0.03, yfe - 0.16, yfe - 0.07, CTR + 0.06, CTR + 0.10)    # slide
SB["chrome"].cyl((vx, yfe - 0.19, CTR + 0.08), 0.012, 0.08, "y", 10)                        # screw
SB["chrome"].cyl((vx, yfe - 0.235, CTR + 0.08), 0.009, 0.28, "x", 8)                        # T-handle
for s_ in (-1, 1):
    SB["chrome"].cyl((vx + s_ * 0.14, yfe - 0.235, CTR + 0.08), 0.016, 0.03, "x", 10)
# rolling shop stool in the knee space
sx, sy = (XK0 + xb) / 2 + 0.25, DB - CS_D - 0.35
SB["carcass"].cyl((sx, sy, 0.6), 0.18, 0.07, "z", 24)
SB["chrome"].cyl((sx, sy, 0.34), 0.022, 0.46, "z", 10)
for k in range(5):
    ang = k * 2 * math.pi / 5
    ex, ey = sx + 0.26 * math.cos(ang), sy + 0.26 * math.sin(ang)
    SB["graphite"].beam((sx, sy, 0.09), (ex, ey, 0.07), 0.03, 0.025, (0, 0, 1))
    SB["carcass"].cyl((ex, ey, 0.035), 0.03, 0.025, "x", 10)

# ---- pegboard (perforated: see the "peg" material), power strip, hutch
SB["peg"].box(x0, x1, DB - 0.02, DB, CTR, HUT_Z)
SB["graphite"].box(x0 + 0.05, x1 - 0.05, yp - 0.035, yp, CTR + 0.06, CTR + 0.1)               # power strip
xo = x0 + 0.25
while xo < x1 - 0.2:
    SB["towel"].box(xo - 0.025, xo + 0.025, yp - 0.036, yp - 0.035, CTR + 0.068, CTR + 0.092)
    xo += 0.45
SB["carcass"].box(x0, x1, DB - 0.012, DB, HUT_Z, TALL)               # hutch back
nm = max(2, round((x1 - x0) / 1.27))
mw = (x1 - x0) / nm
for k in range(nm + 1):
    xx = min(max(x0 + k * mw, x0 + 0.0125), x1 - 0.0125)
    SB["salmon"].box(xx - 0.0125, xx + 0.0125, DB - UP_D, DB, HUT_Z, TALL)
HUT_S = [HUT_Z, HUT_Z + (TALL - HUT_Z) / 2]
for zs in HUT_S + [TALL - 0.025]:
    SB["salmon"].box(x0, x1, DB - UP_D, DB, zs, zs + 0.025)
led(x0 + 0.02, x1 - 0.02, DB - UP_D + 0.05, HUT_Z - 0.001)
random.seed(11)
for zs in HUT_S:                                                    # scoop-front bins, labelled; some boxes
    zs += 0.025
    hb = min(0.24, (TALL - HUT_Z) / 2 - 0.08)
    for k in range(nm):
        a, b = x0 + k * mw + 0.035, x0 + (k + 1) * mw - 0.035
        if (k + int(zs * 7)) % 4 == 3:                              # a pair of archive boxes instead
            for j in range(2):
                xa = a + j * (b - a) / 2 + 0.01
                SB["kraft"].box(xa, xa + (b - a) / 2 - 0.02, DB - UP_D + 0.03, DB - 0.03, zs, zs + hb)
            continue
        nbins = 4
        bw = (b - a - 0.015 * (nbins - 1)) / nbins
        for j in range(nbins):
            xa = a + j * (bw + 0.015)
            yb0 = DB - UP_D + 0.03
            SB["graphite"].box(xa, xa + bw, yb0 + 0.05, DB - 0.03, zs, zs + hb)                 # body
            SB["graphite"].box(xa, xa + bw, yb0, yb0 + 0.05, zs, zs + hb * 0.55)                # scoop front
            SB["towel"].box(xa + bw * 0.25, xa + bw * 0.75, yb0 - 0.002, yb0, zs + hb * 0.25, zs + hb * 0.42)


def peg(x, z):                                                      # a steel pegboard hook
    SB["steel"].cyl((x, yp - 0.025, z), 0.003, 0.05, "y", 6)


# ---- bay 2 board: F-clamps on a rail (left), cordless-tool station (right)
cx = x0 + 0.12
SB["steel"].box(cx - 0.04, cx + 0.62, yp - 0.03, yp, 1.70, 1.72)                           # clamp rail
for i in range(5):
    x = cx + i * 0.13
    L = 0.30 + 0.04 * (i % 3)
    SB["steel"].box(x - 0.007, x + 0.007, YT - 0.003, YT + 0.003, 1.72 - L, 1.74)           # bar
    SB["grip"].box(x - 0.01, x + 0.075, YT - 0.012, YT + 0.012, 1.68, 1.715)                # fixed jaw
    SB["grip"].box(x - 0.01, x + 0.07, YT - 0.012, YT + 0.012, 1.72 - L + 0.07, 1.72 - L + 0.1)  # sliding jaw
    SB["butcher"].cyl((x + 0.06, YT, 1.72 - L + 0.035), 0.013, 0.07, "z", 10)              # screw handle
SB["tool_y"].box(cx - 0.02, cx + 0.62, YT - 0.012, YT + 0.012, 1.08, 1.14)                  # 24" level
for x in (cx + 0.1, cx + 0.5):
    peg(x, 1.075)
# cordless station: a slotted steel shelf, tools seated by the motor, handles and batteries below
shx0, shx1, shz = XK0 + 0.1, xb - 0.1, 1.46
SB["graphite"].box(shx0, shx1, yp - 0.24, yp, shz - 0.02, shz)
for x in (shx0 + 0.03, shx1 - 0.03):
    SB["graphite"].box(x - 0.005, x + 0.005, yp - 0.22, yp, shz - 0.14, shz - 0.02)          # brackets
TOOLS = [("drill", 0.21), ("impact", 0.17), ("wrench", 0.22), ("grinder", 0.30)]
x = shx0 + 0.14
for kind, ln in TOOLS:
    yb = yp - 0.12
    if kind == "grinder":                                           # angle grinder lying on the shelf
        SB["graphite"].cyl((x + 0.05, yb, shz + 0.035), 0.033, ln, "x", 14)
        SB["steel"].cyl((x + 0.05 + ln / 2 - 0.02, yb - 0.04, shz + 0.035), 0.06, 0.012, "y", 20)  # guard
        SB["grip"].box(x - 0.1, x - 0.06, yb - 0.03, yb + 0.03, shz + 0.005, shz + 0.065)        # battery
        x += 0.42
        continue
    r = 0.034 if kind != "wrench" else 0.04
    SB["graphite"].cyl((x, yb - 0.02, shz + r), r, ln, "y", 14)                                 # motor body
    SB["grip"].cyl((x, yb + ln / 2 - 0.01, shz + r), r * 1.02, 0.03, "y", 14)                   # red end cap
    SB["chrome"].cyl((x, yb - 0.02 - ln / 2 - 0.02, shz + r), 0.012 if kind == "drill" else 0.008, 0.045, "y", 10)
    SB["grip"].box(x - 0.018, x + 0.018, yb - 0.035, yb + 0.03, shz - 0.17, shz)                # handle, through the slot
    SB["graphite"].box(x - 0.04, x + 0.04, yb - 0.07, yb + 0.05, shz - 0.24, shz - 0.17)        # battery
    x += 0.2
SB["graphite"].box(shx1 - 0.2, shx1 - 0.02, yp - 0.2, yp - 0.04, shz, shz + 0.06)           # charger
SB["grip"].box(shx1 - 0.17, shx1 - 0.05, yp - 0.17, yp - 0.07, shz + 0.06, shz + 0.11)       # battery on it

# ---- bay 3 board: the hand tools
bx = xb + 0.1
# combination wrenches, metric then SAE, box end up on a rack, graduated
for rack in range(2):
    rx = bx + rack * 0.62
    SB["graphite"].box(rx - 0.02, rx + 0.56, yp - 0.03, yp, 1.715, 1.735)                   # rack rail
    for i in range(12):
        x = rx + 0.02 + i * 0.045
        L = 0.12 + i * 0.012
        r = 0.009 + i * 0.0007
        zt = 1.712
        SB["chrome"].cyl((x, YT, zt - r), r, 0.006, "y", 14)                                 # box end
        SB["chrome"].box(x - r * 0.45, x + r * 0.45, YT - 0.0025, YT + 0.0025, zt - L + r, zt - r)  # shank
        for s_ in (-1, 1):                                                                   # open end
            SB["chrome"].box(x + s_ * r * 0.55 - r * 0.25, x + s_ * r * 0.55 + r * 0.25, YT - 0.003, YT + 0.003,
                             zt - L - r * 0.4, zt - L + r * 0.5)
# socket rails under the wrenches: 3/8" and 1/2" drive, graduated, and two ratchets
for row, (zr, r0) in enumerate(((1.36, 0.0085), (1.22, 0.012))):
    rx0, rx1 = bx, bx + 0.95
    SB["grip"].box(rx0, rx1, yp - 0.03, yp - 0.005, zr - 0.02, zr)                          # rail
    x = rx0 + 0.03
    i = 0
    while x < rx1 - 0.03:
        r = r0 + i * 0.0011
        SB["chrome"].cyl((x + r, yp - 0.0175, zr + 0.02 + row * 0.006), r, 0.04 + row * 0.012, "z", 14)
        x += 2 * r + 0.012
        i += 1
for j, x in enumerate((bx + 1.05, bx + 1.15)):                                               # ratchets
    peg(x, 1.45)
    SB["chrome"].cyl((x, YT, 1.425), 0.022 + 0.004 * j, 0.012, "y", 16)
    SB["chrome"].box(x - 0.007, x + 0.007, YT - 0.004, YT + 0.004, 1.2 - 0.04 * j, 1.405)
    SB["carcass"].box(x - 0.009, x + 0.009, YT - 0.006, YT + 0.006, 1.2 - 0.04 * j, 1.29 - 0.04 * j)
# screwdriver rack: handles up, shafts down through the rack
sx0 = bx + 1.3
SB["graphite"].box(sx0, sx0 + 0.62, yp - 0.06, yp, 1.53, 1.55)
for i in range(13):
    x = sx0 + 0.03 + i * 0.044
    SB["grip" if i % 3 else "carcass"].cyl((x, yp - 0.035, 1.61), 0.0125, 0.12, "z", 10)  # handle
    SB["carcass"].cyl((x, yp - 0.035, 1.675), 0.009, 0.01, "z", 10)
    sl = 0.08 + 0.025 * (i % 4)
    SB["chrome"].cyl((x, yp - 0.035, 1.53 - sl / 2), 0.0035, sl, "z", 6)                   # shaft
# pliers, hung by the jaws: slip-joint, needle-nose, diagonal cutters, locking, groove-joint
px0 = bx + 2.05
for i, (L, spread) in enumerate(((0.2, 0.035), (0.21, 0.025), (0.18, 0.03), (0.24, 0.03), (0.26, 0.04))):
    x = px0 + i * 0.12
    zp = 1.66
    peg(x, zp + 0.05)
    SB["chrome"].box(x - 0.009, x + 0.009, YT - 0.004, YT + 0.004, zp, zp + 0.055 + 0.02 * (i == 1))  # jaws
    SB["chrome"].cyl((x, YT, zp), 0.011, 0.012, "y", 12)                                         # pivot
    for s_ in (-1, 1):
        a = Vector((x, YT, zp)); b = Vector((x + s_ * spread, YT, zp - L))
        SB["chrome"].beam(a, a + (b - a) * 0.35, 0.012, 0.007, (0, 1, 0))
        SB["grip"].beam(a + (b - a) * 0.35, b, 0.016, 0.01, (0, 1, 0))                         # dipped grips
# hammers, head up on two hooks: claw, ball-peen, dead-blow
hx0 = bx + 2.75
for i, kind in enumerate(("claw", "peen", "dead")):
    x = hx0 + i * 0.2
    zh = 1.62
    for s_ in (-1, 1):
        peg(x + s_ * 0.03, zh - 0.025)
    if kind == "dead":
        SB["grip"].cyl((x, YT - 0.01, zh), 0.032, 0.13, "x", 16)
        SB["carcass"].box(x - 0.014, x + 0.014, YT - 0.024, YT + 0.004, zh - 0.34, zh - 0.03)
    else:
        SB["graphite"].box(x - 0.06, x + 0.05, YT - 0.024, YT + 0.002, zh - 0.013, zh + 0.013)
        if kind == "claw":
            SB["graphite"].beam((x + 0.05, YT - 0.011, zh), (x + 0.1, YT - 0.011, zh - 0.025), 0.02, 0.026, (0, 1, 0))
        else:
            SB["graphite"].cyl((x + 0.06, YT - 0.011, zh), 0.016, 0.03, "x", 12)
        SB["butcher" if kind == "claw" else "carcass"].box(x - 0.011, x + 0.011, YT - 0.02, YT, zh - 0.33, zh - 0.013)
# torque wrench on two hooks along the bottom, and a tape measure
tx = bx + 1.3
for x in (tx + 0.1, tx + 0.45):
    peg(x, 1.115)
SB["chrome"].box(tx, tx + 0.5, YT - 0.006, YT + 0.006, 1.12, 1.135)
SB["carcass"].box(tx + 0.33, tx + 0.5, YT - 0.009, YT + 0.009, 1.117, 1.138)
SB["chrome"].cyl((tx - 0.012, YT, 1.1275), 0.02, 0.014, "y", 14)
peg(bx + 2.2, 1.21)
SB["tool_y"].box(bx + 2.16, bx + 2.24, YT - 0.02, YT + 0.01, 1.13, 1.205)

# F. East wall: built further down (east_wall), once the cars are in to lend their wheels. The electrical panel
#    is in its corner tall; the room is conditioned by a ducted unit, so no head on the wall.

# G. EV chargers on the door piers, beside the frame columns, one per car bay, at the door wall.
for xb in BAY_LINES[1:5]:
    SB["graphite"].box(xb + FB / 2 + 0.04, xb + FB / 2 + 0.38, CD, CD + 0.14, 1.05, 1.5)
    SB["led"].box(xb + FB / 2 + 0.17, xb + FB / 2 + 0.25, CD + 0.141, CD + 0.145, 1.4, 1.42)
    SB["carcass"].cyl((xb + FB / 2 + 0.21, CD + 0.1, 0.85), 0.14, 0.05, "y", 16)

for key, mb in SB.items():
    if mb.v:
        mb.obj("Storage " + key, MAT.get(key) or MAT["glulam"], C_PROG)
for nm_ in ("Storage stool", "Storage knit", "Storage stoolchrome", "Storage caster", "Storage alabaster",
            "Storage brass", "Storage cer_cream", "Storage cer_terra", "Storage cer_green", "Storage cer_black",
            "Storage silver", "Storage bronze", "Storage linen", "Storage dbrass", "Storage stem", "Storage lmsteel",
            "Storage porcelain", "Storage chrome", "Storage dwalnut"):                       # the stools shade smooth, sharp by angle
    o_ = bpy.data.objects.get(nm_)
    if o_:
        o_.data.polygons.foreach_set("use_smooth", [True] * len(o_.data.polygons))
        try:
            o_.data.set_sharp_from_angle(angle=math.radians(40))
        except Exception as e:
            print("sharp by angle failed", e)
        o_.data.update()
if HELMETS:
    hm = bpy.data.meshes.new("helmet")
    bm = bmesh.new(); bmesh.ops.create_uvsphere(bm, u_segments=20, v_segments=12, radius=1.0); bm.to_mesh(hm); bm.free()
    for p in hm.polygons:
        p.use_smooth = True
    hmats = [principled("Helmet %d" % i, c, 0.2) for i, c in enumerate(
        [(0.85, 0.85, 0.83), (0.5, 0.03, 0.02), (0.02, 0.02, 0.02), (0.55, 0.56, 0.58)])]
    hm.materials.append(hmats[0])
    for (loc, k) in HELMETS:
        o = bpy.data.objects.new("helmet", hm)
        C_PROG.objects.link(o)
        o.scale = (0.13, 0.15, 0.14); o.location = loc
        o.material_slots[0].link = "OBJECT"; o.material_slots[0].material = hmats[k]


# ------------------------------------------------------------------ planting
ico = bpy.data.meshes.new("plant")
bm = bmesh.new(); bmesh.ops.create_icosphere(bm, subdivisions=2, radius=1.0); bm.to_mesh(ico); bm.free()
trunk_me = MB(); trunk_me.cyl((0, 0, 0.5), 1.0, 1.0, "z", 10)
trunk_mesh = trunk_me.obj("trunk", MAT["trunk"], C_TMP).data
for o in list(C_TMP.objects):
    drop(o)
ico.materials.append(MAT["green"][0])


def plant(x, y, r, h=None, col=C_SITE, z=0.0, mat=None):
    o = bpy.data.objects.new("plant", ico)
    col.objects.link(o)
    h = h or r * random.uniform(0.7, 1.1)
    o.scale = (r * random.uniform(0.85, 1.15), r * random.uniform(0.85, 1.15), h)
    o.location = (x, y, z + h * 0.55)
    o.rotation_euler = (0, 0, random.uniform(0, 6.28))
    o.material_slots[0].link = "OBJECT"
    o.material_slots[0].material = mat or random.choice(MAT["green"])
    return o


def tree(x, y, h=6.0, r=2.2):
    t = bpy.data.objects.new("tree trunk", trunk_mesh)
    C_SITE.objects.link(t)
    t.scale = (0.14, 0.14, h * 0.75)
    t.location = (x, y, -0.1)
    for k in range(5):
        a = random.uniform(0, 6.28)
        rr = r * random.uniform(0.55, 0.85)
        plant(x + math.cos(a) * r * 0.45, y + math.sin(a) * r * 0.45, rr, rr * 0.75,
              z=h * random.uniform(0.62, 0.8) - rr * 0.4)


def bed(x0, x1, y0, y1, n, rmin, rmax, z=-0.1, col=C_SITE):
    for _ in range(n):
        plant(random.uniform(x0, x1), random.uniform(y0, y1), random.uniform(rmin, rmax), z=z, col=col)


# Landscape: a desert garden of photo-scanned plants (Quixel Megascans, free on Fab), in drifts. Tall
# spineless yuccas and columnar cacti for height, golden barrel cacti, aloes, red fountain grass, grey
# rhazya and rosemary mounds and kangaroo paw, round the house on all sides; olive trees beyond. Placed by
# dart-throwing with a spacing per plant, kept off the stepping stones; the lighter scan variants only.
LANDSCAPE = {           # folder: (variants, height range in metres or None for its own size x scale range, spacing)
    "spineless_yucca": ("BCDE", (1.6, 3.0), 1.5),
    "column_cactus": ("A", (1.2, 2.2), 0.9),
    "barrel_cactus": ("A", None, 0.7),
    "aloe_vera": ("BCF", None, 0.75),
    "red_fountain_grass": ("ABD", None, 0.8),
    "rhazya": ("FGH", None, 0.95),
    "rosemary": ("DEFG", None, 0.8),
    "kangaroo_paw": ("ABC", None, 0.7),
}
SCALE = {"barrel_cactus": (1.2, 1.9), "aloe_vera": (1.0, 1.4), "red_fountain_grass": (1.0, 1.35),
         "rhazya": (1.0, 1.4), "rosemary": (1.4, 2.0), "kangaroo_paw": (0.85, 1.1)}
_rl = random.Random(23)
_placed = []


def _clear(x, y, r):
    if XO - 2.95 < x < XO - 1.25 and PATIO_R[2] - 6.8 < y < PATIO_R[2]:   # the stepping stones
        return False
    _pb = (PATIO_R[0] - PATIO_BAND - 0.3, PATIO_R[1] + 0.6, PATIO_R[2] - PATIO_BAND - 0.3, PATIO_R[3] + PATIO_BAND + 0.3)
    for x0, x1, y0, y1 in (APRON, PATIO_R, _pb):                     # the paving and the patio's planting band
        if x0 - r < x < x1 + r and y0 - r < y < y1 + r:
            return False
    return all((x - px_) ** 2 + (y - py_) ** 2 > (r + pr_) ** 2 for px_, py_, pr_ in _placed)


def drift(x0, x1, y0, y1, mix, n, tries=60):
    """n plants in the rectangle, species drawn by weight from mix ({folder: weight}), in small clumps."""
    names, w = zip(*mix.items())
    for _ in range(n):
        f = _rl.choices(names, w)[0]
        vars_, hr, sp = LANDSCAPE[f]
        for _t in range(tries):
            x, y = _rl.uniform(x0, x1), _rl.uniform(y0, y1)
            if _clear(x, y, sp * 0.5):
                break
        else:
            continue
        v = _rl.choice(vars_)
        if hr:
            o = ms_place(f, v, (x, y, -0.1), height=_rl.uniform(*hr), rot=_rl.uniform(0, 6.28))
        else:
            o = ms_place(f, v, (x, y, -0.1), scale=_rl.uniform(*SCALE.get(f, (1.0, 1.2))), rot=_rl.uniform(0, 6.28))
        if o:
            for c_ in list(o.users_collection):
                c_.objects.unlink(o)
            C_SITE.objects.link(o)
            o["landscape"] = 1
        _placed.append((x, y, sp * 0.5))


WEST = {"spineless_yucca": 2, "column_cactus": 3, "barrel_cactus": 4, "aloe_vera": 4, "red_fountain_grass": 5,
        "rhazya": 3, "rosemary": 3, "kangaroo_paw": 3}
drift(PATIO_R[0] - PATIO_BAND - 6.0, PATIO_R[0] - PATIO_BAND - 0.5, PATIO_R[2] - 2.0, PATIO_R[3] + 2.0, WEST, 36)  # the garden past the band
drift(XO - 5.0, XO - WALL - 0.2, PATIO_R[2] - PATIO_BAND - 3.5, PATIO_R[2] - PATIO_BAND - 0.3, {"aloe_vera": 3, "barrel_cactus": 3, "red_fountain_grass": 2,
                                               "column_cactus": 1}, 10)        # by the stepping stones
drift(PATIO_R[0], X_E + 2.0, D + WALL + 0.9, D + WALL + 2.8,
      {"rosemary": 3, "rhazya": 3, "red_fountain_grass": 3, "kangaroo_paw": 2, "spineless_yucca": 1}, 26)   # north
drift(X_E + WALL + 0.3, X_E + WALL + 2.4, -0.5, D + 2.0,
      {"rhazya": 3, "red_fountain_grass": 2, "aloe_vera": 1, "spineless_yucca": 1}, 12)                    # east


# Lounge planting: photo-scanned plants in matte stoneware and concrete planters, grouped in the south-west
# corner (bird of paradise and elephant ear), spaced along the glass (snake plants, a dragon tree), a lady palm
# in the north-west corner by the library, a ZZ between the chair and the sectional, and a tall olive tree in a
# white belly pot at the north end of the sectional (after the AllModern Alvina, scaled up to about 9 ft).
MAT.update(pl_cream=glaze_mat("Planter cream stoneware", (0.78, 0.75, 0.68), 0.85, speck=(0.32, 0.29, 0.25)),
           pl_char=glaze_mat("Planter charcoal", (0.075, 0.075, 0.08), 0.8, speck=(0.2, 0.2, 0.2)),
           pl_white=glaze_mat("Planter white", (0.86, 0.85, 0.82), 0.6),
           bark=principled("Olive bark", (0.19, 0.165, 0.13), 0.85))
PLB = {}


def planter(kind, mat, cx, cy, D, H):
    """A designer planter, its soil just below the rim; returns the soil level."""
    R = D / 2; zs_ = H - 0.035
    if kind == "cyl":            # straight cylinder, eased rim
        prof = [(0, 0), (R - 0.012, 0), (R, 0.012), (R, H - 0.008), (R - 0.006, H), (R - 0.022, H), (R - 0.024, zs_), (0, zs_)]
    elif kind == "bowl":         # low, wide bowl
        prof = [(0, 0), (R * 0.55, 0), (R * 0.8, H * 0.2), (R * 0.96, H * 0.52), (R, H * 0.85), (R, H - 0.006),
                (R - 0.008, H), (R - 0.026, H), (R - 0.03, zs_), (0, zs_)]
    elif kind == "tall":         # tall, gently tapered to the foot
        prof = [(0, 0), (R * 0.78 - 0.01, 0), (R * 0.78, 0.01), (R, H - 0.008), (R - 0.006, H), (R - 0.022, H),
                (R - 0.025, zs_), (0, zs_)]
    else:                        # "belly": rounded, fullest low, an inturned lip
        prof = [(0, 0), (R * 0.62, 0), (R * 0.86, H * 0.12), (R, H * 0.42), (R * 0.97, H * 0.72), (R * 0.9, H - 0.01),
                (R * 0.88, H), (R * 0.84, H), (R * 0.83, zs_), (0, zs_)]
    PLB.clear(); PLB.update(pot=MB(), soil=MB(), bark=MB(), mat=mat)
    lathe(PLB["pot"], cx, cy, prof, 72)
    ri = prof[-3][0] - 0.004
    lathe(PLB["soil"], cx, cy, [(0, zs_ - 0.01), (ri, zs_ - 0.01), (ri, zs_ + 0.004), (ri * 0.6, zs_ + 0.008), (0, zs_ + 0.009)], 48)
    return zs_ + 0.004


_OLV = {}


def olive_leaf_mat():
    """Olive leaves: dark grey-green above, silvery beneath, each leaf a touch lighter or darker. Made once."""
    if "m" in _OLV:
        return _OLV["m"]
    m, nt, out = new_mat("Olive leaf")
    N, L = nt.nodes, nt.links
    b = N.new("ShaderNodeBsdfPrincipled"); b.inputs["Roughness"].default_value = 0.48
    geo = N.new("ShaderNodeNewGeometry")
    mx = N.new("ShaderNodeMix"); mx.data_type = "RGBA"
    mx.inputs[6].default_value = (0.11, 0.145, 0.08, 1); mx.inputs[7].default_value = (0.33, 0.37, 0.30, 1)
    L.new(geo.outputs["Backfacing"], mx.inputs[0])
    rv = N.new("ShaderNodeMapRange"); rv.inputs[3].default_value = 0.75; rv.inputs[4].default_value = 1.2
    L.new(geo.outputs["Random Per Island"], rv.inputs[0])
    hs = N.new("ShaderNodeHueSaturation"); L.new(mx.outputs[2], hs.inputs["Color"]); L.new(rv.outputs[0], hs.inputs["Value"])
    L.new(hs.outputs[0], b.inputs["Base Color"])
    tl = N.new("ShaderNodeBsdfTranslucent"); tl.inputs["Color"].default_value = (0.16, 0.22, 0.08, 1)
    ms = N.new("ShaderNodeMixShader"); ms.inputs[0].default_value = 0.18
    L.new(b.outputs[0], ms.inputs[1]); L.new(tl.outputs[0], ms.inputs[2]); L.new(ms.outputs[0], out.inputs[0])
    m.diffuse_color = (0.2, 0.25, 0.16, 1)
    _OLV["m"] = m
    return m


def olive_tree(cx, cy, z0, H, seed=11, bark=None, coarse=1.0, girth=1.0):
    """A young olive: three slim, gently wandering trunks leaning apart, an airy oval crown of thin branches
    and twigs set with pairs of narrow leaves. bark: the builder for the wood (the pot's by default); coarse
    makes the leaves larger and fewer (for trees seen from further off), girth thickens the wood."""
    rnd = random.Random(seed); lv = MB(); up = Vector((0, 0, 1))
    sc = max(1.0, H / 2.2) ** 0.85                      # branch and twig lengths grow with the tree
    BK = bark if bark is not None else PLB["bark"]
    def path(p, d, Lp, n, wob, lift=0.0):
        pts = [Vector(p)]; d = Vector(d).normalized()
        for _ in range(n):
            d = (d + Vector((rnd.gauss(0, wob), rnd.gauss(0, wob), rnd.gauss(0, wob) * 0.6 + lift))).normalized()
            pts.append(pts[-1] + d * (Lp / n))
        return pts
    def limb(pts, r0, r1, seg=8):                      # one continuous tube, tapering from r0 to r1
        P = [Vector(p) for p in pts]; n = len(P)
        T = [((P[min(i + 1, n - 1)] - P[max(i - 1, 0)]).normalized()) for i in range(n)]
        e1 = (Vector((1, 0, 0)) if abs(T[0].x) < 0.9 else Vector((0, 1, 0)))
        V = []
        for i in range(n):
            e1 = (e1 - T[i] * e1.dot(T[i])).normalized(); e2 = T[i].cross(e1)
            r = r0 + (r1 - r0) * i / (n - 1)
            V += [P[i] + e1 * (r * math.cos(2 * math.pi * k / seg)) + e2 * (r * math.sin(2 * math.pi * k / seg)) for k in range(seg)]
        F = [tuple(range(seg - 1, -1, -1)), tuple(range((n - 1) * seg, n * seg))]
        F += [(i * seg + k, i * seg + (k + 1) % seg, (i + 1) * seg + (k + 1) % seg, (i + 1) * seg + k)
              for i in range(n - 1) for k in range(seg)]
        BK.solid(V, F)
    def leaf(p, t, s):
        dv = (t * 0.55 + s * 0.8 + Vector((0, 0, rnd.uniform(-0.4, 0.1)))).normalized()
        w = dv.cross(up); w = w.normalized() if w.length > 1e-3 else s
        nr = w.cross(dv).normalized()
        tw = rnd.uniform(-0.7, 0.7); w2 = w * math.cos(tw) + nr * math.sin(tw); n2 = nr * math.cos(tw) - w * math.sin(tw)
        Ll = rnd.uniform(0.05, 0.075) * coarse; Wl = Ll * rnd.uniform(0.14, 0.19); f = Wl * 0.3; p0 = p + dv * 0.004
        V = [p0, p0 + dv * Ll * 0.3 + w2 * Wl * 0.45 + n2 * f, p0 + dv * Ll * 0.3 - w2 * Wl * 0.45 + n2 * f,
             p0 + dv * Ll * 0.65 + w2 * Wl * 0.42 + n2 * f, p0 + dv * Ll * 0.65 - w2 * Wl * 0.42 + n2 * f, p0 + dv * Ll - n2 * f * 0.5]
        lv.solid(V, [(0, 1, 3, 5), (0, 5, 4, 2)])
    def leaves_on(pts, start=0.0, step=0.022 * coarse):
        sm_, acc = [], 0.0
        for a, b in zip(pts, pts[1:]):
            sl = (b - a).length; t = (b - a) / sl
            while acc <= sl:
                sm_.append((a + t * acc, t)); acc += step * rnd.uniform(0.8, 1.25)
            acc -= sl
        for p, t in sm_[int(len(sm_) * start):]:
            s0 = t.cross(up); s0 = s0.normalized() if s0.length > 1e-3 else Vector((1, 0, 0))
            ph = rnd.uniform(0, math.pi); s = (s0 * math.cos(ph) + t.cross(s0) * math.sin(ph)).normalized()
            leaf(p, t, s); leaf(p, t, -s)
        tt = (pts[-1] - pts[-2]).normalized()
        for _ in range(3):
            leaf(pts[-1], tt, Vector((rnd.gauss(0, 1), rnd.gauss(0, 1), rnd.gauss(0, 0.3))).normalized())
    for k in range(3):
        az = 2 * math.pi * k / 3 + rnd.uniform(-0.3, 0.3); lean = math.radians(rnd.uniform(5, 11))
        d = Vector((math.sin(lean) * math.cos(az), math.sin(lean) * math.sin(az), math.cos(lean)))
        tr = path((cx + 0.03 * math.cos(az), cy + 0.03 * math.sin(az), z0 - 0.02), d, H * rnd.uniform(0.88, 1.0), 16, 0.07, 0.04)
        limb(tr, 0.022 * girth, 0.004 * girth)
        for i, p in enumerate(tr[:-1]):
            h = (p.z - z0) / H
            if h < 0.36:
                continue
            for _ in range(2 if h < 0.85 else 1):
                f = math.sin(math.pi * min(1.0, (h - 0.33) / 0.67))           # an oval crown, fullest mid-height
                a2 = rnd.uniform(0, 2 * math.pi); el = math.radians(rnd.uniform(25, 55))
                bd = Vector((math.cos(el) * math.cos(a2), math.cos(el) * math.sin(a2), math.sin(el)))
                br = path(p, bd, (0.15 + 0.36 * f) * sc * rnd.uniform(0.75, 1.15), 6, 0.18, 0.02)
                limb(br, 0.0075 * (1 - h * 0.4) * girth, 0.0025 * girth ** 0.5, 6)
                leaves_on(br, 0.35)
                for j in range(2, len(br) - 1):
                    td = ((br[j] - br[j - 1]).normalized() + Vector((rnd.gauss(0, 0.7), rnd.gauss(0, 0.7), rnd.uniform(-0.2, 0.6)))).normalized()
                    tw_ = path(br[j], td, rnd.uniform(0.08, 0.2) * (0.6 + f * 0.6) * sc, 4, 0.25, -0.03)
                    limb(tw_, 0.0025, 0.0015, 5)
                    leaves_on(tw_)
        leaves_on(tr, 0.8)
    return lv.obj("Olive leaves", olive_leaf_mat(), C_PROG)


XG = X_W + 0.45                                    # the line of pots along the glass
def pot_parts():
    return [(PLB["pot"], MAT[PLB["mat"]], True), (PLB["soil"], MAT["gravel"], False), (PLB["bark"], MAT["bark"], True)]


# Each potted plant is one object (plant + pot + soil), origin at the pot's foot: click it and move or turn it.
for (nm, fd, var, px, py, kind, mat, Dp, Hp, ph_, rot) in (
        # placed by the client in the model
        ("bird of paradise", "bird_of_paradise", "F", -7.902, 4.344, "cyl", "pl_cream", 0.56, 0.52, 1.6, math.pi / 2),
        ("elephant ear", "taro", "C", -8.639, 3.705, "bowl", "pl_char", 0.62, 0.34, 1.05, 0.6),
        # the dragon tree and the cream snake plant along the glass were taken out by the client (the planter fills that run)
        ("lady palm", "broadleaf_lady_palm", "E", X_W + 0.45, D - 0.7, "cyl", "pl_cream", 0.46, 0.48, 1.35, 0.0),
        ("ZZ plant", "zz_plant", "C", -9.601, 7.19, "bowl", "pl_cream", 0.42, 0.28, 0.62, 0.0)):
    zp = planter(kind, mat, px, py, Dp, Hp)
    potted("Potted " + nm, (px, py, 0.0),
           pot_parts() + [ms_place(fd, var, (px, py, zp - 0.02), height=ph_, rot=rot)])
_ox, _oy = -8.979, 7.349                                   # where the client set it
_zo = planter("belly", "pl_white", _ox, _oy, 0.66, 0.56)
potted("Potted olive tree", (_ox, _oy, 0.0), pot_parts() + [olive_tree(_ox, _oy, _zo, 2.2)])

# the patio past the gable: paving details, tree boxes, display plinth, furniture and its planting band
exec(compile(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "aframe_patio.py"), encoding="utf-8").read(),
             "aframe_patio.py", "exec"))


# Linear planter along the glass, as long as the coffee table (55") and square to it: a charcoal fiberstone trough
# planted full. Back row, clumps of Mexican fence post cactus (Pachycereus marginatus) in columns to about 6'-6";
# middle, snake plants; front, soft Agave attenuata rosettes spilling over the lip; pea gravel on top.
def cactus_mat():
    """Waxy mid-green skin, faintly mottled, going corky grey-tan at the foot of the older stems."""
    m, nt, out = new_mat("Fence post cactus")
    N, L = nt.nodes, nt.links
    b = N.new("ShaderNodeBsdfPrincipled"); b.inputs["Roughness"].default_value = 0.42
    b.inputs["Coat Weight"].default_value = 0.2; b.inputs["Coat Roughness"].default_value = 0.35
    tc = N.new("ShaderNodeTexCoord"); sp = N.new("ShaderNodeSeparateXYZ"); L.new(tc.outputs["Object"], sp.inputs[0])
    nz = N.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 14.0; nz.inputs["Detail"].default_value = 6.0
    L.new(tc.outputs["Object"], nz.inputs["Vector"])
    g = N.new("ShaderNodeMix"); g.data_type = "RGBA"; L.new(nz.outputs["Fac"], g.inputs[0])
    g.inputs[6].default_value = (0.02, 0.055, 0.02, 1); g.inputs[7].default_value = (0.045, 0.095, 0.032, 1)
    ck = N.new("ShaderNodeMapRange"); L.new(sp.outputs[2], ck.inputs[0])
    ck.inputs[1].default_value = PLANT_SOIL + 0.11; ck.inputs[2].default_value = PLANT_SOIL + 0.01
    nk = N.new("ShaderNodeMath"); nk.operation = "MULTIPLY"; L.new(ck.outputs[0], nk.inputs[0]); L.new(nz.outputs["Fac"], nk.inputs[1])
    nk2 = N.new("ShaderNodeMath"); nk2.operation = "MULTIPLY"; L.new(nk.outputs[0], nk2.inputs[0]); nk2.inputs[1].default_value = 1.6
    c = N.new("ShaderNodeMix"); c.data_type = "RGBA"; c.clamp_factor = True; L.new(nk2.outputs[0], c.inputs[0])
    L.new(g.outputs[2], c.inputs[6]); c.inputs[7].default_value = (0.2, 0.17, 0.12, 1)
    L.new(c.outputs[2], b.inputs["Base Color"])
    bm_ = N.new("ShaderNodeBump"); bm_.inputs["Strength"].default_value = 0.08; L.new(nz.outputs["Fac"], bm_.inputs["Height"])
    L.new(bm_.outputs[0], b.inputs["Normal"]); L.new(b.outputs[0], out.inputs[0])
    m.diffuse_color = (0.05, 0.1, 0.04, 1)
    return m


def felt_mat():
    """The felted areoles along each rib: grey-white wool flecked with tiny dark spines."""
    m, nt, out = new_mat("Cactus areole felt")
    N, L = nt.nodes, nt.links
    b = N.new("ShaderNodeBsdfPrincipled"); b.inputs["Roughness"].default_value = 0.95
    nz = N.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 220.0; nz.inputs["Detail"].default_value = 2.0
    r = N.new("ShaderNodeValToRGB"); L.new(nz.outputs["Fac"], r.inputs[0])
    r.color_ramp.elements[0].position = 0.38; r.color_ramp.elements[0].color = (0.05, 0.035, 0.025, 1)
    r.color_ramp.elements[1].position = 0.46; r.color_ramp.elements[1].color = (0.62, 0.6, 0.55, 1)
    L.new(r.outputs[0], b.inputs["Base Color"]); L.new(b.outputs[0], out.inputs[0])
    return m


def agave_mat():
    """Agave attenuata: soft pale grey-green with a bloom, a touch yellower toward the leaf edges and tips."""
    m, nt, out = new_mat("Agave attenuata")
    N, L = nt.nodes, nt.links
    b = N.new("ShaderNodeBsdfPrincipled"); b.inputs["Roughness"].default_value = 0.55
    b.inputs["Sheen Weight"].default_value = 0.3; b.inputs["Sheen Tint"].default_value = (0.8, 0.9, 0.85, 1)
    at = N.new("ShaderNodeAttribute"); at.attribute_name = "UVMap"
    sp = N.new("ShaderNodeSeparateXYZ"); L.new(at.outputs["Vector"], sp.inputs[0])
    e = N.new("ShaderNodeMath"); e.operation = "MAXIMUM"; L.new(sp.outputs[0], e.inputs[0]); L.new(sp.outputs[1], e.inputs[1])
    g = N.new("ShaderNodeMix"); g.data_type = "RGBA"; L.new(e.outputs[0], g.inputs[0])
    g.inputs[6].default_value = (0.13, 0.22, 0.15, 1); g.inputs[7].default_value = (0.24, 0.3, 0.1, 1)
    L.new(g.outputs[2], b.inputs["Base Color"])
    tl = N.new("ShaderNodeBsdfTranslucent"); tl.inputs["Color"].default_value = (0.2, 0.35, 0.12, 1)
    mx = N.new("ShaderNodeMixShader"); mx.inputs[0].default_value = 0.15
    L.new(b.outputs[0], mx.inputs[1]); L.new(tl.outputs[0], mx.inputs[2]); L.new(mx.outputs[0], out.inputs[0])
    m.diffuse_color = (0.15, 0.24, 0.16, 1)
    return m


def fence_post(mg, mf, base, H, r0, ribs, lean, rnd):
    """One column: ribs with broad rounded crests and sharp grooves, a domed tip, a narrowing or two where it
    paused in growth, swinging out a little at the foot (it rises from a clump) then straight up. The felted
    areoles run as a near-continuous line down every crest."""
    bx, by, bz = base; lx, ly = lean
    tw = rnd.uniform(0, 2 * math.pi)
    joints = [rnd.uniform(0.25, 0.85) * H for _ in range(rnd.randint(0, 2))]
    zd = 1.1 * r0; seg = ribs * 10
    def centre(z):
        k = 1 - math.exp(-max(z, 0) / 0.2); t = max(z, 0) / H
        return (bx + lx * (0.6 * k + 0.4 * t), by + ly * (0.6 * k + 0.4 * t), bz + z)
    def rad(z):
        r = r0 * (0.88 + 0.12 * min(1.0, max(z, 0) / 0.15)) * (1 + 0.025 * math.sin(z * 9 + tw))
        for j in joints:
            r *= 1 - 0.1 * math.exp(-((z - j) / 0.035) ** 2)
        if z > H - zd:
            u = (z - (H - zd)) / zd; r *= math.sqrt(max(0.0, 1 - u * u))
        return r
    zs_ = [-0.06 + i * 0.016 for i in range(int((H - zd + 0.06) / 0.016) + 1)]
    zs_ += [H - zd + zd * math.sin(math.pi / 2 * k / 9) for k in range(1, 9)]
    def prof(t):
        c = 0.5 + 0.5 * math.cos(ribs * (t - tw))
        return 0.79 + 0.21 * c ** 0.35
    V, F = [], []
    for z in zs_:
        cx, cy, cz = centre(z); r = rad(z)
        for k in range(seg):
            t = 2 * math.pi * k / seg; q = prof(t) * r
            V.append((cx + q * math.cos(t), cy + q * math.sin(t), cz))
    nr = len(zs_)
    for i in range(nr - 1):
        for k in range(seg):
            a, b_ = i * seg + k, i * seg + (k + 1) % seg
            F.append((a, b_, b_ + seg, a + seg))
    V.append(centre(H)); tip = len(V) - 1
    for k in range(seg):
        F.append(((nr - 1) * seg + k, (nr - 1) * seg + (k + 1) % seg, tip))
    F.append(tuple(range(seg - 1, -1, -1)))
    mg.solid(V, F)
    for k in range(ribs):                                # felt line down each crest
        t = tw + 2 * math.pi * k / ribs
        pts = []
        for z in zs_:
            if z < 0.02 or rad(z) < 0.3 * r0:
                continue
            cx, cy, cz = centre(z); q = rad(z) + 0.0012
            pts.append((cx + q * math.cos(t), cy + q * math.sin(t), cz))
        if len(pts) > 2:
            sweep(mf, pts[::2], 0.0034, 6)


def agave(mb, c, R, nl, rnd):
    """A soft-leaved agave rosette: broad spoon-shaped leaves on a 137.5 deg spiral, the young ones upright at the
    heart, the old ones lying out and arching down, each cupped along its length. Returns per-vertex (across, along)."""
    cx, cy, cz = c; out = []
    for i in range(nl):
        a = i / (nl - 1)                                   # 0 = youngest (centre), 1 = oldest (outside)
        th = i * 2.39996 + rnd.uniform(-0.1, 0.1)
        Lf = R * (0.45 + 0.55 * a ** 0.6) * rnd.uniform(0.9, 1.08); W = Lf * 0.34
        el0 = math.radians(78 - 70 * a); droop = math.radians(10 + 45 * a)
        d = Vector((math.cos(th), math.sin(th), 0)); side = Vector((-math.sin(th), math.cos(th), 0))
        NU, NV = 12, 6; P = Vector((cx, cy, cz + 0.01 + 0.04 * (1 - a))); spine = [P.copy()]
        for j in range(1, NU + 1):
            u = j / NU; el = el0 - droop * u * u
            P = P + (d * math.cos(el) + Vector((0, 0, math.sin(el)))) * (Lf / NU); spine.append(P.copy())
        V = []; UV = []
        for j, Q in enumerate(spine):
            u = j / NU; w = W * (0.35 + 0.65 * math.sin(math.pi * min(1.0, u * 0.85 + 0.12))) * (1 - u ** 5)
            el = el0 - droop * u * u
            up = Vector((-d.x * math.sin(el), -d.y * math.sin(el), math.cos(el)))
            for k in range(NV + 1):
                v = -1 + 2 * k / NV
                V.append(Q + side * (v * w / 2) + up * (0.35 * w * v * v)); UV.append((abs(v), u, 0))
        base = len(mb.v)
        F = [(j * (NV + 1) + k, j * (NV + 1) + k + 1, (j + 1) * (NV + 1) + k + 1, (j + 1) * (NV + 1) + k)
             for j in range(NU) for k in range(NV)]
        mb.solid(V, F); out += UV
    return out


PLANT_SOIL = 0.42
_LP_D, _LP_H = 0.46, 0.45
_lx0 = X_W - 0.006                                          # tight to the glass, as the client set it
_lx1 = _lx0 + _LP_D
_ly0, _ly1 = D * 1 / NDIV, D * 6 / NDIV                     # mullion to mullion: the 1st to the 6th from the south
_LP_L = _ly1 - _ly0
_NREP = max(1, round(_LP_L / CT_L)); _SEG = _LP_L / _NREP    # the planting below is laid out for a 55" run;
def _ly(y):                                                 # repeated along the length, every other run mirrored
    return [_ly0 + k * _SEG + (y if k % 2 == 0 else CT_L - y) * _SEG / CT_L for k in range(_NREP)]
_lp, _ls, _cg, _cf, _ag, _pb = MB(), MB(), MB(), MB(), MB(), MB()
_t = 0.032                                                  # wall
_lp.box(_lx0 + 0.02, _lx1 - 0.02, _ly0 + 0.02, _ly1 - 0.02, 0, 0.035)           # recessed toe
_lp.box(_lx0, _lx1, _ly0, _ly1, 0.035, 0.06)                                    # floor
for (a0, a1, b0, b1) in ((_lx0, _lx0 + _t, _ly0, _ly1), (_lx1 - _t, _lx1, _ly0, _ly1),
                         (_lx0, _lx1, _ly0, _ly0 + _t), (_lx0, _lx1, _ly1 - _t, _ly1)):
    _lp.box(a0, a1, b0, b1, 0.035, _LP_H)
_ls.box(_lx0 + _t, _lx1 - _t, _ly0 + _t, _ly1 - _t, 0.06, PLANT_SOIL)
_rnd = random.Random(23)
_bx = _lx0 + 0.13                                           # the cactus row, toward the glass
for (cy_, stems) in ((0.17, ((1.55, 0.05), (1.05, 0.048), (0.7, 0.042))),
                     (0.5, ((1.98, 0.055), (1.72, 0.052), (1.3, 0.05), (0.92, 0.045))),
                     (0.86, ((1.45, 0.05), (1.15, 0.047))),
                     (1.18, ((1.85, 0.054), (1.6, 0.05), (1.22, 0.048), (0.8, 0.043)))):
    for k_, yc_ in enumerate(_ly(cy_)):
        n_ = len(stems); a0_ = _rnd.uniform(0, 2 * math.pi)
        for i, (h_, r_) in enumerate(stems):
            h_ *= _rnd.uniform(0.9, 1.06) if k_ else 1.0
            a_ = a0_ + 2 * math.pi * i / n_; sp_ = 0.06 + 0.05 * (i > 0) + _rnd.uniform(0, 0.04)
            lean_ = (math.cos(a_) * sp_ * 0.7 + 0.03, math.sin(a_) * sp_)
            fence_post(_cg, _cf, (_bx + math.cos(a_) * 0.025, yc_ + math.sin(a_) * 0.025, PLANT_SOIL - 0.02),
                       h_, r_, _rnd.choice((5, 6, 6, 7)), lean_, _rnd)
_agv = []
for (ax_, ay_, R_, nl_) in ((_lx1 - 0.12, 0.15, 0.32, 30), (_lx1 - 0.15, 0.44, 0.27, 26),
                            (_lx1 - 0.11, 0.71, 0.34, 32), (_lx1 - 0.16, 0.99, 0.26, 26),
                            (_lx1 - 0.12, 1.26, 0.31, 30)):
    for yc_ in _ly(ay_):
        _agv += agave(_ag, (ax_, yc_, PLANT_SOIL), R_, nl_, _rnd)
for _ in range(int(900 * _LP_L / CT_L)):                    # loose stones over the pea gravel, for relief
    px_, py_ = _rnd.uniform(_lx0 + 0.04, _lx1 - 0.04), _rnd.uniform(_ly0 + 0.04, _ly1 - 0.04)
    rr_ = _rnd.uniform(0.005, 0.011); sx_ = _rnd.uniform(1.0, 1.5); a_ = _rnd.uniform(0, math.pi)
    V_ = []
    for i in range(5):
        ph_ = -math.pi / 2 + math.pi * i / 4
        for k in range(8):
            t_ = 2 * math.pi * k / 8; x_, y_ = math.cos(t_) * math.cos(ph_) * rr_ * sx_, math.sin(t_) * math.cos(ph_) * rr_
            V_.append((px_ + x_ * math.cos(a_) - y_ * math.sin(a_), py_ + x_ * math.sin(a_) + y_ * math.cos(a_),
                       PLANT_SOIL + 0.003 + math.sin(ph_) * rr_ * 0.6 + rr_ * 0.3))
    F_ = [(i * 8 + k, i * 8 + (k + 1) % 8, (i + 1) * 8 + (k + 1) % 8, (i + 1) * 8 + k) for i in range(4) for k in range(8)]
    _pb.solid(V_, F_)
MAT.update(cactus=cactus_mat(), felt=felt_mat(), agave=agave_mat())
_ago = _ag.obj("_agave", MAT["agave"], C_PROG)
_ago.data.polygons.foreach_set("use_smooth", [True] * len(_ago.data.polygons))
_ul = _ago.data.uv_layers.new(name="UVMap")                 # (across, along) each leaf, kept through the join
_lv = [0] * len(_ago.data.loops); _ago.data.loops.foreach_get("vertex_index", _lv)
_ul.data.foreach_set("uv", [c for i in _lv for c in _agv[i][:2]])
_lpp = [(_lp, MAT["pl_char"], False), (_ls, MAT["gravel"], False), (_cg, MAT["cactus"], True), (_cf, MAT["felt"], True),
        _ago, (_pb, MAT["stones"], True)]
_sx = _lx0 + 0.27                                           # snake plants through the middle
for (v_, yy, h_, r_) in (("A", 0.12, 0.78, 0.3), ("C", 0.36, 0.95, 1.4), ("E", 0.62, 0.7, 2.2), ("G", 0.84, 0.88, 0.6),
                         ("H", 1.07, 0.74, 2.9), ("B", 1.28, 0.82, 1.9)):
    for k_, yc_ in enumerate(_ly(yy)):
        _lpp.append(ms_place("snake_plant", v_, (_sx + _rnd.uniform(-0.03, 0.03), yc_, PLANT_SOIL - 0.02),
                             height=h_ * (_rnd.uniform(0.9, 1.08) if k_ else 1.0), rot=r_ + 1.7 * k_))
potted("Linear planter (fence post cactus)", ((_lx0 + _lx1) / 2, (_ly0 + _ly1) / 2, 0.0), _lpp)


# On the coffee table: a 14" MacBook Pro open toward the sofa, and a cappuccino cup on its saucer. Each is one
# object, its origin on the table top under it.
def rrect(mb, x0, x1, y0, y1, z0, z1, r, f, seg=6):
    """A rounded-rectangle slab in a local frame, each point mapped to the world by f(x, y, z)."""
    cs = ((x1 - r, y1 - r, 0), (x0 + r, y1 - r, 1), (x0 + r, y0 + r, 2), (x1 - r, y0 + r, 3))
    ring = [(cx + r * math.cos(math.pi / 2 * (q + k / seg)), cy + r * math.sin(math.pi / 2 * (q + k / seg)))
            for cx, cy, q in cs for k in range(seg + 1)]
    n = len(ring)
    V = [f(x, y, z0) for x, y in ring] + [f(x, y, z1) for x, y in ring]
    F = [tuple(range(n - 1, -1, -1)), tuple(range(n, 2 * n))] + [(k, (k + 1) % n, n + (k + 1) % n, n + k) for k in range(n)]
    mb.solid(V, F)


def laptop_mats():
    d = principled("Laptop keys", (0.012, 0.012, 0.013), 0.55)
    g = principled("Laptop screen glass", (0.005, 0.005, 0.006), 0.04)
    m, nt, out = new_mat("Laptop display")
    N, L = nt.nodes, nt.links
    tc = N.new("ShaderNodeTexCoord"); sp = N.new("ShaderNodeSeparateXYZ"); L.new(tc.outputs["UV"], sp.inputs[0])
    wv = N.new("ShaderNodeTexWave"); wv.inputs["Scale"].default_value = 1.6; wv.inputs["Distortion"].default_value = 3.0
    wv.inputs["Detail"].default_value = 2.0; L.new(tc.outputs["UV"], wv.inputs["Vector"])
    mx = N.new("ShaderNodeMath"); mx.operation = "MULTIPLY_ADD"; L.new(wv.outputs["Fac"], mx.inputs[0])
    mx.inputs[1].default_value = 0.35; L.new(sp.outputs[1], mx.inputs[2])
    r = N.new("ShaderNodeValToRGB"); L.new(mx.outputs[0], r.inputs[0]); cr = r.color_ramp
    cr.elements[0].color = (0.01, 0.01, 0.05, 1); cr.elements[1].position = 1.2; cr.elements[1].color = (0.9, 0.45, 0.55, 1)
    for pos, col in ((0.35, (0.05, 0.08, 0.35, 1)), (0.65, (0.35, 0.15, 0.6, 1)), (0.9, (0.85, 0.35, 0.45, 1))):
        e = cr.elements.new(pos); e.color = col
    em = N.new("ShaderNodeEmission"); em.inputs["Strength"].default_value = 1.6; L.new(r.outputs[0], em.inputs["Color"])
    L.new(em.outputs[0], out.inputs[0])
    m.diffuse_color = (0.2, 0.15, 0.5, 1)
    a = principled("Space grey aluminium", (0.28, 0.28, 0.29), 0.32, metal=1.0)
    return a, d, g, m


def macbook(c, rot, ang=112):
    """14" MacBook Pro (12.31" x 8.71" x 0.61"), open to ang degrees: the base with its black key bed, a full
    keyboard and a big trackpad; the lid on a dark hinge barrel, a thin black glass face and the display lit."""
    al, keys, glass, disp = laptop_mats()
    W, Dp, TB, TL, R = 0.3126, 0.2212, 0.0095, 0.0058, 0.011
    cx, cy, cz = c; ca, sa = math.cos(rot), math.sin(rot)
    def f(x, y, z):                                         # base frame: x across, y to the hinge (+), z up
        return (cx + x * ca - y * sa, cy + x * sa + y * ca, cz + z)
    A = math.radians(ang); hy, hz = Dp / 2 - 0.004, TB
    def fl(x, t, s):                                        # lid frame: t up the lid from the hinge, s through it,
        return f(x, hy - t * math.cos(A) + s * math.sin(A), hz + t * math.sin(A) + s * math.cos(A))   # -s = screen side
    base, kb, scr, lid = MB(), MB(), MB(), MB()
    rrect(base, -W / 2, W / 2, -Dp / 2, Dp / 2, 0.0006, TB, R, f)
    for x in (-W / 2 + 0.03, W / 2 - 0.03):                 # feet
        for y in (-Dp / 2 + 0.03, Dp / 2 - 0.03):
            rrect(kb, x - 0.007, x + 0.007, y - 0.007, y + 0.007, 0, 0.0008, 0.0068, f, 3)
    kw, ky0 = 0.276, Dp / 2 - 0.018                        # key bed and keys
    rrect(kb, -kw / 2 - 0.004, kw / 2 + 0.004, ky0 - 0.112, ky0 + 0.004, TB - 0.0004, TB + 0.0001, 0.004, f, 3)
    rows = [(14, 0.0085), (14, 0.0155), (14, 0.0155), (13, 0.0155), (12, 0.0155), (None, 0.0155)]
    y = ky0
    for n, h in rows:
        y -= h
        if n:
            u = kw / n; ws = [u] * n
        else:
            ws = [kw * w / 16.25 for w in (1, 1, 1, 1.25, 6.0, 1.25, 1, 1, 1, 1, 0.75)]   # bottom row, space bar
            ws[-1] += kw - sum(ws)
        x = -kw / 2
        for w in ws:
            rrect(kb, x + 0.0014, x + w - 0.0014, y + 0.0014, y + h - 0.0014, TB - 0.0002, TB + 0.0007, 0.0012, f, 2)
            x += w
        y -= 0.0025
    rrect(kb, -0.078, 0.078, -Dp / 2 + 0.01, -Dp / 2 + 0.01 + 0.091, TB - 0.0001, TB + 0.00005, 0.006, f, 3)   # trackpad seam
    base.tube(f(-W / 2 + 0.035, hy, hz), f(W / 2 - 0.035, hy, hz), 0.0045, 16)
    rrect(lid, -W / 2, W / 2, 0.003, Dp - 0.002, 0.0, TL, R, fl)                        # the lid shell
    rrect(scr, -W / 2 + 0.0008, W / 2 - 0.0008, 0.0035, Dp - 0.0028, -0.0004, 0.0, R - 0.001, fl)
    dm = MB(); x0, x1, t0, t1 = -0.1515, 0.1515, 0.0125, 0.0125 + 0.1965                # the lit display, with UVs
    nu, nt_ = 2, 2
    V = [fl(x0 + (x1 - x0) * i / nu, t0 + (t1 - t0) * j / nt_, -0.00045) for j in range(nt_ + 1) for i in range(nu + 1)]
    F = [(j * (nu + 1) + i, j * (nu + 1) + i + 1, (j + 1) * (nu + 1) + i + 1, (j + 1) * (nu + 1) + i) for j in range(nt_) for i in range(nu)]
    dm.solid(V, F); do = dm.obj("_display", disp, C_PROG)
    uv = do.data.uv_layers.new(name="UVMap"); lv = [0] * len(do.data.loops); do.data.loops.foreach_get("vertex_index", lv)
    uv.data.foreach_set("uv", [c for i in lv for c in ((i % (nu + 1)) / nu, (i // (nu + 1)) / nt_)])
    nb = MB(); rrect(nb, -0.0165, 0.0165, t1 - 0.006, t1 + 0.0004, -0.0006, -0.0005, 0.003, fl, 3)   # camera notch
    return [(base, al, False), (lid, al, False), (kb, keys, False), (scr, glass, False), do, (nb, glass, False)]


MBP_GLB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets", "models", "macbook-pro-14.glb")
# The scan's own materials (Sketchfab's random names), sorted onto the four laptop materials; the rest go by tone.
MBP_GLASS = {"SELuppcPLrlTpBi", "ZpTrUizuxJQUyzW", "CGiumILqqSMVyeb", "jRMWtdSAaujlvUA", "iPZiEncThgnBMJv"}
MBP_DARK = {"HpEeGHRuOqfcIZU", "PCfVLhSpFVCvRmc", "yVmFXNTCIwNkqVT", "SKOFticEGTqECbB"}
MBP_DROP = {"BczvixNfkWQzRzZ"}                              # a 10% clear cover over the camera
MBP_DISPLAY, MBP_LEGENDS = "UpOvKwLUUXPmnPU", "NQXltfOcKPZPQdI"


def macbook_glb(c, rot):
    """The 14" MacBook Pro scan (akshatmittal, CC BY 4.0), open at ~111 degrees toward -y like macbook(), its
    parts recoloured in space grey with the lit display; returns mesh objects, already in place, for potted()."""
    if ARGS.blocks or not os.path.exists(MBP_GLB):
        return None
    al, keys, glass, disp = laptop_mats()
    mats0, imgs0 = set(bpy.data.materials), set(bpy.data.images)
    objs = import_glb(MBP_GLB, C_PROG)
    bpy.context.view_layer.update()
    T = Matrix.Translation(Vector(c)) @ Matrix.Rotation(rot, 4, "Z") @ Matrix.Translation((0, -0.0065, 0.0127))
    out = []
    for o in objs:
        if o.type != "MESH":
            continue
        src = [s.material for s in o.material_slots]
        nm = src[0].name.split(".")[0] if src and src[0] else ""
        if nm in MBP_DROP:
            continue
        me = o.data.copy(); me.transform(o.matrix_world)            # scan units are metres, z up, base under z=0
        if nm == MBP_DISPLAY:                                       # the panel: UVs across it and up the lid
            vs = [v.co for v in me.vertices]
            x0, x1 = min(v.x for v in vs), max(v.x for v in vs); z0, z1 = min(v.z for v in vs), max(v.z for v in vs)
            while me.uv_layers:
                me.uv_layers.remove(me.uv_layers[0])
            uv = me.uv_layers.new(name="UVMap")
            for l in me.loops:
                v = vs[l.vertex_index]; uv.data[l.index].uv = ((v.x - x0) / (x1 - x0), (v.z - z0) / (z1 - z0))
            m = disp
        elif nm == MBP_LEGENDS:                                     # key legends, lifted off the key tops
            for v in me.vertices:
                v.co.z += 0.0002
            m = al
        elif nm in MBP_GLASS:
            m = glass
        elif nm in MBP_DARK:
            m = keys
        else:
            p = next((n for n in src[0].node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None) if src and src[0] and src[0].node_tree else None
            col = p.inputs["Base Color"].default_value if p else (0.3, 0.3, 0.3, 1)
            m = al if 0.2126 * col[0] + 0.7152 * col[1] + 0.0722 * col[2] >= 0.2 else keys
        me.transform(T)
        me.materials.clear(); me.materials.append(m)
        me.polygons.foreach_set("material_index", [0] * len(me.polygons))
        n = bpy.data.objects.new("_mbp", me); C_PROG.objects.link(n); out.append(n)
    for o in objs:
        bpy.data.objects.remove(o, do_unlink=True)
    for m in [m for m in bpy.data.materials if m not in mats0 and m.users == 0]:
        bpy.data.materials.remove(m)
    for i in [i for i in bpy.data.images if i not in imgs0 and i.users == 0]:
        bpy.data.images.remove(i)
    return out


def cup_and_saucer(c, rot):
    """A white porcelain cappuccino cup (6 oz) with a loop handle, on its saucer, a cappuccino with crema in it."""
    cx, cy, cz = c; por = glaze_mat("Cup porcelain", (0.88, 0.87, 0.85), 0.12)
    crema = principled("Cappuccino crema", (0.33, 0.19, 0.09), 0.3)
    pc, cf = MB(), MB()
    lathe(pc, cx, cy, [(0, cz), (0.044, cz), (0.05, cz + 0.004), (0.074, cz + 0.013), (0.077, cz + 0.017),
                       (0.074, cz + 0.0185), (0.05, cz + 0.0095), (0.046, cz + 0.008), (0, cz + 0.008)], 64)
    z = cz + 0.008
    lathe(pc, cx, cy, [(0, z), (0.024, z), (0.026, z + 0.004), (0.03, z + 0.006), (0.038, z + 0.016), (0.044, z + 0.035),
                       (0.0465, z + 0.058), (0.0465, z + 0.062), (0.0435, z + 0.062), (0.0425, z + 0.056), (0.039, z + 0.03),
                       (0.03, z + 0.012), (0, z + 0.01)], 64)
    lathe(cf, cx, cy, [(0, z + 0.012), (0.03, z + 0.012), (0.0428, z + 0.052), (0, z + 0.052)], 48)
    hx, hy = math.cos(rot), math.sin(rot)                   # handle: a loop off the side
    pts = []
    for k in range(13):
        a = -math.pi / 2 + math.pi * k / 12
        rr = 0.0435 + 0.016 * math.cos(a) + 0.002; zz = z + 0.034 + 0.016 * math.sin(a)
        pts.append((cx + hx * rr, cy + hy * rr, zz))
    sweep(pc, pts, 0.0042, 10)
    return [(pc, por, True), (cf, crema, True)]


# Lounge rug, after the client's reference: 6' x 9', a cream ground with a brown blob in fine tan arcs and a grey
# blob in white arcs (exports/aframe/art/make_rug.py draws it), the lines a touch proud of the ground. In place of
# the lounge model's rug, on the same centre; the north end of the image to the north, its left to the glass.
def rug_mat():
    m, nt, out = new_mat("Rug arc lines")
    N, L = nt.nodes, nt.links
    art = os.path.join(ROOT, "exports", "aframe", "art")
    ci = N.new("ShaderNodeTexImage"); ci.image = bpy.data.images.load(os.path.join(art, "rug-arcs.png"), check_existing=True)
    hi = N.new("ShaderNodeTexImage"); hi.image = bpy.data.images.load(os.path.join(art, "rug-arcs-h.png"), check_existing=True)
    hi.image.colorspace_settings.name = "Non-Color"
    nz = N.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 900.0; nz.inputs["Detail"].default_value = 2.0
    hm = N.new("ShaderNodeMath"); hm.operation = "MULTIPLY_ADD"; L.new(nz.outputs["Fac"], hm.inputs[0])
    hm.inputs[1].default_value = 0.35; L.new(hi.outputs[0], hm.inputs[2])
    bp = N.new("ShaderNodeBump"); bp.inputs["Strength"].default_value = 0.35; bp.inputs["Distance"].default_value = 0.0015
    L.new(hm.outputs[0], bp.inputs["Height"])
    b = N.new("ShaderNodeBsdfPrincipled"); b.inputs["Roughness"].default_value = 0.95
    b.inputs["Sheen Weight"].default_value = 0.5; b.inputs["Sheen Roughness"].default_value = 0.6
    L.new(ci.outputs[0], b.inputs["Base Color"]); L.new(bp.outputs[0], b.inputs["Normal"]); L.new(b.outputs[0], out.inputs[0])
    m.diffuse_color = (0.6, 0.55, 0.48, 1)
    return m


_old = bpy.data.objects.get("FURN_L1_LivingRug")
if _old:
    _rcx, _rcy = _old.matrix_world.translation.x, _old.matrix_world.translation.y
    bpy.data.objects.remove(_old, do_unlink=True)
else:
    _rcx, _rcy = CT_C[0] - 0.06, CT_C[1] + 0.33
RUG_W, RUG_L = 1.829, 2.743
_rg = MB(); _rx0, _ry0 = _rcx - RUG_W / 2, _rcy - RUG_L / 2
rrect(_rg, _rx0, _rx0 + RUG_W, _ry0, _ry0 + RUG_L, 0.0, 0.012, 0.015, lambda x, y, z: (x, y, z), 4)
_rgo = _rg.obj("_rug", rug_mat(), C_PROG)
_ruv = _rgo.data.uv_layers.new(name="UVMap"); _rl = [0] * len(_rgo.data.loops); _rgo.data.loops.foreach_get("vertex_index", _rl)
_ruv.data.foreach_set("uv", [c for i in _rl for c in ((_rgo.data.vertices[i].co.x - _rx0) / RUG_W, (_rgo.data.vertices[i].co.y - _ry0) / RUG_L)])
potted("Rug (arc lines)", (_rcx, _rcy, 0.0), [_rgo])

_TX, _TY, _TZ = CT_C[0] + CT_DX, CT_C[1], CT_H              # table centre, top
_mbc = (_TX + 0.13, _TY + 0.2, _TZ)
_mb = potted("MacBook Pro", _mbc, macbook_glb(_mbc, math.radians(100)) or macbook(_mbc, math.radians(100)))
_cs = potted("Coffee cup and saucer", (_TX + 0.27, _TY - 0.3, _TZ), cup_and_saucer((_TX + 0.27, _TY - 0.3, _TZ), math.radians(-30)))


# ------------------------------------------------------------------ east wall: detailing, chargers, wheels and tyres
# The east gable either side of its slot window (y 4.88 to 5.48), everything under the casework's 10'-0" line,
# which is also the window's transom. North of the window the back wall's casework turns the corner: a sage end
# cap at the jamb carries the two wall chargers on a fixed panel; then a detailing run, sage lowers (drawers |
# a pair of doors under the sink | drawers) under the butcher-block top, with open salmon cubes above, four by
# three, stocked with the detailing kit; a sage tall in the corner holds the electrical panel. South of the
# window, no cabinets: a black steel rack of five equal bays, floor to the 10'-0" line, 26" deep. In four bays,
# spare tyres stand three to a bay, tread out, on twin rails; the 930's and the GT3's wheels hang face out above
# on cantilever arms, a tier each; tyre totes stacked on the top shelf. The fifth bay, at the window, is for air:
# the compressor on the floor, the air and water hose reels on the wall above it.
EW = {k: MB() for k in ("steel", "led", "chglass", "chshell", "chled", "cable", "tyre", "tote", "label", "air",
                        "hose", "bot_r", "bot_b", "bot_w", "bot_k", "towel_g", "towel_b", "towel_y", "kraft",
                        "bucket_r", "bucket_k", "polisher", "pad_o", "pad_y", "pad_k", "stainless", "graphite", "red")}
MAT.update(stainless=principled("Stainless steel", (0.55, 0.55, 0.56), 0.28, 1.0),
           chglass=principled("Charger glass", (0.012, 0.012, 0.014), 0.06),
           chshell=principled("Charger shell", (0.80, 0.80, 0.80), 0.3, 0.6),
           chled=emit_mat("Charger status light", (0.2, 1.0, 0.45), 6.0),
           cable=principled("Charge cable", (0.03, 0.03, 0.032), 0.55),
           tote=principled("Tyre tote", (0.035, 0.036, 0.04), 0.9),
           label=principled("Tag white", (0.8, 0.8, 0.78), 0.6),
           air=principled("Air hose", (0.75, 0.55, 0.06), 0.5), hose=principled("Water hose", (0.05, 0.12, 0.3), 0.5),
           bot_r=principled("Bottle red", (0.45, 0.04, 0.03), 0.25), bot_b=principled("Bottle blue", (0.04, 0.12, 0.42), 0.25),
           bot_w=principled("Bottle white", (0.82, 0.82, 0.8), 0.3), bot_k=principled("Bottle black", (0.02, 0.02, 0.02), 0.3),
           towel_g=principled("Microfibre grey", (0.25, 0.26, 0.27), 0.95), towel_b=principled("Microfibre blue", (0.08, 0.2, 0.45), 0.95),
           towel_y=principled("Microfibre yellow", (0.75, 0.55, 0.08), 0.95),
           bucket_r=principled("Bucket red", (0.42, 0.03, 0.02), 0.45), bucket_k=principled("Bucket black", (0.025, 0.025, 0.025), 0.45),
           polisher=principled("Polisher orange", (0.75, 0.22, 0.02), 0.4),
           pad_o=principled("Pad orange", (0.8, 0.3, 0.05), 0.9), pad_y=principled("Pad yellow", (0.8, 0.65, 0.1), 0.9),
           pad_k=principled("Pad black", (0.03, 0.03, 0.03), 0.9), red=principled("Compressor red", (0.5, 0.04, 0.03), 0.4))
XW = X_E                                              # the wall face
WJ0, WJ1 = 4.88, 5.48                                 # the slot window's jambs


def car_wheel(cid, corner):
    """One of a car's wheels, rim, tyre, hub and lug nuts together (the scans keep some of these in the body),
    as a world-space mesh with its materials; with its hub and radius."""
    car = bpy.data.objects.get("Car " + cid)
    if not car:
        return None
    def under(o):
        while o:
            if o is car:
                return True
            o = o.parent
        return False
    kids = [o for o in bpy.data.objects if o.type == "MESH" and under(o)]
    wo = next((o for o in kids if o.name.startswith("Wheel_" + corner)), None)
    if not wo:
        return None
    bpy.context.view_layer.update()
    W = [wo.matrix_world @ v.co for v in wo.data.vertices]
    lo = Vector([min(v[i] for v in W) for i in range(3)]); hi = Vector([max(v[i] for v in W) for i in range(3)])
    hub = (lo + hi) / 2; r = max(hi.y - lo.y, hi.z - lo.z) / 2
    mats, bm = [], bmesh.new()

    def add(o, faces=None):
        me = o.data.copy(); me.transform(o.matrix_world)
        b2 = bmesh.new(); b2.from_mesh(me)
        if faces is not None:
            b2.faces.ensure_lookup_table()
            bmesh.ops.delete(b2, geom=[f for f in b2.faces if f.index not in faces], context="FACES")
        remap = []
        for m in me.materials:
            if m not in mats:
                mats.append(m)
            remap.append(mats.index(m))
        for f in b2.faces:
            f.material_index = remap[min(f.material_index, len(remap) - 1)] if remap else 0
        b2.to_mesh(me); b2.free(); bm.from_mesh(me); bpy.data.meshes.remove(me)

    add(wo)
    x0, x1, R2 = lo.x - 0.06, hi.x + 0.06, (r * 1.04) ** 2
    for o in kids:
        if o is wo or o.name.startswith("Wheel_"):
            continue
        ok = {i for i, s in enumerate(o.material_slots)
              if not (s.material and any(k in s.material.name.lower() for k in ("glass", "lamp", "lens")))}
        b2 = bmesh.new(); b2.from_mesh(o.data); b2.faces.ensure_lookup_table()
        M = o.matrix_world; P = [M @ v.co for v in b2.verts]
        seen, keep = set(), set()
        for f in b2.faces:
            if f.index in seen or f.material_index not in ok:
                continue
            isl, st = [], [f]; seen.add(f.index)
            while st:
                g = st.pop(); isl.append(g)
                for v in g.verts:
                    for h in v.link_faces:
                        if h.index not in seen and h.material_index in ok:
                            seen.add(h.index); st.append(h)
            vs = [P[v.index] for g in isl for v in g.verts]
            a = Vector([min(v[i] for v in vs) for i in range(3)]); b = Vector([max(v[i] for v in vs) for i in range(3)])
            if a.x < x0 or b.x > x1 or any((v.y - hub.y) ** 2 + (v.z - hub.z) ** 2 > R2 for v in vs):
                continue
            c = (a + b) / 2; off = ((c.y - hub.y) ** 2 + (c.z - hub.z) ** 2) ** 0.5
            nm = [o.material_slots[g.material_index].material.name.split(".")[0] if o.material_slots[g.material_index].material else "" for g in isl]
            if any(n.startswith("Paint") for n in nm) and max(b - a) > 0.1:
                continue                                       # brake discs in body colour: not on a spare
            if all(n in ("Tyre", "Car wheels") for n in nm) or off < 0.2 * r or (max(b - a) < 0.08 and off < 0.6 * r):
                keep.update(g.index for g in isl)
        b2.free()
        if keep:
            add(o, keep)
    me = bpy.data.meshes.new("wheel " + cid + " " + corner)
    bm.to_mesh(me); bm.free()
    for m in mats:
        me.materials.append(m)
    me.transform(Matrix.Translation(-hub))                     # hub at the origin, axle along x, outer face -x
    return me, r


def tyre(mb, c, r=0.32, w=0.245, seg=40):
    """A tyre, axle along y: a revolved section, rounded shoulders, three tread grooves, the bead at 0.66 r."""
    h = w / 2; ri = 0.66 * r
    prof = [(ri, -h + 0.01), (ri + 0.02, -h), (r - 0.05, -h - 0.004), (r - 0.012, -h + 0.008), (r, -h + 0.03)]
    for g in (-0.06, 0.0, 0.06):                                          # grooves across the tread
        prof += [(r, g - 0.012), (r - 0.009, g - 0.009), (r - 0.009, g + 0.009), (r, g + 0.012)]
    prof += [(r, h - 0.03), (r - 0.012, h - 0.008), (r - 0.05, h + 0.004), (ri + 0.02, h), (ri, h - 0.01)]
    n = len(prof); V = []
    for k in range(seg):
        a = 2 * math.pi * k / seg
        V += [(c[0] + rr * math.cos(a), c[1] + t, c[2] + rr * math.sin(a)) for rr, t in prof]
    F = [(k * n + i, k * n + (i + 1) % n, ((k + 1) % seg) * n + (i + 1) % n, ((k + 1) % seg) * n + i)
         for k in range(seg) for i in range(n)]
    mb.solid(V, F)


def charger(xf, yc, z):
    """Wall connector on a face at x = xf: glass front, status light; cable down to a hook, three loops, the handle holstered."""
    f = lambda u, v, w: (xf - w, yc + u, z + v)
    rrect(EW["chshell"], -0.08, 0.08, 0.0, 0.39, 0.0, 0.12, 0.05, f, 6)
    rrect(EW["chglass"], -0.077, 0.077, 0.003, 0.387, 0.12, 0.14, 0.048, f, 6)
    EW["chled"].box(xf - 0.1405, xf - 0.139, yc - 0.035, yc + 0.035, z + 0.33, z + 0.338)
    EW["cable"].tube((xf - 0.06, yc, z), (xf - 0.06, yc, z - 0.14), 0.011, 10)
    EW["graphite"].box(xf - 0.09, xf, yc - 0.03, yc + 0.03, z - 0.2, z - 0.17)       # hook
    for k in range(3):
        rr, dx = 0.15 - 0.012 * k, 0.03 + 0.022 * k
        pts = [(xf - dx, yc + rr * math.sin(2 * math.pi * t / 24), z - 0.18 - rr + rr * math.cos(2 * math.pi * t / 24)) for t in range(25)]
        for p0, p1 in zip(pts, pts[1:]):
            EW["cable"].tube(p0, p1, 0.011, 8)


def spray(m, y, x, z, h=0.24, r=0.034):
    EW[m].cyl((x, y, z + h / 2), r, h, "z", 16)
    EW["bot_k"].cyl((x, y, z + h + 0.02), r * 0.45, 0.04, "z", 10)
    EW["bot_k"].box(x - 0.055, x + 0.012, y - 0.012, y + 0.012, z + h + 0.03, z + h + 0.06)   # trigger head, nozzle to the room
    EW["bot_k"].box(x - 0.03, x - 0.018, y - 0.008, y + 0.008, z + h - 0.02, z + h + 0.03)


def east_wall():
    global SB, DB
    keep_sb, keep_db = SB, DB
    SB = {k: MB() for k in ("carcass", "front", "salmon", "butcher", "graphite", "led", "stainless")}
    DB = XW                                        # the casework helpers work along a run: here x is y, y is x
    TOP = TALL
    # -- north of the window: end cap | detailing run | corner tall
    E0, E1 = WJ1, WJ1 + 0.75                       # end cap at the jamb
    R0, R1 = E1, 8.84                              # the run
    C0, C1 = R1, 9.493                             # corner tall, to the face of the back wall's tall
    yf, zb = carcass(E0, E1, 0, TOP, CS_D, True)   # end cap: a fixed sage panel, no pull (the chargers hang on it)
    SB["front"].box(E0, E0 + EP, yf, DB, 0, TOP)                                 # finished end in the window reveal
    SB["front"].box(E0 + EP + G3, E1 - G3, yf, yf + FT_, zb + G3, TOP - G3)
    yf, zb = carcass(C0, C1, 0, TOP, CS_D, True)
    fronts_doors(C0, C1, zb, TOP, yf, 1, "side")                                 # the electrical panel is in here
    yf, zb = carcass(R0, R1, 0, CTR - TOP_T, CS_D, True)
    col = (R1 - R0) / 4
    a, b = R0 + col, R1 - col
    fronts_drawers(R0, a, zb, CTR - TOP_T, yf, [0.16, 0.2, CTR - TOP_T - TOE - 0.36])
    fronts_doors(a, b, zb, CTR - TOP_T, yf, 2, "top")                            # the sink base
    fronts_drawers(b, R1, zb, CTR - TOP_T, yf, [0.16, 0.2, CTR - TOP_T - TOE - 0.36])
    worktop(R0, R1)
    sy = (R0 + R1) / 2                                                           # the sink, under-mounted, and its tap
    SB["stainless"].box(sy - 0.3, sy + 0.3, DB - 0.52, DB - 0.1, CTR - 0.002, CTR + 0.0015)
    SB["carcass"].box(sy - 0.28, sy + 0.28, DB - 0.5, DB - 0.12, CTR - 0.004, CTR + 0.002)
    # open salmon cubes, four by three, 3/4" stock, a back; LED under
    T_ = 0.019
    SB["salmon"].box(R0, R1, DB - UP_D, DB, UP_Z, UP_Z + T_)
    SB["salmon"].box(R0, R1, DB - UP_D, DB, TOP - T_, TOP)
    SB["salmon"].box(R0, R1, DB - T_, DB, UP_Z, TOP)
    rows = [UP_Z + T_ + k * (TOP - UP_Z - 2 * T_) / 3 for k in range(4)]
    for k in range(5):
        x = R0 + k * col
        SB["salmon"].box(max(R0, x - T_ / 2), min(R1, x + T_ / 2) if 0 < k < 4 else (R0 + T_ if k == 0 else R1),
                         DB - UP_D, DB, UP_Z, TOP)
    for z in rows[1:3]:
        SB["salmon"].box(R0, R1, DB - UP_D, DB, z - T_ / 2, z + T_ / 2)
    led(R0 + 0.02, R1 - 0.02, DB - UP_D + 0.05, UP_Z - 0.001)
    for key, mb in SB.items():                     # out of the run's frame into the world's: swap x and y
        if mb.v:
            mb.v = [(y, x, z) for x, y, z in mb.v]
            mb.obj("East wall " + key, MAT.get(key) or MAT["sage"], C_PROG)
    SB, DB = keep_sb, keep_db
    # the tap: satin black gooseneck at the back of the sink
    XF = XW - CS_D
    EW["graphite"].tube((XW - 0.07, sy, CTR), (XW - 0.07, sy, CTR + 0.36), 0.012, 12)
    pts = [(XW - 0.07 - 0.2 * (1 - math.cos(math.pi * t / 10)) / 2, sy, CTR + 0.36 + 0.07 * math.sin(math.pi * t / 10)) for t in range(11)]
    for p0, p1 in zip(pts, pts[1:]):
        EW["graphite"].tube(p0, p1, 0.011, 10)
    EW["graphite"].tube((XW - 0.07, sy + 0.12, CTR), (XW - 0.07, sy + 0.12, CTR + 0.1), 0.01, 10)   # soap pump
    # two wall chargers on the end cap's face
    for yc in ((E0 + EP + E1) / 2 - 0.17, (E0 + EP + E1) / 2 + 0.17):
        charger(XF, yc, 1.05)
    # the kit in the cubes: (column, row from the bottom)
    cx0, cx1 = XW - UP_D + 0.02, XW - 0.03
    def cube(i, j):
        return R0 + i * col + 0.012, R0 + (i + 1) * col - 0.012, rows[j] + T_ / 2 * (j > 0), rows[j + 1] - T_ / 2 * (j < 2)
    rnd = random.Random(11)
    # bottom row: wash buckets | spray bottles | spray bottles | foam cannon, brushes and mitts
    ya, yb, za, zt = cube(0, 0)
    for k, m in enumerate(("bucket_r", "bucket_k")):
        yy = ya + (yb - ya) * (0.27 + 0.46 * k)
        EW[m].cyl((XW - 0.18, yy, za + 0.17), 0.14, 0.34, "z", 28)
        EW[m].cyl((XW - 0.18, yy, za + 0.345), 0.148, 0.015, "z", 28)
        EW["steel"].tube((XW - 0.3, yy - 0.12, za + 0.33), (XW - 0.3, yy + 0.12, za + 0.33), 0.004, 6)
    for i, ms in ((1, ("bot_r", "bot_w", "bot_b", "bot_w", "bot_r", "bot_w")), (2, ("bot_b", "bot_k", "bot_w", "bot_k", "bot_b", "bot_k"))):
        ya, yb, za, zt = cube(i, 0)
        for k, m in enumerate(ms):
            spray(m, ya + 0.06 + k * (yb - ya - 0.12) / 5, XW - 0.16, za, rnd.uniform(0.2, 0.25))
    ya, yb, za, zt = cube(3, 0)
    EW["bot_w"].cyl((XW - 0.17, ya + 0.12, za + 0.11), 0.06, 0.22, "z", 18)                 # foam cannon bottle
    EW["stainless"].cyl((XW - 0.17, ya + 0.12, za + 0.25), 0.03, 0.06, "z", 12)
    EW["bot_k"].tube((XW - 0.17, ya + 0.12, za + 0.28), (XW - 0.17, ya + 0.12, za + 0.42), 0.022, 12)
    for k, m in enumerate(("towel_b", "towel_y", "towel_g")):                                # mitts, stacked
        EW[m].box(XW - 0.27, XW - 0.07, ya + 0.24, ya + 0.4, za + k * 0.05, za + k * 0.05 + 0.045)
    for k in range(3):                                                                       # brushes stood in a tub
        EW["bot_k"].cyl((XW - 0.17, yb - 0.1, za + 0.08), 0.07, 0.16, "z", 18)
        yy = yb - 0.13 + k * 0.03
        EW["polisher" if k == 1 else "graphite"].tube((XW - 0.17, yy, za + 0.12), (XW - 0.17 - 0.02 * (k - 1), yy, za + 0.36), 0.009, 8)
        EW["bot_w"].cyl((XW - 0.17 - 0.02 * (k - 1), yy, za + 0.4), 0.022, 0.08, "z", 10)
    # middle row: polishers | gallon jugs | gallon jugs | pads
    ya, yb, za, zt = cube(0, 1)
    for k in range(2):                                                                       # two DA polishers, lying down
        yy = ya + (yb - ya) * (0.28 + 0.44 * k)
        EW["polisher"].tube((XW - 0.27, yy, za + 0.07), (XW - 0.05, yy, za + 0.07), 0.05, 16)
        EW["graphite"].tube((XW - 0.05, yy, za + 0.07), (XW - 0.03, yy, za + 0.07), 0.035, 12)
        EW["graphite"].cyl((XW - 0.3, yy, za + 0.07), 0.075, 0.04, "x", 24)
        EW["pad_o"].cyl((XW - 0.335, yy, za + 0.07), 0.075, 0.03, "x", 24)
        EW["graphite"].tube((XW - 0.22, yy, za + 0.12), (XW - 0.22, yy, za + 0.2), 0.015, 8)  # side handle
    for i, ms in ((1, ("bot_w", "bot_r", "bot_w")), (2, ("bot_b", "bot_w", "bot_k"))):
        ya, yb, za, zt = cube(i, 1)
        for k, m in enumerate(ms):
            yy = ya + 0.1 + k * (yb - ya - 0.2) / 2
            EW[m].box(XW - 0.27, XW - 0.12, yy - 0.075, yy + 0.075, za, za + 0.27)
            EW[m].box(XW - 0.22, XW - 0.15, yy - 0.075, yy - 0.04, za + 0.27, za + 0.3)
            EW["bot_k"].cyl((XW - 0.24, yy + 0.04, za + 0.29), 0.022, 0.04, "z", 10)
    ya, yb, za, zt = cube(3, 1)
    for s, m in enumerate(("pad_o", "pad_y", "pad_k")):                                     # three stacks of pads
        for k in range(4):
            EW[m].cyl((XW - 0.17, ya + 0.1 + s * 0.2, za + 0.015 + k * 0.032), 0.075, 0.028, "z", 24)
    # top row: kraft boxes | microfibre stacks | microfibre stacks | kraft boxes
    for i in (0, 3):
        ya, yb, za, zt = cube(i, 2)
        for k in range(2):
            y0_, y1_ = ya + 0.02 + k * (yb - ya) / 2, ya + (k + 1) * (yb - ya) / 2 - 0.02
            EW["kraft"].box(XW - 0.32, XW - 0.03, y0_, y1_, za, za + 0.3)
            EW["label"].box(XW - 0.3205, XW - 0.32, (y0_ + y1_) / 2 - 0.05, (y0_ + y1_) / 2 + 0.05, za + 0.2, za + 0.25)
    for i, ms in ((1, ("towel_g", "towel_b", "towel_y")), (2, ("towel_y", "towel_g", "towel_b"))):
        ya, yb, za, zt = cube(i, 2)
        w_ = (yb - ya - 0.06) / 3
        for s, m in enumerate(ms):
            for k in range(7):
                EW[m].box(XW - 0.3 + rnd.uniform(0, 0.01), XW - 0.05, ya + 0.03 + s * w_ + 0.01, ya + 0.03 + (s + 1) * w_ - 0.01,
                          za + k * 0.034, za + k * 0.034 + 0.031)
    # -- south of the window: the wheel and tyre rack, five bays, floor to the 10'-0" line
    RD = 0.66                                                  # deep enough for a tyre stood tread out
    Q0, Q1 = 0.30, WJ0 - 0.02
    bay = (Q1 - Q0) / 5
    lines = [Q0 + k * bay for k in range(6)]
    XR = XW - RD
    for y in lines:
        EW["steel"].box(XR, XR + 0.04, y - 0.02, y + 0.02, 0.0, TOP - 0.05)                 # front upright, 40 mm
        EW["steel"].box(XW - 0.04, XW, y - 0.02, y + 0.02, 0.0, TOP - 0.05)                 # back upright, on the wall
        for z in (0.1, 0.86, 1.7, 2.44):                                                    # side rails at each tier
            if z == 2.44 and y > lines[4] + 0.01:
                continue
            EW["steel"].box(XR, XW, y - 0.006, y + 0.006, z - 0.03, z)
        EW["steel"].box(XR + 0.04, XW - 0.04, y - 0.006, y + 0.006, TOP - 0.05, TOP - 0.02)
    EW["steel"].box(XR - 0.005, XW, Q0 - 0.02, Q1 + 0.02, TOP - 0.05, TOP)                  # cap at the 10'-0" line
    EW["led"].box(XR + 0.03, XR + 0.06, Q0, Q1, TOP - 0.056, TOP - 0.05)                    # its LED, washing down
    t4 = lines[4]
    for xr in (XW - 0.2, XW - 0.46):                                                        # the tyre rails
        EW["steel"].tube((xr, Q0, 0.13), (xr, t4, 0.13), 0.014, 12)
    EW["steel"].box(XR, XW, Q0, t4, 2.44, 2.452)                                            # top shelf
    rt, made = 0.32, 0
    zt_ = 0.13 + math.sqrt(rt * rt - 0.13 * 0.13)                                           # a tyre's centre on the rails
    for b in range(4):
        y0, y1 = lines[b], lines[b + 1]
        for k in range(3):
            tyre(EW["tyre"], (XW - 0.33, y0 + (y1 - y0) * (k + 0.5) / 3, zt_), rt)
        yb = (y0 + y1) / 2
        EW["label"].box(XR - 0.002, XR, yb - 0.04, yb + 0.04, 0.05, 0.085)                  # set tag on the rail
        for k in range(2):                                                                  # two totes, stacked flat
            z0 = 2.452 + k * 0.26
            EW["tote"].cyl((XW - 0.33, yb, z0 + 0.125), 0.31, 0.25, "z", 40)
            EW["label"].box(XW - 0.33 - 0.311, XW - 0.33 - 0.3, yb - 0.05, yb + 0.05, z0 + 0.1, z0 + 0.15)
        for (cid, cn), zb in ((("930-turbo", ("FL", "RL", "FL", "RL")[b]), 0.86), (("gt3-992", ("FL", "RL", "FL", "RL")[b]), 1.7)):
            ARM = 0.17
            for s_ in (-1, 1):
                EW["steel"].tube((XW - 0.04, yb + s_ * ARM, zb + 0.04), (XW - 0.47, yb + s_ * ARM, zb + 0.04), 0.014, 10)
                EW["steel"].box(XW - 0.482, XW - 0.47, yb + s_ * ARM - 0.016, yb + s_ * ARM + 0.016, zb + 0.04, zb + 0.09)
            got = None if ARGS.blocks else car_wheel(cid, cn)       # left wheels: their faces turn to the room
            if not got:
                EW["tyre"].cyl((XW - 0.25, yb, zb + 0.37), 0.33, 0.26, "x", 32)
                continue
            me, r = got
            ob = bpy.data.objects.new("Spare wheel %s %s %d" % (cid, cn, made), me)
            ob.location = (XW - 0.25, yb, zb + 0.054 + math.sqrt(max(r * r - ARM * ARM, 0.01)))
            C_PROG.objects.link(ob); made += 1
    # the air bay, at the window: compressor on the floor, the two reels on the wall, the inflator on a hook
    y0, y1 = lines[4], lines[5]; yb = (y0 + y1) / 2
    EW["steel"].box(XR, XW, y0, y1, 0.1, 0.112)                                             # bottom shelf
    EW["red"].cyl((XW - 0.33, yb, 0.33), 0.17, 0.62, "y", 32)                               # the tank, on it
    for s_ in (-1, 1):
        EW["red"].cyl((XW - 0.33, yb + s_ * 0.31, 0.33), 0.165, 0.03, "y", 32)
        EW["graphite"].box(XW - 0.45, XW - 0.21, yb + s_ * 0.2 - 0.02, yb + s_ * 0.2 + 0.02, 0.112, 0.19)
    EW["graphite"].box(XW - 0.44, XW - 0.2, yb - 0.2, yb + 0.12, 0.49, 0.66)                 # motor and pump
    EW["graphite"].cyl((XW - 0.25, yb + 0.2, 0.58), 0.06, 0.1, "x", 20)
    EW["stainless"].cyl((XW - 0.51, yb + 0.2, 0.55), 0.035, 0.012, "x", 20)                  # gauge
    EW["air"].tube((XW - 0.2, yb + 0.2, 0.55), (XW - 0.05, yb + 0.2, 0.9), 0.008, 8)        # line up to the reels
    EW["air"].tube((XW - 0.05, yb + 0.2, 0.9), (XW - 0.05, yb + 0.2, 1.6), 0.008, 8)
    for zc, hm in ((1.62, "air"), (2.36, "hose")):
        EW["steel"].box(XW - 0.03, XW, yb - 0.15, yb + 0.15, zc - 0.22, zc + 0.22)
        EW["steel"].cyl((XW - 0.06, yb, zc), 0.21, 0.02, "x", 36)
        ring = [(XW - 0.28, yb + 0.2 * math.cos(2 * math.pi * t / 32), zc + 0.2 * math.sin(2 * math.pi * t / 32)) for t in range(33)]
        for p0, p1 in zip(ring, ring[1:]):                                                 # the open front flange
            EW["steel"].tube(p0, p1, 0.012, 8)
        for t in range(4):
            a_ = math.pi / 4 + t * math.pi / 2
            EW["steel"].tube((XW - 0.28, yb, zc), (XW - 0.28, yb + 0.2 * math.cos(a_), zc + 0.2 * math.sin(a_)), 0.01, 8)
        EW[hm].cyl((XW - 0.17, yb, zc), 0.16, 0.2, "x", 36)
        EW["steel"].cyl((XW - 0.17, yb, zc), 0.05, 0.24, "x", 12)
        EW[hm].tube((XW - 0.17, yb, zc - 0.16), (XW - 0.17, yb - 0.25, zc - 0.36), 0.009, 8)  # to the guide, gun on a hook
        EW["graphite"].box(XW - 0.21, XW - 0.13, yb - 0.29, yb - 0.21, zc - 0.5, zc - 0.36)
    EW["graphite"].box(XW - 0.08, XW, y1 - 0.1, y1 - 0.06, 1.1, 1.13)                        # inflator hook
    EW["air"].tube((XW - 0.06, y1 - 0.08, 1.12), (XW - 0.06, y1 - 0.08, 0.95), 0.007, 8)
    EW["stainless"].cyl((XW - 0.06, y1 - 0.08, 0.92), 0.04, 0.03, "x", 18)
    for key, mb in EW.items():
        if mb.v:
            mb.obj("East wall " + key, MAT.get(key) or MAT["steel"], C_PROG)
    return made


print("east wall: %d spare wheels" % east_wall())


# ------------------------------------------------------------------ interior lighting
# Long black linear pendants on the steel frame lines, to start: on each interior frame, two fixtures run front
# to back, one each side of the ridge, hung on aircraft cables from the frame's bottom flange at 12'-2". Each
# is a slim black extrusion (2" x 3") with an opal diffuser underneath, and lights the room for real.
LL_Z, LL_W, LL_H = 3.71, 0.05, 0.075
LL_LIGHTS = []
def linear_pendant(x, y0, y1, z=LL_Z):
    LB.box(x - LL_W / 2, x + LL_W / 2, y0, y1, z, z + LL_H)                            # black body
    LB.box(x - LL_W / 2 - 0.002, x + LL_W / 2 + 0.002, y0 - 0.002, y0 + 0.004, z - 0.001, z + LL_H + 0.001)
    LB.box(x - LL_W / 2 - 0.002, x + LL_W / 2 + 0.002, y1 - 0.004, y1 + 0.002, z - 0.001, z + LL_H + 0.001)
    LD.box(x - LL_W / 2 + 0.006, x + LL_W / 2 - 0.006, y0 + 0.006, y1 - 0.006, z - 0.002, z)   # opal diffuser
    for yc in (y0 + 0.3, y1 - 0.3):                                                     # cables and canopies
        zt = rb(yc)
        if zt > z + LL_H + 0.05:
            LB.cyl((x, yc, (z + LL_H + zt) / 2), 0.0012, zt - z - LL_H, "z", 6)
            LB.cyl((x, yc, zt - 0.006), 0.022, 0.012, "z", 16)
    lt = bpy.data.lights.new("Linear pendant", "AREA")
    lt.shape, lt.size, lt.size_y = "RECTANGLE", y1 - y0 - 0.02, LL_W - 0.012
    lt.energy, lt.color = 55.0, (1.0, 0.86, 0.72)
    o = bpy.data.objects.new("Linear pendant light", lt)
    o.location = (x, (y0 + y1) / 2, z - 0.004)
    o.rotation_euler = (0.0, 0.0, math.pi / 2)                                         # long side along y, aims down
    C_PROG.objects.link(o)
    LL_LIGHTS.append(o)
LB, LD = MB(), MB()
for xf in FRAMES[1:-1]:
    for y0, y1 in ((CD + 0.9, YR - 0.45), (YR + 0.45, D - CD - 0.9)):
        linear_pendant(xf, y0, y1)
LB.obj("Linear pendants", MAT["steel"], C_PROG)
LD.obj("Linear pendant diffusers", MAT["led"], C_PROG)

# ------------------------------------------------------------------ light, world, render
world = bpy.data.worlds.new("Sky") if not SC.world else SC.world
SC.world = world
try:
    world.use_nodes = True
except Exception:
    pass
bg = world.node_tree.nodes.get("Background") or world.node_tree.nodes.new("ShaderNodeBackground")
bg.inputs[0].default_value = (0.66, 0.74, 0.84, 1)
bg.inputs[1].default_value = 1.0
if not bg.outputs[0].links:
    wo = world.node_tree.nodes.get("World Output") or world.node_tree.nodes.new("ShaderNodeOutputWorld")
    world.node_tree.links.new(bg.outputs[0], wo.inputs[0])

sun_d = bpy.data.lights.new("Sun", "SUN")
sun_d.energy = 4.2
sun_d.angle = math.radians(1.5)
sun_d.color = (1.0, 0.95, 0.88)
sun = bpy.data.objects.new("Sun", sun_d)
C_CAM.objects.link(sun)
az, el = math.radians(205), math.radians(34)   # from the south-west
to_sun = Vector((math.cos(el) * math.cos(az), math.cos(el) * math.sin(az), math.sin(el)))
sun.rotation_euler = (-to_sun).to_track_quat("-Z", "Y").to_euler()

try:
    SC.render.engine = "BLENDER_EEVEE"
except Exception:
    SC.render.engine = "BLENDER_EEVEE_NEXT"
ee = SC.eevee
for attr, val in (("taa_render_samples", ARGS.samples), ("use_raytracing", True), ("use_shadows", True),
                  ("use_gtao", True), ("shadow_ray_count", 2), ("shadow_step_count", 8),
                  ("use_soft_shadows", True), ("fast_gi_method", "GLOBAL_ILLUMINATION"), ("use_fast_gi", True),
                  ("shadow_pool_size", "2048")):
    try:
        setattr(ee, attr, val)
    except Exception:
        pass
try:
    ee.ray_tracing_options.resolution_scale = "1"
except Exception:
    pass
SC.view_settings.view_transform = "AgX"
for look in ("AgX - Medium High Contrast", "Medium High Contrast"):
    try:
        SC.view_settings.look = look
        break
    except Exception:
        pass
SC.render.image_settings.file_format = "PNG"
SC.render.film_transparent = False


def camera(name, loc, target, lens=24, level=True, shift_y=0.0, ortho=None, clip=(0.1, 600)):
    cd = bpy.data.cameras.new(name)
    cd.lens = lens
    cd.clip_start, cd.clip_end = clip
    cd.shift_y = shift_y
    cd.sensor_width = 36
    if ortho:
        cd.type = "ORTHO"
        cd.ortho_scale = ortho
    ob = bpy.data.objects.new(name, cd)
    C_CAM.objects.link(ob)
    ob.location = loc
    tgt = Vector(target)
    if level:
        tgt.z = loc[2]
    ob.rotation_euler = (tgt - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    return ob


CAMS = {
    "gable": (camera("Cam gable 3-4", (XO - 10.0, D + 3.2, 1.5), (XO, D * 0.4, 0), 26, shift_y=0.16),
              (int(ARGS.res * 0.8), ARGS.res), 0.0),
    "side": (camera("Cam long side", (XO - 3.0, -14.5, 1.6), (X_MID + 2.0, 2.0, 0), 22, shift_y=0.12),
             (ARGS.res, int(ARGS.res * 2 / 3)), 0.0),
    "interior": (camera("Cam lounge interior", (X_W + 4.4, D - 1.45, 1.5), (X_W - 2.0, 2.6, 2.7), 15, level=False),
                 (ARGS.res, int(ARGS.res * 2 / 3)), 0.25),
}
CAMS["bays"] = (camera("Cam bays interior", (X_W + 2.2, 1.0, 1.6), (X_E, D * 0.62, 4.2), 16, level=False),
                (ARGS.res, int(ARGS.res * 2 / 3)), 0.25)
CAMS["storage"] = (camera("Cam storage wall", (X_E - 0.9, LIFT["yR"] + 0.9, 1.65), (X_W + 4.0, D - 0.2, 1.5), 17,
                          level=False), (ARGS.res, int(ARGS.res * 2 / 3)), 0.25)
CAMS["workzone"] = (camera("Cam work zone", (BAY_LINES[2], LIFT["yR"] + 0.45, 1.6), (BAY_LINES[2], D, 1.6), 13),
                    (ARGS.res, int(ARGS.res * 2 / 3)), 0.25)
if SKY_X:   # looking up into a skylight well over the work zone (detail view)
    _e, _ye, _r, _t, _n = slope(-1)
    _xm = sum(SKY_X[2]) / 2
    _c = Vector((_xm, _ye, _e)) + _t * (sum(SKY_S) / 2)
    CAMS["skylight"] = (camera("Cam skylight well", (_xm - 1.6, _c.y - 3.2, 1.7), tuple(_c), 18, level=False),
                        (ARGS.res, int(ARGS.res * 2 / 3)), 0.25)
    CAMS["skylight-roof"] = (camera("Cam skylight roof", (_xm + 3.0, D + 9.0, RIDGE + 4.0), tuple(_c), 30,
                                    level=False), (ARGS.res, int(ARGS.res * 2 / 3)), 0.0)
_kc, _lc = (FRAMES[1] + FRAMES[2]) / 2, (X_W + 0.75 + FRAMES[1]) / 2
CAMS["kitchen"] = (camera("Cam kitchen", (_kc + 0.5, min(LIFT["yR"] + 0.3, iys - 1.6), 1.6), ((FRAMES[1] + T1[1]) / 2, D, 1.65), 15),
                   (ARGS.res, int(ARGS.res * 2 / 3)), 0.25)
_sx = ix0 + IS_L * 0.3
CAMS["lift"] = (camera("Cam lift", (BAYS[2] + 0.2, 0.3, 1.45), (BAYS[2] - LIFT["postX"], LIFT["yF"] + 0.2, 1.65), 22,
                       level=False), (ARGS.res, int(ARGS.res * 2 / 3)), 0.25)
CAMS["stools"] = (camera("Cam stools", (_sx + 1.3, iys - 1.7, 1.05), (_sx - 0.2, iys - 0.1, 0.6), 35, level=False),
                  (ARGS.res, int(ARGS.res * 2 / 3)), 0.25)
_px, _py = ix0 + IS_L * 0.3, iys + IS_D / 2                                 # close on an Odyssey pendant
CAMS["pendant"] = (camera("Cam pendant", (_px + 0.75, _py - 1.0, 1.62), (_px, _py, 1.83), 50, level=False),
                   (ARGS.res, int(ARGS.res * 2 / 3)), 0.25)
_bx = STORE["bar"][0]                                                         # close on the books
CAMS["books"] = (camera("Cam books", (_bx + 1.75, DB - 2.6, 1.62), (_bx + 1.45, DB, 1.42), 30, level=False),
                 (ARGS.res, int(ARGS.res * 2 / 3)), 0.25)
CAMS["sink"] = (camera("Cam sink", (xs_ + 0.45, cy0 - 0.85, CTR + 0.72), (xs_ - 0.02, (cy0 + cy1) / 2 + 0.02, CTR - 0.06), 32,
                       level=False), (ARGS.res, int(ARGS.res * 2 / 3)), 0.25)
CAMS["sinktop"] = (camera("Cam sinktop", (xs_, cy0 - 0.25, CTR + 1.3), (xs_, (cy0 + cy1) / 2, CTR - 0.1), 30,
                          level=False), (ARGS.res, int(ARGS.res * 2 / 3)), 0.25)
CAMS["coffee"] = (camera("Cam coffee", (K0 + 1.05, DB - 1.55, 1.42), (K0 + 0.66, DB - 0.2, 1.08), 32, level=False),
                  (ARGS.res, int(ARGS.res * 2 / 3)), 0.25)
CAMS["bench"] = (camera("Cam bench", (W0 + 1.6, DB - 1.0, 1.35), (W0 + 3.6, DB - 0.05, 1.0), 28, level=False),
                 (ARGS.res, int(ARGS.res * 2 / 3)), 0.25)
CAMS["plantsw"] = (camera("Cam plants SW", (-9.3, 2.9, 1.45), (-11.5, 0.8, 0.8), 30, level=False), (ARGS.res, int(ARGS.res * 2 / 3)), 0.25)
CAMS["glassrun"] = (camera("Cam glass run", (-9.5, 2.6, 1.35), (-11.9, 6.0, 0.9), 28, level=False), (ARGS.res, int(ARGS.res * 2 / 3)), 0.25)
CAMS["olive"] = (camera("Cam olive", (-11.4, 4.2, 1.6), (-9.05, 7.5, 1.45), 28, level=False), (ARGS.res, int(ARGS.res * 2 / 3)), 0.25)
CAMS["planter"] = (camera("Cam linear planter", (-9.7, 2.9, 1.35), (-12.0, 5.7, 0.95), 22, level=False), (ARGS.res, int(ARGS.res * 2 / 3)), 0.25)
CAMS["rug"] = (camera("Cam rug", (-10.62, 3.9, 3.6), (-10.62, 5.15, 0.0), 30, level=False), (ARGS.res, int(ARGS.res * 2 / 3)), 0.25)
CAMS["table"] =(camera("Cam coffee table", (-9.55, 4.45, 0.95), (-10.32, 5.0, 0.36), 32, level=False), (ARGS.res, int(ARGS.res * 2 / 3)), 0.25)
CAMS["pothos"] = (camera("Cam pothos", (-11.25, 8.55, 1.3), (-10.97, 9.85, 1.02), 40, level=False), (ARGS.res, int(ARGS.res * 2 / 3)), 0.25)
CAMS["lounge"] = (camera("Cam lounge", (-9.2, 2.2, 1.45), (-10.6, 4.3, 0.3), 26, level=False),
                  (ARGS.res, int(ARGS.res * 2 / 3)), 0.25)
CAMS["chair"] = (camera("Cam chair", (CT_C[0] + 0.55 + 2.4, CT_C[1] - CT_L / 2 - 0.9 - 0.3, 0.75),
                        (CT_C[0] + 0.55, CT_C[1] - CT_L / 2 - 0.9, 0.5), 35, level=False), (ARGS.res, int(ARGS.res * 2 / 3)), 0.25)
_chx, _chy = CT_C[0] + 0.55, CT_C[1] - CT_L / 2 - 0.9
CAMS["chair34"] = (camera("Cam chair 3/4", (_chx + 1.15, _chy + 1.55, 1.4), (_chx, _chy, 0.42), 40, level=False),
                   (ARGS.res, int(ARGS.res * 2 / 3)), 0.25)
CAMS["library"] = (camera("Cam library", (_lc + 0.6, D - 5.2, 1.5), (_lc - 0.3, D, 1.6), 17, level=False),
                   (ARGS.res, int(ARGS.res * 2 / 3)), 0.25)
_od = DOORS[min(DOOR_OPEN)] if DOOR_OPEN else DOORS[0]
CAMS["ram"] = (camera("Cam door ram", (_od + DOOR_W / 2 + 2.6, -4.6, 1.5), (_od + DOOR_W / 2 - 0.4, -0.9, 2.6), 26, level=False),
               (ARGS.res, int(ARGS.res * 2 / 3)), 0.25)
CAMS["doors"] = (camera("Cam doors", (DOORS[3] - 6.5, -8.5, 1.5), (DOORS[3] - 0.5, 0.0, 2.9), 20, level=False),
                 (ARGS.res, int(ARGS.res * 2 / 3)), 0.0)
CAMS["elevation"] = (camera("Cam gable elevation", (XO - 32.0, D / 2, RIDGE * 0.42), (XO, D / 2, RIDGE * 0.42), 50),
                     (ARGS.res, int(ARGS.res * 2 / 3)), 0.0)
cx = X_E + 40
CAMS["section"] = (camera("Cam section bay 4", (cx, D / 2, RIDGE / 2 + 0.6), (0, D / 2, RIDGE / 2 + 0.6), 50,
                          ortho=max(19.0, (RIDGE + 2.0) * 4 / 3), clip=(cx - BAYS[3], 600)),
                   (int(ARGS.res * 0.75), int(ARGS.res * 0.75 * 3 / 4)), 0.3)

camera("Cam patio axis", (XO - 0.5, D / 2 - 2.6, 1.6), (PATIO_R[0] - 4.0, D / 2 - 0.6, 1.0), 20)
camera("Cam patio plinth", (PLX - 7.0, D / 2 - 4.4, 1.7), (PLX + 0.5, D / 2 + 0.3, 0.7), 24, level=False)
camera("Cam patio lounge", (FX + 3.2, FY + 2.4, 1.6), (FX - 1.6, FY - 0.6, 0.4), 22, level=False)

# ------------------------------------------------------------------ section labels (section view only)
C_LBL = coll("Section labels")


def ftin(m):
    t = round(m / IN)
    return "%d'-%d\"" % (t // 12, t % 12)


def label(txt, y, z, right=False, y_to=None):
    cu = bpy.data.curves.new("lbl", "FONT")
    cu.body = txt
    cu.size = 0.3
    cu.align_x = "RIGHT" if right else "LEFT"
    cu.align_y = "CENTER"
    ob = bpy.data.objects.new("Label " + txt, cu)
    ob.data.materials.append(MAT["steel"])
    C_LBL.objects.link(ob)
    xl = BAYS[3] - 0.6
    ob.location = (xl, y, z)
    ob.rotation_euler = (math.pi / 2, 0, math.pi / 2)
    if y_to is not None:
        a, b = sorted((y + (0.15 if not right else -0.15), y_to))
        build("Leader", MAT["steel"], C_LBL, lambda m: m.box(xl, xl + 0.01, a, b, z - 0.012, z + 0.012))


LY0, LY1 = -1.2, D + 1.4
if V["dormers"]:
    label("Dormer apex " + ftin(REPORT_AD := V["eD"] + (BAY_W - 0.2) / 2 * TAN), LY0, REPORT_AD, True, BAYS[3] * 0 - 0.4)
    label("Dormer eave " + ftin(V["eD"]), LY0, V["eD"], True, -0.3)
if not TILT:
    label("Door track " + ftin(TRACK_TOP), LY0, TRACK_TOP - (0.4 if abs(TRACK_TOP - eF) < 0.4 else 0), True, 0.0)
label("Door head " + ftin(DOOR_H), LY0, DOOR_H, True, -0.3)
if abs(eF - DOOR_H) > 0.3:
    label(("Eave " if V["dormers"] else "Door wall eave ") + ftin(eF), LY0, eF - (0.0 if not V["dormers"] else 0.0), True,
          -0.3 if not V["dormers"] else -0.3)
label("Ridge " + ftin(RIDGE), LY1, RIDGE, False, YR + 0.2)
label("Back eave " + ftin(eB), LY1, eB, False, D + WALL)
label("Car on lift " + ftin(LIFT["top"] + 1.32), LY1, LIFT["top"] + 1.32 - (0.4 if abs(eB - LIFT["top"] - 1.32) < 0.4 else 0),
      False, CAR_Y + 1.2)
label("Clear " + ftin(min(rb(CAR_Y - 2.1 + k * 0.1) for k in range(43)) - LIFT["top"] - 1.32) + " to frame",
      LY1, LIFT["top"] + 0.45, False, None)

# ------------------------------------------------------------------ report
lo_car_top = 1.32
top_car = LIFT["top"] + 1.32
ys = [CAR_Y - 2.1 + k * 0.1 for k in range(43)]
REPORT = dict(
    variant=ARGS.variant, name=V["name"], pitch_deg=V.get("pitch", 56.0),
    eave_front_m=round(eF, 3), eave_back_m=round(eB, 3), ridge_m=round(RIDGE, 3), ridge_y_m=round(YR, 3),
    ridge_ft=round(RIDGE / FT, 2), dormer_eave_m=round(V.get("eD", 0), 3),
    dormer_apex_m=round(V["eD"] + (BAY_W - 0.2) / 2 * TAN, 3) if V["dormers"] else None,
    door_head_m=round(DOOR_H, 3), track_top_m=None if TILT else TRACK_TOP, doors=ARGS.doors,
    stacked_car_roof_m=round(top_car, 3),
    min_ceiling_over_lift_car_m=round(min(under(y) for y in ys), 3),
    min_frame_underside_over_lift_car_m=round(min(rb(y) for y in ys), 3),
    clear_over_stacked_car_m=round(min(rb(y) for y in ys) - top_car, 3),
    imported_cars=IMPORTED, imported_lounge=lounge_ok,
)
print("REPORT", json.dumps(REPORT))
with open(os.path.join(ARGS.out, "report-%s.json" % ARGS.variant), "w") as f:
    json.dump(REPORT, f, indent=1)


def render(view, fname):
    cam, res, exposure = CAMS[view]
    sect = view == "section"
    C_LBL.hide_render = not sect
    for o in C_SITE.objects:
        if o.name.startswith(("plant", "tree")):
            # the straight-on elevation clears the planting in front of the gable, to read the shape
            o.hide_render = sect or (view == "elevation" and o.location.x < XO - 0.3)
    SC.camera = cam
    SC.render.resolution_x, SC.render.resolution_y = res
    SC.render.resolution_percentage = 100
    SC.view_settings.exposure = exposure
    SC.render.filepath = os.path.join(ARGS.out, fname)
    bpy.ops.render.render(write_still=True)
    print("WROTE", SC.render.filepath)


views = ARGS.views
if views == "final":
    for v in ("elevation", "gable", "side", "doors", "interior", "bays", "storage", "workzone", "kitchen", "library",
              "section"):
        render(v, {"slats": "aframe-slats-%s.png", "slats-long": "aframe-slats-long-%s.png"}.get(ARGS.ceiling, "aframe-%s.png") % v)
elif views == "cladding":
    walls = [o for o in C_SHELL.objects if o.data and o.data.materials and o.data.materials[0].name.startswith("Wall")]
    for k in ("seam", "corten", "stone", "fibercement"):
        for o in walls:
            o.data.materials[0] = MAT["walls"][k]
        for v in ("gable", "side"):
            render(v, "cladding/%s-%s.png" % (k, v))
    for o in walls:
        o.data.materials[0] = MAT["walls"][ARGS.cladding]
elif views == "compare":
    for v in ("side", "section"):
        render(v, "variants/variant-%s-%s.png" % (ARGS.variant, v))
elif views != "none":
    for v in views.split(","):
        render(v, "test-%s-%s.png" % (ARGS.variant, v))

SC.camera = CAMS["gable"][0]
C_LBL.hide_render = True
for o in C_SITE.objects:
    o.hide_render = False
# Placements set by hand in Blender (blender/placements.json: object name -> world matrix, written from the open
# file by blender/capture_placements.py), applied last so a rebuild keeps what was moved.
_pf = os.path.join(os.path.dirname(os.path.abspath(__file__)), "placements.json")
if os.path.exists(_pf):
    with open(_pf) as f:
        for _n, _m in json.load(f).items():
            _o = bpy.data.objects.get(_n)
            if _o:
                _o.matrix_world = Matrix([_m[0:4], _m[4:8], _m[8:12], _m[12:16]])
            else:
                print("placement: no object", _n)


# how the moving parts move, for the web export (blender/export_web.py), in Blender coordinates
bpy.context.scene["web_rig"] = json.dumps(dict(
    doors=DOOR_RIG, lifts=LIFT_RIG, door_w=DOOR_W, door_h=DOOR_H, car_y=CAR_Y,
    cars=[dict(id=cid, x=cx, y=CAR_Y, z=z0, bay=BAYS.index(cx) + 1, upper=z0 > 0.1, model=bool(IMPORTED.get(cid)))
          for cid, cx, z0 in CARS]))
if ARGS.save:
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(ARGS.out, "aframe-study.blend"), compress=True)
    print("SAVED")
