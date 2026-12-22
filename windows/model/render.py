"""Render the sample villa as the studio model in the Windows app.

Run it in a separate environment, only to change the pictures: pip install bpy pillow, then python render.py
b00-b38 build the villa from the flat plan. s01-s13 move the sun over the half-built walls (b12).
"""

import math
import sys
from pathlib import Path

import bpy
from PIL import Image, ImageChops

out, scale, spp = Path(__file__).parent, 1.5, 128
PAPER = "#e9edeb"  # Look.Paper
TOP, BOTTOM = 130, 490  # The part of the 440 x 600 panel that the picture covers
frames = {}
for n in range(39):
    up = 0.42 * n / 12 if n <= 12 else min(1, 0.42 + 0.58 * (n - 12) / 16)
    settle = max(0, (n - 18) / 20)
    frames[f"b{n:02d}"] = (up, settle * settle * (3 - 2 * settle), 0.5 * max(0, n - 12) / 26)
for n in range(1, 14):
    frames[f"s{n:02d}"] = (0.42, 0, 0.9 * n / 13)
only = sys.argv[1:]
W, H = 440, 600
FULL, T = 2.6, 0.2


def srgb(code):
    values = [int(code[i : i + 2], 16) / 255 for i in (0, 2, 4)]
    return *[v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in values], 1


bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.render.engine = "CYCLES"
prefs = bpy.context.preferences.addons["cycles"].preferences
prefs.compute_device_type = "METAL"
prefs.get_devices()
for d in prefs.devices:
    d.use = d.type == "METAL"
sc.cycles.device = "GPU"
sc.cycles.samples = spp
sc.cycles.use_denoising = True
sc.cycles.max_bounces = 6
sc.render.film_transparent = True
sc.render.resolution_x, sc.render.resolution_y = int(W * scale), int(H * scale)
sc.view_settings.view_transform = (
    "Khronos PBR Neutral"
    if "Khronos PBR Neutral"
    in [
        i.identifier
        for i in bpy.types.ColorManagedViewSettings.bl_rna.properties["view_transform"].enum_items
    ]
    else "Standard"
)
sc.render.use_border = sc.render.use_crop_to_border = True
sc.render.border_min_x, sc.render.border_max_x = 0, 1
sc.render.border_min_y, sc.render.border_max_y = 1 - BOTTOM / H, 1 - TOP / H
sc.render.image_settings.file_format = "PNG"
sc.render.image_settings.color_mode = "RGBA"


def mat(name, color, rough=0.7, **kw):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = srgb(color)
    b.inputs["Roughness"].default_value = rough
    for k, v in kw.items():
        b.inputs[k.replace("_", " ")].default_value = v
    return m


WALL = mat("wall", "ecebe6")
CUT = mat("cut", "1f4d3d", 0.5)
STONE = mat("stone", "cdd3cd", 0.85)
SOFA = mat("sofa", "8fa89a", 0.9)
LINEN = mat("linen", "f1ede4", 0.95)
TREE = mat("tree", "4f7a5e", 0.9)
DARK = mat("dark", "2a3a34", 0.5)
GLASS = mat("glass", "cfe3e2", 0.05, Transmission_Weight=0.95, IOR=1.1)


def wood(name, a, b, stretch):
    m = mat(name, a, 0.55)
    nt = m.node_tree
    n = nt.nodes
    tc = n.new("ShaderNodeTexCoord")
    mp = n.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = stretch
    no = n.new("ShaderNodeTexNoise")
    no.inputs["Scale"].default_value = 1.4
    no.inputs["Detail"].default_value = 5
    br = n.new("ShaderNodeTexBrick")
    br.inputs["Scale"].default_value = 1
    br.inputs["Mortar Size"].default_value = 0.006
    br.inputs["Brick Width"].default_value = 2.4
    br.inputs["Row Height"].default_value = 0.22
    br.inputs["Color1"].default_value = srgb(a)
    br.inputs["Color2"].default_value = srgb(b)
    br.inputs["Mortar"].default_value = srgb("a98a66")
    mx = n.new("ShaderNodeMix")
    mx.data_type = "RGBA"
    mx.blend_type = "MULTIPLY"
    mx.inputs[0].default_value = 0.22
    L = nt.links.new
    L(tc.outputs["Object"], mp.inputs[0])
    L(mp.outputs[0], no.inputs["Vector"])
    L(tc.outputs["Object"], br.inputs["Vector"])
    L(br.outputs["Color"], mx.inputs[6])
    L(no.outputs["Color"], mx.inputs[7])
    L(mx.outputs[2], n["Principled BSDF"].inputs["Base Color"])
    return m


OAK = wood("oak", "dcbf98", "d2b38a", (1, 9, 1))
OAK2 = mat("oak2", "c9a679", 0.5)


def box(x0, y0, z0, x1, y1, z1, m, bevel=0.012, coll=None):
    me = bpy.data.meshes.new("b")
    v = [(x, y, z) for z in (0, 1) for y in (0, 1) for x in (0, 1)]
    dims = (x1 - x0, y1 - y0, z1 - z0)
    me.from_pydata(
        [(a * dims[0], b * dims[1], c * dims[2]) for a, b, c in v],
        [],
        [(0, 2, 3, 1), (4, 5, 7, 6), (0, 1, 5, 4), (2, 6, 7, 3), (0, 4, 6, 2), (1, 3, 7, 5)],
    )
    o = bpy.data.objects.new("b", me)
    o.location = (x0, y0, z0)
    me.materials.append(m)
    sc.collection.objects.link(o)
    if bevel:
        b = o.modifiers.new("bv", "BEVEL")
        b.width = min(bevel, min(dims) * 0.45)
        b.segments = 3
        me.shade_smooth()
        o.modifiers.new("wn", "WEIGHTED_NORMAL")
    temp.append(o)
    return o


def ball(x, y, z, r, m, sz=1.0):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=48, ring_count=24, radius=r, location=(x, y, z))
    o = bpy.context.object
    o.scale.z = sz
    o.data.materials.append(m)
    bpy.ops.object.shade_smooth()
    temp.append(o)
    return o


def rod(x, y, z0, z1, r, m):
    bpy.ops.mesh.primitive_cylinder_add(
        vertices=48, radius=r, depth=z1 - z0, location=(x, y, (z0 + z1) / 2)
    )
    o = bpy.context.object
    o.data.materials.append(m)
    b = o.modifiers.new("bv", "BEVEL")
    b.width = 0.01
    b.segments = 2
    temp.append(o)
    return o


temp = []

h = T / 2
# axis, fixed coordinate, start, end, openings (start, end, sill, head)
WALLS = [
    ("x", 0, -h, 11.4 + h, [(0.9, 1.9, 0, 2.1), (3.3, 5.4, 0.75, 2.1)]),
    ("x", 8, -h, 11.4 + h, [(2, 4.2, 0.75, 2.1), (7.8, 9.6, 0.75, 2.1)]),
    ("y", 0, h, 8 - h, []),
    ("y", 11.4, h, 8 - h, [(1.3, 2.8, 0.75, 2.1)]),
    ("x", 4.4, h, 11.4 - h, [(4.5, 5.4, 0, 2.1), (7.5, 8.4, 0, 2.1)]),
    ("y", 6.6, h, 4.4 - h, [(2.1, 3.1, 0, 2.1)]),
    ("y", 6.6, 4.4 + h, 8 - h, []),
]


def walls(top):
    def piece(axis, at, a, b, z0, z1, cap):
        if z1 - z0 < 0.004:
            return
        c = 0.014 if cap else 0

        def put(z0, z1, m, bv):
            if axis == "x":
                box(a, at - h, z0, b, at + h, z1, m, bv)
            else:
                box(at - h, a, z0, at + h, b, z1, m, bv)

        if z1 - c - z0 > 0.003:
            put(z0, z1 - c, WALL, 0)
        if cap:
            put(max(z0, z1 - c), z1, CUT, 0)

    for axis, at, a, b, holes in WALLS:
        cur = a
        for s, e, sill, head in holes:
            piece(axis, at, cur, s, 0, top, True)
            if sill:
                piece(axis, at, s, e, 0, min(top, sill), top <= sill)
                if top <= sill:
                    pass
                g = min(top, head)
                if g > sill + 0.05:
                    if axis == "x":
                        box(s, at - 0.012, sill, e, at + 0.012, g, GLASS, 0)
                        [
                            box(x - 0.02, at - 0.035, sill, x + 0.02, at + 0.035, g, WALL, 0)
                            for x in (s + 0.02, (s + e) / 2, e - 0.02)
                        ]
                        box(s, at - 0.13, sill - 0.03, e, at + 0.13, sill + 0.01, WALL, 0.006)
                    else:
                        box(at - 0.012, s, sill, at + 0.012, e, g, GLASS, 0)
                        [
                            box(at - 0.035, y - 0.02, sill, at + 0.035, y + 0.02, g, WALL, 0)
                            for y in (s + 0.02, (s + e) / 2, e - 0.02)
                        ]
                        box(at - 0.13, s, sill - 0.03, at + 0.13, e, sill + 0.01, WALL, 0.006)
            if top > head:
                piece(axis, at, s, e, head, top, True)
            cur = e
        piece(axis, at, cur, b, 0, top, True)


# hinge, closed direction, swing sign
DOORS = [
    ((1.9, 0), 180, -1, 1.0),
    ((6.6, 3.1), 270, -1, 1.0),
    ((4.5, 4.4), 0, 1, 0.9),
    ((8.4, 4.4), 180, -1, 0.9),
]


def doors(top):
    for (x, y), base, sign, w in DOORS:
        curve = bpy.data.curves.new("arc", "CURVE")
        curve.dimensions = "3D"
        curve.bevel_depth = 0.011
        sp = curve.splines.new("POLY")
        n = 24
        sp.points.add(n)
        for i in range(n + 1):
            a = math.radians(base + sign * 90 * i / n)
            sp.points[i].co = (x + w * math.cos(a), y + w * math.sin(a), 0.006, 1)
        o = bpy.data.objects.new("arc", curve)
        curve.materials.append(CUT)
        sc.collection.objects.link(o)
        temp.append(o)
        d = box(0, -0.022, 0, w - 0.02, 0.022, max(0.012, min(top, 2.06)), OAK2, 0.004)
        d.location = (x, y, 0.004)
        d.rotation_euler.z = math.radians(base + sign * 78)


def furniture(g):
    if g <= 0.001:
        return
    start = len(temp)
    # living
    box(2.3, 2.95, 0.1, 4.4, 3.85, 0.42, SOFA, 0.07)
    box(2.3, 3.62, 0.3, 4.4, 3.9, 0.8, SOFA, 0.07)
    box(2.2, 2.95, 0.1, 2.42, 3.9, 0.6, SOFA, 0.06)
    box(4.28, 2.95, 0.1, 4.5, 3.9, 0.6, SOFA, 0.06)
    box(2.05, 1.35, 0, 4.7, 3.2, 0.015, LINEN, 0.004)
    rod(3.35, 2.1, 0.3, 0.35, 0.48, OAK2)
    rod(3.35, 2.1, 0, 0.3, 0.05, DARK)
    box(0.25, 1.9, 0, 0.6, 3.9, 0.5, LINEN, 0.02)
    # kitchen
    box(6.8, 0.12, 0, 11.28, 0.75, 0.88, LINEN, 0.01)
    box(6.78, 0.1, 0.88, 11.3, 0.78, 0.93, OAK2, 0.008)
    rod(9.1, 2.6, 0.7, 0.75, 0.72, OAK2)
    rod(9.1, 2.6, 0, 0.7, 0.06, DARK)
    for a in (20, 110, 200, 290):
        cx, cy = 9.1 + 1.02 * math.cos(math.radians(a)), 2.6 + 1.02 * math.sin(math.radians(a))
        rod(cx, cy, 0.4, 0.46, 0.21, SOFA)
        rod(cx, cy, 0, 0.4, 0.035, DARK)
    # bedroom
    box(1.0, 5.3, 0.12, 3.1, 7.0, 0.42, LINEN, 0.06)
    box(0.75, 5.25, 0, 0.98, 7.05, 0.95, OAK2, 0.03)
    box(1.75, 5.27, 0.3, 3.14, 7.03, 0.47, SOFA, 0.05)
    box(1.12, 5.45, 0.42, 1.55, 6.08, 0.56, WALL, 0.06)
    box(1.12, 6.22, 0.42, 1.55, 6.85, 0.56, WALL, 0.06)
    box(5.85, 5.0, 0, 6.42, 7.7, 1.9 * min(1, g), LINEN, 0.01)
    # study
    box(7.7, 7.05, 0.68, 9.7, 7.75, 0.73, OAK2, 0.01)
    [box(x, y, 0, x + 0.05, y + 0.05, 0.68, DARK, 0) for x in (7.75, 9.6) for y in (7.1, 7.65)]
    rod(8.7, 6.6, 0.4, 0.47, 0.25, SOFA)
    rod(8.7, 6.6, 0, 0.4, 0.04, DARK)
    box(10.75, 4.65, 0, 11.2, 6.9, 1.7, OAK2, 0.01)
    for o in temp[start:]:
        o.location.z *= g
        o.scale.z *= g


def trees(g):
    if g <= 0.001:
        return
    for x, y, r in (
        (-1.0, 1.0, 0.5),
        (-1.0, 6.9, 0.8),
        (12.4, 5.6, 0.72),
        (12.35, 7.3, 0.5),
        (2.75, -1.05, 0.42),
        (7.6, -1.05, 0.6),
        (8.75, -1.15, 0.4),
    ):
        k = min(1, g * 1.15)
        rod(x, y, 0, 0.95 * k + 0.02, 0.05 * k, OAK2)
        ball(x, y, (0.8 + r * 0.8) * k, r * k, TREE)


# Fixed parts
plate = box(-1.9, -1.9, -0.5, 13.3, 9.5, -0.12, OAK2, 0.06)
lawn = box(-1.84, -1.84, -0.12, 13.24, 9.44, -0.06, STONE, 0.03)
slab = box(-0.1, -0.1, -0.06, 11.5, 8.1, 0, OAK, 0)
path = box(0.8, -1.8, -0.06, 2.0, -0.1, -0.035, WALL, 0.008)
ground = box(-60, -60, -0.52, 70, 70, -0.5, STONE, 0)
ground.is_shadow_catcher = True
temp.clear()

cam = bpy.data.cameras.new("c")
cam.type = "ORTHO"
co = bpy.data.objects.new("c", cam)
sc.collection.objects.link(co)
sc.camera = co
az, el = math.radians(-58), math.radians(43)
target = (5.8, 3.45, 0.4)
dist = 50
from mathutils import Vector

d = Vector((math.cos(az) * math.cos(el), math.sin(az) * math.cos(el), math.sin(el)))
co.location = Vector(target) + d * dist
co.rotation_euler = d.to_track_quat("Z", "Y").to_euler()
cam.clip_end = 200
bpy.context.view_layer.update()
m = co.matrix_world.inverted()
seen = [m @ Vector((x, y, z)) for x in (-1.9, 13.3) for y in (-1.9, 9.5) for z in (-0.5, 1.6)]
xs, ys = [v.x for v in seen], [v.y for v in seen]
unit = (max(xs) - min(xs)) / 408  # metres per pixel, with a margin at both sides
cam.ortho_scale = unit * 600
co.location = co.matrix_world @ Vector(
    ((max(xs) + min(xs)) / 2, (max(ys) + min(ys)) / 2 - 6 * unit, 0)
)
world = bpy.data.worlds.new("w")
sc.world = world
world.use_nodes = True
bg = world.node_tree.nodes["Background"]
bg.inputs[0].default_value = srgb("eef3f6")
bg.inputs[1].default_value = 0.8
sun = bpy.data.lights.new("s", "SUN")
sun.angle = math.radians(5)
sun.color = (1, 0.95, 0.87)
so = bpy.data.objects.new("s", sun)
sc.collection.objects.link(so)
lamps = []
for x, y in ((3.3, 2.1), (9.1, 2.6), (3.6, 6.2), (8.9, 6.2)):
    l = bpy.data.lights.new("l", "POINT")
    l.color = (1, 0.72, 0.42)
    l.shadow_soft_size = 0.16
    o = bpy.data.objects.new("l", l)
    o.location = (x, y, 1.75)
    sc.collection.objects.link(o)
    lamps.append(l)


def flatten(source, target):
    """Put the picture on the window colour, with shadows that fade out before its edges."""
    picture = Image.open(source)
    w, h = picture.size
    edge = Image.new("L", (w, h))
    edge.putdata(
        [
            min(255, int(min(x, w - 1 - x, y, h - 1 - y) * 255 / 14))
            for y in range(h)
            for x in range(w)
        ]
    )
    # The faintest shadow covers the whole ground, which would show as a grey rectangle.
    solid = picture.getchannel("A").point([max(0, round((a - 6) * 255 / 249)) for a in range(256)])
    picture.putalpha(ImageChops.multiply(solid, edge))
    paper = Image.new("RGBA", (w, h), PAPER)
    paper.alpha_composite(picture)
    paper.convert("RGB").save(target, quality=88, subsampling=0, optimize=True)


for name, (rise, life, day) in frames.items():
    if only and name not in only:
        continue
    for o in temp:
        bpy.data.objects.remove(o, do_unlink=True)
    temp.clear()
    top = 0.014 + (FULL - 0.014) * rise
    walls(top)
    doors(top)
    furniture(life)
    trees(life)
    a = math.radians(205 + day * 50)
    e = math.radians(50 - 8 * abs(day))
    s = Vector((math.cos(a) * math.cos(e), math.sin(a) * math.cos(e), math.sin(e)))
    so.rotation_euler = s.to_track_quat("Z", "Y").to_euler()
    sun.energy = 2.5 - 0.35 * life
    for l in lamps:
        l.energy = 20 * max(0, life * 2 - 1)
    raw = Path(bpy.app.tempdir) / f"{name}.png"
    sc.render.filepath = str(raw)
    bpy.ops.render.render(write_still=True)
    flatten(raw, out / f"{name}.jpg")
