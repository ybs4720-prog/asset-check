"""Draws before/after pictures for the three example pairs, with the problems made visible.

    python examples/make_before_after.py      (needs Pillow; run make_examples.py first)

A plain render hides most of what asset-check reports: an unapplied scale looks the same
as an applied one, and Cycles renders both sides of a face. So each pair is rendered with
Workbench from the same camera, and the problem is drawn on top:

    crate    bounding box with the mesh size and the object scale, loose vertices as red dots
    lantern  face orientation (blue = points out, red = points in) and a UV checker texture
    sword    every edge drawn as a wire (triangle density), one flat colour per material
             slot, the size of the texture

Written to docs/: before_after_crate.png, before_after_lantern.png, before_after_sword.png
and before_after_all.png (the three stacked).

The script runs twice: with plain Python (the driver below) and once per .blend file inside
Blender to render it and measure it (``--render``).
"""
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DOCS = os.path.join(ROOT, "docs")
PAIRS = ["crate", "lantern", "sword"]

# camera per pair: location, point to look at, orthographic scale, resolution
CAMERAS = {
    "crate": ((1.55, -1.9, 1.25), (0.0, 0.0, 0.3), 1.75, (640, 640)),
    "lantern": ((0.55, -0.75, 0.42), (0.0, 0.0, 0.16), 0.46, (420, 420)),
    "sword": ((0.0, -2.0, 0.49), (0.0, 0.0, 0.49), 1.06, (300, 860)),
}


# ---------------------------------------------------------------------------
# inside Blender: render one file and measure what the overlay needs
# ---------------------------------------------------------------------------

def render(pair, blend_name, out_dir):
    import bmesh
    import bpy
    from bpy_extras.object_utils import world_to_camera_view
    from mathutils import Vector

    scene = bpy.context.scene
    obj = next(o for o in scene.objects if o.type == "MESH")
    loc, target, ortho, (res_x, res_y) = CAMERAS[pair]

    cam_data = bpy.data.cameras.new("BA_Cam")
    cam_data.type = "ORTHO"
    cam_data.ortho_scale = ortho
    cam = bpy.data.objects.new("BA_Cam", cam_data)
    scene.collection.objects.link(cam)
    cam.location = loc
    cam.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    scene.camera = cam

    scene.render.engine = "BLENDER_WORKBENCH"
    scene.render.resolution_x, scene.render.resolution_y = res_x, res_y
    scene.render.resolution_percentage = 100
    scene.render.film_transparent = False
    scene.render.image_settings.file_format = "PNG"
    scene.view_settings.view_transform = "Standard"
    shading = scene.display.shading
    shading.light = "STUDIO"
    shading.show_backface_culling = False
    shading.show_object_outline = False
    world = scene.world or bpy.data.worlds.new("BA_World")
    scene.world = world
    world.color = (0.82, 0.83, 0.85)
    bpy.context.view_layer.update()

    def to_px(co):
        v = world_to_camera_view(scene, cam, obj.matrix_world @ Vector(co))
        rx, ry = scene.render.resolution_x, scene.render.resolution_y
        return [round(v.x * rx, 1), round((1.0 - v.y) * ry, 1)]

    def shoot(name):
        path = os.path.join(out_dir, "%s_%s.png" % (blend_name, name))
        scene.render.filepath = path
        bpy.ops.render.render(write_still=True)
        return os.path.basename(path)

    me = obj.data
    info = {"pair": pair, "size": [res_x, res_y], "images": {}}

    if pair == "crate":
        shading.color_type = "MATERIAL"
        for mat in me.materials:
            mat.diffuse_color = (0.62, 0.42, 0.24, 1)
        info["images"]["main"] = shoot("main")
        used = {v for p in me.polygons for v in p.vertices}
        face_co = [me.vertices[i].co for i in used]
        lo = [min(c[k] for c in face_co) for k in range(3)]
        hi = [max(c[k] for c in face_co) for k in range(3)]
        corners = [(x, y, z) for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])]
        info["box"] = [to_px(c) for c in corners]
        cam_pos = obj.matrix_world.inverted() @ cam.location
        info["far"] = max(range(8), key=lambda i: (Vector(corners[i]) - cam_pos).length)
        info["mesh_size"] = [round(hi[k] - lo[k], 3) for k in range(3)]
        info["scale"] = [round(s, 3) for s in obj.scale]
        info["world_size"] = [round((hi[k] - lo[k]) * obj.scale[k], 3) for k in range(3)]
        in_edges = {v for e in me.edges for v in e.vertices}
        info["loose"] = [to_px(v.co) for v in me.vertices if v.index not in in_edges]

    elif pair == "lantern":
        # face orientation: which faces point the other way than Recalculate Outside says
        bm = bmesh.new()
        bm.from_mesh(me)
        before = [f.normal.copy() for f in bm.faces]
        bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
        inward = [f.index for f in bm.faces if f.normal.dot(before[f.index]) < 0]
        bm.free()
        attr = me.color_attributes.new("BA_Orientation", "BYTE_COLOR", "CORNER")
        bad = set(inward)
        for poly in me.polygons:
            col = (0.95, 0.12, 0.12, 1) if poly.index in bad else (0.12, 0.35, 0.95, 1)
            for li in poly.loop_indices:
                attr.data[li].color = col
        me.color_attributes.active_color = attr
        shading.color_type = "VERTEX" if "VERTEX" in {i.identifier for i in shading.bl_rna.properties["color_type"].enum_items} else "ATTRIBUTE"
        info["images"]["orientation"] = shoot("orientation")
        info["inward_faces"] = len(inward)
        info["faces"] = len(me.polygons)

        # UV checker on the material (in memory only, the file is not saved)
        checker = bpy.data.images.new("BA_Checker", 1024, 1024)
        checker.generated_type = "COLOR_GRID"
        mat = me.materials[0]
        tex = mat.node_tree.nodes.new("ShaderNodeTexImage")
        tex.image = checker
        mat.node_tree.nodes.active = tex
        info["uv_layers"] = len(me.uv_layers)
        if me.uv_layers:
            shading.color_type = "TEXTURE"
        else:
            shading.color_type = "SINGLE"          # nothing to map a texture with
            shading.single_color = (0.9, 0.1, 0.75)
        info["images"]["uv"] = shoot("uv")

    elif pair == "sword":
        palette = [(0.85, 0.85, 0.88, 1), (0.95, 0.65, 0.1, 1), (0.25, 0.75, 0.3, 1)]
        for i, mat in enumerate(me.materials):
            mat.diffuse_color = palette[i % len(palette)]
        shading.color_type = "MATERIAL"
        info["images"]["main"] = shoot("main")
        info["edges"] = [to_px(me.vertices[e.vertices[0]].co) + to_px(me.vertices[e.vertices[1]].co)
                         for e in me.edges]
        # close-up of pommel, grip and the bottom of the blade, same direction
        cam.location = (0.0, -2.0, 0.27)
        cam_data.ortho_scale = 0.56
        scene.render.resolution_x, scene.render.resolution_y = 440, 860
        bpy.context.view_layer.update()
        info["images"]["zoom"] = shoot("zoom")
        info["zoom_edges"] = [to_px(me.vertices[e.vertices[0]].co) + to_px(me.vertices[e.vertices[1]].co)
                              for e in me.edges]
        me.calc_loop_triangles()
        info["tris"] = len(me.loop_triangles)
        info["slots"] = [m.name for m in me.materials]
        info["slot_colors"] = [list(palette[i % len(palette)][:3]) for i in range(len(me.materials))]
        info["textures"] = [[img.name, img.size[0], img.size[1]] for img in bpy.data.images
                            if img.name.startswith("T_")]

    with open(os.path.join(out_dir, blend_name + ".json"), "w") as fp:
        json.dump(info, fp)


# ---------------------------------------------------------------------------
# plain Python: render, then draw the panels
# ---------------------------------------------------------------------------

BG = (24, 26, 30)
PANEL = (36, 39, 46)
TEXT = (225, 228, 233)
DIM = (150, 156, 166)
RED = (240, 80, 80)
GREEN = (95, 215, 115)
YELLOW = (240, 200, 70)

COL_W = 800
PAD = 24


def font(size, bold=False):
    names = (("arialbd.ttf", "DejaVuSans-Bold.ttf", "Arial Bold.ttf") if bold
             else ("arial.ttf", "DejaVuSans.ttf", "Arial.ttf"))
    from PIL import ImageFont
    for name in names + ("consola.ttf",):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default()


def verdicts():
    """First result line of each example in output.txt, e.g. 'asset-check: FAIL ...'."""
    out = {}
    with open(os.path.join(HERE, "output.txt"), encoding="utf-8") as fp:
        for block in fp.read().strip().split("\n\n"):
            lines = block.splitlines()
            out[lines[0].split()[3].replace(".blend", "")] = lines[1]
    return out


def tag(draw, xy, text, fnt, fill, bg=(0, 0, 0, 170)):
    x, y = xy
    l, t, r, b = draw.textbbox((x, y), text, font=fnt)
    draw.rounded_rectangle((l - 8, t - 5, r + 8, b + 5), radius=6, fill=bg)
    draw.text((x, y), text, font=fnt, fill=fill)


def fmt_size(v):
    return " x ".join("%.2f" % c for c in v) + " m"


def draw_crate(img, info, broken):
    from PIL import ImageDraw
    d = ImageDraw.Draw(img, "RGBA")
    box = info["box"]
    col = RED if broken else GREEN
    for i in range(8):
        for j in range(i + 1, 8):
            if bin(i ^ j).count("1") == 1:          # corners that differ in one axis share an edge
                hidden = info["far"] in (i, j)       # edges behind the box: thin
                d.line(box[i] + box[j], fill=col + ((90,) if hidden else (255,)), width=2 if hidden else 5)
    f = font(30, True)
    sx, sy, sz = info["scale"]
    if broken:
        tag(d, (18, 18), "object scale  %.1f / %.1f / %.1f" % (sx, sy, sz), f, RED)
        tag(d, (18, 62), "mesh data  " + fmt_size(info["mesh_size"]), font(26), TEXT)
        tag(d, (18, 100), "looks like  " + fmt_size(info["world_size"]), font(26), TEXT)
        for x, y in info["loose"]:
            d.ellipse((x - 17, y - 17, x + 17, y + 17), fill=(235, 30, 30, 255), outline=(255, 255, 255, 255), width=3)
        x, y = min(info["loose"], key=lambda p: p[0])
        tag(d, (x - 40, y + 30), "%d loose verts" % len(info["loose"]), f, RED)
    else:
        tag(d, (18, 18), "object scale  1 / 1 / 1", f, GREEN)
        tag(d, (18, 62), "mesh data  " + fmt_size(info["mesh_size"]), font(26), TEXT)
        tag(d, (18, 100), "loose verts  0", font(26), TEXT)


def wires(img, edges, alpha):
    from PIL import Image, ImageDraw
    over = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(over)
    for x1, y1, x2, y2 in edges:
        d.line((x1, y1, x2, y2), fill=(10, 10, 14, alpha), width=1)
    img.alpha_composite(over)


def draw_sword(views, info, broken):
    from PIL import ImageDraw
    wires(views["main"], info["edges"], 110)
    wires(views["zoom"], info["zoom_edges"], 160)
    col = RED if broken else GREEN
    f = font(30, True)
    d = ImageDraw.Draw(views["zoom"], "RGBA")
    tag(d, (14, 14), "{:,} tris".format(info["tris"]), f, col)
    d = ImageDraw.Draw(views["main"], "RGBA")
    tag(d, (12, 14), "%d materials" % len(info["slots"]), font(26, True), col)
    y = 56
    for name, c in zip(info["slots"], info["slot_colors"]):
        rgb = tuple(int(v * 255) for v in c)
        d.rectangle((14, y + 2, 40, y + 28), fill=rgb, outline=(255, 255, 255))
        tag(d, (52, y), name, font(22), TEXT)
        y += 40
    name, w, h = info["textures"][0]
    tag(d, (12, y + 10), "texture", font(22), TEXT)
    tag(d, (12, y + 46), "%dx%d" % (w, h), font(28, True), col)


def draw_lantern(views, info, broken):
    from PIL import ImageDraw
    d = ImageDraw.Draw(views["orientation"], "RGBA")
    f = font(26, True)
    if info["inward_faces"]:
        tag(d, (12, 12), "%d faces point inward" % info["inward_faces"], f, RED)
    else:
        tag(d, (12, 12), "all faces point out", f, GREEN)
    d = ImageDraw.Draw(views["uv"], "RGBA")
    if info["uv_layers"]:
        tag(d, (12, 12), "UV map: checker fits", f, GREEN)
    else:
        tag(d, (12, 12), "no UV map:", f, RED)
        tag(d, (12, 52), "texture cannot be placed", font(24), TEXT)


def column(pair, name, info, tmp, verdict):
    """One BEFORE or AFTER column: header, picture(s) with overlay, verdict line."""
    from PIL import Image, ImageDraw
    broken = name.endswith("_broken")
    pics = {k: Image.open(os.path.join(tmp, v)).convert("RGBA") for k, v in info["images"].items()}
    if pair == "crate":
        draw_crate(pics["main"], info, broken)
        body = pics["main"]
    elif pair == "sword":
        draw_sword(pics, info, broken)
        a, b = pics["main"], pics["zoom"]
        body = Image.new("RGBA", (a.size[0] + b.size[0] + 12, a.size[1]), PANEL + (255,))
        body.paste(a, (0, 0))
        body.paste(b, (a.size[0] + 12, 0))
        dd = ImageDraw.Draw(body)
        dd = ImageDraw.Draw(body, "RGBA")
        tag(dd, (a.size[0] + 26, 62), "close-up, every edge drawn", font(22), TEXT)
    else:
        draw_lantern(pics, info, broken)
        a, b = pics["orientation"], pics["uv"]
        body = Image.new("RGBA", (a.size[0] + b.size[0] + 12, max(a.size[1], b.size[1]) + 40), PANEL + (255,))
        body.paste(a, (0, 0))
        body.paste(b, (a.size[0] + 12, 0))
        dd = ImageDraw.Draw(body)
        dd.text((6, a.size[1] + 6), "face orientation: blue out / red in", font=font(20), fill=DIM)
        dd.text((a.size[0] + 18, a.size[1] + 6), "UV checker texture", font=font(20), fill=DIM)
    scale = min(1.0, (COL_W - 2 * PAD) / body.size[0])
    if scale < 1.0:
        body = body.resize((int(body.size[0] * scale), int(body.size[1] * scale)), Image.LANCZOS)

    head_f, verdict_f = font(40, True), font(21)
    head_h, foot_h = 70, 48
    col = Image.new("RGB", (COL_W, head_h + body.size[1] + foot_h + PAD), PANEL)
    d = ImageDraw.Draw(col)
    fails = verdict.split("(")[1].split(" fail")[0] if "FAIL" in verdict else "0"
    if broken:
        reasons = {"crate": "scale, loose verts", "lantern": "normals, no UV",
                   "sword": "tris, materials, texture"}[pair]
        d.text((PAD, 16), "BEFORE: FAIL (%s)" % reasons, font=head_f, fill=RED)
    else:
        d.text((PAD, 16), "AFTER: PASS", font=head_f, fill=GREEN)
    x = (COL_W - body.size[0]) // 2
    col.paste(body.convert("RGB"), (x, head_h))
    d.text((PAD, head_h + body.size[1] + 12), verdict.replace("  ", " "), font=verdict_f,
           fill=RED if "FAIL" in verdict else GREEN)
    return col


def pair_panel(pair, cols):
    from PIL import Image
    h = max(c.size[1] for c in cols)
    panel = Image.new("RGB", (PAD * 3 + COL_W * 2, h + PAD * 2), BG)
    for i, c in enumerate(cols):
        panel.paste(c, (PAD + i * (COL_W + PAD), PAD))
    return panel


def find_blender():
    sys.path.insert(0, os.path.join(ROOT, "tests"))
    from run_tests import find_blender as find
    return find()


def main():
    from PIL import Image
    exe = find_blender()
    verdict = verdicts()
    os.makedirs(DOCS, exist_ok=True)
    panels = []
    with tempfile.TemporaryDirectory() as tmp:
        for pair in PAIRS:
            cols = []
            for name in (pair + "_broken", pair + "_fixed"):
                subprocess.run([exe, "-b", "--factory-startup", os.path.join(HERE, name + ".blend"),
                                "--python-exit-code", "1", "--python", os.path.abspath(__file__),
                                "--", "--render", pair, name, tmp],
                               check=True, stdout=subprocess.DEVNULL)
                with open(os.path.join(tmp, name + ".json")) as fp:
                    info = json.load(fp)
                cols.append(column(pair, name, info, tmp, verdict[name]))
            panel = pair_panel(pair, cols)
            panel.save(os.path.join(DOCS, "before_after_%s.png" % pair), optimize=True)
            print("written: docs/before_after_%s.png" % pair)
            panels.append(panel)
    w = max(p.size[0] for p in panels)
    allp = Image.new("RGB", (w, sum(p.size[1] for p in panels)), BG)
    y = 0
    for p in panels:
        allp.paste(p, (0, y))
        y += p.size[1]
    allp.save(os.path.join(DOCS, "before_after_all.png"), optimize=True)
    print("written: docs/before_after_all.png")


if __name__ == "__main__":
    if "--render" in sys.argv:
        i = sys.argv.index("--render")
        render(sys.argv[i + 1], sys.argv[i + 2], sys.argv[i + 3])
    else:
        main()
