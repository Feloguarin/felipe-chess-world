"""
Felipe the Host: procedural toon bust, built to match docs/reference/felipe-reference.png.

Every coordinate below is traced from the reference illustration (1513 x 2000 px) and
converted with XZ(): 350 px = 1 Blender unit, the face split line (px x=845) is X=0 and
the eye line (px y=810) sits at Z=1.86. The character faces -Y.

Run from the project root:

    blender --background assets/blender/felipe_world.blend --python tools/blender/build_felipe.py

It rebuilds the 'Cartoon_Felipe' collection, writes public/models/felipe_host.glb and
saves the master .blend. The palette and surface finish travel with the GLB as material
extras and are turned into materials by src/hostLook.ts (objects named Toon_* are flat
illustration helpers that the 3D look leaves out).
"""
import math
import os
import sys

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.geometry import delaunay_2d_cdt

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
GLB_OUT = os.path.join(ROOT_DIR, 'public', 'models', 'felipe_host.glb')
BLEND_OUT = os.path.join(ROOT_DIR, 'assets', 'blender', 'felipe_world.blend')

# Placement of the bust on its pedestal inside the world .blend (mirrored in src/main.ts).
HOST_SCALE = 0.86
HOST_WORLD = (0.0, 5.65, 2.0)

PXU = 350.0  # reference pixels per Blender unit
CX_PX = 845.0
EYE_PX = 810.0
Z_EYE = 1.86
S = 1.0 / PXU

rng = np.random.default_rng(7)


def XZ(px, py):
    return ((px - CX_PX) * S, Z_EYE + (EYE_PX - py) * S)


# --------------------------------------------------------------------------------------
# Palette (sampled from the reference). lit = viewer's right half, shadow = left half.
# --------------------------------------------------------------------------------------
INK = '#6369B6'
SKIN = dict(rough=0.48, coat=0.15)
HAIR = dict(rough=0.32, coat=0.7)
PATCH = dict(rough=0.7)
MATS = {
    'Skin': dict(lit='#FBDEEA', shadow='#C3ADD4', rim=1.0, rim_edge=0.965, **SKIN),
    'SkinShade': dict(lit='#C3ADD4', shadow='#C3ADD4', **SKIN),
    'SkinGlow': dict(lit='#FBDEEA', shadow='#E4CBE4', **SKIN),
    'Ear': dict(lit='#C3ADD4', shadow='#C3ADD4', rim=1.0, **SKIN),
    'HairTop': dict(lit='#9F9ED1', shadow='#9F9ED1', rim=1.0, **HAIR),
    'HairCap': dict(lit='#9F9ED1', shadow='#7176BD', split=0.92, rim=1.0, **HAIR),
    'HairDark': dict(lit='#7176BD', shadow='#7176BD', rim=1.0, **HAIR),
    'InkHair': dict(lit=INK, shadow=INK, rim=1.0, rough=0.38, coat=0.5),
    'Ink': dict(lit=INK, shadow=INK, rough=0.5, coat=0.2),
    'Pupil': dict(lit=INK, shadow=INK, rough=0.08, coat=1.0),
    'EyeWhite': dict(lit='#FFFFFF', shadow='#FFFFFF', rough=0.06, coat=1.0),
    'Nose': dict(lit='#EC8DC4', shadow='#AC71B7', split=-0.045, rough=0.18, coat=1.0),
    'Blush': dict(lit='#EE8EC5', shadow='#AF6FB7', **SKIN),
    'LipUpper': dict(lit='#EA8CC2', shadow='#DC84BF', rough=0.25, coat=0.8),
    'LipLower': dict(lit='#DD7FBB', shadow='#B66DB5', rough=0.25, coat=0.8),
    'Shirt': dict(lit='#FFFFFF', shadow='#C6C0E2', rim=0.6, rough=0.75, sheen=0.6),
    'Sweater': dict(lit='#54CED2', shadow='#32C8E5', rough=0.8, sheen=1.0),
    'PatchLav': dict(lit='#C6C0E2', shadow='#C6C0E2', **PATCH),
    'Heart': dict(lit='#EE8FC3', shadow='#EE8FC3', rough=0.4, coat=0.5),
    'Bunny': dict(lit='#C0C1E3', shadow='#C0C1E3', **PATCH),
    'Egg': dict(lit='#F9FCF6', shadow='#F9FCF6', rough=0.35, coat=0.6),
    'Yolk': dict(lit='#E7E9AB', shadow='#E7E9AB', rough=0.25, coat=0.9),
    'Gem': dict(lit='#AEE4D9', shadow='#AEE4D9', rough=0.12, coat=1.0),
    'GemDark': dict(lit='#8AACD6', shadow='#8AACD6', rough=0.12, coat=1.0),
    'GemLight': dict(lit='#DDF5EF', shadow='#DDF5EF', rough=0.12, coat=1.0),
    'Cyan': dict(lit='#4DCCE0', shadow='#4DCCE0'),
    'White': dict(lit='#FFFFFF', shadow='#FFFFFF'),
}


# --------------------------------------------------------------------------------------
# Math helpers
# --------------------------------------------------------------------------------------
def smoothstep(e0, e1, x):
    t = np.clip((np.asarray(x, float) - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def normalize(v):
    v = np.asarray(v, float)
    n = np.linalg.norm(v, axis=-1, keepdims=True)
    return v / np.maximum(n, 1e-12)


class SQ:
    """Superquadric whose exponents/radii depend on direction: lets one shape be boxy at
    the jaw and round at the crown, like the reference's vinyl-toy head."""

    def __init__(self, center, a, b_front, b_back, c_top, c_bot, n_top, n_bot, m):
        self.center = np.array(center, float)
        self.a, self.b_front, self.b_back = a, b_front, b_back
        self.c_top, self.c_bot = c_top, c_bot
        self.n_top, self.n_bot, self.m = n_top, n_bot, m

    def radius(self, d):
        dx, dy, dz = d[:, 0], d[:, 1], d[:, 2]
        t = smoothstep(-0.3, 0.3, dz)
        n = self.n_bot + (self.n_top - self.n_bot) * t
        c = np.where(dz >= 0, self.c_top, self.c_bot)
        b = np.where(dy <= 0, self.b_front, self.b_back)
        A = np.abs(dx / self.a) ** n + np.abs(dz / c) ** n
        val = A ** (self.m / n) + np.abs(dy / b) ** self.m
        return val ** (-1.0 / self.m)

    def implicit(self, p):
        q = np.atleast_2d(p) - self.center
        r = np.linalg.norm(q, axis=1)
        r = np.maximum(r, 1e-9)
        return r / self.radius(q / r[:, None]) - 1.0

    def ray_radius(self, origin, dirs, hi=8.0):
        origin = np.asarray(origin, float)
        lo = np.full(len(dirs), 1e-3)
        hi = np.full(len(dirs), hi)
        for _ in range(44):
            mid = 0.5 * (lo + hi)
            inside = self.implicit(origin + dirs * mid[:, None]) < 0
            lo = np.where(inside, mid, lo)
            hi = np.where(inside, hi, mid)
        return 0.5 * (lo + hi)

    def front_y(self, X, Z):
        """y of the front (-Y) surface at (X, Z); None if outside the silhouette."""
        cy = self.center[1]
        if self.implicit(np.array([[X, cy, Z]]))[0] >= 0:
            return None
        lo, hi = cy - 6.0, cy
        for _ in range(48):
            mid = 0.5 * (lo + hi)
            if self.implicit(np.array([[X, mid, Z]]))[0] < 0:
                hi = mid
            else:
                lo = mid
        return 0.5 * (lo + hi)

    def surface(self, n):
        dirs, quads = quad_sphere(n)
        return self.center + dirs * self.radius(dirs)[:, None], quads


def quad_sphere(n):
    """Cube-sphere: unit directions + outward-wound quads, welded along cube edges."""
    index = {}
    dirs = []
    quads = []

    def vid(p):
        key = tuple(np.round(p, 7))
        i = index.get(key)
        if i is None:
            i = len(dirs)
            index[key] = i
            dirs.append(p / np.linalg.norm(p))
        return i

    ticks = np.tan(np.linspace(-math.pi / 4, math.pi / 4, n + 1))
    frames = {0: (1, 2), 1: (2, 0), 2: (0, 1)}
    for axis in range(3):
        for sign in (-1.0, 1.0):
            ua, va = frames[axis]
            if sign < 0:
                ua, va = va, ua
            for i in range(n):
                for j in range(n):
                    corner = []
                    for (di, dj) in ((0, 0), (1, 0), (1, 1), (0, 1)):
                        p = np.zeros(3)
                        p[axis] = sign
                        p[ua] = ticks[i + di]
                        p[va] = ticks[j + dj]
                        corner.append(vid(p))
                    quads.append(corner)
    return np.array(dirs), quads


def catmull(ctrl, sps, closed=False):
    P = np.asarray(ctrl, float)
    K = len(P)
    if closed:
        ext = np.vstack([P[-1:], P, P[:2]])
        nseg = K
    else:
        ext = np.vstack([2 * P[0] - P[1], P, 2 * P[-1] - P[-2]])
        nseg = K - 1
    out = []
    ts = np.arange(sps) / sps
    for i in range(nseg):
        p0, p1, p2, p3 = ext[i], ext[i + 1], ext[i + 2], ext[i + 3]
        for t in ts:
            out.append(0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t
                              + (-p0 + 3 * p1 - 3 * p2 + p3) * t ** 3))
    if not closed:
        out.append(P[-1])
    return np.array(out)


def polyline(ctrl, step):
    """Linear resample (keeps corners sharp)."""
    P = np.asarray(ctrl, float)
    out = [P[0]]
    for a, b in zip(P[:-1], P[1:]):
        n = max(1, int(math.ceil(np.linalg.norm((b - a)[:2]) / step)))
        for k in range(1, n + 1):
            out.append(a + (b - a) * (k / n))
    return np.array(out)


def signed_volume(verts, faces):
    vol = 0.0
    for f in faces:
        v0 = verts[f[0]]
        for k in range(1, len(f) - 1):
            vol += np.dot(v0, np.cross(verts[f[k]], verts[f[k + 1]]))
    return vol / 6.0


def flip(faces):
    return [list(reversed(f)) for f in faces]


def sweep(path, hw, ht, nrm, ring=12, closed=False, caps=True):
    """Sweep an ellipse (hw across, ht along the normal) along a path -> closed solid."""
    path = np.asarray(path, float)
    M = len(path)
    hw = np.broadcast_to(np.asarray(hw, float), (M,)).copy()
    ht = np.broadcast_to(np.asarray(ht, float), (M,)).copy()
    nrm = np.broadcast_to(np.asarray(nrm, float), (M, 3)).copy()
    if closed:
        T = np.roll(path, -1, 0) - np.roll(path, 1, 0)
    else:
        T = np.gradient(path, axis=0)
    T = normalize(T)
    N = nrm - (nrm * T).sum(1, keepdims=True) * T
    bad = np.linalg.norm(N, axis=1) < 1e-6
    N[bad] = np.cross(T[bad], [0.0, 0.0, 1.0])
    N = normalize(N)
    B = np.cross(T, N)
    th = np.linspace(0, 2 * math.pi, ring, endpoint=False)
    cos, sin = np.cos(th), np.sin(th)

    def ring_at(i, scale=1.0, shift=0.0):
        c = path[i] + T[i] * shift
        return c + scale * (hw[i] * cos[:, None] * B[i] + ht[i] * sin[:, None] * N[i])

    rings = []
    apex0 = apex1 = None
    if not closed and caps:
        L0 = hw[0]
        apex0 = path[0] - T[0] * L0
        for a in (60.0, 30.0):
            ar = math.radians(a)
            rings.append(ring_at(0, math.cos(ar), -L0 * math.sin(ar)))
    for i in range(M):
        rings.append(ring_at(i))
    if not closed and caps:
        L1 = hw[-1]
        for a in (30.0, 60.0):
            ar = math.radians(a)
            rings.append(ring_at(M - 1, math.cos(ar), L1 * math.sin(ar)))
        apex1 = path[-1] + T[-1] * L1
    R = len(rings)
    verts = [v for r in rings for v in r]
    faces = []
    last = R if closed else R - 1
    for k in range(last):
        k2 = (k + 1) % R
        for j in range(ring):
            j2 = (j + 1) % ring
            faces.append([k * ring + j, k2 * ring + j, k2 * ring + j2, k * ring + j2])
    if apex0 is not None:
        a0 = len(verts)
        verts.append(apex0)
        for j in range(ring):
            faces.append([a0, j, (j + 1) % ring])
        a1 = len(verts)
        verts.append(apex1)
        base = (R - 1) * ring
        for j in range(ring):
            faces.append([a1, base + (j + 1) % ring, base + j])
    verts = np.array(verts)
    if (closed or caps) and signed_volume(verts, faces) < 0:
        faces = flip(faces)
    return verts, faces


def inside_poly(P, poly):
    x, y = P[:, 0], P[:, 1]
    c = np.zeros(len(P), bool)
    K = len(poly)
    for i in range(K):
        x1, y1 = poly[i]
        x2, y2 = poly[i - 1]
        with np.errstate(divide='ignore', invalid='ignore'):
            cond = ((y1 > y) != (y2 > y)) & (x < (x2 - x1) * (y - y1) / (y2 - y1) + x1)
        c ^= cond
    return c


def seg_dist(P, poly, closed=True):
    P = np.asarray(P, float)
    poly = np.asarray(poly, float)
    A = poly if closed else poly[:-1]
    Bp = np.roll(poly, -1, 0) if closed else poly[1:]
    best = np.full(len(P), 1e9)
    for a, b in zip(A, Bp):
        ab = b - a
        den = max(float(ab @ ab), 1e-12)
        t = np.clip(((P - a) @ ab) / den, 0, 1)
        d = np.linalg.norm(P - (a + t[:, None] * ab), axis=1)
        best = np.minimum(best, d)
    return best


def fill_polygon(poly, grid):
    """Triangulate a 2D polygon with interior grid points so it can bend over a surface."""
    poly = np.asarray(poly, float)
    keep_pts = [poly[0]]
    for q in poly[1:]:
        if np.linalg.norm(q - keep_pts[-1]) > 1e-6:
            keep_pts.append(q)
    if np.linalg.norm(keep_pts[0] - keep_pts[-1]) < 1e-6:
        keep_pts.pop()
    dense = []
    for i in range(len(keep_pts)):
        a_, b_ = keep_pts[i], keep_pts[(i + 1) % len(keep_pts)]
        n_ = max(1, int(math.ceil(np.linalg.norm(b_ - a_) / grid)))
        for k in range(n_):
            dense.append(a_ + (b_ - a_) * (k / n_))
    poly = np.array(dense)
    mn, mx = poly.min(0), poly.max(0)
    gx = np.arange(mn[0] + grid * 0.5, mx[0], grid)
    gy = np.arange(mn[1] + grid * 0.5, mx[1], grid)
    pts = np.empty((0, 2))
    if len(gx) and len(gy):
        G = np.array(np.meshgrid(gx, gy)).reshape(2, -1).T
        keep = inside_poly(G, poly) & (seg_dist(G, poly) > grid * 0.45)
        pts = G[keep]
    allv = [Vector(p) for p in poly] + [Vector(p) for p in pts]
    res = delaunay_2d_cdt(allv, [], [list(range(len(poly)))], 1, 1e-7)
    verts2 = np.array([[v.x, v.y] for v in res[0]])
    faces = [list(f) for f in res[2]]
    return verts2, faces


def ellipse_px(cx, cy, rx, ry, n=40, rot=0.0):
    t = np.linspace(0, 2 * math.pi, n, endpoint=False)
    x, y = rx * np.cos(t), ry * np.sin(t)
    cr, sr = math.cos(math.radians(rot)), math.sin(math.radians(rot))
    return np.stack([cx + x * cr - y * sr, cy + x * sr + y * cr], 1)


# --------------------------------------------------------------------------------------
# Geometry registry: one Blender object per entry
# --------------------------------------------------------------------------------------
GEO = {}
PIVOT = {'Felipe_Root': np.zeros(3)}
PIVOT_PARENT = {'Felipe_Root': None}


def pivot(name, pos, parent='Felipe_Root'):
    PIVOT[name] = np.array(pos, float)
    PIVOT_PARENT[name] = parent


def emit(name, verts, faces, mat, parent='Felipe_Root', outline=0.0, origin=None):
    e = GEO.get(name)
    if e is None:
        e = dict(verts=[], faces=[], mat=mat, parent=parent, outline=outline, origin=origin)
        GEO[name] = e
    off = len(e['verts'])
    e['verts'].extend(np.asarray(verts, float).tolist())
    e['faces'].extend([[i + off for i in f] for f in faces])


class Surface:
    """Front projection (along +Y) onto already-emitted geometry."""

    def __init__(self, *names):
        self.trees = []
        for n in names:
            e = GEO[n]
            self.trees.append(BVHTree.FromPolygons([Vector(v) for v in e['verts']], e['faces']))

    def project(self, X, Z):
        best = None
        for t in self.trees:
            loc, nrm, _, _ = t.ray_cast(Vector((X, -9.0, Z)), Vector((0, 1, 0)))
            if loc is not None and (best is None or loc.y < best[0].y):
                best = (loc, nrm)
        if best is None:
            for t in self.trees:
                loc, nrm, _, dist = t.find_nearest(Vector((X, 0.1, Z)))
                if loc is not None and (best is None or dist < best[2]):
                    best = (loc, nrm, dist)
        loc, nrm = best[0], best[1]
        n = np.array(nrm)
        if n[1] > 0:
            n = -n
        return np.array(loc), n

    def project_many(self, XZs):
        P, N = [], []
        for X, Z in XZs:
            p, n = self.project(X, Z)
            P.append(p)
            N.append(n)
        return np.array(P), normalize(np.array(N))


def px_to_xz(pts):
    pts = np.asarray(pts, float)
    return np.stack([(pts[:, 0] - CX_PX) * S, Z_EYE + (EYE_PX - pts[:, 1]) * S], 1)


def stroke(name, pts_px, width_px, surf, offset=0.012, thick=0.006, mat='Ink', parent='Head_Pivot',
           closed=False, smooth=True, taper=None, sps=8, ring=8):
    """Ink line drawn on a surface. pts_px rows are (x, y) or (x, y, width)."""
    P = np.asarray(pts_px, float)
    if P.shape[1] == 2:
        w = np.full((len(P), 1), float(width_px))
        if taper == 'both':
            w[0, 0] = w[-1, 0] = width_px * 0.2
        elif taper == 'end':
            w[-1, 0] = width_px * 0.15
        elif taper == 'start':
            w[0, 0] = width_px * 0.15
        P = np.hstack([P, w])
    if smooth and len(P) > 2:
        Q = catmull(P, sps, closed)
    elif smooth and len(P) == 2:
        Q = polyline(P, 6.0)
    else:
        Q = polyline(np.vstack([P, P[:1]]) if closed else P, 5.0)
        if closed:
            Q = Q[:-1]
    xz = px_to_xz(Q[:, :2])
    pos, nrm = surf.project_many(xz)
    hw = np.maximum(Q[:, 2], 0.6) * S * 0.5
    v, f = sweep(pos + nrm * offset, hw, thick, nrm, ring=ring, closed=closed, caps=not closed)
    emit(name, v, f, mat, parent)


def decal(name, poly_px, surf, offset, mat, parent='Head_Pivot', grid=0.035):
    v2, faces = fill_polygon(px_to_xz(poly_px), grid)
    pos, nrm = surf.project_many(v2)
    verts = pos + nrm * offset
    # face the viewer: (-Y) for front decals
    f0 = faces[0]
    fn = np.cross(verts[f0[1]] - verts[f0[0]], verts[f0[2]] - verts[f0[0]])
    if np.dot(fn, nrm[f0[0]]) < 0:
        faces = flip(faces)
    emit(name, verts, faces, mat, parent)


# --------------------------------------------------------------------------------------
# 1. Head, ears, neck
# --------------------------------------------------------------------------------------
pivot('Head_Pivot', (0.0, 0.10, 0.55))

SKULL = SQ(center=(0.0, 0.0, 2.09), a=1.145, b_front=1.0, b_back=1.08,
           c_top=1.66, c_bot=1.66, n_top=2.8, n_bot=5.5, m=2.4)
v, f = SKULL.surface(48)
emit('Head', v, f, 'Skin', 'Head_Pivot', outline=1.0)
HEAD = Surface('Head')

for side, name in ((-1, 'Ear_L'), (1, 'Ear_R')):
    dirs, quads = quad_sphere(10)
    e = dirs * np.array([0.21, 0.10, 0.315])
    ang = math.radians(25.0 * side)
    ca, sa = math.cos(ang), math.sin(ang)
    e = np.stack([e[:, 0] * ca - e[:, 1] * sa, e[:, 0] * sa + e[:, 1] * ca, e[:, 2]], 1)
    e += np.array([1.2 * side, 0.20, 1.345])
    emit(name, e, quads, 'Ear', 'Head_Pivot', outline=1.0)


def tube_z(cx, cy, rx, ry, z0, z1, segs=40, rings=5):
    verts, faces = [], []
    for k in range(rings + 1):
        z = z0 + (z1 - z0) * k / rings
        for j in range(segs):
            a = 2 * math.pi * j / segs
            verts.append([cx + rx * math.sin(a), cy - ry * math.cos(a), z])
    for k in range(rings):
        for j in range(segs):
            j2 = (j + 1) % segs
            faces.append([k * segs + j, k * segs + j2, (k + 1) * segs + j2, (k + 1) * segs + j])
    verts = np.array(verts)
    # make sure the wall faces outward
    f0 = faces[0]
    n = np.cross(verts[f0[1]] - verts[f0[0]], verts[f0[2]] - verts[f0[0]])
    c = verts[f0[0]] - np.array([cx, cy, verts[f0[0]][2]])
    if np.dot(n, c) < 0:
        faces = flip(faces)
    return verts, faces


v, f = tube_z(0.0, 0.12, 0.44, 0.42, -0.6, 0.95)
emit('Neck', v, f, 'Skin', 'Felipe_Root', outline=1.0)

# --------------------------------------------------------------------------------------
# 2. Sweater bust, ribbed collar, shirt collar
# --------------------------------------------------------------------------------------
TORSO = SQ(center=(0.0, 0.12, -1.75), a=1.82, b_front=0.95, b_back=0.95,
           c_top=1.60, c_bot=0.42, n_top=3.2, n_bot=2.6, m=2.4)
v, f = TORSO.surface(40)
emit('Sweater_Torso', v, f, 'Sweater', 'Felipe_Root', outline=1.0)

RING_C = np.array([-0.03, 0.12])


def collar_center(phi):
    c = math.cos(phi)
    r = 0.70 + 0.10 * max(c, 0.0) ** 2 - 0.14 * max(-c, 0.0) ** 2
    z = -0.10 - 0.41 * c
    return np.array([RING_C[0] + r * math.sin(phi), RING_C[1] - r * math.cos(phi), z])


def collar_frame(phi):
    R = np.array([math.sin(phi), -math.cos(phi), 0.0])
    tau = math.radians(34.0)
    w = normalize(np.array([0, 0, 1.0]) * math.cos(tau) - R * math.sin(tau))
    t = normalize(R * math.cos(tau) + np.array([0, 0, 1.0]) * math.sin(tau))
    return w, t


NPHI, NTH = 240, 16
RIBS = 30
HW_C, HT_C = 0.172, 0.118
cv, cf = [], []
for i in range(NPHI):
    phi = 2 * math.pi * i / NPHI
    c = collar_center(phi)
    w, t = collar_frame(phi)
    k = 1.0 + 0.075 * math.cos(RIBS * phi)
    for j in range(NTH):
        th = 2 * math.pi * j / NTH
        cv.append(c + HW_C * k * math.cos(th) * w + HT_C * k * math.sin(th) * t)
for i in range(NPHI):
    i2 = (i + 1) % NPHI
    for j in range(NTH):
        j2 = (j + 1) % NTH
        cf.append([i * NTH + j, i2 * NTH + j, i2 * NTH + j2, i * NTH + j2])
cv = np.array(cv)
if signed_volume(cv, cf) < 0:
    cf = flip(cf)
emit('Sweater_Collar', cv, cf, 'Sweater', 'Felipe_Root', outline=1.0)

# skirt that closes the gap between the tilted collar and the shoulders
sv, sf = [], []
NPHI = 72
for i in range(NPHI):
    phi = 2 * math.pi * i / NPHI
    c = collar_center(phi)
    sv.append(c)
    sv.append(np.array([RING_C[0] + (c[0] - RING_C[0]) * 1.12, RING_C[1] + (c[1] - RING_C[1]) * 1.12, c[2] - 0.75]))
for i in range(NPHI):
    i2 = (i + 1) % NPHI
    sf.append([i * 2, i * 2 + 1, i2 * 2 + 1, i2 * 2])
sv = np.array(sv)
f0 = sf[0]
n0 = np.cross(sv[f0[1]] - sv[f0[0]], sv[f0[2]] - sv[f0[0]])
if np.dot(n0, sv[f0[0]] - np.array([RING_C[0], RING_C[1], sv[f0[0]][2]])) < 0:
    sf = flip(sf)
emit('Sweater_Yoke', sv, sf, 'Sweater', 'Felipe_Root', outline=0.0)

# knit ribs: ink loops wrapped around the collar band
for k in range(RIBS):
    phi = 2 * math.pi * (k + 0.5) / RIBS
    c = collar_center(phi)
    w, t = collar_frame(phi)
    th = np.linspace(0, 2 * math.pi, 20, endpoint=False)
    loop = c + (HW_C + 0.004) * np.cos(th)[:, None] * w + (HT_C + 0.004) * np.sin(th)[:, None] * t
    nr = normalize(loop - c)
    v, f = sweep(loop, 0.012, 0.007, nr, ring=6, closed=True)
    emit('Toon_Ribs', v, f, 'Ink', 'Felipe_Root')

# shirt collar: thick band with a V notch at the front
SHIRT_C = np.array([0.0, 0.12])


def shirt_top(phi):
    a = abs(math.degrees(math.atan2(math.sin(phi), math.cos(phi))))
    phi0 = 62.0
    dip = 0.0 if a >= phi0 else 0.40 * (1 - a / phi0) ** 1.25
    return 0.34 - dip


NPH2 = 96
prof_n = 0
sv, sf = [], []
for i in range(NPH2):
    phi = 2 * math.pi * i / NPH2
    zt = shirt_top(phi)
    R = np.array([math.sin(phi), -math.cos(phi) * 0.94, 0.0])
    prof = []
    zb = -0.55
    th = 0.055
    for t in (0.0, 0.35, 0.7, 0.92):  # outer wall
        r = 0.61 + (0.535 - 0.61) * t + 0.03 * max(0.0, t - 0.7) / 0.3
        prof.append((r, zb + (zt - th - zb) * t / 0.92))
    r_top = 0.535 + 0.03
    for a in (20, 55, 90, 125, 160):  # rounded rim
        ar = math.radians(a)
        prof.append((r_top - th * 0.5 + th * 0.5 * math.cos(ar), zt - th * 0.5 + th * 0.5 * math.sin(ar) - th * 0.0))
    for t in (0.2, 0.6):  # inner wall
        prof.append((r_top - th, zt - th - 0.5 * t))
    prof_n = len(prof)
    for (r, z) in prof:
        sv.append(np.array([SHIRT_C[0] + R[0] * r, SHIRT_C[1] + R[1] * r, z]))
for i in range(NPH2):
    i2 = (i + 1) % NPH2
    for j in range(prof_n - 1):
        sf.append([i * prof_n + j, i2 * prof_n + j, i2 * prof_n + j + 1, i * prof_n + j + 1])
sv = np.array(sv)
f0 = sf[0]
n0 = np.cross(sv[f0[1]] - sv[f0[0]], sv[f0[2]] - sv[f0[0]])
if np.dot(n0, sv[f0[0]] - np.array([SHIRT_C[0], SHIRT_C[1], sv[f0[0]][2]])) < 0:
    sf = flip(sf)
emit('Shirt_Collar', sv, sf, 'Shirt', 'Felipe_Root', outline=1.0)

# --------------------------------------------------------------------------------------
# 3. Face
# --------------------------------------------------------------------------------------
# --- eyes: domes that follow the face, pupil with the lightning-bolt notch -------------
EYES = {'L': (642.0, 808.0), 'R': (1042.0, 808.0)}
EYE_RX, EYE_RY = 93.0, 158.0  # px half-size (inside the ink rim)


def eye_surface(cx, cy, u, v, lift):
    """Point on the eye dome for unit-disc coords (u right, v up)."""
    X, Z = XZ(cx + u * EYE_RX, cy - v * EYE_RY)
    p, n = HEAD.project(X, Z)
    h = 0.05 * math.sqrt(max(0.0, 1.0 - min(1.0, u * u + v * v)))
    return p + n * (0.012 + h + lift)


for side, (ecx, ecy) in EYES.items():
    X0, Z0 = XZ(ecx, ecy)
    p0, _ = HEAD.project(X0, Z0)
    pivot('Eye_' + side, p0, 'Head_Pivot')
    par = 'Eye_' + side

    # white dome (polar grid)
    rings, segs = 8, 40
    ev = [eye_surface(ecx, ecy, 0, 0, 0.0)]
    ef = []
    for r in range(1, rings + 1):
        rr = math.sin(0.5 * math.pi * r / rings)
        for s in range(segs):
            a = 2 * math.pi * s / segs
            ev.append(eye_surface(ecx, ecy, rr * math.cos(a), rr * math.sin(a), 0.0))
    for s in range(segs):
        ef.append([0, 1 + s, 1 + (s + 1) % segs])
    for r in range(1, rings):
        b0, b1 = 1 + (r - 1) * segs, 1 + r * segs
        for s in range(segs):
            s2 = (s + 1) % segs
            ef.append([b0 + s, b1 + s, b1 + s2, b0 + s2])
    ev = np.array(ev)
    fn = np.cross(ev[ef[0][1]] - ev[ef[0][0]], ev[ef[0][2]] - ev[ef[0][0]])
    if fn[1] > 0:
        ef = flip(ef)
    emit('Eye_White_' + side, ev, ef, 'EyeWhite', par)

    # pupil: left part of the eye, cut by the zig-zag catch-light
    arc = [(0.985 * math.cos(math.radians(a)), 0.985 * math.sin(math.radians(a)))
           for a in np.linspace(73.0, 275.0, 34)]
    zig = [(0.31, -0.72), (0.40, -0.44), (0.37, -0.30), (-0.13, -0.03), (0.37, 0.27),
           (0.42, 0.50), (0.38, 0.76)]
    poly = np.array(arc + zig)
    v2, pf = fill_polygon(poly, 0.09)
    pv = np.array([eye_surface(ecx, ecy, u, w, 0.008) for (u, w) in v2])
    fn = np.cross(pv[pf[0][1]] - pv[pf[0][0]], pv[pf[0][2]] - pv[pf[0][0]])
    if fn[1] > 0:
        pf = flip(pf)
    emit('Pupil_' + side, pv, pf, 'Pupil', par)

    # ink rim
    th = np.linspace(0, 2 * math.pi, 56, endpoint=False)
    rim = np.array([eye_surface(ecx, ecy, math.cos(a), math.sin(a), 0.0) for a in th])
    rn = np.array([HEAD.project(*XZ(ecx + math.cos(a) * EYE_RX, ecy - math.sin(a) * EYE_RY))[1] for a in th])
    v, f = sweep(rim + rn * 0.022, 6.2 * S, 0.028, rn, ring=10, closed=True)
    emit('Eye_Ink_' + side, v, f, 'Ink', par)

# lashes (blink with the eye)
LASH = {
    'L': [[(568, 690), (540, 671), (510, 662)], [(552, 720), (520, 708), (488, 711)],
          [(546, 750), (515, 751), (486, 761)]],
    'R': [[(1116, 690), (1144, 671), (1174, 662)], [(1132, 720), (1164, 708), (1196, 711)],
          [(1138, 750), (1169, 751), (1198, 761)]],
}
TICKS = {
    'L': [[(576, 936), (568, 950)], [(593, 947), (588, 962)], [(610, 955), (607, 969)]],
    'R': [[(1108, 936), (1116, 950)], [(1091, 947), (1096, 962)], [(1074, 955), (1077, 969)]],
}
for side in ('L', 'R'):
    for pts in LASH[side]:
        stroke('Eye_Ink_' + side, pts, 10.0, HEAD, offset=0.016, parent='Eye_' + side, taper='end')
    for pts in TICKS[side]:
        stroke('Eye_Ink_' + side, pts, 5.5, HEAD, offset=0.016, parent='Eye_' + side, taper='end')

# crease lines + the soft crescents hugging the lower-right of each eye
stroke('Face_Ink', [(560, 705), (588, 658), (640, 633), (694, 642)], 4.0, HEAD, taper='both')
stroke('Face_Ink', [(990, 642), (1045, 631), (1100, 652), (1136, 694)], 4.0, HEAD, taper='both')
stroke('Face_Ink', [(749, 885), (734, 948), (698, 988), (648, 1001)], 4.0, HEAD, taper='both')
stroke('Face_Ink', [(1153, 885), (1140, 952), (1100, 994), (1046, 1005)], 4.0, HEAD, taper='both')
decal('Toon_FaceGlow', [(749, 880), (736, 946), (700, 986), (650, 999), (655, 972), (700, 952), (728, 908), (740, 868)],
      HEAD, 0.006, 'SkinGlow')
decal('Toon_FaceShade', [(1153, 880), (1141, 950), (1101, 992), (1046, 1003), (1050, 972), (1100, 952), (1130, 912),
                     (1143, 868)], HEAD, 0.006, 'SkinShade')

# --- eyebrows ---------------------------------------------------------------------------
BROWS = {
    'L': [(488, 603, 8), (530, 573, 19), (585, 557, 26), (650, 574, 28), (720, 610, 27), (776, 637, 22)],
    'R': [(916, 633, 22), (965, 606, 27), (1030, 576, 28), (1100, 551, 26), (1165, 553, 22), (1205, 575, 14),
          (1233, 603, 7)],
}
for side, pts in BROWS.items():
    Q = catmull(np.array(pts, float), 8)
    pos, nrm = HEAD.project_many(px_to_xz(Q[:, :2]))
    hw = np.maximum(Q[:, 2], 2.0) * S * 1.12
    ht = np.minimum(0.06, hw * 0.75)
    c = pos.mean(0)
    v, f = sweep(pos + nrm * 0.02, hw, ht, nrm, ring=14)
    emit('Eyebrow_' + side, v, f, 'InkHair', 'Head_Pivot', origin=c)

# frown ticks beside the nose bridge
stroke('Face_Ink', [(790, 618), (792, 652)], 4.5, HEAD, taper='both')
stroke('Face_Ink', [(905, 616), (903, 650)], 4.5, HEAD, taper='both')

# --- nose: tall pink capsule ------------------------------------------------------------
nose_px = np.array([(846.0, 661.0), (846.0, 760.0), (846.0, 860.0), (846.0, 960.0), (846.0, 1040.0)])
pos, nrm = HEAD.project_many(px_to_xz(nose_px))
nrm_c = normalize(nrm.mean(0))
v, f = sweep(pos + nrm * 0.03, 38.5 * S, 0.16, np.tile(nrm_c, (len(pos), 1)), ring=20)
emit('Nose', v, f, 'Nose', 'Head_Pivot', outline=1.0)
v, f = sweep(pos + nrm * 0.004, (38.5 + 9.5) * S, 0.02, nrm, ring=14)
emit('Toon_Underlay', v, f, 'Ink', 'Head_Pivot')
NOSE = Surface('Nose')
stroke('Toon_NoseShine', [(866, 652), (867, 720), (866, 800)], 7.0, NOSE, offset=0.004, thick=0.004, mat='White',
       taper='both')
stroke('Toon_NoseShine', [(866, 838), (866, 856)], 6.0, NOSE, offset=0.004, thick=0.004, mat='White', taper='both')
stroke('Toon_NoseShine', [(865, 968), (865, 1030)], 6.0, NOSE, offset=0.004, thick=0.004, mat='White', taper='both')

# --- blush --------------------------------------------------------------------------------
decal('Blush', ellipse_px(550, 1035, 68, 52), HEAD, 0.006, 'Blush')
decal('Blush', ellipse_px(1088, 1048, 66, 52), HEAD, 0.006, 'Blush')
decal('Toon_FaceWhite', ellipse_px(1132, 1015, 13, 13, 16), HEAD, 0.011, 'White', grid=0.02)
decal('Toon_FaceWhite', ellipse_px(1117, 1041, 7, 7, 12), HEAD, 0.011, 'White', grid=0.02)

# --- lips + chin ------------------------------------------------------------------------
lip_u = np.array([(798, 1160, 6), (822, 1147, 13), (845, 1153, 11), (868, 1147, 13), (892, 1160, 6)], float)
Q = catmull(lip_u, 6)
pos, nrm = HEAD.project_many(px_to_xz(Q[:, :2]))
c = pos.mean(0)
v, f = sweep(pos + nrm * 0.012, Q[:, 2] * S, 0.03, nrm, ring=10)
emit('Lip_Upper', v, f, 'LipUpper', 'Head_Pivot', outline=0.6, origin=c)
v, f = sweep(pos + nrm * 0.004, (Q[:, 2] + 6.0) * S, 0.016, nrm, ring=10)
emit('Toon_Underlay', v, f, 'Ink', 'Head_Pivot')
lip_l = np.array([(796, 1181, 9), (820, 1192, 19), (845, 1196, 22), (870, 1192, 19), (896, 1181, 9)], float)
Q = catmull(lip_l, 6)
pos, nrm = HEAD.project_many(px_to_xz(Q[:, :2]))
c = pos.mean(0)
v, f = sweep(pos + nrm * 0.014, Q[:, 2] * S, 0.042, nrm, ring=10)
emit('Lip_Lower', v, f, 'LipLower', 'Head_Pivot', outline=0.6, origin=c)
v, f = sweep(pos + nrm * 0.004, (Q[:, 2] + 6.5) * S, 0.018, nrm, ring=10)
emit('Toon_Underlay', v, f, 'Ink', 'Head_Pivot')
stroke('Face_Ink', [(812, 1218), (845, 1221), (876, 1218)], 4.5, HEAD, taper='both')
stroke('Face_Ink', [(826, 1229), (858, 1229)], 4.0, HEAD, taper='both')
stroke('Face_Ink', [(838, 1237), (850, 1237)], 3.5, HEAD, taper='both')

# --- mustache: handlebar with curled tips ---------------------------------------------
half = [(560, 1134, 3), (558, 1114, 8), (538, 1100, 12), (513, 1107, 16), (498, 1135, 20), (502, 1170, 25),
        (527, 1205, 34), (572, 1221, 46), (632, 1205, 66), (700, 1167, 86), (780, 1131, 66)]
mirror = [(1690 - x, y, w) for (x, y, w) in reversed(half)]
st = np.array(half + [(845, 1113, 40)] + mirror, float)
Q = catmull(st, 8)
pos, nrm = HEAD.project_many(px_to_xz(Q[:, :2]))
hw = np.maximum(Q[:, 2], 1.5) * S
ht = np.minimum(0.19, hw * 0.66)
flat = normalize(nrm * 0.35 + np.array([0.0, -1.0, 0.0]) * 0.65)
MUST_C = np.array([0.0, float(pos[:, 1].min()), XZ(845, 1150)[1]])
v, f = sweep(pos + flat * (ht * 0.5)[:, None], hw, ht, flat, ring=16)
emit('Mustache_Main', v, f, 'InkHair', 'Head_Pivot', origin=MUST_C)
# --- forehead: shadow cast by the hair onto the lit half ---------------------------------
shadow_poly = [(850, 190), (850, 300)]
for a in np.linspace(180, 90, 6):  # rounded inner corner
    shadow_poly.append((872 + 22 * math.cos(math.radians(a)), 300 + 22 * math.sin(math.radians(a))))
shadow_poly += [(1060, 322), (1105, 334), (1150, 372), (1200, 400), (1180, 190)]
decal('Toon_FaceShade', shadow_poly, HEAD, 0.006, 'SkinShade')

# --------------------------------------------------------------------------------------
# 4. Hair: dark cap + light top swoop, both filleted into the surface beneath
# --------------------------------------------------------------------------------------
HAIR_O = np.array([0.0, 0.05, 2.2])
# H1 is the darker under-hair, H2 the light swoop combed over it. Both stand well clear of
# the skull so the hairline is a chunky rounded step, not a thin skin-tight cap.
H1 = SQ(center=(0.03, 0.10, 2.30), a=1.48, b_front=1.30, b_back=1.32, c_top=1.55, c_bot=1.55,
        n_top=2.1, n_bot=2.1, m=2.2)
H2 = SQ(center=(0.04, 0.08, 2.30), a=1.57, b_front=1.46, b_back=1.42, c_top=1.61, c_bot=1.61,
        n_top=2.3, n_bot=2.3, m=2.1)
RU = 1.1  # unrolled radius used to measure distances to the hairline


def azimuth(p):
    return np.arctan2(p[..., 0] - HAIR_O[0], -(p[..., 1] - HAIR_O[1]))


def table_from_px(sq, pts_px):
    out = []
    for (x, y) in pts_px:
        X, Z = XZ(x, y)
        yy = None
        for _ in range(40):
            yy = sq.front_y(X, Z)
            if yy is not None:
                break
            X = sq.center[0] + (X - sq.center[0]) * 0.985
        out.append((float(azimuth(np.array([X, yy, Z]))), Z))
    return out


def make_table(left, front, right):
    rows = [(math.radians(a), z) for a, z in left] + front + [(math.radians(a), z) for a, z in right]
    rows.sort(key=lambda r: r[0])
    clean = [rows[0]]
    for r in rows[1:]:
        if r[0] > clean[-1][0] + 1e-3:
            clean.append(r)
    return np.array(clean)


def hair_signed(table, P):
    """Signed distance (+ = hair side) from points P to the line z = h(azimuth)."""
    phi = azimuth(P)
    z = P[:, 2]
    line = np.stack([table[:, 0] * RU, table[:, 1]], 1)
    d = seg_dist(np.stack([phi * RU, z], 1), line, closed=False)
    h = np.interp(phi, table[:, 0], table[:, 1])
    return np.where(z > h, d, -d)


def fillet(s, R):
    t = np.clip(s / R, 0.0, 1.0)
    return np.sqrt(1.0 - (1.0 - t) ** 2)


# Hairline as drawn: it comes in over the viewer's-left temple and sits low on the forehead.
HAIRLINE_PX = [(452, 575), (470, 490), (515, 410), (585, 350), (680, 315), (790, 300), (900, 298), (985, 304),
               (1040, 318), (1090, 352), (1130, 398), (1175, 445), (1225, 492)]


SIDE_L = [(-180, 1.25), (-140, 1.25), (-124, 1.55), (-112, 1.78), (-97, 1.74), (-89, 1.64), (-81, 1.66),
          (-77, 2.0), (-74, 2.4), (-70.5, 2.75)]
SIDE_R = [(74, 2.72), (76.5, 2.4), (78, 2.0), (81, 1.66), (89, 1.64), (97, 1.74), (112, 1.78), (124, 1.55),
          (140, 1.25), (180, 1.25)]


def hairline_table(front_px):
    front = table_from_px(SKULL, front_px)
    gap = math.degrees(0.035)
    return make_table(
        [(a, z) for a, z in SIDE_L if a < math.degrees(front[0][0]) - gap and z < front[0][1]],
        front,
        [(a, z) for a, z in SIDE_R if a > math.degrees(front[-1][0]) + gap and z < front[-1][1]])


T1 = hairline_table(HAIRLINE_PX)


def cap_radius(d):
    """Hair cap: rises out of the skull along the hairline (returns radius, signed dist)."""
    rS = SKULL.ray_radius(HAIR_O, d)
    rH = H1.ray_radius(HAIR_O, d)
    s = hair_signed(T1, HAIR_O + d * rS[:, None])
    return (rS - 0.05) + (rH - rS + 0.05) * fillet(s, 0.17), s


SWOOP_PX = [(338, 560), (362, 520), (420, 450), (480, 380), (550, 312), (610, 252), (730, 206), (880, 186),
            (980, 192), (1040, 212), (1110, 236), (1200, 268), (1290, 308), (1370, 372)]
T2 = make_table([(-180, 2.45), (-120, 2.45)], table_from_px(H1, SWOOP_PX), [(115, 2.75), (150, 2.5), (180, 2.45)])


def top_radius(d):
    """Light top swoop: a second layer rising out of the cap."""
    rH1 = H1.ray_radius(HAIR_O, d)
    rH2 = H2.ray_radius(HAIR_O, d)
    s = hair_signed(T2, HAIR_O + d * rH1[:, None])
    return (rH1 - 0.10) + (rH2 - rH1 + 0.10) * fillet(s, 0.16), s


def hair_shell(name, base, outer, table, mat, inset, R, n_u=260, n_fill=26):
    """Hair layer rising from `base` to `outer` above the line z = h(azimuth).

    The grid's first row IS that line, so the rim is a clean bevel with no stair-stepping.
    """
    line = catmull(np.stack([table[:, 0], table[:, 1]], 1), 8)
    flat = np.stack([line[:, 0] * RU, line[:, 1]], 1)
    cum = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(flat, axis=0), axis=1))])
    u = np.linspace(0.0, cum[-1], n_u, endpoint=False)
    phi = np.interp(u, cum, line[:, 0])
    z0 = np.interp(u, cum, line[:, 1])
    hdir = np.stack([np.sin(phi), -np.cos(phi), np.zeros_like(phi)], 1)
    axis = np.stack([np.full_like(phi, HAIR_O[0]), np.full_like(phi, HAIR_O[1]), z0], 1)
    r0 = np.array([base.ray_radius(axis[i], hdir[i:i + 1])[0] for i in range(n_u)])
    th0 = np.arctan2(z0 - HAIR_O[2], r0)

    rim_s = np.array([0.0, 0.012, 0.035, 0.07, 0.11, 0.15, R])
    rim_s = np.unique(rim_s[rim_s <= R])
    rows_d, rows_f = [], []
    for sdist in rim_s:
        rows_d.append(th0 + sdist / 1.35)
        t = sdist / R
        rows_f.append(math.sqrt(1.0 - (1.0 - t) ** 2))
    th_r = rows_d[-1]
    for k in range(1, n_fill + 1):
        rows_d.append(th_r + (0.5 * math.pi - th_r) * (k / (n_fill + 1)))
        rows_f.append(1.0)
    verts = []
    for th, f in zip(rows_d, rows_f):
        th = np.minimum(th, 0.5 * math.pi - 0.02)
        d = np.stack([np.sin(phi) * np.cos(th), -np.cos(phi) * np.cos(th), np.sin(th)], 1)
        rb = base.ray_radius(HAIR_O, d)
        ro = outer.ray_radius(HAIR_O, d)
        r = (rb - inset) + (np.maximum(ro, rb) - rb + inset) * f
        verts.append(HAIR_O + d * r[:, None])
    nrow = len(verts)
    verts = np.concatenate(verts + [(HAIR_O + np.array([0, 0, 1.0]) * outer.ray_radius(HAIR_O, np.array([[0, 0, 1.0]]))[0])[None, :]])
    faces = []
    for j in range(nrow - 1):
        for i in range(n_u):
            i2 = (i + 1) % n_u
            faces.append([j * n_u + i, j * n_u + i2, (j + 1) * n_u + i2, (j + 1) * n_u + i])
    apex = nrow * n_u
    for i in range(n_u):
        faces.append([(nrow - 1) * n_u + i, (nrow - 1) * n_u + (i + 1) % n_u, apex])
    f0 = faces[len(faces) // 3]
    nn = np.cross(verts[f0[1]] - verts[f0[0]], verts[f0[2]] - verts[f0[0]])
    if np.dot(nn, verts[f0[0]] - HAIR_O) < 0:
        faces = flip(faces)
    emit(name, verts, faces, mat, 'Head_Pivot', outline=1.0)


hair_shell('Hair_Cap', SKULL, H1, T1, 'HairCap', inset=0.03, R=0.20)

# The top swoop: a thick layer, with fat overlapping locks sculpted into it below.
H2_FILL = H2
hair_shell('Hair_Top', H1, H2_FILL, T2, 'HairTop', inset=0.03, R=0.13)


def lock_dir(alpha, beta):
    """Direction from the hair centre: alpha sweeps viewer-left (0) over the crown (90deg)
    to viewer-right (180deg); beta is how far the arc sits toward the face."""
    return np.stack([-np.cos(alpha) * np.cos(beta), -np.sin(beta), np.sin(alpha) * np.cos(beta)], 1)


def swoop_edge_angles():
    """The traced front edge of the swoop as (alpha, beta) pairs."""
    out = []
    for (x, y) in SWOOP_PX:
        X, Z = XZ(x, y)
        yy = None
        for _ in range(40):
            yy = H1.front_y(X, Z)
            if yy is not None:
                break
            X = H1.center[0] + (X - H1.center[0]) * 0.985
        d = normalize(np.array([X, yy, Z]) - HAIR_O)
        out.append((math.atan2(d[2], -d[0]), math.asin(-d[1])))
    out.sort()
    return np.array(out)


EDGE = swoop_edge_angles()

# Swept locks: each one starts at the part on the viewer's left, arcs over the crown
# parallel to the traced swoop edge and tapers out on the right. The first is the front
# roll that overhangs the forehead; the rest step back toward the crown. They are wide,
# half-sunk and overlapping so the top reads as one sculpted mass rather than separate tubes.
LOCK_W = 0.275
N_LOCKS = 5
for k in range(N_LOCKS):
    a0 = math.radians(9 + 3 * (k % 2))
    a1 = math.radians(164 - 4 * (k % 3))
    al = np.linspace(a0, a1, 48)
    edge = np.interp(al, EDGE[:, 0], EDGE[:, 1])
    edge = np.convolve(np.pad(edge, 5, mode='edge'), np.ones(11) / 11.0, mode='valid')
    # the front roll hugs the traced edge; further back the flow relaxes into plain arcs
    relax = k / (N_LOCKS - 1.0)
    plain = float(np.interp(math.radians(90), EDGE[:, 0], EDGE[:, 1])) + math.radians(9) * ((al - math.radians(90)) / math.radians(80)) ** 2
    be = edge * (1.0 - relax) + plain * relax - math.radians(3.0 + 14.5 * k)
    d = lock_dir(al, be)
    t = np.linspace(0.0, 1.0, len(al))
    taper = np.minimum(1.0, (t / 0.16) ** 0.6) * np.minimum(1.0, ((1.0 - t) / 0.20) ** 0.55)
    swell = 1.0 + (0.22 if k == 0 else 0.06) * np.sin(math.pi * np.clip((t - 0.25) / 0.7, 0, 1))
    hw = LOCK_W * (1.0 - 0.03 * k) * taper * swell + 0.004
    ht = np.maximum(hw * (0.62 if k == 0 else 0.56), 0.004)
    base = np.maximum(H2_FILL.ray_radius(HAIR_O, d), H1.ray_radius(HAIR_O, d))
    v, f = sweep(HAIR_O + d * (base + ht * (0.35 if k == 0 else 0.32))[:, None], hw, ht, d, ring=16)
    emit('Hair_Locks', v, f, 'HairTop', 'Head_Pivot', outline=1.0)

# Side and back locks hang from under the swoop down to the hairline in overlapping,
# uneven lengths, so the lower edge reads as hair rather than a helmet rim. The viewer's
# right side is light like the swoop; the rest is the darker under-hair.
for sgn in (-1, 1):
    for j, phi_deg in enumerate((86, 100.5, 115, 129.5, 144, 158.5, 173)):
        phi = math.radians(sgn * (phi_deg + rng.uniform(-1.5, 1.5)))
        h = float(np.interp(phi, T1[:, 0], T1[:, 1]))
        el = np.radians(np.linspace(38.0, -42.0, 52))
        d = np.stack([math.sin(phi) * np.cos(el), -math.cos(phi) * np.cos(el), np.sin(el)], 1)
        r = H1.ray_radius(HAIR_O, d)
        pts = HAIR_O + d * r[:, None]
        over = (j + (sgn > 0)) % 2  # alternate locks sit on top of their neighbours
        keep = pts[:, 2] > h + 0.03 + rng.uniform(0.0, 0.14)
        if keep.sum() < 8:
            continue
        d, r = d[keep], r[keep]
        t = np.linspace(0.0, 1.0, len(d))
        hw = (0.23 + 0.03 * over) * np.minimum(1.0, ((1.0 - t) / 0.42) ** 0.85) + 0.004
        ht = np.maximum(hw * 0.32, 0.004)
        lift = ht * (0.45 if over else 0.10)
        v, f = sweep(HAIR_O + d * (r + lift)[:, None], hw, ht, d, ring=12)
        light = sgn > 0 and phi_deg <= 115
        emit('Hair_SideLocks_Light' if light else 'Hair_SideLocks', v, f, 'HairTop' if light else 'HairDark',
             'Head_Pivot', outline=1.0)

HAIR_SURF = Surface('Hair_Locks', 'Hair_SideLocks', 'Hair_SideLocks_Light', 'Hair_Top', 'Hair_Cap')

# quiff: the wave crest and the spiky strands flicking out to the viewer's right.
# rows: (px x, px y, half-width px, lift off the hair surface)
QUIFF = [
    [(1090, 228, 28, 0.00), (1160, 260, 44, 0.05), (1240, 296, 46, 0.08), (1312, 332, 36, 0.08),
     (1358, 364, 19, 0.05), (1389, 395, 1.5, 0.03)],
    [(1150, 236, 30, 0.00), (1218, 216, 28, 0.04), (1262, 194, 17, 0.05), (1290, 176, 3, 0.04)],
    [(1200, 276, 28, 0.00), (1254, 260, 24, 0.04), (1288, 246, 13, 0.04), (1308, 236, 3, 0.03)],
]
for strand in QUIFF:
    Q = catmull(np.array(strand, float), 8)
    xz = px_to_xz(Q[:, :2])
    ys, last = [], None
    for X, Z in xz:
        yy = H2.front_y(X, Z)
        if yy is None:  # past the silhouette: let the lock curl back around the head
            yy = (last if last is not None else -0.5) + 0.03
        last = yy
        ys.append(yy)
    path = np.stack([xz[:, 0], np.array(ys) - Q[:, 3], xz[:, 1]], 1)
    hw = np.maximum(Q[:, 2], 0.8) * S
    v, f = sweep(path, hw, np.maximum(hw * 0.9, 0.012), np.array([0.0, -1.0, 0.0]), ring=14)
    emit('Hair_Quiff', v, f, 'HairTop', 'Head_Pivot', outline=1.0)

# cyan back-light streaks (viewer's left) and white gloss
stroke('Toon_HairCyan', [(350, 705, 8), (346, 620, 24), (362, 520, 30), (398, 430, 26), (450, 350, 18), (505, 292, 6)],
       0, HAIR_SURF, offset=0.012, thick=0.005, mat='Cyan')
stroke('Toon_HairCyan', [(552, 302, 5), (610, 244, 15), (660, 208, 13), (704, 186, 4)], 0, HAIR_SURF, offset=0.014,
       thick=0.005, mat='Cyan')
stroke('Toon_HairCyan', [(372, 800, 5), (360, 740, 12), (366, 690, 5)], 0, HAIR_SURF, offset=0.012, thick=0.005, mat='Cyan')
stroke('Toon_HairWhite', [(905, 97), (945, 94), (988, 96)], 7.0, HAIR_SURF, offset=0.012, thick=0.005, mat='White', taper='both')
stroke('Toon_HairWhite', [(1000, 100), (1010, 101)], 6.0, HAIR_SURF, offset=0.012, thick=0.005, mat='White')
QS = Surface('Hair_Quiff', 'Hair_Locks', 'Hair_Top', 'Hair_Cap')
stroke('Toon_HairWhite', [(1170, 300, 3), (1222, 312, 11), (1262, 340, 3)], 0, QS, offset=0.012, thick=0.005, mat='White')
stroke('Toon_HairWhite', [(1322, 520, 4), (1336, 560, 8), (1342, 600, 3)], 0, QS, offset=0.012, thick=0.005, mat='White')
decal('Toon_HairWhiteDots', ellipse_px(1290, 318, 7, 7, 12), QS, 0.016, 'White', grid=0.02)
decal('Toon_HairWhiteDots', ellipse_px(1126, 124, 5, 5, 10), QS, 0.016, 'White', grid=0.02)

# ear swirls
EAR_L, EAR_R = Surface('Ear_L'), Surface('Ear_R')
stroke('Face_Ink', [(374, 922), (360, 975), (366, 1030), (392, 1066)], 5.0, EAR_L, taper='both')
stroke('Face_Ink', [(384, 986), (374, 1012), (386, 1036)], 4.0, EAR_L, taper='both')
stroke('Face_Ink', [(1272, 922), (1292, 975), (1286, 1030), (1258, 1064)], 5.0, EAR_R, taper='both')
stroke('Face_Ink', [(1264, 986), (1276, 1012), (1262, 1036)], 4.0, EAR_R, taper='both')

# --------------------------------------------------------------------------------------
# 5. Neck + shirt details
# --------------------------------------------------------------------------------------
NECK = Surface('Neck')
for pts in ([(884, 1326), (940, 1362), (996, 1398)], [(910, 1322), (958, 1352), (1002, 1382)],
            [(940, 1322), (976, 1343), (1004, 1364)]):
    stroke('Body_Ink', pts, 4.0, NECK, parent='Felipe_Root', taper='both')
SHIRT = Surface('Shirt_Collar')
stroke('Body_Ink', [(838, 1474), (846, 1522), (862, 1574)], 5.0, SHIRT, parent='Felipe_Root', taper='end')
stroke('Body_Ink', [(758, 1446), (814, 1490), (852, 1534)], 4.0, SHIRT, parent='Felipe_Root', taper='both')
stroke('Body_Ink', [(906, 1440), (882, 1490), (868, 1556)], 4.0, SHIRT, parent='Felipe_Root', taper='both')

# --------------------------------------------------------------------------------------
# 6. Sweater patches
# --------------------------------------------------------------------------------------
BODY = Surface('Sweater_Torso')
B = dict(parent='Felipe_Root')
O_BORDER, O_FILL, O_FACET, O_LINE = 0.004, 0.011, 0.015, 0.019


def patch(name, poly, mat, border=8.0, grid=0.04):
    stroke('Patch_Ink', poly, border, BODY, offset=O_BORDER, thick=0.004, closed=True, **B)
    decal(name, poly, BODY, O_FILL, mat, grid=grid, **B)


def pline(pts, w=4.5, smooth=True, closed=False):
    stroke('Patch_Ink', pts, w, BODY, offset=O_LINE, thick=0.004, smooth=smooth, closed=closed, **B)


def pdot(cx, cy, r):
    decal('Patch_Dots', ellipse_px(cx, cy, r, r, 12), BODY, O_LINE, 'Ink', grid=0.02, **B)


# Picasso face
patch('Patch_Face', ellipse_px(410, 1750, 82, 108, 44, rot=-6), 'PatchLav')
pline(ellipse_px(370, 1738, 22, 12, 18), 4.0, closed=True)
pdot(370, 1738, 6)
pline([(447, 1682), (419, 1688), (425, 1740), (433, 1792), (398, 1796)], 4.5, smooth=False)
pline(ellipse_px(448, 1721, 9, 9, 12), 3.5, closed=True)
pline([(448, 1702), (448, 1742)], 3.5)
pline([(392, 1816), (441, 1816)], 4.5)
pline([(422, 1816), (422, 1834)], 4.0)
pline([(412, 1833), (432, 1833)], 4.0)

# heart
tt = np.linspace(0, 2 * math.pi, 40, endpoint=False)
hx = 16 * np.sin(tt) ** 3
hy = 13 * np.cos(tt) - 5 * np.cos(2 * tt) - 2 * np.cos(3 * tt) - np.cos(4 * tt)
ca, sa = math.cos(math.radians(-8)), math.sin(math.radians(-8))
heart = np.stack([308 + 3.55 * (hx * ca + hy * sa), 1962 - 3.55 * (-hx * sa + hy * ca)], 1)
patch('Patch_Heart', heart, 'Heart')

# bunny (ears match the reference; the head continues below the reference crop)
def capsule_px(a, b, r, n=10):
    a, b = np.array(a, float), np.array(b, float)
    d = normalize(b - a)
    nrm = np.array([-d[1], d[0]])
    pts = []
    for t in np.linspace(-90, 90, n):
        ar = math.radians(t)
        pts.append(b + r * (math.cos(ar) * d + math.sin(ar) * nrm))
    for t in np.linspace(90, 270, n):
        ar = math.radians(t)
        pts.append(a + r * (math.cos(ar) * d + math.sin(ar) * nrm))
    return np.array(pts)


stroke('Patch_Ink', capsule_px((626, 1985), (590, 1888), 21), 8.0, BODY, offset=O_BORDER, thick=0.004, closed=True, **B)
stroke('Patch_Ink', capsule_px((684, 1985), (663, 1862), 23), 8.0, BODY, offset=O_BORDER, thick=0.004, closed=True, **B)
stroke('Patch_Ink', ellipse_px(690, 2046, 84, 72, 40), 8.0, BODY, offset=O_BORDER, thick=0.004, closed=True, **B)
decal('Patch_Bunny', capsule_px((626, 1985), (590, 1888), 21), BODY, O_FILL, 'Bunny', **B)
decal('Patch_Bunny', capsule_px((684, 1985), (663, 1862), 23), BODY, O_FILL, 'Bunny', **B)
decal('Patch_Bunny', ellipse_px(690, 2046, 84, 72, 40), BODY, O_FILL, 'Bunny', **B)
pdot(662, 2040, 6)
pdot(716, 2040, 6)
pline([(680, 2064), (690, 2072), (700, 2064)], 4.0)

# fried egg
tt = np.linspace(0, 2 * math.pi, 48, endpoint=False)
rr = 70 * (1 + 0.13 * np.sin(3 * tt + 0.5) + 0.07 * np.sin(5 * tt + 1.2))
egg = np.stack([925 + rr * np.cos(tt), 1836 + rr * np.sin(tt)], 1)
patch('Patch_Egg', egg, 'Egg')
stroke('Patch_Ink', ellipse_px(927, 1832, 23, 23, 24), 6.0, BODY, offset=O_FACET, thick=0.003, closed=True, **B)
decal('Patch_Yolk', ellipse_px(927, 1832, 23, 23, 24), BODY, O_LINE, 'Yolk', grid=0.02, **B)

# crystal
G = [(1190, 1685), (1265, 1705), (1260, 1820), (1185, 1885), (1105, 1835), (1105, 1750)]
GA, GB, GC = (1213, 1750), (1176, 1780), (1190, 1838)
patch('Patch_Gem', G, 'Gem')
decal('Patch_GemLight', [G[0], G[1], GA], BODY, O_FACET, 'GemLight', grid=0.03, **B)
decal('Patch_GemLight', [G[5], GB, GC, G[4]], BODY, O_FACET, 'GemLight', grid=0.03, **B)
decal('Patch_GemDark', [GA, G[1], G[2], GC, GB], BODY, O_FACET, 'GemDark', grid=0.03, **B)
for a, b in ((G[0], GA), (GA, G[1]), (GA, GB), (GB, G[5]), (GB, GC), (GC, G[2]), (GC, G[3]), (GC, G[4])):
    pline([a, b], 4.5, smooth=False)

# sleeve badge
patch('Patch_Badge', ellipse_px(1392, 1925, 84, 96, 40, rot=-20), 'White')
decal('Patch_Dots', ellipse_px(1398, 1932, 52, 62, 30, rot=-20), BODY, O_FACET, 'Ink', grid=0.03, **B)

# gloss on the lit shoulder
stroke('Toon_BodyWhite', [(1150, 1526, 3), (1232, 1566, 8), (1302, 1614, 3)], 0, BODY, offset=0.008, thick=0.004,
       mat='White', **B)
stroke('Toon_BodyWhite', [(1350, 1702, 3), (1366, 1740, 7), (1376, 1774, 3)], 0, BODY, offset=0.008, thick=0.004,
       mat='White', **B)
decal('Toon_BodyWhiteDots', ellipse_px(1321, 1650, 6, 6, 10), BODY, 0.010, 'White', grid=0.02, **B)
decal('Toon_BodyWhiteDots', ellipse_px(1331, 1676, 4, 4, 10), BODY, 0.010, 'White', grid=0.02, **B)


# --------------------------------------------------------------------------------------
# 7. Blender scene assembly
# --------------------------------------------------------------------------------------
def hex_to_linear(h):
    h = h.lstrip('#')
    out = []
    for i in (0, 2, 4):
        c = int(h[i:i + 2], 16) / 255.0
        out.append(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4)
    return out


def make_material(name, spec):
    m = bpy.data.materials.get('Felipe_' + name)
    if m is None:
        m = bpy.data.materials.new('Felipe_' + name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new('ShaderNodeOutputMaterial')
    bsdf = nt.nodes.new('ShaderNodeBsdfPrincipled')
    bsdf.inputs['Base Color'].default_value = (*hex_to_linear(spec['lit']), 1.0)
    bsdf.inputs['Roughness'].default_value = 1.0
    nt.links.new(bsdf.outputs['BSDF'], out.inputs['Surface'])
    m.diffuse_color = (*hex_to_linear(spec['lit']), 1.0)
    m['lit'] = spec['lit']
    m['shadow'] = spec['shadow']
    m['split'] = float(spec.get('split', 0.0))
    m['rim'] = float(spec.get('rim', 0.0))
    m['spec'] = float(spec.get('spec', 0.0))
    m['rim_edge'] = float(spec.get('rim_edge', 0.90))
    m['rough'] = float(spec.get('rough', 0.5))
    m['coat'] = float(spec.get('coat', 0.0))
    m['sheen'] = float(spec.get('sheen', 0.0))
    m['toon'] = 1
    return m


def to_preview_nodes(m, spec):
    """Two-tone Principled material so the .blend renders like the three.js look."""
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new('ShaderNodeOutputMaterial')
    bsdf = nt.nodes.new('ShaderNodeBsdfPrincipled')
    geo = nt.nodes.new('ShaderNodeNewGeometry')
    sep = nt.nodes.new('ShaderNodeSeparateXYZ')
    gt = nt.nodes.new('ShaderNodeMath')
    gt.operation = 'GREATER_THAN'
    gt.inputs[1].default_value = float(spec.get('split', 0.0)) * HOST_SCALE
    mix = nt.nodes.new('ShaderNodeMix')
    mix.data_type = 'RGBA'
    mix.inputs['A'].default_value = (*hex_to_linear(spec['shadow']), 1.0)
    mix.inputs['B'].default_value = (*hex_to_linear(spec['lit']), 1.0)
    nt.links.new(geo.outputs['Position'], sep.inputs[0])
    nt.links.new(sep.outputs['X'], gt.inputs[0])
    nt.links.new(gt.outputs[0], mix.inputs['Factor'])
    nt.links.new(mix.outputs['Result'], bsdf.inputs['Base Color'])
    bsdf.inputs['Roughness'].default_value = float(spec.get('rough', 0.5))
    for key, val in (('Coat Weight', spec.get('coat', 0.0)), ('Sheen Weight', spec.get('sheen', 0.0))):
        if key in bsdf.inputs:
            bsdf.inputs[key].default_value = float(val)
    nt.links.new(bsdf.outputs['BSDF'], out.inputs['Surface'])


def build_scene():
    coll = bpy.data.collections.get('Cartoon_Felipe')
    if coll is None:
        coll = bpy.data.collections.new('Cartoon_Felipe')
        bpy.context.scene.collection.children.link(coll)
    for o in list(coll.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    for block in (bpy.data.meshes, bpy.data.curves, bpy.data.lights):
        for d in list(block):
            if d.users == 0:
                block.remove(d)

    mats = {k: make_material(k, v) for k, v in MATS.items()}
    objs = {}
    for name, pos in PIVOT.items():
        e = bpy.data.objects.new(name, None)
        e.empty_display_size = 0.15
        coll.objects.link(e)
        objs[name] = e
    for name, parent in PIVOT_PARENT.items():
        if parent:
            objs[name].parent = objs[parent]
            objs[name].location = tuple(PIVOT[name] - PIVOT[parent])

    total_v = 0
    for name, e in GEO.items():
        verts = np.array(e['verts'])
        origin = PIVOT[e['parent']] if e['origin'] is None else np.asarray(e['origin'], float)
        me = bpy.data.meshes.new(name)
        me.from_pydata((verts - origin).tolist(), [], e['faces'])
        me.polygons.foreach_set('use_smooth', [True] * len(me.polygons))
        me.update()
        me.materials.append(mats[e['mat']])
        ob = bpy.data.objects.new(name, me)
        coll.objects.link(ob)
        ob.parent = objs[e['parent']]
        ob.location = tuple(origin - PIVOT[e['parent']])
        ob['outline'] = float(e['outline'])
        objs[name] = ob
        total_v += len(verts)
    print(f'[felipe] {len(GEO)} meshes, {total_v} vertices')
    for name, e in sorted(GEO.items(), key=lambda kv: -len(kv[1]['verts']))[:12]:
        print(f'[felipe]   {name:18s} {len(e["verts"])}')
    return coll, objs, mats


coll, objs, mats = build_scene()

# export with the root at the origin
bpy.ops.object.select_all(action='DESELECT')
for o in coll.objects:
    o.select_set(True)
bpy.context.view_layer.objects.active = objs['Felipe_Root']
os.makedirs(os.path.dirname(GLB_OUT), exist_ok=True)
bpy.ops.export_scene.gltf(filepath=GLB_OUT, export_format='GLB', use_selection=True, export_extras=True,
                          export_yup=True, export_apply=False, export_animations=False)
print('[felipe] wrote', GLB_OUT, os.path.getsize(GLB_OUT) // 1024, 'KB')

# master .blend: preview materials, illustration-only helpers hidden, bust placed on its pedestal
for k, m in mats.items():
    to_preview_nodes(m, MATS[k])
for name, o in objs.items():
    if name.startswith('Toon_'):
        o.hide_render = True
        o.hide_viewport = True
objs['Felipe_Root'].location = HOST_WORLD
objs['Felipe_Root'].scale = (HOST_SCALE, HOST_SCALE, HOST_SCALE)
if '--no-save' not in sys.argv:
    bpy.ops.wm.save_as_mainfile(filepath=BLEND_OUT)
    print('[felipe] saved', BLEND_OUT)
