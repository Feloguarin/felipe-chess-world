"""Turns the game's chess set into print-ready parts (millimetres, watertight STL).

Run:  blender --background --python tools/blender/export_print.py

Reads   public/models/chess_pieces.glb, public/models/chess_board.glb
Writes  print/pieces/*.stl              one fused solid per piece shape (paint the trim)
        print/pieces/two-colour/*.stl   body + trim as separate, non-overlapping solids
        print/board/*.stl               board top quadrant, four skirt corners, foot
        print/board/board_artwork.svg   the 64 tile colours, for a UV-printed play surface
        print/board/board_paint_map.svg the same with square names and hex codes
        print/report.json               sizes, volumes and checks for every part

Scale: one game square (1.05 units) becomes 50 mm, so the king stands about 93 mm tall.
"""
import json
import math
import os
import struct

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, 'print')
MM = 50.0 / 1.05  # game units -> millimetres

# Weight pocket in the underside of each piece: (largest diameter, depth) in mm, for steel
# washers or shot set in epoxy; a felt pad then covers the hole. The diameter is reduced
# where needed so at least MIN_WALL of material is left around it.
POCKETS = {'Pawn': (19.0, 6.0), 'Bishop': (20.0, 7.0), 'Rook': (22.0, 7.0), 'Knight': (22.0, 7.0),
           'Queen': (22.0, 7.0), 'King': (25.0, 8.0)}
MIN_WALL = 3.0
KINDS = ['Pawn', 'Rook', 'Knight', 'Bishop', 'Queen', 'King']
COUNT = {'Pawn': 16, 'Rook': 4, 'Knight': 4, 'Bishop': 4, 'Queen': 2, 'King': 2}

SLAB_BOTTOM = -10.6   # underside of the board top (tiles are 7.6 mm thick, top at z = 0)
SLAB_INSET = 5.0      # the slab stops short of the outer tile edge so it stays in shadow
PIN_D, PIN_DEPTH = 3.2, 8.0
FOOT_H = 55.0         # lifts the board so the longest drip (60 mm) clears the table


# ---------------------------------------------------------------------------------------
# mesh helpers
# ---------------------------------------------------------------------------------------
def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def import_glb(name):
    bpy.ops.import_scene.gltf(filepath=os.path.join(ROOT, 'public', 'models', name))


def new_object(bm, name):
    me = bpy.data.meshes.new(name)
    bm.normal_update()
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    return ob


def pos_key(co):
    return (round(co.x, 3), round(co.y, 3), round(co.z, 3))


def shells(obj, smooth=False):
    """Splits a mesh into its closed shells: [(object in mm, material name, volume cm3)].

    With smooth=True, low-poly shells are subdivided so their facets do not show on a print.
    Real corners (edges sharper than 30 degrees, or shaded hard in the GLB) stay crisp, and
    the shell is scaled back to its original bounds, since subdividing shrinks round forms."""
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bm.transform(obj.matrix_world)
    bmesh.ops.scale(bm, vec=(MM, MM, MM), verts=bm.verts)
    hard = set()
    for e in bm.edges:
        if len(e.link_faces) == 1:
            hard.add(frozenset((pos_key(e.verts[0].co), pos_key(e.verts[1].co))))
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-4)
    bm.faces.ensure_lookup_table()
    mats = [s.material.name if s.material else '' for s in obj.material_slots]
    seen, out = set(), []
    for f in bm.faces:
        if f.index in seen:
            continue
        seen.add(f.index)
        stack, comp = [f], []
        while stack:
            g = stack.pop()
            comp.append(g)
            for e in g.edges:
                for h in e.link_faces:
                    if h.index not in seen:
                        seen.add(h.index)
                        stack.append(h)
        part = bmesh.new()
        vmap = {}
        for g in comp:
            vs = []
            for v in g.verts:
                if v not in vmap:
                    vmap[v] = part.verts.new(v.co)
                vs.append(vmap[v])
            part.faces.new(vs)
        bmesh.ops.recalc_face_normals(part, faces=part.faces)
        mat = mats[comp[0].material_index] if mats else ''
        refine = smooth and len(part.faces) < 1000 and max(
            max(v.co[i] for v in part.verts) - min(v.co[i] for v in part.verts) for i in range(3)) > 7.0
        if refine:
            crease = part.edges.layers.float.new('crease_edge')
            for e in part.edges:
                sharp = len(e.link_faces) == 2 and e.calc_face_angle(0.0) > math.radians(30)
                if sharp or frozenset((pos_key(e.verts[0].co), pos_key(e.verts[1].co))) in hard:
                    e[crease] = 1.0
            lo0 = np.array([min(v.co[i] for v in part.verts) for i in range(3)])
            hi0 = np.array([max(v.co[i] for v in part.verts) for i in range(3)])
            keep = [e for e in part.edges if e[crease] > 0]
            bmesh.ops.join_triangles(part, faces=part.faces, angle_face_threshold=math.radians(12),
                                     angle_shape_threshold=math.radians(40))
            for e in keep:
                if e.is_valid:
                    e[crease] = 1.0
        ob = new_object(part, f'{obj.name}_shell{len(out)}')
        if refine:
            mod = ob.modifiers.new('smooth', 'SUBSURF')
            mod.levels = 2
            mod.use_creases = True
            bpy.context.view_layer.update()
            me = bpy.data.meshes.new_from_object(ob.evaluated_get(bpy.context.evaluated_depsgraph_get()))
            ob.modifiers.remove(mod)
            old, ob.data = ob.data, me
            bpy.data.meshes.remove(old)
            co = np.array([v.co for v in me.vertices])
            lo1, hi1 = co.min(0), co.max(0)
            co = (co - 0.5 * (lo1 + hi1)) * ((hi0 - lo0) / np.maximum(hi1 - lo1, 1e-9)) + 0.5 * (lo0 + hi0)
            me.vertices.foreach_set('co', co.ravel())
            me.update()
        tmp = bmesh.new()
        tmp.from_mesh(ob.data)
        vol = tmp.calc_volume(signed=False) / 1000.0
        tmp.free()
        out.append((ob, mat, vol))
    bm.free()
    return out


SOLVER = 'EXACT'


def boolean(a, b, op):
    """a = a <op> b, in place."""
    mod = a.modifiers.new('bool', 'BOOLEAN')
    mod.operation = op
    mod.object = b
    mod.solver = SOLVER
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(a.evaluated_get(dg))
    a.modifiers.remove(mod)
    old = a.data
    a.data = me
    bpy.data.meshes.remove(old)
    return a


def copy(obj, name):
    ob = bpy.data.objects.new(name, obj.data.copy())
    bpy.context.scene.collection.objects.link(ob)
    return ob


def union(objs, name):
    base = copy(objs[0], name)
    for o in objs[1:]:
        boolean(base, o, 'UNION')
    return base


def cylinder(name, radius, z0, z1, x=0.0, y=0.0, segments=64, axis='Z', radius_top=None):
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=segments, radius1=radius,
                          radius2=radius if radius_top is None else radius_top, depth=z1 - z0)
    bmesh.ops.translate(bm, verts=bm.verts, vec=(0, 0, 0.5 * (z0 + z1)))
    if axis == 'X':
        bmesh.ops.rotate(bm, verts=bm.verts, cent=(0, 0, 0), matrix=Matrix.Rotation(math.pi / 2, 3, 'Y'))
    elif axis == 'Y':
        bmesh.ops.rotate(bm, verts=bm.verts, cent=(0, 0, 0), matrix=Matrix.Rotation(-math.pi / 2, 3, 'X'))
    bmesh.ops.translate(bm, verts=bm.verts, vec=(x, y, 0))
    return new_object(bm, name)


def box(name, lo, hi):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    lo, hi = Vector(lo), Vector(hi)
    for v in bm.verts:
        v.co = Vector(((v.co.x + 0.5) * (hi.x - lo.x) + lo.x, (v.co.y + 0.5) * (hi.y - lo.y) + lo.y,
                       (v.co.z + 0.5) * (hi.z - lo.z) + lo.z))
    return new_object(bm, name)


def tree_of(obj):
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    tree = BVHTree.FromBMesh(bm)
    bm.free()
    return tree


def inside(tree, p):
    """True if point p is inside the closed surface held by the BVH tree."""
    d = Vector((0.137, 0.291, 0.947)).normalized()
    o, n = Vector(p), 0
    for _ in range(64):
        hit = tree.ray_cast(o, d)
        if hit[0] is None:
            break
        n += 1
        o = hit[0] + d * 1e-4
    return n % 2 == 1


def nudge(obj):
    """Tiny turn and swell about the part's own centre, so decorations sink into the body
    instead of only touching it (surfaces that merely touch do not fuse cleanly)."""
    co = np.array([v.co for v in obj.data.vertices])
    c = co.mean(0)
    a = math.radians(0.61)
    q = co - c
    x = q[:, 0] * math.cos(a) - q[:, 1] * math.sin(a)
    y = q[:, 0] * math.sin(a) + q[:, 1] * math.cos(a)
    out = np.stack([x, y, q[:, 2]], 1) * 1.004 + c
    obj.data.vertices.foreach_set('co', out.ravel())
    obj.data.update()


def attach_floaters(parts, body_index, log):
    """The game art lets some decorations hover (a ring around a waist, an orb in a crown).
    A print cannot: tighten hovering rings onto the body and give anything else a hidden stem.
    Returns extra stem objects as [(object, index of the part it belongs to)]."""
    trees = [tree_of(o) for o in parts]
    linked = {body_index}
    grew = True
    while grew:
        grew = False
        for i in range(len(parts)):
            if i in linked:
                continue
            if any(trees[i].overlap(trees[j]) or inside(trees[j], parts[i].data.vertices[0].co) for j in linked):
                linked.add(i)
                grew = True
    stems = []
    loose = [i for i in range(len(parts)) if i not in linked]
    # rings first: shrink them until they bite 0.6 mm into the surface they surround
    for i in list(loose):
        co = np.array([v.co for v in parts[i].data.vertices])
        size = co.max(0) - co.min(0)
        c = co.mean(0)
        if not (size[2] < 4.5 and size[0] > 3 * size[2] and abs(c[0]) < 0.5 and abs(c[1]) < 0.5):
            continue
        r_in = float(np.hypot(co[:, 0] - c[0], co[:, 1] - c[1]).min())
        radii = []
        for k in range(36):
            th = 2 * math.pi * k / 36
            o = Vector((60 * math.cos(th), 60 * math.sin(th), c[2]))
            hits = [t.ray_cast(o, -Vector((math.cos(th), math.sin(th), 0.0))) for j, t in enumerate(trees) if j in linked]
            rs = [math.hypot(h[0].x, h[0].y) for h in hits if h[0] is not None]
            if rs:
                radii.append(max(rs))
        if not radii:
            continue
        k = (min(radii) - 0.6) / r_in
        if k < 1.0:
            co[:, 0] = c[0] + (co[:, 0] - c[0]) * k
            co[:, 1] = c[1] + (co[:, 1] - c[1]) * k
            parts[i].data.vertices.foreach_set('co', co.ravel())
            parts[i].data.update()
            trees[i] = tree_of(parts[i])
            log.append(f'ring at z={c[2]:.0f} mm tightened by {100 * (1 - k):.0f}% to grip the body')
        linked.add(i)
        loose.remove(i)
    # anything that now touches a linked part is fine; the rest gets a stem straight down
    grew = True
    while grew:
        grew = False
        for i in list(loose):
            if any(trees[i].overlap(trees[j]) for j in linked):
                linked.add(i)
                loose.remove(i)
                grew = True
        if grew or not loose:
            continue
        i = min(loose, key=lambda n: min(v.co.z for v in parts[n].data.vertices))
        co = np.array([v.co for v in parts[i].data.vertices])
        c = co.mean(0)
        hits = [t.ray_cast(Vector(c), Vector((0, 0, -1))) for j, t in enumerate(trees) if j in linked]
        below = [h[0].z for h in hits if h[0] is not None]
        if not below:
            break
        r = max(1.6, 0.3 * float(min(co[:, 0].max() - co[:, 0].min(), co[:, 1].max() - co[:, 1].min())))
        stem = cylinder(f'{parts[i].name}_stem', r, max(below) - 2.0, float(c[2]), x=float(c[0]), y=float(c[1]), segments=24)
        stems.append((stem, i))
        log.append(f'hidden {2 * r:.1f} mm stem added under the hovering part at z={c[2]:.0f} mm')
        linked.add(i)
        loose.remove(i)
        grew = True
    return stems


def clean(obj):
    info = check(obj)
    return info['open_edges'] == 0 and info['non_manifold_edges'] == 0


def triangulated(obj):
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    bmesh.ops.triangulate(bm, faces=bm.faces)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return bm


def check(obj, thickness=False):
    """Printability facts for a finished part."""
    bm = triangulated(obj)
    bm.verts.ensure_lookup_table()
    bm.faces.ensure_lookup_table()
    open_edges = sum(1 for e in bm.edges if len(e.link_faces) == 1)
    bad_edges = sum(1 for e in bm.edges if len(e.link_faces) > 2)
    seen, comps = set(), 0
    for v in bm.verts:
        if v.index in seen:
            continue
        comps += 1
        stack = [v]
        seen.add(v.index)
        while stack:
            w = stack.pop()
            for e in w.link_edges:
                o = e.other_vert(w)
                if o.index not in seen:
                    seen.add(o.index)
                    stack.append(o)
    co = np.array([v.co for v in bm.verts])
    info = {
        'size_mm': [round(float(x), 1) for x in (co.max(0) - co.min(0))],
        'z_min_mm': round(float(co[:, 2].min()), 2),
        'volume_cm3': round(bm.calc_volume(signed=False) / 1000.0, 2),
        'triangles': len(bm.faces),
        'open_edges': open_edges,
        'non_manifold_edges': bad_edges,
        'separate_solids': comps,
    }
    if thickness:
        tree = BVHTree.FromBMesh(bm)
        thin, total, thinnest = 0.0, 0.0, []
        for f in bm.faces:
            c = f.calc_center_median()
            hit = tree.ray_cast(c - f.normal * 1e-3, -f.normal)
            area = f.calc_area()
            total += area
            if hit[0] is not None and hit[3] < 1.5:
                thin += area
                thinnest.append((hit[3], c.z))
        info['area_thinner_than_1.5mm_pct'] = round(100.0 * thin / total, 2)
        if thinnest:
            zs = [z for _, z in thinnest]
            info['thin_area_z_range_mm'] = [round(min(zs), 1), round(max(zs), 1)]
    bm.free()
    return info


def write_stl(obj, path):
    bm = triangulated(obj)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'wb') as fh:
        fh.write(b'Felipe chess world print part (mm)'.ljust(80, b' '))
        fh.write(struct.pack('<I', len(bm.faces)))
        for f in bm.faces:
            n = f.normal
            fh.write(struct.pack('<3f', n.x, n.y, n.z))
            for v in f.verts:
                fh.write(struct.pack('<3f', v.co.x, v.co.y, v.co.z))
            fh.write(b'\0\0')
    bm.free()


def srgb_hex(lin):
    out = []
    for c in lin[:3]:
        c = max(0.0, min(1.0, float(c)))
        s = 12.92 * c if c <= 0.0031308 else 1.055 * c ** (1 / 2.4) - 0.055
        out.append(int(round(255 * s)))
    return '#%02X%02X%02X' % tuple(out)


def material_hex(name):
    m = bpy.data.materials.get(name)
    if not m or not m.node_tree:
        return None
    for nd in m.node_tree.nodes:
        if nd.type == 'BSDF_PRINCIPLED':
            return srgb_hex(nd.inputs['Base Color'].default_value)
    return None


report = {'scale_mm_per_unit': round(MM, 3), 'pieces': {}, 'board': {}, 'colours': {}}

# ---------------------------------------------------------------------------------------
# pieces
# ---------------------------------------------------------------------------------------
reset()
import_glb('chess_pieces.glb')
for mat in ('Chess_White_Body', 'Chess_Indigo_Body', 'Chess_Pink_Trim', 'Chess_Teal_Trim'):
    report['colours'][mat] = material_hex(mat)

for kind in KINDS:
    white = shells(bpy.data.objects[f'Mesh_{kind}_White'], smooth=True)
    indigo = shells(bpy.data.objects[f'Mesh_{kind}_Indigo'])
    body_index = max(range(len(white)), key=lambda i: white[i][2])
    body_mat = white[body_index][1]
    is_trim = [m != body_mat for _, m, _ in white]
    indigo_body = max(indigo, key=lambda s: s[2])[1]
    same_split = is_trim == [m != indigo_body for _, m, _ in indigo]

    parts = [o for o, _, _ in white]
    for i, o in enumerate(parts):
        # the body and anything standing on the table keep their exact shape
        if i != body_index and min(v.co.z for v in o.data.vertices) > 0.01:
            nudge(o)
    fixes = []
    stems = attach_floaters(parts, body_index, fixes)
    order = [body_index] + [i for i in range(len(parts)) if i != body_index]
    body_shells = [parts[i] for i in order if not is_trim[i]] + [s for s, i in stems if not is_trim[i]]
    trim_shells = [parts[i] for i in order if is_trim[i]] + [s for s, i in stems if is_trim[i]]

    d, depth = POCKETS[kind]
    solid = body = None
    for solver in ('MANIFOLD', 'EXACT'):
        SOLVER = solver
        try:
            body = union(body_shells, f'{kind}_body')
            solid = union(body_shells + trim_shells, f'{kind}')
        except (TypeError, RuntimeError):
            continue
        # widest pocket that still leaves MIN_WALL of material all the way round
        tree = tree_of(solid)

        def walls(diameter):
            side, roof = [], []
            for k in range(24):
                th = 2 * math.pi * k / 24
                u = Vector((math.cos(th), math.sin(th), 0.0))
                for z in np.linspace(0.6, depth, 6):
                    hit = tree.ray_cast(u * (diameter / 2.0) + Vector((0, 0, z)), u)
                    side.append(hit[3] if hit[0] is not None else 0.0)
                for frac in (0.0, 0.5, 1.0):
                    hit = tree.ray_cast(u * (frac * diameter / 2.0) + Vector((0, 0, depth)), Vector((0, 0, 1)))
                    roof.append(hit[3] if hit[0] is not None else 0.0)
            return min(side), min(roof)

        d = POCKETS[kind][0]
        while walls(d)[0] < MIN_WALL and d > 8.0:
            d -= 0.5
        wall, roof = walls(d)
        pocket = cylinder(f'{kind}_pocket', d / 2.0, -2.0, depth)
        boolean(solid, pocket, 'DIFFERENCE')
        boolean(body, pocket, 'DIFFERENCE')
        if clean(solid) and clean(body):
            break

    low = kind.lower()
    write_stl(solid, os.path.join(OUT, 'pieces', f'{low}.stl'))
    entry = {'print_count': COUNT[kind], 'one_piece': check(solid, thickness=True),
             'weight_pocket_mm': {'diameter': d, 'depth': depth, 'min_wall': round(wall, 1), 'material_above': round(roof, 1)},
             'shells_fused': len(white), 'trim_shells': sum(is_trim), 'white_and_indigo_split_alike': same_split,
             'changes_for_printing': fixes}
    if any(is_trim):
        # trim = everything that is not body, so the two solids never overlap
        want = entry['one_piece']['volume_cm3'] - check(body)['volume_cm3']
        trim = None
        for solver in ('MANIFOLD', 'EXACT'):
            SOLVER = solver
            trim = union(trim_shells, f'{kind}_trim')
            boolean(trim, body, 'DIFFERENCE')
            got = check(trim)
            if got['open_edges'] == 0 and got['non_manifold_edges'] == 0 and abs(got['volume_cm3'] - want) < 0.05:
                break
        else:
            print(f'[print] WARNING {low}: trim part is not clean', got)
        write_stl(body, os.path.join(OUT, 'pieces', 'two-colour', f'{low}_body.stl'))
        write_stl(trim, os.path.join(OUT, 'pieces', 'two-colour', f'{low}_trim.stl'))
        entry['body'] = check(body)
        entry['trim'] = dict(check(trim), expected_volume_cm3=round(want, 2))
    SOLVER = 'EXACT'
    report['pieces'][low] = entry
    print(f'[print] {low}: {entry["one_piece"]} {fixes}')

# ---------------------------------------------------------------------------------------
# board
# ---------------------------------------------------------------------------------------
reset()
import_glb('chess_board.glb')

# The game board has a light square in White's left-hand corner. A real board needs a dark
# a1 (light square at each player's right), so the physical board is the game board turned
# a quarter turn: White then plays from the cyan edge toward the pink one.
TURN = Matrix.Rotation(math.pi / 2, 4, 'Z')
for ob in bpy.data.objects:
    if ob.parent is None:
        ob.matrix_world = TURN @ ob.matrix_world
bpy.context.view_layer.update()

# --- tile colours (vertex colours) -> artwork + paint map --------------------------------
tiles = []
for name in ('Board_Tiles_Dark', 'Board_Tiles_Light'):
    ob = bpy.data.objects[name]
    attr = ob.data.color_attributes[0]
    cols = np.array([d.color[:] for d in attr.data])
    if attr.domain == 'CORNER':
        vert_col = np.zeros((len(ob.data.vertices), 4))
        hits = np.zeros(len(ob.data.vertices))
        for loop in ob.data.loops:
            vert_col[loop.vertex_index] += cols[loop.index]
            hits[loop.vertex_index] += 1
        cols = vert_col / np.maximum(hits, 1)[:, None]
    P = np.array([ob.matrix_world @ v.co for v in ob.data.vertices]) * MM
    col_i = np.clip(np.floor((P[:, 0] + 200.0) / 50.0), 0, 7).astype(int)
    row_i = np.clip(np.floor((P[:, 1] + 200.0) / 50.0), 0, 7).astype(int)
    for c in range(8):
        for r in range(8):
            sel = (col_i == c) & (row_i == r)
            if sel.any():
                # file a / rank 1 sit at -x / -y: White's left-hand corner
                tiles.append({'square': 'abcdefgh'[c] + str(r + 1), 'col': c, 'row': r,
                              'hex': srgb_hex(cols[sel].mean(0)), 'shade': 'dark' if 'Dark' in name else 'light'})
tiles.sort(key=lambda t: (t['row'], t['col']))
report['board']['tile_colours'] = {t['square']: t['hex'] for t in tiles}
report['board']['a1_is'] = next(t['shade'] for t in tiles if t['square'] == 'a1')


def board_svg(labels):
    rows = ['<svg xmlns="http://www.w3.org/2000/svg" width="400mm" height="400mm" viewBox="0 0 400 400">']
    for t in tiles:
        x, y = t['col'] * 50, (7 - t['row']) * 50  # rank 8 at the top
        rows.append(f'<rect x="{x}" y="{y}" width="50" height="50" fill="{t["hex"]}"/>')
        if labels:
            rows.append(f'<text x="{x + 25}" y="{y + 23}" font-family="Helvetica, Arial, sans-serif" font-size="7" '
                        f'font-weight="bold" text-anchor="middle" fill="#1A1246">{t["square"]}</text>')
            rows.append(f'<text x="{x + 25}" y="{y + 33}" font-family="Helvetica, Arial, sans-serif" font-size="5.5" '
                        f'text-anchor="middle" fill="#1A1246">{t["hex"]}</text>')
    rows.append('</svg>')
    return '\n'.join(rows) + '\n'


os.makedirs(os.path.join(OUT, 'board'), exist_ok=True)
with open(os.path.join(OUT, 'board', 'board_artwork.svg'), 'w') as fh:
    fh.write(board_svg(False))
with open(os.path.join(OUT, 'board', 'board_paint_map.svg'), 'w') as fh:
    fh.write(board_svg(True))

# skirt colour along each side, for painting
sk_ob = bpy.data.objects['Board_Melting_Skirt']
sk_attr = sk_ob.data.color_attributes[0]
sk_cols = np.array([d.color[:] for d in sk_attr.data])
if sk_attr.domain == 'CORNER':
    acc = np.zeros((len(sk_ob.data.vertices), 4))
    hits = np.zeros(len(sk_ob.data.vertices))
    for loop in sk_ob.data.loops:
        acc[loop.vertex_index] += sk_cols[loop.index]
        hits[loop.vertex_index] += 1
    sk_cols = acc / np.maximum(hits, 1)[:, None]
SP = np.array([sk_ob.matrix_world @ v.co for v in sk_ob.data.vertices]) * MM
report['board']['skirt_colours'] = {
    'left (a-file side)': srgb_hex(sk_cols[SP[:, 0] < -150].mean(0)),
    'right (h-file side)': srgb_hex(sk_cols[SP[:, 0] > 150].mean(0)),
    'near (rank 1 side)': srgb_hex(sk_cols[SP[:, 1] < -150].mean(0)),
    'far (rank 8 side)': srgb_hex(sk_cols[SP[:, 1] > 150].mean(0)),
}

# --- board top: one quadrant of 16 tiles fused to a backing slab (print 4) -----------------
tile_shells = []
for name in ('Board_Tiles_Dark', 'Board_Tiles_Light'):
    for ob, _, _ in shells(bpy.data.objects[name]):
        c = sum((Vector(v.co) for v in ob.data.vertices), Vector()) / len(ob.data.vertices)
        if c.x > 0 and c.y > 0:
            tile_shells.append(ob)
assert len(tile_shells) == 16, len(tile_shells)
edge = max(max(v.co.x for v in ob.data.vertices) for ob in tile_shells)
top = box('board_top_quadrant', (0.0, 0.0, SLAB_BOTTOM), (edge - SLAB_INSET, edge - SLAB_INSET, -7.0))
for ob in tile_shells:
    boolean(top, ob, 'UNION')
# alignment pin holes in the two inner faces; the same part fits all four corners
pins = []
for dist in (75.0, 175.0):
    px = cylinder('pin_x', PIN_D / 2.0, -1.0, PIN_DEPTH, segments=32, axis='X')
    px.location = (0.0, dist, -4.5)
    py = cylinder('pin_y', PIN_D / 2.0, -1.0, PIN_DEPTH, segments=32, axis='Y')
    py.location = (dist, 0.0, -4.5)
    pins += [px, py]
for p in pins:
    boolean(top, p, 'DIFFERENCE')
write_stl(top, os.path.join(OUT, 'board', 'board_top_quadrant.stl'))
report['board']['board_top_quadrant'] = dict(check(top), print_count=4)
print('[print] board top:', report['board']['board_top_quadrant'])

# --- skirt: the melting band, flattened flush with the tiles and cut into four corners -----
skirt = shells(sk_ob)
assert len(skirt) == 1
skirt = skirt[0][0]
# corners are named from White's seat
for (sx, sy), where in (((1, 1), 'far_right'), ((-1, 1), 'far_left'), ((-1, -1), 'near_left'), ((1, -1), 'near_right')):
    part = copy(skirt, f'board_skirt_{where}')
    cutter = box('cut', (min(0, sx * 300), min(0, sy * 300), -100.0), (max(0, sx * 300), max(0, sy * 300), 0.0))
    boolean(part, cutter, 'INTERSECT')
    write_stl(part, os.path.join(OUT, 'board', f'board_skirt_{where}.stl'))
    report['board'][f'board_skirt_{where}'] = dict(check(part, thickness=True), print_count=1)
    print(f'[print] skirt {where}:', report['board'][f'board_skirt_{where}'])

# --- foot: hidden riser so the drips hang free --------------------------------------------
foot = cylinder('board_foot', 20.0, 0.0, FOOT_H, radius_top=17.0, segments=96)
write_stl(foot, os.path.join(OUT, 'board', 'board_foot.stl'))
report['board']['board_foot'] = dict(check(foot), print_count=4)

with open(os.path.join(OUT, 'report.json'), 'w') as fh:
    json.dump(report, fh, indent=2)
print('[print] wrote', OUT)
