"""The animation studio: blocky avatars, sets, faces, acting and camera, rendered with Blender (bpy).

Flat toon-shaded emission materials keep CPU rendering fast and noise-free (no GPU needed).
Drop a Roblox Studio export at assets/sets/<setting>.obj to replace a built-in set.
"""
import math, random
import bpy
import bmesh
from mathutils import Vector
from .config import ASSETS

_mats = {}
_tint = (1.0, 1.0, 1.0)

def _lin(c):
    return tuple(x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c)

def rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))

def mat(color, flat=False, image=None):
    key = (color, flat, _tint, image.name if image else None)
    if key in _mats:
        return _mats[key]
    m = bpy.data.materials.new("m")
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    em = nt.nodes.new("ShaderNodeEmission")
    base = tuple(c * t for c, t in zip(_lin(rgb(color)), _tint))
    col = nt.nodes.new("ShaderNodeRGB")
    col.outputs[0].default_value = (*base, 1)
    source = col.outputs[0]
    if image:
        tex = nt.nodes.new("ShaderNodeTexImage")
        tex.image = image
        mul = nt.nodes.new("ShaderNodeVectorMath"); mul.operation = "MULTIPLY"
        nt.links.new(tex.outputs["Color"], mul.inputs[0])
        mul.inputs[1].default_value = _tint
        source = mul.outputs[0]
    if flat:
        nt.links.new(source, em.inputs["Color"])
    else:
        geo = nt.nodes.new("ShaderNodeNewGeometry")
        dot = nt.nodes.new("ShaderNodeVectorMath"); dot.operation = "DOT_PRODUCT"
        nt.links.new(geo.outputs["Normal"], dot.inputs[0])
        dot.inputs[1].default_value = Vector((-0.4, -0.75, 0.55)).normalized()
        rng = nt.nodes.new("ShaderNodeMapRange")
        rng.interpolation_type = "STEPPED"          # two-tone cel shading
        rng.inputs["Steps"].default_value = 1
        rng.inputs["From Min"].default_value = -0.1
        rng.inputs["From Max"].default_value = 0.6
        rng.inputs["To Min"].default_value = 0.68
        rng.inputs["To Max"].default_value = 1.04
        nt.links.new(dot.outputs["Value"], rng.inputs["Value"])
        sc = nt.nodes.new("ShaderNodeVectorMath"); sc.operation = "SCALE"
        nt.links.new(source, sc.inputs[0])
        nt.links.new(rng.outputs["Result"], sc.inputs["Scale"])
        nt.links.new(sc.outputs[0], em.inputs["Color"])
    nt.links.new(em.outputs[0], out.inputs["Surface"])
    _mats[key] = m
    return m

def obj(name, mesh, color, parent=None, loc=(0, 0, 0), flat=False):
    o = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(o)
    mesh.materials.append(mat(color, flat))
    o.location = loc
    if parent:
        o.parent = parent
    return o

def empty(parent=None, loc=(0, 0, 0)):
    o = bpy.data.objects.new("e", None)
    bpy.context.scene.collection.objects.link(o)
    o.location = loc
    if parent:
        o.parent = parent
    return o

def box(size, color, parent=None, loc=(0, 0, 0), bevel=0.0, flat=False):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1)
    bmesh.ops.scale(bm, vec=size, verts=bm.verts)
    if bevel:
        bmesh.ops.bevel(bm, geom=list(bm.edges), offset=bevel, segments=3, affect="EDGES", profile=0.5)
    me = bpy.data.meshes.new("b")
    bm.to_mesh(me)
    bm.free()
    return obj("b", me, color, parent, loc, flat)

def poly(points, color, parent, loc):
    """Flat shape in the XZ plane, facing the camera."""
    me = bpy.data.meshes.new("p")
    me.from_pydata([(x, 0, z) for x, z in points], [], [list(range(len(points)))])
    return obj("p", me, color, parent, loc, flat=True)

def disc(rx, rz, color, parent, loc):
    return poly([(rx * math.cos(a), rz * math.sin(a)) for a in (i / 20 * 2 * math.pi for i in range(20))], color, parent, loc)

def arc(width, depth, thick, color, parent, loc):
    """Smile (depth>0) or frown (depth<0)."""
    xs = [-width / 2 + width * i / 10 for i in range(11)]
    curve = lambda x: -depth * (1 - (2 * x / width) ** 2)
    pts = [(x, curve(x)) for x in xs] + [(x, curve(x) + thick) for x in reversed(xs)]
    return poly(pts, color, parent, loc)

def rounded_cylinder(radius, height, bevel, color, parent, loc):
    """The rounded drum-shaped head."""
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=40, radius1=radius, radius2=radius, depth=height)
    rims = [e for e in bm.edges if len(e.link_faces) == 2 and e.calc_face_angle() > 1.0]
    bmesh.ops.bevel(bm, geom=rims, offset=bevel, segments=5, affect="EDGES", profile=0.5)
    for f in bm.faces:
        f.smooth = True
    me = bpy.data.meshes.new("h")
    bm.to_mesh(me)
    bm.free()
    return obj("h", me, color, parent, loc)

class Avatar:
    INK = "#1b1b22"

    def __init__(self, c):
        self.root = empty()
        self.body = empty(self.root)
        skin, shirt, pants = c["skin"], c["shirt"], c["pants"]
        shadow = disc(1.35, 0.8, "#4a4a52", self.root, (0, 0, 0.012))
        shadow.rotation_euler = (math.pi / 2, 0, 0)
        self.legs, self.arms = [], []
        for side in (-1, 1):            # solid block legs, side by side
            hip = empty(self.body, (side * 0.5, 0, 2.0))
            box((0.99, 1.0, 2.0), pants, hip, (0, 0, -1.0), 0.035)
            self.legs.append(hip)
            sh = empty(self.body, (side * 1.5, 0, 3.75))   # solid block arms, flush with the torso
            box((0.99, 1.0, 1.45), shirt, sh, (0, 0, -0.475), 0.035)
            box((0.99, 1.0, 0.56), skin, sh, (0, 0, -1.47), 0.035)
            self.arms.append(sh)
        box((2.0, 1.02, 2.0), shirt, self.body, (0, 0, 3.0), 0.035)
        self.head = empty(self.body, (0, 0, 4.0))
        h = self.head
        rounded_cylinder(0.72, 1.36, 0.3, skin, h, (0, 0, 0.7))
        self._hair(c)
        fy = -0.735
        self.eyes, self.brows = [], []
        for side in (-1, 1):
            e = empty(h, (side * 0.25, fy, 0.86))
            disc(0.1, 0.17, self.INK, e, (0, 0, 0))
            disc(0.03, 0.04, "#ffffff", e, (0.03, -0.006, 0.065))
            self.eyes.append(e)
            self.brows.append(box((0.3, 0.03, 0.065), self.INK, h, (side * 0.25, fy - 0.01, 1.17), flat=True))
        mz = 0.42
        self.mouths = {
            "smile": arc(0.62, 0.17, 0.075, self.INK, h, (0, fy, mz + 0.06)),
            "frown": arc(0.5, -0.14, 0.075, self.INK, h, (0, fy, mz - 0.06)),
            "flat": box((0.36, 0.03, 0.07), self.INK, h, (0, fy, mz), flat=True),
            "open": empty(h, (0, fy - 0.004, mz)),
        }
        disc(0.25, 0.2, "#4a1620", self.mouths["open"], (0, 0, 0))
        disc(0.15, 0.07, "#ee6f7c", self.mouths["open"], (0, -0.004, -0.1))
        self.tears = [disc(0.06, 0.11, "#5fc4ff", h, (s * 0.27, fy - 0.02, 0.6)) for s in (-1, 1)]
        self._accessory(c)

    def _hair(self, c):
        h, col, kind = self.head, c["hair_color"], c["hair"]
        if kind == "bald":
            return
        if kind == "cap":
            box((1.62, 1.46, 0.45), col, h, (0, 0, 1.45), 0.18)
            box((1.0, 0.6, 0.12), col, h, (0, -0.88, 1.31), 0.04)
            return
        box((1.62, 1.48, 0.42), col, h, (0, 0.03, 1.48), 0.17)
        box((1.62, 0.4, 0.9), col, h, (0, 0.6, 1.05), 0.12)
        if kind == "long":
            box((1.7, 0.4, 1.5), col, h, (0, 0.62, 0.45), 0.15)
            for s in (-1, 1):
                box((0.24, 0.9, 1.6), col, h, (s * 0.83, 0.1, 0.65), 0.09)
        if kind == "spiky":
            for i, x in enumerate((-0.55, -0.18, 0.18, 0.55)):
                box((0.3, 0.5, 0.55), col, h, (x, -0.1, 1.77), 0.07).rotation_euler = (0, (i - 1.5) * 0.3, 0)
        if kind == "ponytail":
            box((0.5, 0.5, 1.3), col, h, (0.75, 0.7, 0.75), 0.2).rotation_euler = (0, -0.4, 0)
        if kind == "bun":
            box((0.75, 0.75, 0.6), col, h, (0, 0.25, 1.88), 0.28)

    def _accessory(self, c):
        h, kind = self.head, c["accessory"]
        if kind == "glasses":
            for s in (-1, 1):
                for dz, dx, sx, sz in ((0.23, 0, 0.46, 0.05), (-0.23, 0, 0.46, 0.05), (0, -0.23, 0.05, 0.46), (0, 0.23, 0.05, 0.46)):
                    part = box((sx * 0.9, 0.04, sz * 0.8), "#222228", h, (s * 0.27 + dx * 0.85, -0.775, 0.86 + dz * 0.85), flat=True)
                    if "noink" in bpy.data.collections:
                        bpy.data.collections["noink"].objects.link(part)
        elif kind == "crown":
            box((1.0, 1.0, 0.22), "#ffcf33", h, (0, 0, 1.8), 0.02)
            for x in (-0.38, 0, 0.38):
                box((0.2, 0.2, 0.35), "#ffcf33", h, (x, -0.4, 2.02), 0.03)
        elif kind == "helmet":
            box((1.75, 1.6, 0.62), "#4f6b3a", h, (0, 0, 1.52), 0.28)
        elif kind == "cape":
            box((2.1, 0.12, 3.0), "#d62f3d", self.body, (0, 0.68, 2.35), 0.04).rotation_euler = (0.12, 0, 0)
        elif kind == "tie":
            box((0.26, 0.04, 1.2), "#b3202e", self.body, (0, -0.53, 3.2), 0.01)
        elif kind == "bow":
            for s in (-1, 1):
                box((0.45, 0.2, 0.35), "#ff4f9a", h, (s * 0.27 + 0.4, -0.45, 1.8), 0.09).rotation_euler = (0, s * 0.35, 0)

    def pose(self, t, age, x, emotion, action, speaking, mouth, phase):
        r = self.root
        r.location = (x, 0, 0)
        r.rotation_euler = (0, 0, -0.22 * x / 2.6)
        bob = 0.035 * math.sin(t * 2.4 + phase)
        arm = [[0.0, -0.06], [0.0, 0.06]]   # per arm: (pitch about X, roll about Y)
        leg = [0.0, 0.0]
        head = [0.0, 0.035 * math.sin(t * 1.1 + phase), 0.0]
        lean, z = 0.0, 0.0
        if speaking:
            head[0] += 0.07 * math.sin(t * 9)
        a = action if speaking else "idle"
        if a == "talk":
            i = int(phase * 7) % 2
            arm[i][0] = 0.55 + 0.25 * math.sin(t * 5)
        elif a == "wave":
            arm[1] = [0.0, -2.55 + 0.35 * math.sin(t * 11)]
        elif a == "point":
            arm[1 if x <= 0 else 0][0] = 1.5 * min(1, age * 5)
            lean = 0.08
        elif a == "jump":
            z = abs(math.sin(age * 5.5)) * 0.8 if age < 1.6 else 0
            arm = [[0, 2.4], [0, -2.4]]
        elif a == "shake":
            r.location.x += 0.05 * math.sin(t * 40)
            arm = [[0.9, -0.3], [0.9, 0.3]]
        elif a == "laugh":
            lean = -0.09
            z = abs(math.sin(t * 13)) * 0.09
            arm = [[0.5, -0.35], [0.5, 0.35]]
        elif a == "cheer":
            arm = [[0, 2.7 + 0.2 * math.sin(t * 10)], [0, -2.7 - 0.2 * math.sin(t * 10)]]
        elif a in ("enter", "exit", "step_forward"):
            p = min(1, age / 1.0)
            if a == "enter":
                r.location.x = x + (1 - p) * (5 if x >= 0 else -5)
            elif a == "exit":
                r.location.x = x + p * (6 if x >= 0 else -6)
            else:
                r.location.y = -1.3 * p
            if p < 1:
                s = math.sin(age * 11) * 0.65
                leg = [s, -s]
                arm[0][0], arm[1][0] = -s, s
        elif a == "fall":
            p = min(1, age * 2.2)
            lean = -1.25 * p
            arm = [[2.2 * p, -0.2], [2.2 * p, 0.2]]
        if emotion == "sad" or emotion == "crying":
            head[0] += 0.16
        if emotion == "crying" and speaking:
            arm = [[1.9, 0.45], [1.9, -0.45]]
        self.body.location = (0, 0, z + bob)
        self.body.rotation_euler = (lean, 0, 0)
        for o, (rx, ry) in zip(self.arms, arm):
            o.rotation_euler = (-rx, ry, 0)
        for o, rx in zip(self.legs, leg):
            o.rotation_euler = (rx, 0, 0)
        self.head.rotation_euler = head
        self._face(t, emotion, speaking, mouth, phase)

    def _face(self, t, emotion, speaking, mouth, phase):
        blink = 0.1 if (t + phase * 3) % 3.3 < 0.13 else 1.0
        wide = {"surprised": 1.3, "scared": 1.25, "angry": 0.8, "smug": 0.6, "happy": 0.95}.get(emotion, 1.0)
        for e in self.eyes:
            e.scale = (1.15 if wide > 1 else 1, 1, wide * blink)
        tilt, lift = {"angry": (0.42, -0.06), "sad": (-0.3, 0.02), "crying": (-0.38, 0.02), "surprised": (0, 0.15),
                      "scared": (-0.28, 0.13), "smug": (0.18, 0.02), "happy": (-0.05, 0.05)}.get(emotion, (0, 0))
        for side, b in zip((-1, 1), self.brows):
            b.location.z = 1.17 + lift
            b.rotation_euler = (0, side * -tilt, 0)
        rest = {"happy": "smile", "smug": "smile", "sad": "frown", "crying": "frown", "angry": "frown",
                "surprised": "open", "scared": "open"}.get(emotion, "flat")
        show = "open" if speaking and mouth > 0.12 else rest
        if speaking and mouth <= 0.12 and rest == "open":
            show = "flat"
        for k, m in self.mouths.items():
            hidden = k != show
            for o in [m, *m.children]:
                o.hide_render = hidden
        self.mouths["open"].scale = (0.8 + 0.25 * mouth, 1, 0.35 + 0.85 * mouth) if speaking else (0.65, 1, 0.9)
        for i, tear in enumerate(self.tears):
            tear.hide_render = emotion != "crying"
            tear.location.z = 0.68 - ((t * 0.9 + i * 0.4) % 0.6)

# ------------------------------------------------------------------ sets
def _tree(x, y):
    box((0.8, 0.8, 3), "#7a5236", loc=(x, y, 1.5))
    box((3, 3, 2.4), "#3f9e4d", loc=(x, y, 4), bevel=0.6)

def _window(x, z, y, glass):
    box((2.4, 0.1, 2.4), "#ffffff", loc=(x, y, z))
    box((2.0, 0.12, 2.0), glass, loc=(x, y - 0.03, z), flat=True)
    box((0.12, 0.14, 2.0), "#ffffff", loc=(x, y - 0.05, z))
    box((2.0, 0.14, 0.12), "#ffffff", loc=(x, y - 0.05, z))

def _import_obj(path):
    before = set(bpy.data.objects)
    bpy.ops.wm.obj_import(filepath=str(path))
    for o in set(bpy.data.objects) - before:
        for slot in o.material_slots:
            old, image, color = slot.material, None, "#b0b0b0"
            if old and old.use_nodes:
                for n in old.node_tree.nodes:
                    if n.type == "TEX_IMAGE" and n.image:
                        image = n.image
                    if n.type == "BSDF_PRINCIPLED":
                        c = n.inputs["Base Color"].default_value
                        color = "#%02x%02x%02x" % tuple(int(255 * max(0, min(1, v)) ** (1 / 2.2)) for v in c[:3])
            slot.material = mat(color, False, image)

def build_set(setting, night, rng):
    sky = "#1a2347" if night else "#8fd0ff"
    glass = "#ffd978" if night else "#bfe6ff"
    custom = ASSETS / "sets" / f"{setting}.obj"
    if custom.exists():
        _import_obj(custom)
        return sky
    indoor = {"home": ("#b98a5e", "#f2d9b1"), "poor_house": ("#8a6b4f", "#a39a86"), "mansion": ("#e8e0d0", "#7a2f45"),
              "classroom": ("#c9a06b", "#cfe8d5"), "haunted_house": ("#4a3a30", "#4d4560"), "shop": ("#d7d7dd", "#ffd6a0")}
    if setting in indoor:
        floor, wall = indoor[setting]
        box((40, 40, 0.2), floor, loc=(0, 0, -0.1))
        box((40, 0.4, 16), wall, loc=(0, 5.2, 8))
        box((40, 0.5, 0.5), "#ffffff" if setting != "haunted_house" else "#2e2835", loc=(0, 4.95, 0.25))
        for x in (-5, 5):
            _window(x, 6.3, 4.95, glass)
        if setting == "home":
            box((5, 1.4, 1.6), "#d9594c", loc=(0, 4, 0.8), bevel=0.25)
            box((5, 0.6, 1.6), "#c44c41", loc=(0, 4.6, 2.0), bevel=0.2)
            box((1.6, 0.1, 1.2), "#5a8f6b", loc=(0, 4.9, 6.2))
        elif setting == "poor_house":
            for _ in range(9):
                box((rng.uniform(0.4, 1.3), 0.06, 0.1), "#5e564a", loc=(rng.uniform(-6, 6), 4.95, rng.uniform(1, 8))).rotation_euler = (0, rng.uniform(-1, 1), 0)
            box((2.2, 1.2, 1.3), "#7a5236", loc=(2.6, 4, 0.65))
            box((1.0, 1.0, 1.0), "#c9a56a", loc=(-3, 4, 0.5))
        elif setting == "mansion":
            for x in (-7.5, -2.5, 2.5, 7.5):
                box((0.9, 0.9, 16), "#f4efe2", loc=(x, 4.6, 8), bevel=0.2)
            box((2.6, 0.2, 3.2), "#e0b23c", loc=(0, 4.9, 6.4))
            box((2.1, 0.24, 2.7), "#33506e", loc=(0, 4.86, 6.4))
            box((4, 9, 0.04), "#a3243b", loc=(0, 0, 0.02))
        elif setting == "classroom":
            box((6, 0.15, 3.4), "#ffffff", loc=(0, 4.95, 5.8))
            box((5.6, 0.17, 3.0), "#2f5d46", loc=(0, 4.92, 5.8))
            for x in (-3.6, 0, 3.6):
                box((2.2, 1.2, 0.2), "#a8753f", loc=(x, 3.4, 1.7))
                box((0.2, 0.2, 1.7), "#555560", loc=(x, 3.4, 0.85))
        elif setting == "haunted_house":
            box((3, 0.2, 6), "#241c22", loc=(0, 4.95, 3))
            for x in (-1.0, 1.0):
                disc(0.14, 0.14, "#ffe14a", None, (x * 0.35, 4.8, 4.4))
            for x in (-4, 4):
                box((0.25, 0.25, 1.2), "#e8e2d0", loc=(x, 3.5, 0.6))
                box((0.15, 0.15, 0.3), "#ffb020", loc=(x, 3.5, 1.35), flat=True)
        elif setting == "shop":
            box((9, 1.2, 1.7), "#4a78c2", loc=(0, 3.8, 0.85), bevel=0.08)
            for z in (4.2, 6):
                box((7, 0.8, 0.2), "#8b5a36", loc=(0, 4.7, z))
                for i in range(9):
                    box((0.45, 0.45, rng.uniform(0.6, 1.2)), rng.choice(["#e8504a", "#46b36b", "#f2c230", "#8a5fd1"]), loc=(-3.2 + i * 0.8, 4.6, z + 0.6), bevel=0.08)
        return sky
    ground = {"school_yard": "#77c25a", "street": "#9a9aa4", "military_base": "#b59a6a", "rooftop": "#7d7f8a"}[setting]
    box((60, 60, 0.2), ground, loc=(0, 8, -0.1))
    if setting == "school_yard":
        box((16, 2, 8), "#d8735a", loc=(0, 14, 4))
        box((3, 0.2, 4), "#6b4330", loc=(0, 12.9, 2))
        for x in (-5.5, -3, 3, 5.5):
            _window(x, 4.8, 12.9, glass)
        _tree(-7, 7); _tree(7, 8)
    elif setting == "street":
        for i, x in enumerate((-10, -5, 0, 5, 10)):
            hgt = rng.uniform(7, 13)
            box((4.4, 2, hgt), ["#e0a458", "#7fa7c9", "#c97b84", "#9cbf8a", "#b9a6d3"][i], loc=(x, 13, hgt / 2))
            for z in range(3, int(hgt) - 1, 3):
                _window(x, z, 11.9, glass)
        box((60, 0.3, 0.2), "#e9e9ee", loc=(0, 6, 0.1))
    elif setting == "military_base":
        for x in (-7, 7):
            box((5, 4, 4), "#5d7040", loc=(x, 12, 2), bevel=1.2)
        for i in range(-10, 11):
            box((0.25, 0.25, 2.4), "#6f6a5c", loc=(i * 1.2, 8, 1.2))
        box((26, 0.15, 0.2), "#6f6a5c", loc=(0, 8, 2.0))
        box((0.2, 0.2, 9), "#c8c8c8", loc=(0, 11, 4.5))
        box((2.6, 0.1, 1.6), "#3b7dd8", loc=(1.4, 11, 8.1))
    elif setting == "rooftop":
        box((30, 0.6, 1.6), "#5f616c", loc=(0, 6, 0.8))
        for i in range(-9, 10):
            hgt = rng.uniform(2, 9)
            box((2.4, 2, hgt), rng.choice(["#44507a", "#5b6aa0", "#39406b"]), loc=(i * 2.8, rng.uniform(22, 30), hgt / 2 - 1))
            for _ in range(3):
                box((0.5, 0.1, 0.6), glass, loc=(i * 2.8 + rng.uniform(-0.7, 0.7), 20.9, rng.uniform(1, max(1.5, hgt - 1.5))), flat=True)
    if night:
        disc(1.3, 1.3, "#f5f1d0", None, (6, 34, 19))
    else:
        for x, z in ((-9, 17), (4, 21), (11, 15)):
            box((5, 1, 1.4), "#ffffff", loc=(x, 34, z), bevel=0.6, flat=True)
    return sky

# ------------------------------------------------------------------ scene, camera, render
def reset(width, height, samples):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    _mats.clear()
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    cy = sc.cycles
    cy.device, cy.samples, cy.use_adaptive_sampling, cy.use_denoising = "CPU", samples, False, False
    cy.max_bounces = 1
    sc.render.resolution_x, sc.render.resolution_y = width, height
    sc.render.image_settings.file_format = "JPEG"
    sc.render.image_settings.quality = 93
    sc.render.use_persistent_data = True
    sc.view_settings.view_transform = "Standard"
    cam = bpy.data.cameras.new("c")
    cam.sensor_fit, cam.sensor_height, cam.lens = "VERTICAL", 36, 55
    co = bpy.data.objects.new("c", cam)
    sc.collection.objects.link(co)
    sc.camera = co
    return sc, co

def ink_outlines(sc, thickness):
    """Bold black cartoon outlines (Blender Freestyle)."""
    sc.render.use_freestyle = True
    sc.render.line_thickness = thickness
    layer = sc.view_layers[0]
    layer.use_freestyle = True
    settings = layer.freestyle_settings
    settings.crease_angle = math.radians(120)
    lines = settings.linesets[0] if len(settings.linesets) else settings.linesets.new("ink")
    if lines.linestyle is None:
        lines.linestyle = bpy.data.linestyles.new("ink")
    lines.select_silhouette = lines.select_border = lines.select_crease = True
    noink = bpy.data.collections.new("noink")      # thin parts that ink would swallow
    sc.collection.children.link(noink)
    lines.select_by_collection = True
    lines.collection = noink
    lines.collection_negation = "EXCLUSIVE"
    lines.linestyle.color = (0.01, 0.01, 0.015)
    lines.linestyle.thickness = thickness

def set_sky(sc, color):
    w = bpy.data.worlds.new("w")
    sc.world = w
    w.use_nodes = True
    bg = w.node_tree.nodes["Background"]
    bg.inputs["Color"].default_value = (*_lin(rgb(color)), 1)

def positions(cast):
    xs = {1: [0.0], 2: [-2.15, 2.15], 3: [-4.1, 0.0, 4.1]}[len(cast)]
    return dict(zip(cast, xs))

def aim(cam, pos, target):
    cam.location = pos
    cam.rotation_euler = (Vector(target) - Vector(pos)).to_track_quat("-Z", "Y").to_euler()

def camera_for(cam, shot, focus_x, xs, age, length, first):
    tan_v = 18 / cam.data.lens
    tan_h = tan_v * 9 / 16
    push = 1 - 0.06 * min(1, age / max(length, 0.1))
    if shot == "wide" or focus_x is None:
        half = max(abs(x) for x in xs) + 2.2
        d = max(half / tan_h, 3.6 / tan_v) * push
        aim(cam, (0, -d, 4.6), (0, 0, 2.9))
        return
    if shot == "closeup":
        d, z = 1.95 / tan_h, 4.25
    else:
        d, z = 2.9 / tan_h, 3.6
    if first:                       # hook: fast punch-in during the first second
        push *= 1.0 + 0.55 * max(0, 1 - age / 0.7) ** 2
    d *= push
    aim(cam, (focus_x * 1.05, -d, z + 0.6), (focus_x, 0, z))

def render_video(story, timeline, outdir, vcfg, seed, frames=None):
    """Renders timeline frames to outdir/f00000.jpg ..."""
    global _tint
    chars = {c["id"]: c for c in story["characters"]}
    fps, cues = timeline["fps"], timeline["cues"]
    outdir.mkdir(parents=True, exist_ok=True)
    wanted = range(timeline["frames"]) if frames is None else frames
    built, sc, cam, avatars, xs = None, None, None, {}, {}
    for f in wanted:
        t = f / fps
        idx = max([i for i, c in enumerate(cues) if c["start"] <= t] or [0])
        cue = cues[idx]
        si = cue["scene"]
        if si != built:
            scene = story["scenes"][si]
            sc, cam = reset(vcfg["render_width"], vcfg["render_height"], vcfg["samples"])
            if vcfg.get("outlines", True):
                ink_outlines(sc, vcfg["render_width"] / 240)
            _tint = (0.55, 0.6, 0.88) if scene["night"] else (1.0, 1.0, 1.0)
            set_sky(sc, build_set(scene["setting"], scene["night"], random.Random(seed + si)))
            _tint = (0.8, 0.82, 0.98) if scene["night"] else (1.0, 1.0, 1.0)  # keep faces readable
            xs = positions(scene["cast"])
            avatars = {cid: Avatar(chars[cid]) for cid in scene["cast"]}
            built = si
        nxt = cues[idx + 1]["start"] if idx + 1 < len(cues) else timeline["duration"]
        age = max(0, t - cue["start"])
        for n, (cid, av) in enumerate(avatars.items()):
            mine = cue["speaker"] == cid
            history = [c for c in cues[:idx + 1] if c["scene"] == si]
            gone = any(c["speaker"] == cid and c["action"] == "exit" for c in history[:-1])
            own = [c for c in history if c["speaker"] == cid]
            emotion = cue["emotion"] if mine else (own[-1]["emotion"] if own else "neutral")
            if not mine and cue["emotion"] in ("surprised", "scared", "angry"):
                emotion = "surprised"
            speaking = mine and t <= cue["end"]
            av.pose(t, age, xs[cid], emotion, cue["action"] if mine else "idle", speaking or (mine and cue["action"] in ("exit", "fall", "step_forward")),
                    timeline["mouth"][f] if speaking else 0.0, n * 1.7 + 0.4)
            if gone:
                av.root.location.x = 60
        focus = xs.get(cue["speaker"])
        if focus is not None and cue["action"] in ("enter", "exit", "jump", "fall"):
            shot = "wide"
        else:
            shot = cue["shot"]
        camera_for(cam, shot, focus, list(xs.values()), age, nxt - cue["start"], idx == 0)
        sc.render.filepath = str(outdir / f"f{f:05d}.jpg")
        bpy.ops.render.render(write_still=True)

def render_thumbnail(story, path, vcfg, seed):
    global _tint
    scene = story["scenes"][-1]
    th = story["thumbnail"]
    c = next(c for c in story["characters"] if c["id"] == th["character"])
    sc, cam = reset(1080, 1920, 8)
    if vcfg.get("outlines", True):
        ink_outlines(sc, 1080 / 240)
    _tint = (1.0, 1.0, 1.0)
    set_sky(sc, build_set(scene["setting"], scene["night"], random.Random(seed)))
    av = Avatar(c)
    av.pose(0.7, 0.5, 0.0, th.get("emotion", "surprised"), "idle", False, 0, 0.4)
    av.arms[0].rotation_euler = (0, 2.3, 0)
    av.arms[1].rotation_euler = (0, -2.3, 0)
    d = 2.3 / (18 / cam.data.lens * 9 / 16)
    aim(cam, (0.6, -d, 4.9), (0, 0, 4.0))
    sc.render.filepath = str(path)
    bpy.ops.render.render(write_still=True)
