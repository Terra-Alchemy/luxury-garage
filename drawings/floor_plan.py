#!/usr/bin/env python3
"""Sheets A-101 (floor plan, notes and schedules) and A-201 (exterior elevations) of the
Collector's Garage, A-frame study.

drawings/cut_model.py opens the four GLBs the site loads in Blender and writes drawings/cut/: the section
cut at 4'-0", Line Art traces for the plan and the four elevations, and flat-colour ID renders. This
script draws the sheets from those, and the wall assembly and annotation from the dimensions of
blender/aframe_study.py (variant W, tilt doors, slat ceiling):

    blender -b --factory-startup --python drawings/cut_model.py -- public/aframe drawings/cut/plan-cut.json
    python drawings/floor_plan.py

Writes drawings/A-101-floor-plan.svg and drawings/A-201-elevations.svg (ARCH E, 48" x 36",
1 unit = 0.01") and public/drawings/index.html (both sheets in a pan-and-zoom viewer, the site's Presentation tab).
"""
import json
import math
import os
from fractions import Fraction

import cv2
import numpy as np
from shapely.geometry import MultiLineString, box as sbox
from shapely.ops import linemerge, polygonize, unary_union

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
CUTDIR = os.path.join(HERE, 'cut')
CUTFILE = os.path.join(CUTDIR, 'plan-cut.json')
DATE = '2026-12-08'

# ---- model dimensions (metres), from blender/aframe_study.py, variant W --------------------------
# Blender's frame: x east, y north (doors at y = 0 face south, back wall at y = D), z up.
FT, IN = 0.3048, 0.0254
D = 34 * FT
WALL = 0.3
BAY_W = 12.5 * FT
BAYS = [i * BAY_W for i in (-1.5, -0.5, 0.5, 1.5)]     # the four lift bays
LOUNGE_X = BAYS[0] - BAY_W                               # bay 1, the lounge bay
DOORS = [LOUNGE_X] + BAYS
X_E = 28 * FT
X_W = -28 * FT - BAY_W
INSET = 5 * FT
XO = X_W - INSET
XF = XO - WALL - 0.02
PATIO = 14 * FT
PATIO_R = (XO - WALL - PATIO, X_W - WALL, -WALL, D + WALL)
APRON = (XO - WALL - 1.0, X_E + WALL + 1.0, -14, -WALL)
DOOR_W, DOOR_H = 10 * FT, 10 * FT
GAP = 0.12                           # tilt door: jamb to leaf, room for the ram
TAN = 7 / 12
COS = math.cos(math.atan(TAN))
EAVE = 14.5 * FT
YR = D / 2
RIDGE = EAVE + YR * TAN
CD, FB, TF, TWEB = 0.26, 0.20, 0.016, 0.012
BAY_LINES = [LOUNGE_X - BAY_W / 2 + k * BAY_W for k in range(6)]
FRAMES = sorted([X_W + 0.15] + [b for b in BAY_LINES if X_W + 1.5 < b < X_E - 1.5] + [X_E - 0.15])
GRIDS = [(XF + WALL / 2 + 0.01, '1')] + [(x, str(i + 2)) for i, x in enumerate(FRAMES)]
GRID_Y = [(CD / 2, 'A'), (D - CD / 2, 'B')]
XG = X_W - WALL / 2
GDOOR = (D * 0.7, D * 0.8)
DATUM = DOOR_H
WIN_SH = (DATUM + 0.1, min(4.0, EAVE - 0.42))
WIN_X = [(c - 1.54, c + 1.54) for c in DOORS]
SLOT = (YR - 0.3, YR + 0.3, RIDGE - 2.2)
DB = D - CD
YF = DB - 0.61
CAR_Y = 0.61 + 3.416
POST = 6 * IN
POST_CC = 193.125 * IN - POST
PX = 109.5 * IN / 2 + POST / 2
RUN_W, RUN_C = 20 * IN, (39 + 20) / 2 * IN


def _sky():
    st, s = [], 0.20 + 0.25
    run = (D - YR) / COS
    while s < run - 0.12:
        st.append(s)
        s += 0.61
    k = next(i for i, v in enumerate(st) if v >= 1.0)
    s0, s1 = st[k] + 0.0375, st[k + 4] - 0.0375
    return D - s1 * COS, D - s0 * COS


SKY_Y = _sky()
SKY_X = [(c - 2 * FT, c + 2 * FT) for c in BAYS]
UPPERS = [(-7.617, -3.81), (-2.437, 3.81), (3.81, 7.311)]
YU = 9.773
PENDANTS = [-7.213, -6.613, -4.813, -4.213]
LINEAR = [(1.166, 4.725), (5.637, 9.197)]
HB = (2.25 * IN + 3 / 8 * IN, 8 * IN + 3 / 8 * IN)

# ---- wall types: layers from the exterior face inward (name, from, to), metres ----------------------
# WT-1, the long walls: the model's 11 13/16" outer wall plus its 10 1/4" furred layer, the frame columns
# standing in the furred layer; the studs go in the plane of the columns.
WT1 = [('seam', 0.000, 0.003), ('vent', 0.003, 0.022), ('ply', 0.022, 0.041), ('ci', 0.041, 0.168),
       ('ci', 0.168, 0.281), ('ply', 0.281, 0.300), ('stud', 0.300, 0.535), ('board', 0.535, 0.548),
       ('brick', 0.548, 0.558)]
# WT-2, the east gable and the porch walls: the 11 13/16" wall alone, studs in it.
WT2 = [('seam', 0.000, 0.003), ('vent', 0.003, 0.022), ('ply', 0.022, 0.038), ('stud', 0.038, 0.273),
       ('board', 0.273, 0.286), ('brick', 0.286, 0.300)]
STUD = 1.5 * IN
OC = 16 * IN
WT_TEXT = {
    'WT-1': ['BLACK STANDING SEAM, 24 GA, 1 3/8" RIBS AT 18 3/4" ON SELF-ADHERED UNDERLAYMENT',
             '3/4" VENTED RAINSCREEN CAVITY ON HORIZONTAL HAT CHANNELS AT 24"',
             '3/4" PLYWOOD NAIL BASE',
             '9 1/2" RIGID MINERAL WOOL CONTINUOUS INSULATION, TWO LAYERS (5" + 4 1/2"), JOINTS STAGGERED',
             '3/4" PLYWOOD SHEATHING AND WRB, CONTINUOUS PAST THE COLUMNS',
             '2x10 STUDS AT 16" O.C. BETWEEN THE W10 FRAME COLUMNS, MINERAL WOOL BATTS; DOUBLED AT JAMBS',
             '1/2" CEMENT BACKER BOARD',
             'THIN BRICK, CHARCOAL, FLUSH WITH THE COLUMN FLANGES (FLANGES 1/16" PROUD)'],
    'WT-2': ['BLACK STANDING SEAM, 24 GA, 1 3/8" RIBS AT 18 3/4" ON SELF-ADHERED UNDERLAYMENT',
             '3/4" VENTED RAINSCREEN CAVITY ON HORIZONTAL HAT CHANNELS AT 24"',
             '5/8" PLYWOOD SHEATHING AND WRB',
             '2x10 STUDS AT 16" O.C., MINERAL WOOL BATTS; DOUBLED AT JAMBS AND CORNERS',
             '1/2" CEMENT BACKER BOARD',
             'THIN BRICK, CHARCOAL'],
}

CARS = [('gt3-992', 'PORSCHE 911 GT3 (992)', 2, 'FLOOR'), ('911-singer', 'PORSCHE 911 REIMAGINED BY SINGER', 3, 'FLOOR'),
        ('930-turbo', 'PORSCHE 911 TURBO (930)', 4, 'FLOOR'), ('911-classic', 'PORSCHE 911 (CLASSIC)', 5, 'FLOOR'),
        ('911-1964', 'PORSCHE 911 (1964)', 5, 'ON LIFT')]
REPORT = {}
for c in CARS:
    try:
        with open(os.path.join(ROOT, 'public', 'cars', c[0] + '.json')) as fh:
            REPORT[c[0]] = json.load(fh)
    except OSError:
        pass


# ---- formatting --------------------------------------------------------------------------------
def fi(m, sign=False):
    """Metres as feet-inches to the nearest 1/8"."""
    e = round(abs(m) / IN * 8) / 8
    ft = int(e // 12)
    rem = e - ft * 12
    whole = int(rem + 1e-9)
    fr = Fraction(rem - whole).limit_denominator(8)
    ins = (f'{whole} ' if whole or ft or sign else '') + (f'{fr.numerator}/{fr.denominator}' if fr else '')
    ins = ins.strip() or '0'
    s = f"{ft}'-{ins}\"" if ft or sign else f'{ins}"'
    if sign:
        s = ('±' if abs(m) < IN / 16 else '+' if m > 0 else '-') + s
    return s


def num(v):
    s = f'{v:.1f}'.rstrip('0').rstrip('.')
    return '0' if s == '-0' else s


def esc(s):
    return s.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')


def tw(s, size):
    """Rough width of a string in Archivo Narrow capitals."""
    w = 0
    for ch in s:
        w += 0.28 if ch in " '.,:;!|()/-\"1" else 0.62 if ch in 'MW@' else 0.5
    return w * size * 1.1


def wrap(s, size, width):
    out, line = [], ''
    for word in s.split(' '):
        t = (line + ' ' + word).strip()
        if line and tw(t, size) > width:
            out.append(line)
            line = word
        else:
            line = t
    if line:
        out.append(line)
    return out


# ---- sheet output ------------------------------------------------------------------------------
class Out:
    def __init__(self, pre):
        self.p = []
        self.pre = pre        # id prefix, so both sheets can share one page

    def __call__(self, s):
        self.p.append(s)

    def id(self, s):
        return self.pre + s

    def text(self, x, y, s, size=9, anchor='start', cls='t', rot=0, weight=None):
        tr = f' transform="rotate({num(rot)} {num(x)} {num(y)})"' if rot else ''
        wt = f' font-weight="{weight}"' if weight else ''
        self(f'<text class="{cls}" x="{num(x)}" y="{num(y)}" font-size="{num(size)}" text-anchor="{anchor}"{wt}{tr}>{esc(s)}</text>')

    def line(self, x0, y0, x1, y1, cls='l'):
        self(f'<path class="{cls}" d="M{num(x0)} {num(y0)}L{num(x1)} {num(y1)}"/>')

    def rect(self, x, y, w, h, cls='l', rx=0):
        r = f' rx="{num(rx)}"' if rx else ''
        self(f'<rect class="{cls}" x="{num(x)}" y="{num(y)}" width="{num(w)}" height="{num(h)}"{r}/>')

    def circle(self, x, y, r, cls='l'):
        self(f'<circle class="{cls}" cx="{num(x)}" cy="{num(y)}" r="{num(r)}"/>')


class View:
    """Maps model coordinates to the sheet: plan (x east, y north) or elevation (u across, z up).
    (x0, y0) is the view's top-left corner in model coordinates."""

    def __init__(self, o, ox, oy, x0, y0, x1, y1, s):
        self.o, self.ox, self.oy, self.x0, self.y0, self.x1, self.y1, self.s = o, ox, oy, x0, y0, x1, y1, s
        self.w, self.h = (x1 - x0) * s, (y0 - y1) * s

    def X(self, x):
        return self.ox + (x - self.x0) * self.s

    def Y(self, y):
        return self.oy + (self.y0 - y) * self.s

    def P(self, x, y):
        return f'{num(self.X(x))} {num(self.Y(y))}'

    def rect(self, x0, y0, x1, y1, cls='l', rx=0):
        self.o.rect(self.X(min(x0, x1)), self.Y(max(y0, y1)), abs(x1 - x0) * self.s, abs(y1 - y0) * self.s, cls, rx * self.s)

    def line(self, x0, y0, x1, y1, cls='l'):
        self.o(f'<path class="{cls}" d="M{self.P(x0, y0)}L{self.P(x1, y1)}"/>')

    def poly(self, pts, cls='l', close=True):
        d = 'M' + 'L'.join(self.P(x, y) for x, y in pts) + ('Z' if close else '')
        self.o(f'<path class="{cls}" d="{d}"/>')

    def circle(self, x, y, r, cls='l'):
        self.o.circle(self.X(x), self.Y(y), r * self.s, cls)

    def text(self, x, y, s, size=9, anchor='middle', cls='t', rot=0, weight=None, dy=0):
        self.o.text(self.X(x), self.Y(y) + dy, s, size, anchor, cls, rot, weight)

    def clip(self, cid):
        self.o(f'<clipPath id="{cid}"><rect x="{num(self.ox)}" y="{num(self.oy)}" width="{num(self.w)}" height="{num(self.h)}"/></clipPath>')


# ---- the model ---------------------------------------------------------------------------------
def classify(key):
    obj, mat = key.split('|', 1)
    if mat.startswith('Wall - '):
        return 'furring' if 'Furred' in mat else 'wall'
    if obj == 'Landscape' or any(w in mat for w in ('Megascans', 'actus', 'Olive', 'Agave', 'Dried stem')):
        return 'plant'
    if mat == 'Standing seam rib':
        return 'rib'
    if 'lass' in mat:
        return 'glass'
    if mat in ('Steel', 'Lift', 'Lift black', 'Lift reservoir') and not obj.startswith('Move ramp'):
        return 'steel'
    return 'cw'


def rdp(P, eps):
    n = len(P)
    if n < 3:
        return P
    keep = np.zeros(n, bool)
    keep[0] = keep[-1] = True
    stack = [(0, n - 1)]
    while stack:
        i, j = stack.pop()
        if j <= i + 1:
            continue
        a, b = P[i], P[j]
        seg = P[i + 1:j]
        ab = b - a
        L = math.hypot(ab[0], ab[1])
        if L < 1e-9:
            d = np.hypot(seg[:, 0] - a[0], seg[:, 1] - a[1])
        else:
            d = np.abs(ab[0] * (seg[:, 1] - a[1]) - ab[1] * (seg[:, 0] - a[0])) / L
        k = int(np.argmax(d))
        if d[k] > eps:
            m = i + 1 + k
            keep[m] = True
            stack += [(i, m), (m, j)]
    return P[keep]


class Model:
    def __init__(self, path):
        with open(path) as fh:
            d = json.load(fh)
        self.la = {k: [np.array(s, float) for s in v] for k, v in d['la'].items()}
        segs = {}
        for key, v in d['cut'].items():
            segs.setdefault(classify(key), []).extend(v)
        self.lines, self.polys = {}, {}
        for c, v in segs.items():
            ml = MultiLineString([((round(a, 4), round(b, 4)), (round(e, 4), round(f, 4))) for a, b, e, f in v
                                  if abs(a - e) + abs(b - f) > 1e-6])
            merged = linemerge(ml)
            self.lines[c] = [np.array(g.coords) for g in getattr(merged, 'geoms', [merged])]
            if c in ('wall', 'furring', 'steel'):
                self.polys[c] = [p for p in polygonize(unary_union(ml)) if p.area > 1e-6]
        self.names = {int(k): v for k, v in d['ids']['names'].items()}
        self.group = {}
        for g, names in d['groups'].items():
            for n in names:
                self.group[n] = g
        self.meta = {k: v for k, v in d['ids'].items() if k != 'names'}
        self._ids = {}

    def strokes(self, kind):
        return self.la[kind] if kind in self.la else self.lines.get(kind, [])

    def ids(self, name):
        if name not in self._ids:
            im = cv2.imread(os.path.join(CUTDIR, self.meta[name]['file']), cv2.IMREAD_UNCHANGED)
            b, g, r, a = (im[..., i].astype(np.int32) for i in range(4))
            k = np.rint((r - 4) / 8).astype(np.int32) + 32 * np.rint((g - 4) / 8).astype(np.int32) \
                + 1024 * np.rint((b - 4) / 8).astype(np.int32)
            k[a < 128] = 0
            self._ids[name] = k
        return self._ids[name]

    def idset(self, pred):
        return np.array([i for i, n in self.names.items() if pred(n, self.group.get(n, ''))], np.int32)


def rings(mask, meta, eps=0.8, min_area=6.0, external=False):
    """Outlines of a boolean raster as model-coordinate rings."""
    cs, _ = cv2.findContours(mask.astype(np.uint8), cv2.RETR_EXTERNAL if external else cv2.RETR_CCOMP,
                             cv2.CHAIN_APPROX_SIMPLE)
    u0, v0, u1, v1 = meta['box']
    m = meta['mpp']
    out = []
    for c in cs:
        if len(c) < 3 or cv2.contourArea(c) < min_area:
            continue
        a = cv2.approxPolyDP(c, eps, True)[:, 0, :].astype(float) if eps else c[:, 0, :].astype(float)
        if len(a) < 3:
            continue
        out.append(np.column_stack((u0 + (a[:, 0] + 0.5) * m, v1 - (a[:, 1] + 0.5) * m)))
    return out


def chaikin(P, n=2):
    for _ in range(n):
        Q = np.roll(P, -1, axis=0)
        P = np.column_stack((0.75 * P + 0.25 * Q, 0.25 * P + 0.75 * Q)).reshape(-1, 2)
    return P


def ring_d(v, rs):
    return ''.join('M' + 'L'.join(f'{num(v.X(x))} {num(v.Y(y))}' for x, y in r) + 'Z' for r in rs)


def bbox_hit(P, v, m=0.05):
    return not (P[:, 0].max() < v.x0 - m or P[:, 0].min() > v.x1 + m or P[:, 1].max() < v.y1 - m or P[:, 1].min() > v.y0 + m)


def path_d(v, strokes, eps=0.2, min_len=0.0, closed=False):
    """Polylines in model metres to one compact path in sheet units, simplified to eps sheet units."""
    out = []
    for P in strokes:
        if len(P) < 2 or not bbox_hit(P, v):
            continue
        Q = np.column_stack((v.ox + (P[:, 0] - v.x0) * v.s, v.oy + (v.y0 - P[:, 1]) * v.s))
        if min_len and np.abs(np.diff(Q, axis=0)).sum() < min_len:
            continue
        Q = rdp(Q, eps)
        R = np.round(Q, 1)
        dl = np.diff(R, axis=0)
        dl = dl[np.any(dl != 0, axis=1)]
        if not len(dl):
            continue
        out.append(f'M{num(R[0, 0])} {num(R[0, 1])}l' + ' '.join(f'{num(a)} {num(b)}' for a, b in dl) + ('z' if closed else ''))
    return ''.join(out)


def draw_paths(v, strokes, cls, **kw):
    d = path_d(v, strokes, **kw)
    if d:
        v.o(f'<path class="{cls}" d="{d}"/>')


def draw_polys(v, polys, cls):
    d = []
    for p in polys:
        if p.is_empty:
            continue
        for g in getattr(p, 'geoms', [p]):
            if g.geom_type != 'Polygon':
                continue
            for ring in [g.exterior] + list(g.interiors):
                P = np.array(ring.coords)
                if bbox_hit(P, v):
                    d.append('M' + 'L'.join(f'{num(v.X(x))} {num(v.Y(y))}' for x, y in P) + 'Z')
    if d:
        v.o(f'<path class="{cls}" fill-rule="evenodd" d="{"".join(d)}"/>')


# ---- the wall assembly ---------------------------------------------------------------------------
def _clip_lines(pts, a, b, d0, d1, along_x):
    from shapely.geometry import LineString
    xy = pts if along_x else pts[:, ::-1]
    g = LineString(xy).intersection(sbox(a, d0, b, d1) if along_x else sbox(d0, a, d1, b))
    return [np.array(q.coords) for q in getattr(g, 'geoms', [g]) if q.geom_type == 'LineString' and len(q.coords) > 1]


def batt(a, b, d0, d1, along_x):
    """Batt insulation: the drafting convention is a continuous coil of loops filling the cavity, each loop
    touching both faces, stopped at the framing. Tall narrow loops (an ellipse as deep as the cavity and about
    half as wide) advancing a little less than their width, so each loop just overlaps the next."""
    lo, hi = min(d0, d1), max(d0, d1)
    R = (hi - lo) / 2
    mid = (lo + hi) / 2
    rx, pitch = R * 0.5, R * 0.8
    n_turn = max(1, int(np.ceil((abs(b - a) + 2 * rx) / pitch)))
    t = np.linspace(0, 2 * np.pi * n_turn, n_turn * 48 + 1)
    sc = min(a, b) - rx + pitch * t / (2 * np.pi)
    pts = np.column_stack((sc - rx * np.sin(t), mid - R * np.cos(t)))
    return _clip_lines(pts, min(a, b), max(a, b), lo, hi, along_x)


def rigid(poly, thick, along_x):
    """Rigid insulation board: the board outlined, crossed by diagonals both ways (the NCS rigid-insulation
    hatch), spaced at the board's thickness so the diamonds stay square at any scale."""
    from shapely.geometry import LineString
    x0, y0, x1, y1 = poly.bounds
    sp = thick
    out = []
    L = (x1 - x0) + (y1 - y0)
    for sgn in (1, -1):
        k = -L
        while k < L:
            # lines y = sgn * (x - x0) + y0 + k  (along x walls) or the same in swapped axes
            if along_x:
                ln = LineString([(x0 - 1, y0 + k - sgn * 1), (x1 + 1, y0 + k + sgn * (x1 - x0 + 1))])
            else:
                ln = LineString([(x0 + k - sgn * 1, y0 - 1), (x0 + k + sgn * (y1 - y0 + 1), y1 + 1)])
            g = ln.intersection(poly)
            out += [np.array(q.coords) for q in getattr(g, 'geoms', [g]) if q.geom_type == 'LineString' and len(q.coords) > 1]
            k += sp
    return out


class Walls:
    """Layers, studs, batts and columns of the exterior walls, in model plan coordinates."""

    def __init__(self, M):
        foot = unary_union(M.polys['wall'] + M.polys['furring']).buffer(0)
        self.foot = foot
        self.bands = {}          # layer name -> list of polygons
        self.studs, self.batts, self.cols, self.rigid = [], [], [], []
        zones = [  # (zone box, exterior face, inward sign, axis 'y' or 'x', layers)
            (sbox(X_W - 0.001, -WALL - 0.05, X_E + WALL + 0.05, CD + 0.003), -WALL, 1, 'y', WT1),
            (sbox(X_W - 0.001, D - CD - 0.003, X_E + WALL + 0.05, D + WALL + 0.05), D + WALL, -1, 'y', WT1),
            (sbox(XF - 0.5, -WALL - 0.05, X_W - 0.001, 0.003), -WALL, 1, 'y', WT2),
            (sbox(XF - 0.5, D - 0.003, X_W - 0.001, D + WALL + 0.05), D + WALL, -1, 'y', WT2),
            (sbox(X_E - 0.003, 0.0, X_E + WALL + 0.05, D), X_E + WALL, -1, 'x', WT2),
        ]
        # the east wall owns the corners' inside; the long walls their outside
        zones[0] = (zones[0][0].difference(sbox(X_E, 0, X_E + 1, D)),) + zones[0][1:]
        zones[1] = (zones[1][0].difference(sbox(X_E, 0, X_E + 1, D)),) + zones[1][1:]
        for zb, face, sg, ax, layers in zones:
            zf = foot.intersection(zb)
            if zf.is_empty:
                continue
            for name, d0, d1 in layers:
                a, b = sorted((face + sg * d0, face + sg * d1))
                strip = sbox(-60, a, 60, b) if ax == 'y' else sbox(a, -60, b, 60)
                g = zf.intersection(strip)
                if g.is_empty:
                    continue
                self.bands.setdefault(name, []).append(g)
                if name == 'ci':
                    for q in getattr(g, 'geoms', [g]):
                        if q.geom_type == 'Polygon':
                            self.rigid += rigid(q, b - a, ax == 'y')
                if name == 'stud':
                    self._studs(g, a, b, ax, layers is WT1)

    def _studs(self, g, a, b, ax, long):
        for p in getattr(g, 'geoms', [g]):
            if p.geom_type != 'Polygon' or p.area < 1e-5:
                continue
            x0, y0, x1, y1 = p.bounds
            s0, s1 = (x0, x1) if ax == 'y' else (y0, y1)
            cols = [f for f in FRAMES if s0 - 0.01 < f < s1 + 0.01] if long and ax == 'y' else []
            for f in cols:   # the W10 column, an I in plan: flanges parallel to the wall
                yo, yi = (0.0, CD) if a < D / 2 else (D, D - CD)
                sgn = 1 if yi > yo else -1
                fl = [sbox(f - FB / 2, min(yo, yo + sgn * TF), f + FB / 2, max(yo, yo + sgn * TF)),
                      sbox(f - FB / 2, min(yi, yi - sgn * TF), f + FB / 2, max(yi, yi - sgn * TF)),
                      sbox(f - TWEB / 2, min(yo, yi), f + TWEB / 2, max(yo, yi))]
                self.cols.append(unary_union(fl))
            # the bays between columns and openings, studs at 16" o.c. from the left of each
            cuts = sorted([(f - FB / 2, f + FB / 2) for f in cols])
            segs, cur = [], s0
            for c0, c1 in cuts:
                if c0 > cur + 0.01:
                    segs.append((cur, c0, 'end' if cur == s0 else 'col', 'col'))
                cur = max(cur, c1)
            if s1 > cur + 0.01:
                segs.append((cur, s1, 'end' if cur == s0 else 'col', 'end'))
            for q0, q1, k0, k1 in segs:
                cs = [q0 + STUD / 2] + ([q0 + 1.5 * STUD] if k0 == 'end' else [])
                c = q0 + STUD / 2 + OC
                while c < q1 - STUD * 1.5 - 0.06:
                    cs.append(c)
                    c += OC
                cs += ([q1 - 1.5 * STUD] if k1 == 'end' else []) + [q1 - STUD / 2]
                cs = sorted(set(round(x, 5) for x in cs))
                edges = []
                for c in cs:
                    r = sbox(c - STUD / 2, a, c + STUD / 2, b) if ax == 'y' else sbox(a, c - STUD / 2, b, c + STUD / 2)
                    r = r.intersection(p)
                    if not r.is_empty:
                        self.studs.append(r)
                    edges.append((c - STUD / 2, c + STUD / 2))
                for (e0, e1), (f0, f1) in zip(edges, edges[1:]):
                    if f0 - e1 > 0.03:
                        self.batts += batt(e1, f0, a, b, ax == 'y')

    def draw(self, v, detail):
        o = v.o
        for name, cls in (('ply', 'ply'), ('ci', 'ci'), ('board', 'board'), ('brick', 'brick')):
            draw_polys(v, self.bands.get(name, []), cls)
        draw_paths(v, self.rigid, 'rig', eps=0.05)
        draw_paths(v, self.batts, 'batt', eps=0.08 if detail else 0.15)
        draw_polys(v, self.studs, 'stud')
        if detail or v.s > 200:
            xs = []
            for r in self.studs:
                x0, y0, x1, y1 = r.bounds
                xs.append(np.array([[x0, y0], [x1, y1]]))
                xs.append(np.array([[x0, y1], [x1, y0]]))
            draw_paths(v, xs, 'studx', eps=0.05)
        lines = []
        for g in sum(self.bands.values(), []):
            for p in getattr(g, 'geoms', [g]):
                if p.geom_type == 'Polygon':
                    lines.append(np.array(p.exterior.coords))
        draw_paths(v, lines, 'lay', eps=0.05)
        draw_polys(v, self.cols, 'steel')
        draw_polys(v, [self.foot], 'cutf')


# ---- the plan -----------------------------------------------------------------------------------
def paving(v, rect, edges, along, pre):
    x0, x1, y0, y1 = rect
    pat = 'hby' if along == 'y' else 'hbx'
    inner = [x0 + (HB[1] if 'w' in edges else 0), x1 - (HB[1] if 'e' in edges else 0),
             y0 + (HB[1] if 's' in edges else 0), y1 - (HB[1] if 'n' in edges else 0)]
    v.rect(inner[0], inner[2], inner[1], inner[3], pat)
    for e in edges:   # the soldier course, one brick long, bricks square to the edge
        if e in 'sn':
            yy = (y0, y0 + HB[1]) if e == 's' else (y1 - HB[1], y1)
            v.rect(x0, yy[0], x1, yy[1], 'solv')
        else:
            xx = (x0, x0 + HB[1]) if e == 'w' else (x1 - HB[1], x1)
            v.rect(xx[0], y0, xx[1], y1, 'solh')
    v.rect(x0, y0, x1, y1, 'pv')
    v.rect(inner[0], inner[2], inner[1], inner[3], 'pvi')


def overhead(v):
    """Above the cut: ridge, skylights, frame rafters, high windows, uppers, pendants, rams, open leaves."""
    v.line(XF, YR, X_E + WALL, YR, 'ovr')
    for xa, xb in SKY_X:
        v.rect(xa, SKY_Y[0], xb, SKY_Y[1], 'ov')
        v.rect(xa + 0.05, SKY_Y[0] + 0.05, xb - 0.05, SKY_Y[1] - 0.05, 'ovf')
    for x in FRAMES[1:-1]:
        for dx in (-FB / 2, FB / 2):
            v.line(x + dx, CD, x + dx, D - CD, 'ovf')
    for xa, xb in WIN_X:
        v.line(xa, D + WALL / 2, xb, D + WALL / 2, 'ovf')
    for x0, x1 in UPPERS:
        v.rect(x0, YU, x1, DB, 'ov')
    v.rect(X_E - 0.35, 5.48 + 0.75, X_E, 8.84, 'ov')   # the east wall's open cubes over the detailing run
    for x in PENDANTS:
        v.circle(x, 8.043, 0.075, 'ovf')
    for x in FRAMES[1:-1]:
        for ya, yb in LINEAR:
            v.rect(x - 0.03, ya, x + 0.03, yb, 'ovf')
    reach = DOOR_H * math.sin(math.radians(95)) + 0.15
    for xc in DOORS:
        L, R = xc - DOOR_W / 2 + GAP, xc + DOOR_W / 2 - GAP
        v.rect(L, -0.15 - reach, R, -0.2, 'ovf')
        for k in (1, 2, 3):
            xm = L + k * (R - L) / 4
            v.line(xm, -0.2, xm, -0.15 - reach, 'ovf')
        for sgn in (-1, 1):   # the hydraulic rams, in the gap between leaf and jamb, pivoted high on the jamb
            xs = xc + sgn * (DOOR_W / 2 - 0.07)
            jf = xc + sgn * (DOOR_W / 2 - 0.02)
            v.circle(xs, -0.07, 0.035, 'ram')
            v.rect(min(jf, xs + sgn * 0.045), -0.12, max(jf, xs + sgn * 0.045), -0.02, 'ram')


def plan_masks(o, v, M, name):
    """SVG masks: floor patterns out from under every solid; plan linework out from under plant canopies
    and cars, which are drawn whole from above."""
    cut, top = M.ids('plan_cut'), M.ids('plan_top')
    meta = M.meta['plan_cut']
    k3 = np.ones((3, 3), np.uint8)
    solid = cv2.dilate(((cut > 0) | (top > 0)).astype(np.uint8), k3) > 0
    canopy_ids = M.idset(lambda n, g: g in ('plants', 'cars'))
    canopy = cv2.dilate(np.isin(top, canopy_ids).astype(np.uint8), k3) > 0
    for mid, mask in (('floor', solid), ('canopy', canopy)):
        d = ring_d(v, rings(mask, meta, eps=0.9, min_area=8))
        o(f'<mask id="{o.id(mid + name)}" maskUnits="userSpaceOnUse" x="{num(v.ox)}" y="{num(v.oy)}" width="{num(v.w)}" height="{num(v.h)}">'
          f'<rect x="{num(v.ox)}" y="{num(v.oy)}" width="{num(v.w)}" height="{num(v.h)}" fill="#fff"/>'
          f'<path d="{d}" fill="#000" fill-rule="evenodd"/></mask>')
    return solid


def outlines(M, render, pred, eps=0.7, smooth=2, min_area=30):
    """Closed, smoothed outlines of each piece picked by pred in an ID render (what of it is visible)."""
    ids = M.ids(render)
    meta = M.meta[render]
    want = M.idset(pred)
    sel = np.isin(ids, want)
    if not sel.any():
        return []
    ys, xs = np.nonzero(sel)
    y0, y1, x0, x1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
    sub = ids[y0:y1, x0:x1]
    m2 = dict(meta)
    bx = meta['box']
    m2['box'] = (bx[0] + x0 * meta['mpp'], bx[1], bx[2], bx[3] - y0 * meta['mpp'])
    out = []
    for k in np.unique(sub[np.isin(sub, want)]):
        for r in rings(sub == k, m2, eps=eps, min_area=min_area):
            out.append(np.vstack([chaikin(r, smooth)] * 1))
    return [np.vstack([r, r[:1]]) for r in out]


def over_solids(strokes, mask, meta, keep=0.4, step=0.02):
    """Drop traced lines that mostly run where nothing below the cut was rendered: Line Art leaks a few
    things above the cut (roof ribs, frame rafters) into the plan's below pass."""
    x0, _, _, y1 = meta['box']
    mpp = meta['mpp']
    H, Wd = mask.shape
    out = []
    for P in strokes:
        seg = np.diff(P, axis=0)
        L = np.hypot(seg[:, 0], seg[:, 1])
        if np.ptp(P[:, 0]) < 0.02 and np.ptp(P[:, 1]) > 6 and min(abs(P[0, 0] - f) for f in FRAMES) < 0.15:
            continue                     # a frame rafter overhead, seen through the cut
        if L.sum() < 0.3:
            out.append(P)
            continue
        pts = [P[:1]]
        for a, d, l in zip(P[:-1], seg, L):
            n = max(1, int(l / step))
            pts.append(a + d * (np.arange(1, n + 1) / n)[:, None])
        Q = np.vstack(pts)
        c = np.clip(((Q[:, 0] - x0) / mpp).astype(int), 0, Wd - 1)
        r = np.clip(((y1 - Q[:, 1]) / mpp).astype(int), 0, H - 1)
        if mask[r, c].mean() >= (0.85 if L.sum() > 2.5 else keep):   # long phantom lines cross a few solids
            out.append(P)
    return out


def plan_drawing(v, M, W):
    o = v.o
    o(f'<g clip-path="url(#{o.id("cplan")})">')
    o(f'<g mask="url(#{o.id("floorplan")})">')
    paving(v, APRON, 'wesn', 'y', o.pre)
    paving(v, PATIO_R, 'wsn', 'x', o.pre)
    v.rect(X_W - WALL, -WALL, X_E + WALL, D + WALL, 'terr')
    o('</g>')
    draw_paths(v, M.strokes('land'), 'pl', eps=0.3, min_len=0.8)
    o(f'<g mask="url(#{o.id("canopyplan")})">')
    near = cv2.dilate((M.ids('plan_cut') > 0).astype(np.uint8), np.ones((7, 7), np.uint8)) > 0
    draw_paths(v, over_solids(M.strokes('below'), near, M.meta['plan_cut']), 'bl', eps=0.15)
    soft = outlines(M, 'plan_cut', lambda n, g: g == 'soft')
    draw_paths(v, soft, 'soft', eps=0.12, closed=True)
    o('</g>')
    draw_paths(v, M.strokes('cars'), 'car', eps=0.15, min_len=0.3)
    top, meta = M.ids('plan_top'), M.meta['plan_top']
    csil = [chaikin(r, 1) for r in rings(np.isin(top, M.idset(lambda n, g: g == 'cars')), meta, eps=0.8, min_area=400, external=True)]
    draw_paths(v, [np.vstack([r, r[:1]]) for r in csil], 'carsil', eps=0.15)
    draw_paths(v, M.strokes('plants'), 'plc', eps=0.15, min_len=0.25)
    psil = [chaikin(r, 2) for r in rings(np.isin(top, M.idset(lambda n, g: g == 'plants')), meta, eps=1.0, min_area=200, external=True)]
    draw_paths(v, [np.vstack([r, r[:1]]) for r in psil], 'plsil', eps=0.2)
    draw_paths(v, M.strokes('over_lift'), 'ov', eps=0.3)
    draw_paths(v, M.strokes('over_car'), 'ovc', eps=0.4, min_len=4)
    overhead(v)
    draw_paths(v, M.strokes('cw'), 'cw', eps=0.12)
    draw_paths(v, M.strokes('glass'), 'gl', eps=0.12)
    draw_paths(v, M.strokes('rib'), 'rib', eps=0.08)
    W.draw(v, False)
    draw_polys(v, M.polys['steel'], 'steel')
    draw_paths(v, M.strokes('steel'), 'stl', eps=0.08)
    o('</g>')


# ---- annotation ----------------------------------------------------------------------------------
class Placer:
    """Puts keynote tags near their targets on short straight leaders, clear of each other, of the
    other annotation and, where it can, of busy drawing."""
    DIRS = [(0, 'e'), (-45, 'ne'), (-90, 'n'), (-135, 'nw'), (180, 'w'), (135, 'sw'), (90, 's'), (45, 'se')]

    def __init__(self, occ=None):
        self.boxes, self.segs, self.occ = [], [], occ

    def block(self, x0, y0, x1, y1):
        self.boxes.append((min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1)))

    def text(self, x, y, s, size, anchor='middle'):
        w = tw(s, size)
        x0 = x - w / 2 if anchor == 'middle' else x - w if anchor == 'end' else x
        self.block(x0 - 2, y - size, x0 + w + 2, y + 3)

    @staticmethod
    def _cross(p, q, r, s):
        def ccw(a, b, c):
            return (c[1] - a[1]) * (b[0] - a[0]) - (b[1] - a[1]) * (c[0] - a[0])
        return (ccw(p, q, r) * ccw(p, q, s) < 0) and (ccw(r, s, p) * ccw(r, s, q) < 0)

    def place(self, tx, ty, prefer=None, lengths=(30, 42, 56, 72, 92, 118, 150), r=11):
        best = None
        order = self.DIRS if not prefer else sorted(self.DIRS, key=lambda d: (d[1] not in prefer, prefer.index(d[1]) if d[1] in prefer else 0))
        for li, L in enumerate(lengths):
            for di, (ang, name) in enumerate(order):
                cx, cy = tx + L * math.cos(math.radians(ang)), ty + L * math.sin(math.radians(ang))
                cost = li * 4 + (di * 2.5 if prefer else 0)
                hb = (cx - r - 3, cy - r - 3, cx + r + 3, cy + r + 3)
                for b in self.boxes:
                    if hb[0] < b[2] and hb[2] > b[0] and hb[1] < b[3] and hb[3] > b[1]:
                        cost += 400
                e = (tx + (cx - tx) * 0.08, ty + (cy - ty) * 0.08)
                for s in self.segs:
                    if self._cross(e, (cx, cy), s[0], s[1]):
                        cost += 150
                for b in self.boxes:   # leader through a label
                    if self._cross(e, (cx, cy), (b[0], b[1]), (b[2], b[3])) or self._cross(e, (cx, cy), (b[0], b[3]), (b[2], b[1])):
                        cost += 60
                if self.occ:
                    cost += 40 * self.occ(cx, cy, r)
                if best is None or cost < best[0]:
                    best = (cost, cx, cy)
        _, cx, cy = best
        self.block(cx - r, cy - r, cx + r, cy + r)
        self.segs.append(((tx, ty), (cx, cy)))
        return cx, cy


def keynote(o, x, y, n, target=None):
    if target:
        tx, ty = target
        ang = math.atan2(ty - y, tx - x)
        o.line(x + 9.5 * math.cos(ang), y + 9.5 * math.sin(ang), tx, ty, 'ld')
        o.circle(tx, ty, 1.5, 'dot')
    pts = ' '.join(f'{num(x + 9.5 * math.cos(math.radians(30 + 60 * i)))},{num(y + 9.5 * math.sin(math.radians(30 + 60 * i)))}' for i in range(6))
    o(f'<polygon class="hex" points="{pts}"/>')
    o.text(x, y + 3.1, str(n), 8.5, 'middle', 'tn', weight=700)


def place_keynotes(o, v, P, items):
    """items: (n, (model x, y), preferred directions or None)."""
    for n, (mx, my), pref in items:
        tx, ty = v.X(mx), v.Y(my)
        cx, cy = P.place(tx, ty, pref)
        keynote(o, cx, cy, n, (tx, ty))


def dims(v, pts, at, frm, horizontal=True, size=8.5, labels=None, stagger=True):
    o = v.o
    S = [v.X(p) if horizontal else v.Y(p) for p in pts]
    L = v.Y(at) if horizontal else v.X(at)
    F = frm if isinstance(frm, (list, tuple)) else [frm] * len(pts)
    for s, f in zip(S, F):
        fs = v.Y(f) if horizontal else v.X(f)
        a, b = fs + (3 if L > fs else -3), L + (4 if L > fs else -4)
        if abs(L - fs) > 4:
            o.line(s, a, s, b, 'dm') if horizontal else o.line(a, s, b, s, 'dm')
    lo, hi = min(S) - 5, max(S) + 5
    o.line(lo, L, hi, L, 'dm') if horizontal else o.line(L, lo, L, hi, 'dm')
    for s in S:
        o.line(s - 3.5, L + 3.5, s + 3.5, L - 3.5, 'tk') if horizontal else o.line(L - 3.5, s + 3.5, L + 3.5, s - 3.5, 'tk')
    raised = False
    order = sorted(range(len(S)), key=lambda i: S[i])
    for n in range(len(order) - 1):
        i, j = order[n], order[n + 1]
        lab = labels[n] if labels else fi(abs(pts[j] - pts[i]))
        if lab is None:
            continue
        a, b = S[i], S[j]
        w = tw(lab, size)
        mid = (a + b) / 2
        off = -3
        if w > b - a - 4:
            if n == 0 and len(S) > 2 or len(S) == 2 and not stagger:
                mid = a - w / 2 - 4
            elif n == len(S) - 2 and len(S) > 2:
                mid = b + w / 2 + 4
            else:
                raised = not raised
                off = -3 - (size + 1) if raised else -3
        else:
            raised = False
        if horizontal:
            o.text(mid, L + off, lab, size, 'middle', 'td')
        else:
            o.text(L + off, mid, lab, size, 'middle', 'td', -90)


def tag(o, x, y, s, rx=8, w=30):
    o.rect(x - w / 2, y - 8, w, 16, 'hex', rx)
    o.text(x, y + 3.2, s, 8.5, 'middle', 'tn', weight=700)


def wall_tag(o, x, y, s):
    o(f'<path class="hex" d="M{num(x - 20)} {num(y)}L{num(x - 13)} {num(y - 8)}H{num(x + 13)}L{num(x + 20)} {num(y)}L{num(x + 13)} {num(y + 8)}H{num(x - 13)}Z"/>')
    o.text(x, y + 3.2, s, 8, 'middle', 'tn', weight=700)


def win_tag(o, x, y, s):
    pts = f'{num(x)},{num(y - 10)} {num(x + 13)},{num(y)} {num(x)},{num(y + 10)} {num(x - 13)},{num(y)}'
    o(f'<polygon class="hex" points="{pts}"/>')
    o.text(x, y + 3.2, s, 8, 'middle', 'tn', weight=700)


def spot(o, x, y, s, size=8.5, side=1):
    o.circle(x, y, 5, 'mw')
    o(f'<path class="arrow" d="M{num(x)} {num(y - 5)}A5 5 0 0 1 {num(x + 5)} {num(y)}L{num(x)} {num(y)}Z"/>')
    o(f'<path class="arrow" d="M{num(x)} {num(y + 5)}A5 5 0 0 1 {num(x - 5)} {num(y)}L{num(x)} {num(y)}Z"/>')
    o.text(x + side * 9, y + 3, s, size, 'start' if side > 0 else 'end', 't')


def bubble(o, x, y, s, r=13):
    o.circle(x, y, r, 'mw')
    o.text(x, y + 4.3, s, 12, 'middle', 'tn', weight=600)


def grids(v, top, bottom, left, right, ext_x, ext_y, r=13):
    for x, lab in GRIDS:
        if v.x0 < x < v.x1:
            ya, yb = ext_y
            v.line(x, ya, x, yb, 'cl')
            if top:
                bubble(v.o, v.X(x), v.Y(ya) - r, lab, r)
            if bottom:
                bubble(v.o, v.X(x), v.Y(yb) + r, lab, r)
    for y, lab in GRID_Y:
        if v.y1 < y < v.y0:
            xa, xb = ext_x
            v.line(xa, y, xb, y, 'cl')
            if left:
                bubble(v.o, v.X(xa) - r, v.Y(y), lab, r)
            if right:
                bubble(v.o, v.X(xb) + r, v.Y(y), lab, r)


def title(o, x, y, n, name, scale, width, sheet):
    o.circle(x + 22, y, 22, 'm')
    o.line(x, y, x + 44, y, 'm')
    o.text(x + 22, y - 6, str(n), 15, 'middle', 'tn', weight=700)
    o.text(x + 22, y + 15, sheet, 8.5, 'middle', 'tn')
    o.text(x + 56, y - 4, name, 20, 'start', 'tn', weight=700)
    o.line(x + 52, y + 4, x + width, y + 4, 'k')
    o.text(x + 56, y + 18, scale, 10, 'start', 'tn')


def elev_marker(o, x, y, n, ang):
    """Exterior elevation indicator: a circle with the drawing number and sheet, its arrow toward the wall."""
    a = math.radians(ang)
    tip = (x + 26 * math.cos(a), y + 26 * math.sin(a))
    b1 = (x + 14 * math.cos(a + 1.1), y + 14 * math.sin(a + 1.1))
    b2 = (x + 14 * math.cos(a - 1.1), y + 14 * math.sin(a - 1.1))
    o(f'<path class="arrow" d="M{num(tip[0])} {num(tip[1])}L{num(b1[0])} {num(b1[1])}L{num(b2[0])} {num(b2[1])}Z"/>')
    o.circle(x, y, 15, 'mw')
    o.line(x - 15, y, x + 15, y, 'l')
    o.text(x, y - 3.5, str(n), 10, 'middle', 'tn', weight=700)
    o.text(x, y + 10, 'A-201', 6.5, 'middle', 'tn')


def north(o, x, y):
    o.circle(x, y, 34, 'l')
    o.circle(x, y, 30, 'f')
    o(f'<path class="arrow" d="M{num(x)} {num(y - 40)}L{num(x + 11)} {num(y + 22)}L{num(x)} {num(y + 12)}Z"/>')
    o(f'<path class="mw" d="M{num(x)} {num(y - 40)}L{num(x - 11)} {num(y + 22)}L{num(x)} {num(y + 12)}Z"/>')
    o.text(x, y - 46, 'N', 14, 'middle', 'tn', weight=700)


def scale_bar(o, x, y, s):
    ft = FT * s
    for i in range(4):
        o.rect(x + i * ft, y, ft, 5, 'arrow' if i % 2 == 0 else 'mw')
    o.rect(x + 4 * ft, y, 4 * ft, 5, 'mw')
    o.rect(x + 8 * ft, y, 8 * ft, 5, 'arrow')
    for i, lab in ((0, '0'), (4, "4'"), (8, "8'"), (16, "16'")):
        o.text(x + i * ft, y + 16, lab, 8, 'middle', 'tn')
    o.text(x + 16 * ft + 8, y + 5, 'FEET', 8, 'start', 'tn')


def break_line(v, x0, x1, y):
    xm = (x0 + x1) / 2
    z = 0.25
    v.poly([(x0, y), (xm - z, y), (xm - z / 2, y + 0.35), (xm + z / 2, y - 0.35), (xm + z, y), (x1, y)], 'brk', close=False)


def room(v, P, x, y, name, sub=None, size=13):
    v.text(x, y, name, size, 'middle', 't', weight=700)
    P.text(v.X(x), v.Y(y), name, size)
    if sub:
        v.text(x, y, sub, size * 0.62, 'middle', 't', dy=size * 0.95)
        P.text(v.X(x), v.Y(y) + size * 0.95, sub, size * 0.62)


def table(o, x, y, cols, rows, size=8.6, bold_last=False):
    lh = size + 3.4
    o.rect(x, y - 13, sum(w for _, w in cols), 18, 'grey')
    cx = x
    for name, w in cols:
        o.text(cx + 5, y, name, size, 'start', 'tn', weight=700)
        cx += w
    top = y - 13
    y += 5
    o.line(x, y, x + sum(w for _, w in cols), y, 'm')
    for ri, r in enumerate(rows):
        cells = [wrap(s, size, w - 10) for s, (_, w) in zip(r, cols)]
        n = max(len(c) for c in cells)
        cx = x
        for c, (_, w) in zip(cells, cols):
            for j, ln in enumerate(c):
                o.text(cx + 5, y + 12 + j * lh, ln, size, 'start', 'tn', weight=700 if bold_last and ri == len(rows) - 1 else None)
            cx += w
        y += n * lh + 8
        o.line(x, y, x + sum(w for _, w in cols), y, 'f')
    cx = x
    for _, w in cols[:-1]:
        cx += w
        o.line(cx, top, cx, y, 'f')
    o.rect(x, top, sum(w for _, w in cols), y - top, 'l')
    return y + 4


# ---- sheets -------------------------------------------------------------------------------------
SW, SH = 4800, 3600
GAPX = 200                              # between the two sheets in the viewer
S1 = 0.25 * 100 / FT                    # 1/4" = 1'-0"
S38 = 0.375 * 100 / FT                  # 3/8" = 1'-0"
S12 = 3.0 * 100 / FT                    # 3" = 1'-0"


def herringbone(along):
    W, L = HB
    r = 1 / math.sqrt(2)
    quads = []
    for i in range(-4, 6):
        for j in range(-3, 4):
            tx, ty = i * W - j * L, i * W + j * L
            for (x0, x1, y0, y1) in ((tx, tx + L, ty, ty + W), (tx + L, tx + L + W, ty + W - L, ty + W)):
                q = [((x - y) * r, (x + y) * r) for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))]
                quads.append([(b, a) for a, b in q] if along == 'x' else q)
    a, b = W * math.sqrt(2), L * math.sqrt(2)
    return (a, b, quads) if along == 'y' else (b, a, quads)


STYLE = '''<style>
.t,.td,.tn{font-family:'Archivo Narrow','Arial Narrow','Roboto Condensed',Arial,sans-serif;fill:#000}
.t,.td{paint-order:stroke;stroke:#fff;stroke-width:2.6px;stroke-linejoin:round}
.cutf{fill:none;stroke:#000;stroke-width:2.2;stroke-linejoin:round}
.lay{fill:none;stroke:#000;stroke-width:.3}
.ply{fill:#dcdcdc;stroke:none}
.ci{fill:#fff;stroke:none}
.rig{fill:none;stroke:#000;stroke-width:.22}
.board{fill:#efefef;stroke:none}
.brick{fill:url(#PREbrickh);stroke:none}
.stud{fill:#fff;stroke:#000;stroke-width:.45}
.studx{fill:none;stroke:#000;stroke-width:.25}
.batt{fill:none;stroke:#000;stroke-width:.3;stroke-linejoin:round;stroke-linecap:round}
.steel{fill:#000;stroke:none}
.stl{fill:none;stroke:#000;stroke-width:.8}
.cw{fill:none;stroke:#000;stroke-width:1.1;stroke-linejoin:round;stroke-linecap:round}
.gl{fill:none;stroke:#000;stroke-width:.7}
.rib{fill:none;stroke:#000;stroke-width:.35}
.bl{fill:none;stroke:#222;stroke-width:.42;stroke-linejoin:round;stroke-linecap:round}
.soft{fill:#fff;stroke:#111;stroke-width:.55;stroke-linejoin:round}
.car{fill:none;stroke:#333;stroke-width:.32;stroke-linejoin:round;stroke-linecap:round}
.carsil{fill:none;stroke:#000;stroke-width:.65;stroke-linejoin:round}
.plc{fill:none;stroke:#4d4d4d;stroke-width:.26;stroke-linejoin:round;stroke-linecap:round}
.plsil{fill:none;stroke:#222;stroke-width:.5;stroke-linejoin:round}
.pl{fill:none;stroke:#7a7a7a;stroke-width:.26;stroke-linejoin:round;stroke-linecap:round}
.ov{fill:none;stroke:#000;stroke-width:.6;stroke-dasharray:7 3}
.ovc{fill:none;stroke:#000;stroke-width:.45;stroke-dasharray:4 2.5}
.ovf{fill:none;stroke:#000;stroke-width:.35;stroke-dasharray:5 3}
.ram{fill:none;stroke:#000;stroke-width:.4;stroke-dasharray:2.5 1.5}
.ovr{fill:none;stroke:#000;stroke-width:.6;stroke-dasharray:24 4 4 4 4 4}
.ex{fill:none;stroke:#000;stroke-width:.5;stroke-linejoin:round;stroke-linecap:round}
.thru{fill:none;stroke:#8c8c8c;stroke-width:.3;stroke-linejoin:round;stroke-linecap:round}
.sil{fill:none;stroke:#000;stroke-width:1.8;stroke-linejoin:round}
.gtone{fill:#eef0f1;stroke:none}
.gnd{fill:none;stroke:#000;stroke-width:2.6}
.earth{fill:url(#PREearth);stroke:none}
.lvl{fill:none;stroke:#000;stroke-width:.45;stroke-dasharray:18 4 3 4}
.arrow,.dot{fill:#000;stroke:#000;stroke-width:.5}
.m,.k{fill:none;stroke:#000;stroke-width:1.1}
.k{stroke-width:1.6}
.mw{fill:#fff;stroke:#000;stroke-width:1.1}
.l,.ld{fill:none;stroke:#000;stroke-width:.6}
.ld{stroke-width:.5}
.f{fill:none;stroke:#000;stroke-width:.35}
.cl{fill:none;stroke:#000;stroke-width:.4;stroke-dasharray:22 4 4 4}
.dm{fill:none;stroke:#000;stroke-width:.4}
.tk{fill:none;stroke:#000;stroke-width:1.5}
.hex{fill:#fff;stroke:#000;stroke-width:.8}
.brk{fill:none;stroke:#000;stroke-width:.8}
.wipe{fill:#fff;stroke:none}
.frame{fill:none;stroke:#000;stroke-width:3}
.rule{fill:none;stroke:#000;stroke-width:.6}
.grey{fill:#f2f2f2;stroke:none}
.terr{fill:url(#PREterr);stroke:none}
.pv{fill:none;stroke:#555;stroke-width:.45}
.pvi{fill:none;stroke:#777;stroke-width:.3}
</style>'''

PATTERNS = '''<pattern id="PREbrickh" patternUnits="userSpaceOnUse" width="2.2" height="2.2" patternTransform="rotate(45)"><rect width="2.2" height="2.2" fill="#fff"/><path d="M0 0V2.2" stroke="#000" stroke-width=".25"/></pattern>
<pattern id="PREci" patternUnits="userSpaceOnUse" width="4" height="4"><rect width="4" height="4" fill="#fff"/><path d="M0 0L4 4M4 0L0 4" stroke="#8a8a8a" stroke-width=".22"/></pattern>
<pattern id="PREearth" patternUnits="userSpaceOnUse" width="7" height="7" patternTransform="rotate(45)"><path d="M0 0V7" stroke="#000" stroke-width=".4"/></pattern>
<pattern id="PREterr" patternUnits="userSpaceOnUse" width="40" height="40"><path d="M4 6h.5M15 3h.5M27 9h.5M36 4h.5M9 17h.5M21 15h.5M33 21h.5M3 28h.5M14 32h.5M25 26h.5M36 35h.5M20 38h.5M8 38h.5M30 31h.5" stroke="#9a9a9a" stroke-width=".7" stroke-linecap="round"/><path d="M11 11l1.4-1.6l.9 1.8zM31 15l1.2-1.5l.8 1.6zM18 23l1.3-1.4l.9 1.5zM6 34l1.3-1.3l.7 1.6zM38 26l1-1.5l1 1.4z" fill="#b5b5b5"/></pattern>'''


def defs(o, scales):
    o('<defs>' + STYLE.replace('PRE', o.pre).replace('\n.', f'\n#{o.pre}sheet .').replace('<style>\n.', f'<style>\n#{o.pre}sheet .')
      + PATTERNS.replace('PRE', o.pre))
    for vid, s in scales:   # the paving is drawn at true size, so each scale has its own patterns
        for along in ('x', 'y'):
            w, h, quads = herringbone(along)
            d = ''.join('M' + 'L'.join(f'{x * s:.2f} {y * s:.2f}' for x, y in q) + 'Z' for q in quads)
            o(f'<pattern id="{o.pre}hb{along}{vid}" patternUnits="userSpaceOnUse" width="{w * s:.3f}" height="{h * s:.3f}">'
              f'<path d="{d}" fill="none" stroke="#a8a8a8" stroke-width=".22"/></pattern>')
        o(f'<pattern id="{o.pre}solv{vid}" patternUnits="userSpaceOnUse" width="{HB[0] * s:.3f}" height="40"><path d="M0 0V40" stroke="#a8a8a8" stroke-width=".22"/></pattern>')
        o(f'<pattern id="{o.pre}solh{vid}" patternUnits="userSpaceOnUse" width="40" height="{HB[0] * s:.3f}"><path d="M0 0H40" stroke="#a8a8a8" stroke-width=".22"/></pattern>')
        o(f'<style>#{o.pre}{vid} .hby{{fill:url(#{o.pre}hby{vid});stroke:none}}#{o.pre}{vid} .hbx{{fill:url(#{o.pre}hbx{vid});stroke:none}}'
          f'#{o.pre}{vid} .solv{{fill:url(#{o.pre}solv{vid});stroke:none}}#{o.pre}{vid} .solh{{fill:url(#{o.pre}solh{vid});stroke:none}}</style>')
    o('</defs>')


KN = [
    "STEEL RIGID FRAME ON EACH BAY LINE: W10 COLUMNS (10 1/4\" DEEP, 7 7/8\" FLANGES) STANDING IN THE PLANE OF THE WALL STUDS, CUT; W16 RAFTERS ABOVE (DASHED).",
    "EXTERIOR WALL TYPE WT-1 (LONG WALLS, 1'-10\") OR WT-2 (EAST GABLE AND PORCH WALLS, 11 13/16\"). SEE THE WALL TYPE SCHEDULE.",
    "ONE-PIECE GLASS TILT DOOR IN A 10'-0\" x 10'-0\" OPENING: 9'-2 1/2\" LEAF IN A BLACK STEEL FRAME WITH THREE MULLIONS, HINGED AT THE HEAD. A HYDRAULIC RAM EACH SIDE IN THE 4 3/4\" GAP BETWEEN LEAF AND STEEL JAMB, PIVOTED AT 7'-0\" ON THE JAMB (DASHED). OPEN LEAF DASHED.",
    "WEST GABLE: GLASS FLOOR TO RIDGE IN A BLACK STEEL MULLION GRID OF TEN PANELS, SET BACK 5'-0\" FROM THE GABLE FRAME.",
    "GLASS PIVOT DOOR, 10'-0\" FULL-HEIGHT LEAF IN A SLIM BLACK FRAME, LONG PULLS BOTH FACES.",
    "STEEL GABLE FRAME AT THE PORCH EDGE; THE ROOF, WALLS AND SLATTED CEILING RUN ON PAST THE GLASS TO IT.",
    "HIGH WINDOWS ABOVE THE CABINETS, ONE PER BAY: THREE LITES, 10'-4\" TO 13'-1\" A.F.F.",
    "TALL SLOT WINDOW UNDER THE RIDGE, 2'-0\" WIDE, FLOOR TO 17'-3\".",
    "4'-0\" x 8'-0\" CURB-MOUNTED SKYLIGHT, ONE PER LIFT BAY, LOW ON THE NORTH SLOPE OVER THE WORK ZONE.",
    "FOUR-POST STORAGE LIFT AFTER THE ROTARY PP9P, 9,000 LB, ONE IN EACH OF BAYS 2-5: POSTS CUT; RUNWAYS RAISED TO 7'-0\" (DASHED). TWO SPACES PER LIFT BAY.",
    "FRONT APPROACH RAMPS HANGING FROM THEIR HINGES WITH THE LIFT RAISED.",
    "POWER UNIT ON THE FRONT DRIVER'S POST.",
    "EV CHARGER ON EACH DOOR PIER, ONE PER LIFT BAY.",
    "LINEAR PLANTER ALONG THE GLASS, 55\": CHARCOAL FIBERSTONE TROUGH WITH FENCE POST CACTUS, SNAKE PLANTS AND AGAVE.",
    "SECTIONAL FACING THE GLASS; 55\" MARBLE COFFEE TABLE; TWO LEATHER SWIVEL CHAIRS; 6' x 9' RUG.",
    "OLIVE TREE IN A WHITE BELLY POT, CANOPY TO 9'-1\", SHOWN WHOLE.",
    "LIBRARY: OAK WALL ON A 2'-7\" MODULE, DOORED CABINETS TOP AND BOTTOM, THREE ROWS OF OPEN CUBBIES, A BUILT-IN PICTURE FRAME; SLIDING LADDER ON A RAIL.",
    "KITCHEN: SAGE LOWERS, SALMON UPPERS (DASHED), GREY TERRAZZO COUNTER AND SPLASH; 30\" BLACK UNDERMOUNT SINK; DISHWASHER; BEVERAGE FRIDGE; COFFEE STATION.",
    "FRIDGE COLUMN (30\") AND MICROWAVE COLUMN (24\"), FULL HEIGHT.",
    "TERRAZZO WATERFALL ISLAND ACROSS A 3'-6\" AISLE: SAGE STORAGE ON THE KITCHEN SIDE, 12\" OVERHANG AND FIVE COUNTER STOOLS ON THE LIFT SIDE; ALABASTER PENDANTS ABOVE.",
    "TOOL WALL, BAYS 3-5: ONE BUTCHER-BLOCK WORKTOP END TO END; PEGBOARD AND AN OPEN HUTCH OVER TOOL-CHEST DRAWER BANKS; UPPERS OVER DRAWER BANKS IN BAY 5; FULL-HEIGHT CABINETS AT THE EAST END.",
    "WHEEL AND TIRE RACK: BLACK STEEL, FIVE BAYS, FLOOR TO THE 10'-0\" LINE, 2'-2\" DEEP. FOUR BAYS: THREE SPARE TIRES ON TWIN RAILS, TWO WHEELS ON CANTILEVER ARMS ABOVE, TIRE TOTES ON THE TOP SHELF. FIFTH BAY, AT THE WINDOW: AIR COMPRESSOR, AIR AND WATER HOSE REELS ABOVE.",
    "TWO WALL CHARGERS, GLASS-FACED, ON THE SAGE END CAP AT THE WINDOW JAMB; CABLES COILED ON HOOKS.",
    "DETAILING RUN: SAGE BASE CABINETS (DRAWERS, SINK BASE, DRAWERS), BUTCHER-BLOCK TOP, UNDERMOUNT SINK; OPEN SALMON CUBES ABOVE (DASHED), FOUR BY THREE, TO THE 10'-0\" LINE, STOCKED WITH DETAILING SUPPLIES.",
    "CORNER TALL CABINET, SAGE, HOUSING THE ELECTRICAL PANEL. NO WALL-MOUNTED HEAD: THE ROOM IS CONDITIONED BY A DUCTED UNIT.",
    "PATIO: CLAY BRICK PAVERS 2 1/4\" x 8\" IN A 45° HERRINGBONE WITH A SOLDIER COURSE, THROUGH THE PORCH AND 14'-0\" PAST THE GABLE FRAME.",
    "DRIVEWAY APRON: THE SAME PAVERS, THE HERRINGBONE RUNNING TOWARD THE DOORS, SOLDIER COURSE ALL ROUND.",
    "STEPPING STONES INTO THE SOUTH-WEST GARDEN.",
    "DESERT GARDEN ON ALL SIDES: SPINELESS YUCCA, COLUMN CACTUS, BARREL CACTUS, ALOE, RED FOUNTAIN GRASS, RHAZYA, ROSEMARY AND KANGAROO PAW IN DRIFTS; OLIVE TREES BEYOND.",
    "LINEAR PENDANTS HUNG ON THE FRAME LINES, TWO TO A FRAME (ABOVE).",
    "BLACK STANDING SEAM ROOF AND WALLS, 1 3/8\" RIBS AT 18 3/4\" SET OUT FROM THE BAY LINES SO THE SEAMS LINE UP WITH THE FRAMES AND DOORS; RIDGE CAP AND EAVE TRIM TO MATCH.",
]


def occ_fn(v, mask, meta):
    """Fraction of a disc on the sheet that falls on drawn solids, from a model-space raster."""
    ii = cv2.integral(mask.astype(np.uint8))
    H, W = mask.shape
    u0, _, _, v1 = meta['box']
    m = meta['mpp']

    def f(x, y, r):
        mx, my = v.x0 + (x - v.ox) / v.s, v.y0 - (y - v.oy) / v.s
        R = r / v.s / m
        c, rr = (mx - u0) / m, (v1 - my) / m
        a0, a1 = int(max(0, c - R)), int(min(W, c + R))
        b0, b1 = int(max(0, rr - R)), int(min(H, rr + R))
        if a1 <= a0 or b1 <= b0:
            return 0.0
        s = ii[b1, a1] - ii[b0, a1] - ii[b1, a0] + ii[b0, a0]
        return s / ((a1 - a0) * (b1 - b0))
    return f


def plan_annotation(o, v, P):
    grids(v, True, True, True, True, ext_x=(PATIO_R[0] - 0.5, X_E + WALL + 1.75), ext_y=(D + WALL + 2.35, -3.95))
    for x, _ in GRIDS:
        P.block(v.X(x) - 14, v.Y(D + WALL + 2.35) - 28, v.X(x) + 14, v.Y(D + WALL + 2.35))
    y1, y2, y3 = D + WALL + 0.85, D + WALL + 1.35, D + WALL + 1.85
    dims(v, [g for g, _ in GRIDS], y1, D + WALL + 0.1)
    dims(v, [XF, XG, X_E + WALL], y2, D + WALL + 0.1)
    dims(v, [XF, X_E + WALL], y3, D + WALL + 0.1)
    ys1, ys2 = -WALL - 2.75, -WALL - 3.2
    pts = [X_W]
    for c in DOORS:
        pts += [c - DOOR_W / 2, c + DOOR_W / 2]
    pts.append(X_E)
    dims(v, pts, ys1, -WALL - 2.5)
    dims(v, [X_W] + DOORS + [X_E], ys2, ys1 + 0.1)
    xe1, xe2, xe3 = X_E + WALL + 0.45, X_E + WALL + 0.9, X_E + WALL + 1.35
    dims(v, [0, SLOT[0], SLOT[1], D], xe1, X_E + WALL + 0.1, horizontal=False)
    dims(v, [-WALL, 0, D, D + WALL], xe2, X_E + WALL + 0.1, horizontal=False)
    dims(v, [-WALL, D + WALL], xe3, X_E + WALL + 0.1, horizontal=False)
    xb = BAYS[1]
    yF, yR = CAR_Y - POST_CC / 2, CAR_Y + POST_CC / 2
    dims(v, [xb - PX, xb + PX], yF - 0.55, yF - 0.15)
    dims(v, [yF, yR], xb + PX + 0.45, xb + PX + 0.15, horizontal=False)
    dims(v, [CD, yF], xb - PX - 0.45, xb - PX - 0.15, horizontal=False)
    for x0, y0, x1, y1 in ((xb - PX, yF - 0.75, xb + PX, yF - 0.35), (xb + PX + 0.25, yF, xb + PX + 0.65, yR),
                           (xb - PX - 0.65, CD, xb - PX - 0.25, yF)):
        P.block(v.X(x0), v.Y(y1), v.X(x1), v.Y(y0))

    room(v, P, -15.6, 4.9, 'PATIO', 'CLAY PAVERS, -3/8"')
    room(v, P, -13.18, 3.0, 'PORCH', None, 10)
    room(v, P, -10.1, 2.25, 'BAY 1: LOUNGE', '1 PARKING SPACE')
    room(v, P, -5.7, 8.95, 'KITCHEN', None, 10)
    room(v, P, 1.9, 8.9, 'WORK ZONE', None, 11)
    for i, xc in enumerate(BAYS):
        room(v, P, xc, 0.95, f'BAY {i + 2}', f'LIFT L{i + 1}: 2 SPACES', 11)
    room(v, P, -3.0, -1.9, 'DRIVEWAY APRON', 'CLAY PAVERS, -1 1/8"')
    room(v, P, -16.8, 11.6, 'GARDEN')

    for (x, y, s) in ((-9.0, 0.75, 'T.O. SLAB ' + fi(0, True)), (-17.4, 2.3, 'PATIO ' + fi(-0.01, True)),
                      (-8.4, -2.0, 'APRON ' + fi(-0.03, True))):
        spot(o, v.X(x), v.Y(y), s)
        P.block(v.X(x) - 6, v.Y(y) - 10, v.X(x) + 9 + tw(s, 8.5), v.Y(y) + 6)

    for i, xc in enumerate(DOORS):
        tag(o, v.X(xc), v.Y(-0.85), f'D{i + 1}')
        P.block(v.X(xc) - 16, v.Y(-0.85) - 9, v.X(xc) + 16, v.Y(-0.85) + 9)
    tag(o, v.X(XG - 0.75), v.Y(sum(GDOOR) / 2), 'D6')
    P.block(v.X(XG - 0.75) - 16, v.Y(sum(GDOOR) / 2) - 9, v.X(XG - 0.75) + 16, v.Y(sum(GDOOR) / 2) + 9)
    for xa, xb_ in WIN_X:
        win_tag(o, v.X((xa + xb_) / 2), v.Y(D + WALL + 0.42), 'W1')
        P.block(v.X((xa + xb_) / 2) - 14, v.Y(D + WALL + 0.42) - 11, v.X((xa + xb_) / 2) + 14, v.Y(D + WALL + 0.42) + 11)
    for x, y, s in ((X_E + WALL + 0.25, YR + 0.9, 'W2'), (XG - 0.7, 2.4, 'W3')):
        win_tag(o, v.X(x), v.Y(y), s)
        P.block(v.X(x) - 14, v.Y(y) - 11, v.X(x) + 14, v.Y(y) + 11)
    for x, y, s in ((-1.0, D + WALL + 0.42, 'WT-1'), (-1.0, -WALL - 0.42, 'WT-1'), (X_E + WALL + 0.3, 7.4, 'WT-2'),
                    (X_W - 0.8, -WALL - 0.42, 'WT-2')):
        wall_tag(o, v.X(x), v.Y(y), s)
        P.block(v.X(x) - 21, v.Y(y) - 9, v.X(x) + 21, v.Y(y) + 9)

    elev_marker(o, v.X(-1.9), v.Y(-3.95), 2, -90)
    elev_marker(o, v.X(-1.9), v.Y(D + WALL + 2.35) - 14, 3, 90)
    elev_marker(o, v.X(X_E + WALL + 2.55), v.Y(YR), 4, 180)
    elev_marker(o, v.X(PATIO_R[0] - 1.25), v.Y(YR), 5, 0)
    for x, y in ((v.X(-3.0), v.Y(-5.2) + 26), (v.X(-3.0), v.Y(D + WALL + 3.3)), (v.X(X_E + WALL + 2.55), v.Y(YR)),
                 (v.X(PATIO_R[0] - 1.25), v.Y(YR))):
        P.block(x - 28, y - 28, x + 28, y + 28)

    xb1, xb2, xb3, xb4 = BAYS
    K = [
        (1, (-3.81, D - 0.13), ['n']),
        (3, (xb3 + 0.9, -0.15), ['s', 'se', 'sw']),
        (4, (XG, 1.4), ['w', 'nw', 'sw']),
        (5, (XG, sum(GDOOR) / 2 + 0.25), ['w', 'nw']),
        (6, (XF + 0.05, D + 0.1), ['nw', 'w', 'n']),
        (9, (xb2 + 0.55, SKY_Y[0] + 0.2), ['s', 'se', 'sw']),
        (10, (xb4 + PX, yR), ['ne', 'e', 'se']),
        (11, (xb4 - RUN_C, 1.38), ['s', 'sw', 'se']),
        (12, (xb1 - PX, yF + 0.08), ['sw', 'w', 's']),
        (13, (0.3, 0.33), ['n', 'ne', 'nw']),
        (14, (-12.2, 1.4), ['ne', 'e', 'n']),
        (15, (-9.6, 5.8), ['w', 'sw', 'nw']),
        (16, (-8.9, 7.05), ['n', 'ne', 'e']),
        (17, (-10.3, 9.6), ['s', 'se', 'sw']),
        (18, (-6.9, 9.65), ['s', 'sw', 'se']),
        (19, (-3.43, 9.75), ['s', 'se']),
        (20, (-4.6, 7.9), ['s', 'se', 'sw']),
        (21, (1.9, 9.6), ['s', 'se', 'sw']),
        (22, (X_E - 0.33, 1.68), ['w', 'nw', 'sw']),
        (23, (X_E - 0.62, 5.86), ['w', 'nw', 'sw']),
        (24, (X_E - 0.3, 7.5), ['w', 'nw', 'sw']),
        (25, (X_E - 0.3, 9.17), ['w', 'sw', 'nw']),
        (26, (-17.0, 7.6), ['n', 'e']),
        (27, (4.5, -1.6), ['e', 'se']),
        (28, (-15.95, -2.6), ['ne', 'n', 'e']),
        (29, (-18.3, 12.3), ['e', 'se']),
        (30, (-0.03, 3.0), ['e', 'ne', 'se']),
    ]
    place_keynotes(o, v, P, K)
    o.text(v.X(-1.9), v.Y(-4.95), 'APRON CONTINUES TO 14\'-0" FROM THE DOOR WALL', 8, 'start', 't')


def general_notes_and_keys(o, x0, x1, y0):
    """GENERAL NOTES and LEGEND (column A) and KEYNOTES (column B). Returns the y below."""
    colA, colB, cw = x0, x0 + 780, 740

    def heading(x, y, s, w=cw):
        o.text(x, y, s, 14, 'start', 'tn', weight=700)
        o.line(x, y + 6, x + w, y + 6, 'k')
        return y + 28

    def para(x, y, n, s, w=cw, size=9.5):
        lines = wrap(s, size, w - 30)
        if n is not None:
            o.text(x, y, f'{n}.', size, 'start', 'tn', weight=600)
        for i, ln in enumerate(lines):
            o.text(x + 26, y + i * (size + 3.5), ln, size, 'start', 'tn')
        return y + len(lines) * (size + 3.5) + 6

    y = heading(colA, y0, 'GENERAL NOTES')
    general = [
        'STUDY DRAWINGS FOR DESIGN REVIEW. NOT FOR CONSTRUCTION.',
        'THE PLAN IS CUT AT 4\'-0" ABOVE THE SLAB. WHAT THE CUT PASSES THROUGH IS HEAVY (WALL LAYERS SHOWN, STEEL SOLID); WHAT LIES BELOW IS LIGHT; WHAT IS ABOVE IS DASHED. CARS AND PLANTS ARE SHOWN WHOLE FROM ABOVE.',
        'DIMENSIONS ARE TO THE INSIDE FACE OF THE EXTERIOR WALLS (THE BRICK FACE), TO FRAME AND DOOR CENTRELINES, OR TO THE FACE OF CASEWORK, UNLESS NOTED. DO NOT SCALE THE DRAWINGS.',
        f'BUILDING: {fi(X_E - X_W)} x {fi(D)} INSIDE, FIVE {fi(BAY_W)} BAYS UNDER A 7:12 GABLE WITH ITS RIDGE ALONG THE LENGTH, EAVES AT {fi(EAVE)}, RIDGE AT {fi(RIDGE)}. STEEL RIGID FRAMES ON THE BAY LINES CARRY WOOD JOISTS, A 2x6 DECK AND A SLATTED TIMBER CEILING THAT TURNS DOWN THE WALLS TO A 10\'-0" DATUM.',
        'EXTERIOR WALLS ARE WOOD FRAMED BETWEEN THE STEEL FRAME COLUMNS: 2x10 STUDS AT 16" O.C. IN THE PLANE OF THE W10 COLUMNS, SHEATHED OUTSIDE OVER BOTH. SEE THE WALL TYPE SCHEDULE.',
        'PARKING: NINE SPACES. BAY 1 (THE LOUNGE BAY) HOLDS ONE CAR ON THE FLOOR; BAYS 2-5 EACH HOLD TWO, ONE ON A FOUR-POST STORAGE LIFT AND ONE BELOW.',
        'FLOOR: POLISHED TERRAZZO SLAB, T.O. SLAB ±0\'-0". PATIO AND APRON: CLAY BRICK PAVERS IN A 45° HERRINGBONE WITH A SOLDIER COURSE; PATIO 3/8" AND APRON 1 1/8" BELOW THE SLAB; GRADE 4" BELOW.',
        'ALL FOUR LIFTS ARE SHOWN RAISED TO 7\'-0" WITH THEIR RAMPS HANGING. THE GLASS DOORS ARE SHOWN CLOSED, THEIR OPEN LEAVES DASHED. LIFT DIMENSIONS FOLLOW THE ROTARY PRO PARK 9 PLUS CUT SHEET; VERIFY SLAB, ANCHORAGE AND POWER WITH THE MANUFACTURER.',
        'PAVING PATTERNS ARE DRAWN AT TRUE SIZE. PLANT LOCATIONS ARE INDICATIVE; FINAL PLANTING BY THE LANDSCAPE DESIGNER.',
    ]
    for i, s in enumerate(general):
        y = para(colA, y, i + 1, s)

    y = heading(colA, y + 22, 'LEGEND')
    leg = [
        ('wallsw', 'WOOD FRAMING, CUT (STUDS, CONTINUOUS MEMBERS)'),
        ('battsw', 'BATT INSULATION, MINERAL WOOL'),
        ('rigsw', 'RIGID INSULATION BOARD, MINERAL WOOL'),
        ('steel', 'STEEL, CUT (W10 FRAME COLUMNS, DOOR JAMBS, LIFT POSTS, GLASS FRAMES)'),
        ('cw', 'CASEWORK, GLASS AND EQUIPMENT CUT AT 4\'-0"'),
        ('bl', 'VISIBLE BELOW THE CUT'),
        ('ov', 'ABOVE THE CUT (RAISED LIFTS, SKYLIGHTS, FRAMES, UPPERS, RAMS)'),
        ('ovr', 'RIDGE ABOVE'),
        ('cl', 'GRID LINE'),
        ('terr', 'TERRAZZO FLOOR'),
        ('hb', 'CLAY BRICK PAVERS, 45° HERRINGBONE (TRUE SIZE)'),
    ]
    for cls, s in leg:
        if cls == 'wallsw':
            for k in range(3):
                x_ = colA + 4 + k * 26
                o.rect(x_, y - 10, 14, 14, 'stud')
                o(f'<path class="studx" d="M{x_} {y - 10}l14 14M{x_ + 14} {y - 10}l-14 14"/>')
        elif cls == 'battsw':
            o.rect(colA + 4, y - 10, 70, 14, 'lay')
            o(f'<path class="batt" d="{path_d(View(o, 0, 0, 0, 0, SW, -SH, 1), batt(colA + 4, colA + 74, -(y - 10), -(y + 4), True), eps=0.05)}"/>')
        elif cls == 'rigsw':
            o.rect(colA + 4, y - 10, 70, 14, 'lay')
            o(f'<path class="rig" d="{path_d(View(o, 0, 0, 0, 0, SW, -SH, 1), rigid(sbox(colA + 4, -(y + 4), colA + 74, -(y - 10)), 14, True), eps=0.05)}"/>')
        elif cls in ('steel', 'terr'):
            o.rect(colA + 4, y - 9, 70, 12, cls)
            o.rect(colA + 4, y - 9, 70, 12, 'l')
        elif cls == 'hb':
            o(f'<rect x="{colA + 4}" y="{y - 9}" width="70" height="12" fill="url(#{o.pre}hbyplan)" stroke="#555" stroke-width=".45"/>')
        else:
            o.line(colA + 4, y - 3, colA + 74, y - 3, cls)
        o.text(colA + 90, y, s, 9.5, 'start', 'tn')
        y += 22
    sy = y + 4
    keynote(o, colA + 13, sy, 1)
    o.text(colA + 30, sy + 3.5, 'KEYNOTE', 9.5, 'start', 'tn')
    tag(o, colA + 150, sy, 'D1')
    o.text(colA + 172, sy + 3.5, 'DOOR', 9.5, 'start', 'tn')
    win_tag(o, colA + 240, sy, 'W1')
    o.text(colA + 260, sy + 3.5, 'WINDOW', 9.5, 'start', 'tn')
    wall_tag(o, colA + 345, sy, 'WT-1')
    o.text(colA + 372, sy + 3.5, 'WALL TYPE', 9.5, 'start', 'tn')
    bubble(o, colA + 460, sy, '1', 11)
    o.text(colA + 478, sy + 3.5, 'GRID', 9.5, 'start', 'tn')
    spot(o, colA + 545, sy, 'SPOT ELEVATION', 9.5)
    y = sy + 40
    elev_marker(o, colA + 18, y, 2, -90)
    o.text(colA + 46, y + 3.5, 'EXTERIOR ELEVATION: DRAWING / SHEET', 9.5, 'start', 'tn')
    yA = y + 30

    y = heading(colB, y0, 'KEYNOTES', cw)
    for i, txt in enumerate(KN):
        lines = wrap(txt, 9.2, cw - 34)
        keynote(o, colB + 9, y - 3, i + 1)
        for j, ln in enumerate(lines):
            o.text(colB + 26, y + j * 12.5, ln, 9.2, 'start', 'tn')
        y += len(lines) * 12.5 + 8.5
    return max(yA, y)


def schedules(o, x, y, w):
    """Door and window, parking and lift, vehicle and area schedules across the foot of A-101."""
    def heading(x, y, s, w=w):
        o.text(x, y, s, 14, 'start', 'tn', weight=700)
        o.line(x, y + 6, x + w, y + 6, 'k')
        return y + 28
    half = (w - 60) / 2
    xL, xR = x, x + half + 60
    yy = heading(xL, y, 'DOOR AND WINDOW SCHEDULE', half)
    cols = [('MARK', 40), ('LOCATION', 100), ('OPENING (W x H)', 110), ('TYPE AND OPERATION', half - 250)]
    rows = [[f'D{i + 1}', f'BAY {i + 1}' + (' (LOUNGE)' if i == 0 else ''), '10\'-0" x 10\'-0"',
             'ONE-PIECE GLASS TILT DOOR, 9\'-2 1/2" LEAF, BLACK STEEL FRAME, THREE MULLIONS; HINGED AT THE HEAD ON TWO HYDRAULIC RAMS IN THE JAMB GAPS; OPENS OUT AND UP TO A CANOPY OVER THE APRON'] for i in range(5)]
    rows.append(['D6', 'WEST GABLE', f'{fi(GDOOR[1] - GDOOR[0] - 0.09)} x 10\'-0"', 'GLASS PIVOT DOOR, PORCH TO LOUNGE, SLIM BLACK FRAME, LONG PULLS BOTH FACES'])
    rows.append(['W1', 'NORTH WALL', f'{fi(3.08)} x {fi(WIN_SH[1] - WIN_SH[0])}', 'HIGH WINDOW, ONE PER BAY (5): THREE FIXED LITES, TWO MULLIONS, SILL 10\'-4" A.F.F., OAK LINERS'])
    rows.append(['W2', 'EAST GABLE', f'{fi(0.6)} x {fi(SLOT[2])}', 'TALL FIXED SLOT UNDER THE RIDGE, TWO TRANSOMS'])
    rows.append(['W3', 'WEST GABLE', f'{fi(D)} x TO RIDGE', 'FIXED GLAZING FLOOR TO RIDGE, TEN PANELS IN A BLACK STEEL MULLION GRID WITH TRANSOMS'])
    yL = table(o, xL, yy, cols, rows)
    yL = heading(xL, yL + 24, 'AREAS', half)
    porch = (X_W - XO) * D
    rows = [
        ['GARAGE AND LOUNGE', f"{(D / FT) * ((X_E - X_W) / FT):,.0f} SF INSIDE ({fi(X_E - X_W)} x {fi(D)})"],
        ['COVERED PORCH', f"{porch / FT ** 2:,.0f} SF ({fi(X_W - XO)} x {fi(D)}, UNDER THE ROOF)"],
        ['PATIO, WITH THE PORCH', f"{(PATIO_R[1] - PATIO_R[0]) * (PATIO_R[3] - PATIO_R[2]) / FT ** 2:,.0f} SF"],
        ['DRIVEWAY APRON', f"{(APRON[1] - APRON[0]) * (APRON[3] - APRON[2]) / FT ** 2:,.0f} SF ({fi(APRON[1] - APRON[0])} x {fi(APRON[3] - APRON[2])})"],
    ]
    yL = table(o, xL, yL, [('ITEM', 220), ('AREA', half - 220)], rows)
    yL = heading(xL, yL + 24, 'WALL TYPE SCHEDULE', half)
    rows = [['WT-1', 'LONG WALLS, NORTH AND SOUTH', "1'-10\"", '; '.join(WT_TEXT['WT-1'])],
            ['WT-2', 'EAST GABLE AND PORCH WALLS', '11 13/16"', '; '.join(WT_TEXT['WT-2'])]]
    yL = table(o, xL, yL, [('MARK', 50), ('WHERE', 170), ('OVERALL', 70), ('ASSEMBLY, OUTSIDE TO INSIDE', half - 290)], rows)

    yy = heading(xR, y, 'PARKING AND LIFT SCHEDULE', half)
    cols = [('BAY', 50), ('DOOR', 50), ('LIFT', 330), ('SPACES', 60), ('AS SHOWN', half - 490)]
    rows = [['1', 'D1', 'NONE: THE LOUNGE BAY, ONE CAR ON THE FLOOR', '1', 'LOUNGE FURNITURE IN THE BAY']]
    for i in range(4):
        below = CARS[i][1].replace('PORSCHE ', '')
        rows.append([str(i + 2), f'D{i + 2}', f'L{i + 1}: FOUR-POST STORAGE LIFT AFTER THE ROTARY PP9P, 9,000 LB; POSTS {fi(2 * PX)} C/C ACROSS, {fi(POST_CC)} C/C ALONG; RAISED TO 7\'-0"', '2',
                     ('911 (1964) ON THE LIFT, 911 (CLASSIC) BELOW' if i == 3 else f'{below} BELOW, LIFT EMPTY')])
    rows.append(['', '', 'TOTAL', '9', 'FIVE CARS SHOWN'])
    yR = table(o, xR, yy, cols, rows, bold_last=True)
    yR = heading(xR, yR + 24, 'VEHICLE SCHEDULE (AS SHOWN)', half)
    cols = [('BAY', 40), ('LEVEL', 64), ('VEHICLE', 250), ('LENGTH', 74), ('WIDTH', 74), ('HEIGHT', 74), ('WHEELBASE', half - 576)]
    rows = []
    for cid, name, bay, level in CARS:
        r = REPORT.get(cid)
        if r:
            w_, l_, h_ = r['size_m']
            wh = r['wheels']
            wb = (wh['FL'][1] + wh['FR'][1]) / 2 - (wh['RL'][1] + wh['RR'][1]) / 2
            vals = [fi(l_), fi(w_), fi(h_), fi(wb)]
        else:
            vals = ['-'] * 4
        rows.append([str(bay), level, name] + vals)
    yR = table(o, xR, yR, cols, rows)
    credit = 'CAR DRAWINGS AFTER SKETCHFAB MODELS, CC BY 4.0: GT3 (992) BY SOHYALEBRET; SINGER BY WEECHEEHONG; 930 TURBO BY LIONSHARP; 911 (1964) BY TONIELPRO520; 911 (CLASSIC) BY PAPAX007.'
    for i, ln in enumerate(wrap(credit, 7.5, half)):
        o.text(xR, yR + 10 + i * 10, ln, 7.5, 'start', 'tn')
    return max(yL, yR + 30)


def title_block(o, sheet, lines):
    tb = 4290
    o.line(tb, 30, tb, SH - 30, 'k')
    x = tb + 24
    w = SW - 30 - tb - 48
    yb = 90
    o.text(x, yb, 'STUDY SET', 12, 'start', 'tn', weight=700)
    o.line(x, yb + 12, x + w, yb + 12, 'rule')
    o.text(x, yb + 70, "COLLECTOR'S", 38, 'start', 'tn', weight=700)
    o.text(x, yb + 110, 'GARAGE', 38, 'start', 'tn', weight=700)
    for i, s in enumerate(['A-FRAME GARAGE: FIVE BAYS UNDER A 7:12', 'GABLE, A GLASS WEST END AND PORCH,', 'FOUR STORAGE LIFTS AND A LOUNGE;', 'NINE PARKING SPACES']):
        o.text(x, yb + 140 + i * 14, s, 10, 'start', 'tn')
    yb = 360
    o.line(x, yb, x + w, yb, 'rule')
    fields = [('SHEET TITLE', lines), ('SCALE', ['AS NOTED']), ('DATE', [DATE])]
    yy = yb + 26
    for lab, vals in fields:
        o.text(x, yy, lab, 8, 'start', 'tn')
        for j, s in enumerate(vals):
            o.text(x, yy + 18 + j * 17, s, 13 if lab == 'SHEET TITLE' else 11, 'start', 'tn', weight=600)
        yy += 26 + 17 * len(vals) + 10
        o.line(x, yy - 14, x + w, yy - 14, 'rule')
    o.text(x, yy + 6, 'REVISIONS', 8, 'start', 'tn')
    o.text(x, yy + 24, '0', 10, 'start', 'tn', weight=600)
    o.text(x + 20, yy + 24, DATE, 10, 'start', 'tn')
    o.text(x + 90, yy + 24, 'INITIAL ISSUE', 9, 'start', 'tn')
    for k in range(5):
        o.line(x, yy + 32 + k * 20, x + w, yy + 32 + k * 20, 'f')
    sy = SH - 30 - 560
    o.rect(x, sy, w, 170, 'm')
    o.text(x + w / 2, sy + 70, 'NOT FOR', 22, 'middle', 'tn', weight=700)
    o.text(x + w / 2, sy + 98, 'CONSTRUCTION', 22, 'middle', 'tn', weight=700)
    o.text(x + w / 2, sy + 124, 'STUDY DRAWINGS FOR DESIGN REVIEW', 8.5, 'middle', 'tn')
    o.line(tb, SH - 30 - 330, SW - 30, SH - 30 - 330, 'k')
    o.text(x, SH - 30 - 300, 'SHEET', 9, 'start', 'tn')
    o.text(x + w / 2, SH - 30 - 150, sheet, 84, 'middle', 'tn', weight=700)
    o.text(x + w / 2, SH - 30 - 110, 'ARCH E, 48" x 36"', 9, 'middle', 'tn')
    if sheet == 'A-101':
        north(o, x + w / 2, SH - 30 - 60)


def sheet_a101(M, W):
    o = Out('a1')
    o(f'<g id="a1sheet">')
    v = View(o, 130, 110, -19.6, 13.4, 10.95, -4.4, S38)
    defs(o, [('plan', S38)])
    v.clip(o.id('cplan'))
    solid = plan_masks(o, v, M, 'plan')
    o(f'<rect width="{SW}" height="{SH}" fill="#fff"/>')
    o.rect(30, 30, SW - 60, SH - 60, 'frame')
    o(f'<g id="a1plan">')
    plan_drawing(v, M, W)
    o('</g>')
    break_line(v, APRON[0] - 0.4, APRON[1] + 0.4, -4.1)
    v.rect(APRON[0] - 0.5, -4.4, APRON[1] + 0.5, -4.15, 'wipe')
    P = Placer(occ_fn(v, solid, M.meta['plan_cut']))
    plan_annotation(o, v, P)
    ty = v.oy + v.h + 75
    title(o, 100, ty, 1, 'FLOOR PLAN', 'SCALE: 3/8" = 1\'-0"     CUT AT 4\'-0" ABOVE THE SLAB', 4120, 'A-101')
    scale_bar(o, 3560, ty + 18, S38)
    general_notes_and_keys(o, 100, 1640, ty + 110)
    o.line(1665, ty + 95, 1665, SH - 60, 'rule')
    schedules(o, 1700, ty + 110, 2540)
    title_block(o, 'A-101', ['FLOOR PLAN,', 'NOTES AND', 'SCHEDULES'])
    o('</g>')
    return o


# ---- elevations -----------------------------------------------------------------------------------
ELEV = {   # key: (drawing number, name, u range, the grids it shows (u, label))
    'S': (2, 'SOUTH ELEVATION', (-19.6, 10.95), [(x, s) for x, s in GRIDS]),
    'N': (3, 'NORTH ELEVATION', (-10.95, 19.6), [(-x, s) for x, s in GRIDS]),
    'E': (4, 'EAST ELEVATION', (-1.7, 12.3), [(y, s) for y, s in GRID_Y]),
    'W': (5, 'WEST ELEVATION', (-12.3, 1.7), [(-y, s) for y, s in GRID_Y]),
}
ZTOP, ZBOT = 8.45, -0.55


def elevation(o, M, key, v):
    meta = M.meta[f'{key}_bld']
    ids = M.ids(f'{key}_bld')
    sil = ids > 0
    sil_r = rings(sil, meta, eps=0.6, min_area=40, external=True)
    glass_ids = M.idset(lambda n, g: (n.startswith('Glass|') or (n.startswith('Door ') and 'glass' in n)))
    glass_r = rings(np.isin(ids, glass_ids), meta, eps=0.6, min_area=20)
    k = o.id('e' + key)
    v.clip('c' + k)
    o(f'<mask id="m{k}" maskUnits="userSpaceOnUse" x="{num(v.ox)}" y="{num(v.oy)}" width="{num(v.w)}" height="{num(v.h)}">'
      f'<rect x="{num(v.ox)}" y="{num(v.oy)}" width="{num(v.w)}" height="{num(v.h)}" fill="#fff"/>'
      f'<path d="{ring_d(v, sil_r)}" fill="#000"/></mask>')
    o(f'<g id="{k}" clip-path="url(#c{k})">')
    o(f'<path class="gtone" fill-rule="evenodd" d="{ring_d(v, glass_r)}"/>')
    # garden: only where it is not in front of or behind the building
    H, Wd = sil.shape
    u0, _, _, z1 = meta['box']
    mpp = meta['mpp']
    land = []
    for s in M.strokes(f'{key}_land'):
        c = np.clip(((s[:, 0] - u0) / mpp).astype(int), 0, Wd - 1)
        r = np.clip(((z1 - s[:, 1]) / mpp).astype(int), 0, H - 1)
        if not sil[r, c].all():
            land.append(s)
    o(f'<g mask="url(#m{k})">')
    draw_paths(v, land, 'pl', eps=0.3, min_len=0.8)
    o('</g>')
    draw_paths(v, M.strokes(f'{key}_thru'), 'thru', eps=0.2, min_len=0.5)
    draw_paths(v, M.strokes(f'{key}_ext'), 'ex', eps=0.12)
    o(f'<path class="sil" d="{ring_d(v, sil_r)}"/>')
    v.rect(v.x0, -0.45, v.x1, 0, 'earth')
    v.rect(v.x0, -0.45, v.x1, 0, 'wipe' if False else 'f')
    v.line(v.x0, 0, v.x1, 0, 'gnd')
    o('</g>')
    xs = np.concatenate([r[:, 0] for r in sil_r]) if sil_r else np.array([v.x0, v.x1])
    zs = np.concatenate([r[:, 1] for r in sil_r]) if sil_r else np.array([0, RIDGE])
    return xs.min(), xs.max(), zs.max(), sil


def elevation_annotation(o, M, key, v, ext, P):
    n, name, (u0, u1), grid = ELEV[key]
    bx0, bx1, top, sil = ext
    for u, lab in grid:
        if v.x0 < u < v.x1:
            v.line(u, top + 0.15, u, top + 0.55, 'cl')
            bubble(o, v.X(u), v.Y(top + 0.55) - 13, lab)
            P.block(v.X(u) - 14, v.Y(top + 0.55) - 27, v.X(u) + 14, v.Y(top + 0.55))
    levels = [(0.0, 'T.O. SLAB'), (DOOR_H, 'HEAD OF DOORS'), (EAVE, 'EAVE, T.O. WALL'), (RIDGE, 'RIDGE, U/S DECK'), (top, 'T.O. ROOF')]
    if key in ('E', 'W'):
        levels = [lv for lv in levels if lv[1] != 'HEAD OF DOORS']
    xa = bx1 + 0.35
    for z, lab in levels:
        v.line(xa, z, xa + 1.9, z, 'lvl')
        spot(o, v.X(xa + 1.9), v.Y(z), '', side=1)
        v.text(xa + 2.05, z, lab, 8.5, 'start', 't', dy=-3)
        v.text(xa + 2.05, z, fi(z, True) if z else fi(0, True), 8.5, 'start', 't', dy=9)
        P.block(v.X(xa), v.Y(z) - 12, v.X(xa + 2.05) + 90, v.Y(z) + 12)
    hs = [0.0, DOOR_H, EAVE, top] if key in ('S', 'N') else [0.0, EAVE, RIDGE, top]
    dims(v, hs, bx0 - 0.9, bx0 - 0.15, horizontal=False)
    P.block(v.X(bx0 - 1.2), v.Y(top), v.X(bx0 - 0.1), v.Y(0))
    items = {
        'S': [(31, (-6.5, 5.6), ['n', 'ne']), (3, (DOORS[2] + 0.6, 1.6), ['s', 'sw']), (2, (BAY_LINES[2] + 0.05, 2.0), ['s', 'se']),
              (6, (XF + 0.1, 3.0), ['w', 'nw', 'sw']), (13, (BAY_LINES[3], 1.25), ['s'])],
        'N': [(31, (2.0, 6.0), ['n', 'ne']), (9, (-BAYS[1], 5.7), ['n', 'nw']), (7, (-DOORS[2], (WIN_SH[0] + WIN_SH[1]) / 2), ['n', 'ne']),
              (2, (-BAY_LINES[3] + 0.6, 1.8), ['s', 'se'])],
        'E': [(8, (YR, 3.0), ['e', 'ne', 'se']), (2, (2.3, 2.0), ['s', 'se']), (31, (8.4, 6.1), ['ne', 'e'])],
        'W': [(4, (-2.2, 3.6), ['w', 'nw']), (5, (-sum(GDOOR) / 2, 1.6), ['s', 'sw']), (6, (-0.1, 2.4), ['e', 'ne']),
              (31, (-8.5, 6.4), ['nw', 'n'])],
    }[key]
    place_keynotes(o, v, P, items)


def wall_detail(o, M, W, n, wt, x, y, region, vertical):
    """Plan detail of a wall type at 3" = 1'-0", cut from the plan's own wall drawing, layers called out."""
    x0, y0, x1, y1 = region
    v = View(o, x, y, x0, y0, x1, y1, S12)
    v.clip(o.id(f'cd{n}'))
    o(f'<g clip-path="url(#{o.id(f"cd{n}")})">')
    W.draw(v, True)
    draw_polys(v, M.polys['steel'], 'steel')
    o('</g>')
    o.rect(v.ox, v.oy, v.w, v.h, 'f')
    layers = WT1 if wt == 'WT-1' else WT2
    texts = WT_TEXT[wt]
    size, lh = 10, 13.5
    if not vertical:   # layers run across the sheet: labels in a column to the right
        face = D + WALL
        tgt = [(v.X(x1 - 0.06), v.Y(face - (d0 + d1) / 2)) for _, d0, d1 in [l for l in layers if l[0] != 'ci'][:1]]
        items = []
        li = [l for l in layers if not (l[0] == 'ci' and l[1] > 0.1)]
        for (nm, d0, d1), t in zip(li, texts):
            items.append((t, (v.X(x1 - 0.06), v.Y(face - (d0 + d1) / 2))))
        tx = v.ox + v.w + 40
        ys = [ty for _, (_, ty) in items]
        blocks = []
        for t, (px, py) in items:
            lines = wrap(t, size, 560)
            blocks.append([py, lines, (px, py)])
        yy = v.oy - 10
        for b in blocks:
            b[0] = max(b[0] - (len(b[1]) - 1) * lh / 2, yy)
            yy = b[0] + len(b[1]) * lh + 4
        for y_, lines, (px, py) in blocks:
            ym = y_ + (len(lines) - 1) * lh / 2
            for i, ln in enumerate(lines):
                o.text(tx, y_ + i * lh + 3, ln, size, 'start', 't')
            o(f'<path class="ld" d="M{num(tx - 4)} {num(ym)}L{num(tx - 16)} {num(ym)}L{num(px)} {num(py)}"/>')
            o.circle(px, py, 1.5, 'dot')
        if wt == 'WT-1':
            o.text(v.X(-3.81), v.oy + v.h + 20, 'W10 FRAME COLUMN ON GRID 4', 10, 'middle', 't')
            dims(v, [D + WALL, D, D - CD], x0 + 0.06, x0 + 0.16, horizontal=False, labels=['11 13/16"', '10 1/4"'], size=10)
        else:
            dims(v, [D + WALL, D], x0 + 0.06, x0 + 0.16, horizontal=False, labels=['11 13/16"'], size=10)
        return v, tx + 580


def sheet_a201(M, W):
    o = Out('a2')
    o(f'<g id="a2sheet">')
    o('<defs>' + STYLE.replace('PRE', o.pre).replace('\n.', '\n#a2sheet .').replace('<style>\n.', '<style>\n#a2sheet .')
      + PATTERNS.replace('PRE', o.pre) + '</defs>')
    o(f'<rect width="{SW}" height="{SH}" fill="#fff"/>')
    o.rect(30, 30, SW - 60, SH - 60, 'frame')
    places = {'S': (130, 70, S38, '3/8'), 'N': (130, 1290, S38, '3/8'), 'E': (130, 2530, S1, '1/4'), 'W': (1760, 2530, S1, '1/4')}
    for key, (n, name, (u0, u1), grid) in ELEV.items():
        ox, oy, sc, lab = places[key]
        v = View(o, ox, oy, u0, ZTOP, u1, ZBOT, sc)
        ext = elevation(o, M, key, v)
        P = Placer(occ_fn(v, ext[3], M.meta[f'{key}_bld']))
        elevation_annotation(o, M, key, v, ext, P)
        title(o, ox - 30, oy + v.h + 50, n, name, f'SCALE: {lab}" = 1\'-0"', 3880 if sc == S38 else 1480, 'A-201')
    x, cw, y = 3300, 900, 2560
    o.text(x, y, 'ELEVATION NOTES', 14, 'start', 'tn', weight=700)
    o.line(x, y + 6, x + cw, y + 6, 'k')
    y += 30
    for i, t in enumerate([
            'LEVELS ARE ABOVE THE TOP OF THE SLAB. GRADE IS 4" BELOW THE SLAB AT THE WALLS.',
            'WHAT IS SEEN THROUGH THE GLASS (CARS, LIFTS, CASEWORK, THE LOUNGE) IS DRAWN LIGHT.',
            'GARDEN PLANTING IS SHOWN BESIDE THE BUILDING ONLY; PLANTING IN FRONT OF THE WALLS IS LEFT OFF.',
            'THE LONG ELEVATIONS ARE AT 3/8" = 1\'-0", THE GABLE ENDS AT 1/4" = 1\'-0".',
            'KEYNOTES, WALL TYPES AND SCHEDULES ON SHEET A-101.']):
        lines = wrap(t, 9.5, cw - 30)
        for j, ln in enumerate(lines):
            o.text(x + 26, y + j * 13, ln, 9.5, 'start', 'tn')
        o.text(x, y, f'{i + 1}.', 9.5, 'start', 'tn', weight=600)
        y += len(lines) * 13 + 8
    title_block(o, 'A-201', ['EXTERIOR', 'ELEVATIONS'])
    o('</g>')
    return o


def svg_doc(o, w, h):
    return ('<?xml version="1.0" encoding="UTF-8"?>\n'
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="48in" height="36in">\n' + '\n'.join(o.p) + '\n</svg>')


def main():
    M = Model(CUTFILE)
    W = Walls(M)
    a1 = sheet_a101(M, W)
    a2 = sheet_a201(M, W)
    for o, fn in ((a1, 'A-101-floor-plan.svg'), (a2, 'A-201-elevations.svg')):
        with open(os.path.join(HERE, fn), 'w', encoding='utf-8') as fh:
            fh.write(svg_doc(o, SW, SH))
    both = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {2 * SW + GAPX} {SH}" id="set">\n' + '\n'.join(a1.p)
            + f'\n<g transform="translate({SW + GAPX} 0)">\n' + '\n'.join(a2.p) + '\n</g>\n</svg>')
    with open(os.path.join(HERE, 'viewer.html'), encoding='utf-8') as fh:
        page = fh.read()
    out = os.path.join(ROOT, 'public', 'drawings')       # the site's Presentation tab shows this page
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, 'index.html'), 'w', encoding='utf-8') as fh:
        fh.write(page.replace('<!--SHEET-->', both))
    print(f'A-101 {len(a1.p)} elements, A-201 {len(a2.p)} elements, page {len(both) / 1024:.0f} KB')


if __name__ == '__main__':
    main()
