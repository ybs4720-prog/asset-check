"""Builds the sample assets used by the tests and the README. Runs inside Blender.

Stand-alone use (writes mallet_clean.blend and mallet_broken.blend):
    blender -b --factory-startup --python tests/samples.py -- OUTPUT_DIR
"""
import math
import os
import sys

import bpy
import bmesh
from mathutils import Matrix, Vector


def reset_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    return bpy.context.scene


def add_object(name, bm, location=(0, 0, 0)):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    obj = bpy.data.objects.new(name, me)
    obj.location = location
    bpy.context.scene.collection.objects.link(obj)
    bpy.context.view_layer.update()
    return obj


def new_bmesh():
    """Empty bmesh with a UV layer (the create_* operators only fill an existing one)."""
    bm = bmesh.new()
    bm.loops.layers.uv.new("UVMap")
    return bm


def cube_bmesh(size=1.0, lift=True):
    """Cube with UVs. With lift=True its bottom face sits on z = 0."""
    bm = new_bmesh()
    bmesh.ops.create_cube(bm, size=size, calc_uvs=True)
    if lift:
        bmesh.ops.translate(bm, verts=bm.verts, vec=(0, 0, size / 2))
    return bm


def make_material(name="M_Sample", image=None):
    mat = bpy.data.materials.new(name)
    if mat.node_tree is None:
        mat.use_nodes = True
    if image is not None:
        tex = mat.node_tree.nodes.new("ShaderNodeTexImage")
        tex.image = image
        bsdf = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
        mat.node_tree.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    return mat


def make_image(name, width, height):
    return bpy.data.images.new(name, width, height, alpha=False)


def clean_cube(name="Crate", size=1.0):
    """A cube that passes every default check."""
    obj = add_object(name, cube_bmesh(size))
    obj.data.materials.append(make_material("M_" + name, make_image("T_" + name, 512, 512)))
    return obj


# ---------------------------------------------------------------------------
# mallet: the sample used in the README
# ---------------------------------------------------------------------------

def _scale_uvs(bm, faces, scale_u, offset_u):
    uv = bm.loops.layers.uv.verify()
    for f in faces:
        for loop in f.loops:
            loop[uv].uv.x = loop[uv].uv.x * scale_u + offset_u


def mallet_bmesh(ngon_caps=False):
    bm = new_bmesh()
    # handle: 16-sided cylinder along Z, from z = -0.10 to z = 0.20
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=not ngon_caps, segments=16,
                          radius1=0.018, radius2=0.018, depth=0.30, calc_uvs=True,
                          matrix=Matrix.Translation((0, 0, 0.05)))
    handle_faces = list(bm.faces)
    # head: box on top of the handle
    made = bmesh.ops.create_cube(bm, size=1.0, calc_uvs=True,
                                 matrix=Matrix.Translation((0, 0, 0.235)) @ Matrix.Diagonal((0.16, 0.08, 0.08, 1.0)))
    head_verts = set(made["verts"])
    head_faces = [f for f in bm.faces if all(v in head_verts for v in f.verts)]
    # the two parts get their own half of the UV square
    _scale_uvs(bm, handle_faces, 0.5, 0.5)
    _scale_uvs(bm, head_faces, 0.5, 0.0)
    bm.faces.ensure_lookup_table()
    return bm, head_faces


def mallet_texture(name="T_Mallet", size=512):
    img = make_image(name, size, size)
    wood = (0.45, 0.27, 0.12, 1.0)
    steel = (0.20, 0.24, 0.30, 1.0)
    half = size // 2
    row = list(steel) * half + list(wood) * (size - half)
    img.pixels.foreach_set(row * size)
    img.pack()
    return img


def make_mallet_clean():
    reset_scene()
    bm, _ = mallet_bmesh()
    obj = add_object("Mallet", bm)
    obj.data.materials.append(make_material("M_Mallet", mallet_texture()))
    return obj


def make_mallet_broken():
    """The same mallet with the usual mistakes left in."""
    reset_scene()
    bm, head_faces = mallet_bmesh(ngon_caps=True)          # n-gon caps on the handle
    top = max(head_faces, key=lambda f: f.calc_center_median().z)
    side = max(head_faces, key=lambda f: f.calc_center_median().x)
    side.normal_flip()                                      # one flipped face
    bmesh.ops.delete(bm, geom=[top], context="FACES")       # hole in the head
    bm.verts.new((0.05, 0.05, 0.0))                         # stray vertex
    obj = add_object("Mallet", bm)
    obj.scale = (1.3, 1.3, 1.3)                             # scale not applied
    obj.rotation_euler = (0, 0, math.radians(20))           # rotation not applied
    big = make_image("T_Mallet", 4096, 4096)                # texture above the limit
    big.generated_type = "UV_GRID"
    obj.data.materials.append(make_material("M_Mallet", big))
    obj.data.materials.append(make_material("M_Head"))
    obj.data.materials.append(make_material("M_Extra"))    # three material slots
    bpy.context.view_layer.update()
    return obj


if __name__ == "__main__":
    out_dir = sys.argv[sys.argv.index("--") + 1] if "--" in sys.argv else "."
    os.makedirs(out_dir, exist_ok=True)
    for name, build in (("mallet_clean", make_mallet_clean), ("mallet_broken", make_mallet_broken)):
        build()
        bpy.ops.wm.save_as_mainfile(filepath=os.path.join(os.path.abspath(out_dir), name + ".blend"),
                                    compress=True)
        print("sample written:", name + ".blend")
