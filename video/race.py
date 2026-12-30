"""The 3D race. blender -b --factory-startup -P race.py -- OUT_DIR FIRST LAST [STEP]
Every bar grows in proportion to its measured value, from one baseline, one scale per test."""
import bpy, math, random, sys
from mathutils import Vector

OUT, FIRST, LAST = sys.argv[sys.argv.index("--") + 1:][:3]
STEP = int((sys.argv[sys.argv.index("--") + 1:] + ["1"])[3])
FPS, INTRO, TEST, OUTRO = 30, 90, 150, 165
LEN = 15.0
# title, unit, values by lane, verdict (medians of results/, Unix socket). The video posted on 30 December had
# 2.0x axum for twenty queries, with one Sync per request against one per query: that is corrected here.
TESTS = [
    ("One query, one row", "requests per second   |   PostgreSQL 18, two server cores", dict(dust=70396, axum=58887, vortex=29011), "1.2x axum, 2.4x vortex"),
    ("Twenty queries per request", "requests per second   |   one Sync per query on both sides", dict(dust=4710, axum=3859), "1.2x axum"),
    ("Fortunes: query, sort, HTML", "requests per second   |   server-rendered page", dict(dust=51540, axum=48882, vortex=29171), "1.1x axum, 1.8x vortex"),
    ("JSON, no database", "requests per second   |   where vortex is ahead", dict(dust=90957, vortex=102928), "vortex leads, 1.1x"),
]
END = INTRO + TEST * len(TESTS) + OUTRO
C = {"dust": (0.78, 0.045, 0.06, 1), "axum": (0.04, 0.24, 0.78, 1), "vortex": (0.16, 0.42, 0.62, 1)}
NAME = {"dust": "BlooDust", "axum": "axum", "vortex": "vortex"}

bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.render.engine = "BLENDER_EEVEE"
sc.render.resolution_x, sc.render.resolution_y, sc.render.fps = 1920, 1080, FPS
sc.eevee.taa_render_samples = 24
sc.eevee.use_raytracing = True
sc.view_settings.view_transform = "Standard"
sc.render.image_settings.file_format = "JPEG"
sc.render.image_settings.quality = 95
w = sc.world = bpy.data.worlds.new("w")
w.use_nodes = True
next(n for n in w.node_tree.nodes if n.type == "BACKGROUND").inputs[0].default_value = (0.0012, 0.0015, 0.003, 1)


def mat(name, color, emit=0.0, rough=0.4, metal=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    b.inputs["Base Color"].default_value = color
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    b.inputs["Emission Color"].default_value = color
    b.inputs["Emission Strength"].default_value = emit
    return m


INK = mat("ink", (0.92, 0.93, 0.96, 1), 0.9)
SOFT = mat("soft", (0.42, 0.45, 0.52, 1), 0.7)
BAR = {k: mat(k, v, 0.55, 0.25, 0.1) for k, v in C.items()}
HOT = {k: mat(k + "hot", tuple(min(1, x * 1.25 + 0.05) for x in v[:3]) + (1,), 1.15) for k, v in C.items()}
FLOOR = mat("floor", (0.012, 0.014, 0.02, 1), 0, 0.22, 0.4)
LINE = mat("line", (0.05, 0.06, 0.085, 1), 0.5)
FONT = {k: bpy.data.fonts.load("C:/Windows/Fonts/" + f) for k, f in {"b": "segoeuib.ttf", "s": "seguisb.ttf"}.items()}


def add(ob):
    sc.collection.objects.link(ob)
    return ob


def text(body, size, m, align="LEFT", font="b", depth=0.0):
    cu = bpy.data.curves.new("t", "FONT")
    cu.body, cu.size, cu.font, cu.align_x, cu.extrude = body, size, FONT[font], align, depth * size
    cu.materials.append(m)
    ob = add(bpy.data.objects.new("t", cu))
    ob.rotation_euler = (math.pi / 2, 0, 0)
    return ob


def box(name, m, dims, bevel=0.0):
    """A box from x=0 to dims.x, centred in y, standing on z=0."""
    x, y, z = dims
    v = [(a * x, (b - .5) * y, c * z) for a in (0, 1) for b in (0, 1) for c in (0, 1)]
    me = bpy.data.meshes.new(name)
    me.from_pydata(v, [], [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)])
    me.materials.append(m)
    ob = add(bpy.data.objects.new(name, me))
    if bevel:
        mod = ob.modifiers.new("b", "BEVEL")
        mod.width, mod.segments = bevel, 3
    return ob


floor = box("floor", FLOOR, (900, 900, 0.1))
floor.location = (-450, 0, -0.1)
for i in range(-8, 33):
    ln = box("gx", LINE, (0.02, 60, 0.004)); ln.location = (i * 1.5, 0, 0)
for i in range(-14, 15):
    ln = box("gy", LINE, (90, 0.02, 0.004)); ln.location = (-35, i * 2.0, 0)

for loc, energy, size, col in [((4, -12, 12), 1500, 8, (1, 1, 1)), ((-8, 6, 7), 700, 4, C["dust"][:3]), ((24, 6, 7), 700, 4, C["axum"][:3])]:
    li = bpy.data.lights.new("l", "AREA"); li.energy, li.size, li.color, li.specular_factor = energy, size, col, 0.0
    o = add(bpy.data.objects.new("l", li)); o.location = loc
    o.rotation_euler = (Vector((8, 0, 0)) - o.location).to_track_quat("-Z", "Y").to_euler()

cam = add(bpy.data.objects.new("cam", bpy.data.cameras.new("cam")))
cam.data.lens = 32
sc.camera = cam

def hud(ob, x, y):
    """Fixed to the camera, so it stays readable in every shot."""
    ob.parent, ob.rotation_euler, ob.location = cam, (0, 0, 0), (x, y, -10)


LANE_Y = {"dust": 2.4, "axum": -0.8, "vortex": -4.0}
lanes = {}
for k, y in LANE_Y.items():
    bar = box(k, BAR[k], (1, 1.25, 0.9)); bar.location = (0, y, 0)
    head = box(k + "h", HOT[k], (0.34, 1.45, 1.1), 0.09)
    name = text(NAME[k], 0.8, INK, "RIGHT"); name.location = (-0.45, y - 0.3, 0.12)
    val = text("", 0.95, INK); sparks = []
    rnd = random.Random(k)
    for _ in range(46):
        s = box("s", HOT[k], (0.09, 0.09, 0.09)); sparks.append((s, [rnd.random() for _ in range(5)]))
    lanes[k] = dict(y=y, bar=bar, head=head, name=name, val=val, sparks=sparks)
title = text("", 0.56, INK); unit = text("", 0.25, SOFT, font="s"); verdict = text("", 0.58, INK, "RIGHT")
big = {"dust": text("Bloo", 3.4, INK, "RIGHT"), "axum": text("Dust", 3.4, INK)}
orb = {k: box(k + "o", HOT["dust"], (0.5, 0.5, 0.5), 0.1) for k in big}
sub = text("A PostgreSQL-native web server engine for Blood", 0.72, SOFT, "CENTER", "s")
outro = [
    (text("On a real site", 0.8, SOFT, font="s"), 0, 6.6, None),
    (text("89,377 reads from real visits", 1.35, INK), 6, 4.9, "dust"),
    (text("0 different answers, 32% less CPU", 1.35, INK), 20, 3.0, "dust"),
    (text("Mirrored next to the engine that serves it today, on the live database, read only.", 0.52, SOFT, font="s"), 36, 1.75, None),
    (text("Benchmarks: shared 6-vCPU server, medians, not official TechEmpower. vortex patched to start on this kernel.", 0.52, SOFT, font="s"), 42, 0.95, None),
    (text("github.com/Makto94/bloodust", 0.62, INK, font="s"), 50, 0.12, None),
]
marks = [box("m", HOT["dust"], (0.34, 0.34, 1.0), 0.05) for _ in range(2)]


def ease(x):
    x = max(0.0, min(1.0, x)); return x * x * (3 - 2 * x)


def back(x):
    x = max(0.0, min(1.0, x)); return 1 + 2.2 * (x - 1) ** 3 + 1.2 * (x - 1) ** 2


def show(ob, on, scale=1.0):
    ob.hide_render = not on or scale <= 0.001
    if on: ob.scale = (max(scale, 0.001),) * 3


def look(pos, target, roll=0.0):
    cam.location = pos
    q = (Vector(target) - Vector(pos)).to_track_quat("-Z", "Y")
    cam.rotation_euler = q.to_euler(); cam.rotation_euler.rotate_axis("Z", roll)


def mix(a, b, t): return tuple(x + (y - x) * t for x, y in zip(a, b))


def state(f):
    k = (f - INTRO) // TEST
    intro, end = f < INTRO, k >= len(TESTS)
    race = not intro and not end
    for ob in (title, unit): show(ob, race)
    show(verdict, False)
    for n, L in lanes.items():
        for ob in (L["bar"], L["head"], L["name"], L["val"]): show(ob, race and n in TESTS[k][2])
        for s, _ in L["sparks"]: show(s, False)
    for ob in list(big.values()) + [sub] + list(orb.values()): show(ob, intro)
    for ob, *_ in outro: show(ob, end)
    for m in marks: show(m, end)

    if intro:
        t = f / FPS
        hit = ease(f / 24)
        for n, side in (("dust", -1), ("axum", 1)):
            o = orb[n]; o.location = (8 + side * (14 * (1 - hit) + 0.35) - 0.25, 0, 3.1 + 1.6 * math.sin(math.pi * hit))
            o.rotation_euler = (t * 5, side * t * 7, 0); show(o, f < 26)
            p = back((f - 24) / 14); big[n].location = (8.4 + side * (-0.12 + 1.5 * (1 - p)), 0, 2.2); show(big[n], f >= 24, p)
            for s, r in lanes["dust" if side < 0 else "vortex"]["sparks"]:
                a = (f - 24) / FPS; ang = r[0] * 6.283; v = 3 + 9 * r[1]
                s.location = (8 + math.cos(ang) * v * a, -1 - 4 * r[2] * a, max(0.05, 3.1 + math.sin(ang) * v * a - 5 * a * a))
                s.rotation_euler = (a * 9 * r[3], a * 7, 0); show(s, 0 <= a < 1.3, 1.6 * (1 - a / 1.3))
        sub.location = (8, 0, 0.75); show(sub, f >= 40, back((f - 40) / 12))
        shake = 0.25 * math.exp(-max(0, f - 24) / 5) * math.sin(f * 2.3) if f >= 24 else 0
        look(mix((8 - 5, -20, 2.2), (8 + 2.5, -15.5, 3.6), ease(f / INTRO)), (8, 0, 3.0 + shake), shake * 0.1)
        return
    if race:
        u = f - INTRO - k * TEST
        ti, un, values, ve = TESTS[k]
        # The bars grow for 80 frames, at the same moment on the same scale, then stay at the measured value.
        p = max(0.0, min(1.0, (u - 14) / 80)); p = p + 0.12 * math.sin(math.pi * p) * (1 - p)
        retract = 1 - ease((u - (TEST - 7)) / 7)
        top = max(values.values()); heads = {}
        for n, v in values.items():
            L = lanes[n]; x = max(0.02, LEN * v / top * p * retract); heads[n] = x
            L["bar"].scale = (x, 1, 1)
            L["head"].location = (x - 0.17, L["y"], 0)
            L["val"].data.body = f"{round(v * min(1, p)):,}"
            L["val"].location = (x - 0.2, L["y"], 1.32)
            show(L["val"], u > 12 and retract > 0.6)
            speed = v / top
            for s, r in L["sparks"]:
                life = 0.35 + 0.4 * r[1]; a = ((u / FPS + r[0] * life) % life)
                on = 16 < u < 94 and r[4] < 0.25 + 0.75 * speed
                s.location = (x - (4 + 9 * speed) * a * (0.4 + r[2]), L["y"] + (r[3] - .5) * (1.2 + 3 * a), 0.35 + 0.8 * r[1] + 3 * r[2] * a - 6 * a * a)
                s.rotation_euler = (a * 14, a * 9, r[0] * 6); show(s, on and s.location[2] > 0, 1.5 * (1 - a / life))
        q = back((u - 2) / 12)
        title.data.body, unit.data.body, verdict.data.body = ti, un, ve
        hud(title, -5.15 - 7 * (1 - ease((u - 2) / 12)), 2.35); hud(unit, -5.12 - 9 * (1 - ease((u - 5) / 12)), 1.93)
        hud(verdict, 5.15, 2.2); show(verdict, u >= 97, back((u - 97) / 11))
        lead = max(heads.values())
        side = 1 if k % 2 else -1
        chase = ((lead - 5.5, -13.5, 6.5), (lead + 0.2, -1.4, 1.5))
        hero = ((7.8 + side * 4.5 * (1 - (u - 78) / 72 * 0.8), -20.5, 12.5), (6.4, 0, 0.9))
        a = ease((u - 58) / 32)
        pos, tgt = mix(chase[0], hero[0], a), mix(chase[1], hero[1], a)
        st = 1 - ease(u / 14)            # whip in from the previous hero view
        if k: pos, tgt = mix(pos, (7.8, -20.5, 12.5), st), mix(tgt, (6.4, 0, 0.9), st)
        else: pos, tgt = mix(pos, (10.5, -15.5, 3.6), st), mix(tgt, (8, 0, 3), st)
        hit = 0.16 * math.exp(-max(0, u - 97) / 4) * math.sin(u * 2.6) if u >= 97 else 0
        look(pos, (tgt[0], tgt[1], tgt[2] + hit), 0.05 * side * math.sin(math.pi * a))
        return
    u = f - INTRO - TEST * len(TESTS)
    for i, (ob, d, z, n) in enumerate(outro):
        e = ease((u - 6 - d) / 14); ob.location = (-1.6 + 8 * (1 - e), 0, z); show(ob, u >= 6 + d)
        if n: m = marks[i - 1]; m.location = (-2.35, 0, z - 0.02); show(m, u >= 6 + d, back((u - 6 - d) / 10))
    look(mix((5, -20.5, 5.2), (9.5, -18.0, 3.8), ease(u / OUTRO)), (7.8, 0, 3.1))


@bpy.app.handlers.persistent
def on_frame(scene, *_): state(scene.frame_current)


sc.render.use_lock_interface = True
bpy.app.handlers.frame_change_pre.append(on_frame)
sc.frame_start, sc.frame_end, sc.frame_step = int(FIRST), min(int(LAST), END - 1), STEP
sc.render.filepath = OUT.rstrip("/") + "/f####"
print("TOTAL", END)
bpy.ops.render.render(animation=True)
