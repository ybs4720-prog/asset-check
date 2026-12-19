"""Builds the example assets and runs asset-check on each of them.

    python examples/make_examples.py            # build the .blend files, then check them
    BLENDER=/path/to/blender python examples/make_examples.py

Six files are written into examples/:

    crate_broken.blend    scale not applied, loose vertices
    lantern_broken.blend  flipped normals, no UV map
    sword_broken.blend    over the triangle budget, 4096 px texture, three materials
    crate_fixed.blend     the crate: scale applied, loose vertices deleted
    lantern_fixed.blend   the lantern: normals recalculated, UVs unwrapped
    sword_fixed.blend     the sword: decimated, two materials, 2048 px texture

Each one is checked with the game_prop preset. The JSON report, the Markdown
report and a four-view contact sheet go next to the .blend file.

The script runs twice: once with plain Python (the driver below) and once inside
Blender to build the files (``--build``).
"""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
EXAMPLES = ["crate_broken", "lantern_broken", "sword_broken",
            "crate_fixed", "lantern_fixed", "sword_fixed"]


# ---------------------------------------------------------------------------
# inside Blender: build the files
# ---------------------------------------------------------------------------

def build(out_dir):
    import math
    import bpy
    import bmesh
    from mathutils import Matrix

    def reset():
        bpy.ops.wm.read_factory_settings(use_empty=True)

    def add_object(name, bm):
        me = bpy.data.meshes.new(name)
        bm.to_mesh(me)
        bm.free()
        obj = bpy.data.objects.new(name, me)
        bpy.context.scene.collection.objects.link(obj)
        bpy.context.view_layer.update()
        return obj

    def solid_image(name, size, color):
        img = bpy.data.images.new(name, size, size, alpha=False)
        img.pixels.foreach_set(list(color) * (size * size))
        img.pack()
        return img

    def material(name, color, image=None):
        mat = bpy.data.materials.new(name)
        if mat.node_tree is None:
            mat.use_nodes = True
        bsdf = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
        bsdf.inputs["Base Color"].default_value = color
        if image is not None:
            tex = mat.node_tree.nodes.new("ShaderNodeTexImage")
            tex.image = image
            mat.node_tree.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
        return mat

    def fit_uvs(bm, faces, u0, v0, u1, v1):
        """Squeeze the UVs of some faces into one rectangle of the UV square."""
        uv = bm.loops.layers.uv.verify()
        pts = [l[uv].uv.copy() for f in faces for l in f.loops]
        lo_u, hi_u = min(p.x for p in pts), max(p.x for p in pts)
        lo_v, hi_v = min(p.y for p in pts), max(p.y for p in pts)
        su = (u1 - u0) / ((hi_u - lo_u) or 1.0)
        sv = (v1 - v0) / ((hi_v - lo_v) or 1.0)
        for f in faces:
            for l in f.loops:
                l[uv].uv.x = u0 + (l[uv].uv.x - lo_u) * su
                l[uv].uv.y = v0 + (l[uv].uv.y - lo_v) * sv

    def new_part(bm, op, **kw):
        before = set(bm.faces)
        op(bm, calc_uvs=True, **kw)
        return [f for f in bm.faces if f not in before]

    # crate ------------------------------------------------------------------
    def crate_bmesh():
        """0.6 m box with an inset panel on every side, standing on z = 0."""
        bm = bmesh.new()
        bm.loops.layers.uv.new("UVMap")
        bmesh.ops.create_cube(bm, size=0.6, calc_uvs=True, matrix=Matrix.Translation((0, 0, 0.3)))
        res = bmesh.ops.inset_individual(bm, faces=list(bm.faces), thickness=0.06, depth=-0.02)
        return bm

    def crate_material():
        return material("M_Crate", (0.5, 0.33, 0.18, 1), solid_image("T_Crate", 512, (0.5, 0.33, 0.18, 1)))

    def make_crate_broken():
        reset()
        bm = crate_bmesh()
        for co in ((0.4, 0.0, 0.0), (0.4, 0.1, 0.0), (0.4, 0.2, 0.0)):
            bm.verts.new(co)                               # three stray vertices
        obj = add_object("Crate", bm)
        obj.scale = (1.0, 1.6, 0.8)                        # stretched in object mode, never applied
        obj.data.materials.append(crate_material())

    def make_crate_fixed():
        reset()
        obj = add_object("Crate", crate_bmesh())           # same box, sized in the mesh
        obj.data.transform(Matrix.Diagonal((1.0, 1.6, 0.8, 1.0)))
        obj.data.materials.append(crate_material())

    # lantern ----------------------------------------------------------------
    def lantern_bmesh():
        """Base plate, glass and roof, with the roof inside out and one glass face flipped."""
        bm = bmesh.new()                                    # no UV layer at all
        parts = []
        for r1, r2, depth, z in ((0.10, 0.10, 0.03, 0.015),   # base plate
                                 (0.07, 0.07, 0.20, 0.13),    # glass
                                 (0.11, 0.02, 0.08, 0.27)):   # roof
            before = set(bm.faces)
            bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=True, segments=12, radius1=r1,
                                  radius2=r2, depth=depth, matrix=Matrix.Translation((0, 0, z)))
            parts.append([f for f in bm.faces if f not in before])
        bmesh.ops.reverse_faces(bm, faces=parts[2])        # roof turned inside out
        side = max(parts[1], key=lambda f: f.calc_center_median().x)
        side.normal_flip()                                  # one glass face flipped
        return bm

    def lantern_material():
        return material("M_Lantern", (0.15, 0.15, 0.17, 1))

    def make_lantern_broken():
        reset()
        obj = add_object("Lantern", lantern_bmesh())
        obj.data.materials.append(lantern_material())

    def make_lantern_fixed():
        reset()
        bm = lantern_bmesh()                                # the same broken mesh ...
        bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))   # ... Mesh > Normals > Recalculate Outside
        obj = add_object("Lantern", bm)
        obj.data.materials.append(lantern_material())
        bpy.context.view_layer.objects.active = obj
        obj.select_set(True)
        bpy.ops.object.mode_set(mode="EDIT")                # UV > Smart UV Project
        bpy.ops.mesh.select_all(action="SELECT")
        bpy.ops.uv.smart_project(angle_limit=math.radians(66), island_margin=0.02)
        bpy.ops.object.mode_set(mode="OBJECT")

    # sword ------------------------------------------------------------------
    def sword_object():
        """The broken sword: 16,792 triangles, three material slots, 4096 px texture."""
        bm = bmesh.new()
        bm.loops.layers.uv.new("UVMap")
        # blade: thin box, subdivided far more than it needs
        blade = new_part(bm, bmesh.ops.create_cube, size=1.0,
                         matrix=Matrix.Translation((0, 0, 0.62)) @ Matrix.Diagonal((0.05, 0.008, 0.76, 1)))
        edges = list({e for f in blade for e in f.edges})
        bmesh.ops.subdivide_edges(bm, edges=edges, cuts=24, use_grid_fill=True)
        blade = [f for f in bm.faces if f.calc_center_median().z > 0.235]
        guard = new_part(bm, bmesh.ops.create_cube, size=1.0,
                         matrix=Matrix.Translation((0, 0, 0.22)) @ Matrix.Diagonal((0.20, 0.03, 0.03, 1)))
        grip = new_part(bm, bmesh.ops.create_cone, cap_ends=True, cap_tris=True, segments=64,
                        radius1=0.016, radius2=0.016, depth=0.15, matrix=Matrix.Translation((0, 0, 0.13)))
        pommel = new_part(bm, bmesh.ops.create_uvsphere, u_segments=96, v_segments=48, radius=0.028,
                          matrix=Matrix.Translation((0, 0, 0.028)))
        fit_uvs(bm, blade, 0.0, 0.0, 0.5, 1.0)
        fit_uvs(bm, guard, 0.5, 0.75, 1.0, 1.0)
        fit_uvs(bm, grip, 0.5, 0.25, 1.0, 0.75)
        fit_uvs(bm, pommel, 0.5, 0.0, 1.0, 0.25)
        for f in guard:
            f.material_index = 1
        for f in grip:
            f.material_index = 2
        for f in pommel:
            f.material_index = 1
        obj = add_object("Sword", bm)
        big = bpy.data.images.new("T_Sword_Blade", 4096, 4096, alpha=False)
        big.generated_type = "UV_GRID"                      # 4096 px, limit is 2048
        obj.data.materials.append(material("M_Blade", (0.7, 0.7, 0.72, 1), big))
        obj.data.materials.append(material("M_Brass", (0.75, 0.55, 0.2, 1)))
        obj.data.materials.append(material("M_Leather", (0.25, 0.12, 0.06, 1)))
        return obj

    def make_sword_broken():
        reset()
        sword_object()

    def make_sword_fixed():
        reset()
        obj = sword_object()                                # the same broken sword ...
        me = obj.data
        for poly in me.polygons:                            # grip: leather slot -> brass slot
            if poly.material_index == 2:
                poly.material_index = 1
        me.materials.pop(index=2)                           # two material slots left
        dec = obj.modifiers.new("Decimate", "DECIMATE")     # Decimate (Collapse) to 20%, then apply
        dec.ratio = 0.2
        bpy.context.view_layer.update()
        new_me = bpy.data.meshes.new_from_object(obj.evaluated_get(bpy.context.evaluated_depsgraph_get()))
        obj.modifiers.remove(dec)
        obj.data = new_me
        bpy.data.meshes.remove(me)
        img = bpy.data.images["T_Sword_Blade"]              # texture down to 2048 px
        img.generated_width = 2048
        img.generated_height = 2048

    builders = {"crate_broken": make_crate_broken, "lantern_broken": make_lantern_broken,
                "sword_broken": make_sword_broken, "crate_fixed": make_crate_fixed,
                "lantern_fixed": make_lantern_fixed, "sword_fixed": make_sword_fixed}
    for name in EXAMPLES:
        builders[name]()
        bpy.context.preferences.filepaths.save_version = 0   # no .blend1 backups
        bpy.ops.wm.save_as_mainfile(filepath=os.path.join(out_dir, name + ".blend"), compress=False)
        print("example written:", name + ".blend")


# ---------------------------------------------------------------------------
# plain Python: build, then check
# ---------------------------------------------------------------------------

def strip_save_path(path):
    """Blender writes local folders into the file: the folder it saved to (FileGlobal) and
    the user's documents folder (file browser default). Blank them out so the committed
    files do not carry paths of the machine that made them. The files are saved
    uncompressed for this; both are fixed-size, null-terminated fields."""
    with open(path, "rb") as fp:
        data = bytearray(fp.read())
    home = os.path.expanduser("~")
    folders = sorted({HERE, HERE.replace("\\", "/"), home, home.replace("\\", "/")}, key=len, reverse=True)
    for folder in folders:
        needle = folder.encode("utf-8")
        start = data.find(needle)
        while start != -1:
            end = data.index(b"\0", start)
            data[start:end] = b"\0" * (end - start)
            start = data.find(needle, end)
    with open(path, "wb") as fp:
        fp.write(bytes(data))


def find_blender():
    sys.path.insert(0, os.path.join(ROOT, "tests"))
    from run_tests import find_blender as find
    return find()


def main():
    exe = find_blender()
    subprocess.run([exe, "-b", "--factory-startup", "--python-exit-code", "1",
                    "--python", os.path.abspath(__file__), "--", "--build", HERE], check=True)
    for name in EXAMPLES:
        strip_save_path(os.path.join(HERE, name + ".blend"))
    log = []
    for name in EXAMPLES:
        proc = subprocess.run(
            [exe, "-b", "--factory-startup", os.path.join(HERE, name + ".blend"),
             "--python", os.path.join(ROOT, "asset_check.py"), "--",
             "--preset", "game_prop",
             "--report", os.path.join(HERE, name + ".json"),
             "--contact-sheet", os.path.join(HERE, name + "_sheet.png")],
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        out = proc.stdout.decode("utf-8", "replace")
        lines = [l for l in out.splitlines() if l.startswith(("asset-check:", "  [", "  fbx:"))]
        print("\n".join(lines))
        print("  exit code:", proc.returncode)
        log += ["$ blender -b %s.blend --python asset_check.py -- --preset game_prop" % name]
        log += lines + ["exit code %d" % proc.returncode, ""]
    with open(os.path.join(HERE, "output.txt"), "w", encoding="utf-8", newline="\n") as fp:
        fp.write("\n".join(log))


if __name__ == "__main__":
    if "--build" in sys.argv:
        build(os.path.abspath(sys.argv[sys.argv.index("--build") + 1]))
    else:
        main()
