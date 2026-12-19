"""Unit tests for every check. Runs inside Blender:

    blender -b --factory-startup --python tests/test_checks.py
"""
import copy
import math
import os
import sys
import tempfile
import unittest

import bpy
import bmesh

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))

import asset_check as ac  # noqa: E402
import samples  # noqa: E402


def rules(**overrides):
    r = copy.deepcopy(ac.DEFAULT_RULES)
    for check, cfg in overrides.items():
        r["checks"][check].update(cfg)
    return r


def statuses(rep, check, obj=None):
    return [r["status"] for r in rep.results
            if r["check"] == check and (obj is None or r["object"] == obj)]


def run(r=None):
    bpy.context.view_layer.update()
    rep, objects, summary = ac.run_checks(r or rules())
    return rep, objects, summary


class Base(unittest.TestCase):
    def setUp(self):
        samples.reset_scene()

    def assertProblem(self, rep, check, status=ac.FAIL):
        self.assertIn(status, statuses(rep, check), "%s should report %s: %s" % (check, status, rep.results))

    def assertClean(self, rep, check):
        got = statuses(rep, check)
        self.assertTrue(got, "%s produced no result" % check)
        self.assertNotIn(ac.FAIL, got, rep.results)
        self.assertNotIn(ac.WARN, got, rep.results)


class CleanAsset(Base):
    def test_clean_cube_passes_everything(self):
        samples.clean_cube()
        rep, objects, summary = run()
        self.assertEqual(rep.count(ac.FAIL), 0, rep.results)
        self.assertEqual(rep.count(ac.WARN), 0, rep.results)
        self.assertEqual(summary["triangles"], 12)
        self.assertEqual(len(objects), 1)
        # every check reported something
        for check in ac.DEFAULT_RULES["checks"]:
            self.assertTrue(statuses(rep, check), check)

    def test_clean_mallet_passes_vrchat_presets(self):
        samples.make_mallet_clean()
        for preset in ("vrchat_prop_pc", "vrchat_prop_quest"):
            rep, _, _ = run(ac.load_rules(preset=preset))
            self.assertEqual(rep.count(ac.FAIL), 0, rep.results)
            self.assertEqual(rep.count(ac.WARN), 0, rep.results)

    def test_broken_mallet_fails(self):
        samples.make_mallet_broken()
        rep, _, _ = run(ac.load_rules(preset="vrchat_prop_pc"))
        for check in ("unapplied_scale", "unapplied_rotation", "loose_verts",
                      "flipped_normals", "material_count", "texture_size"):
            self.assertProblem(rep, check, ac.FAIL)
        for check in ("non_manifold", "ngons"):
            self.assertProblem(rep, check, ac.WARN)

    def test_empty_scene_fails(self):
        rep, _, _ = run()
        self.assertProblem(rep, "objects", ac.FAIL)

    def test_render_hidden_objects_are_skipped(self):
        samples.clean_cube("Crate")
        helper = samples.add_object("Helper", samples.cube_bmesh())
        helper.scale = (3, 3, 3)
        helper.hide_render = True
        rep, objects, _ = run()
        self.assertEqual([o.name for o in objects], ["Crate"])
        self.assertEqual(rep.count(ac.FAIL), 0)
        r = rules()
        r["objects"]["include_hidden"] = True
        rep, objects, _ = run(r)
        self.assertEqual(len(objects), 2)
        self.assertProblem(rep, "unapplied_scale")

    def test_name_regex(self):
        samples.clean_cube("Crate")
        samples.add_object("Other", samples.cube_bmesh()).scale = (2, 2, 2)
        r = rules()
        r["objects"]["name_regex"] = "^Crate$"
        rep, objects, _ = run(r)
        self.assertEqual([o.name for o in objects], ["Crate"])


class Transforms(Base):
    def test_unapplied_scale(self):
        samples.clean_cube().scale = (2, 2, 2)
        self.assertProblem(run()[0], "unapplied_scale")

    def test_negative_scale_is_mentioned(self):
        samples.clean_cube().scale = (-1, 1, 1)
        rep, _, _ = run()
        self.assertProblem(rep, "unapplied_scale")
        msg = [r["message"] for r in rep.results if r["check"] == "unapplied_scale"][0]
        self.assertIn("Negative", msg)

    def test_unapplied_rotation(self):
        samples.clean_cube().rotation_euler = (0, 0, math.radians(30))
        rep, _, _ = run()
        self.assertProblem(rep, "unapplied_rotation")
        value = [r["value"] for r in rep.results if r["check"] == "unapplied_rotation"][0]
        self.assertAlmostEqual(value, 30.0, places=2)

    def test_rotation_in_quaternion_mode(self):
        obj = samples.clean_cube()
        obj.rotation_mode = "QUATERNION"
        obj.rotation_quaternion = (0.9238795, 0, 0.3826834, 0)  # 45 deg
        self.assertProblem(run()[0], "unapplied_rotation")

    def test_level_off_and_warn(self):
        samples.clean_cube().scale = (2, 2, 2)
        rep, _, _ = run(rules(unapplied_scale={"level": "off"}))
        self.assertEqual(statuses(rep, "unapplied_scale"), [])
        rep, _, _ = run(rules(unapplied_scale={"level": "warn"}))
        self.assertEqual(statuses(rep, "unapplied_scale"), [ac.WARN])


class Topology(Base):
    def test_hole_is_non_manifold(self):
        bm = samples.cube_bmesh()
        bm.faces.ensure_lookup_table()
        bmesh.ops.delete(bm, geom=[bm.faces[0]], context="FACES")
        samples.add_object("Open", bm)
        rep, _, _ = run()
        self.assertProblem(rep, "non_manifold", ac.WARN)
        entry = [r for r in rep.results if r["check"] == "non_manifold"][0]
        self.assertEqual(len(entry["elements"]["boundary_edges"]), 4)
        # an open part cannot be judged for direction: reported as info, not as a problem
        self.assertIn(ac.INFO, statuses(rep, "flipped_normals"))
        self.assertNotIn(ac.FAIL, statuses(rep, "flipped_normals"))

    def test_allow_boundary(self):
        bm = samples.cube_bmesh()
        bm.faces.ensure_lookup_table()
        bmesh.ops.delete(bm, geom=[bm.faces[0]], context="FACES")
        samples.add_object("Open", bm)
        rep, _, _ = run(rules(non_manifold={"allow_boundary": True}))
        self.assertClean(rep, "non_manifold")

    def test_wire_edge_and_three_face_edge(self):
        bm = samples.cube_bmesh()
        a = bm.verts.new((2, 0, 0))
        b = bm.verts.new((3, 0, 0))
        bm.edges.new((a, b))
        bm.edges.ensure_lookup_table()
        edge = bm.edges[0]
        c = bm.verts.new((0, 0, 5))
        bm.faces.new((edge.verts[0], edge.verts[1], c))
        samples.add_object("Messy", bm)
        rep, _, _ = run(rules(non_manifold={"allow_boundary": True}))
        entry = [r for r in rep.results if r["check"] == "non_manifold"][0]
        self.assertEqual(entry["status"], ac.WARN)
        self.assertEqual(len(entry["elements"]["wire_edges"]), 1)
        self.assertEqual(len(entry["elements"]["multi_face_edges"]), 1)

    def test_loose_vertex(self):
        bm = samples.cube_bmesh()
        bm.verts.new((5, 5, 5))
        samples.add_object("Loose", bm)
        rep, _, _ = run()
        entry = [r for r in rep.results if r["check"] == "loose_verts"][0]
        self.assertEqual(entry["status"], ac.FAIL)
        self.assertEqual(entry["elements"]["verts"], [8])

    def test_zero_area_face(self):
        bm = samples.cube_bmesh()
        v = [bm.verts.new(co) for co in ((2, 0, 0), (3, 0, 0), (4, 0, 0))]
        bm.faces.new(v)
        samples.add_object("Degenerate", bm)
        self.assertProblem(run()[0], "zero_area_faces", ac.WARN)

    def test_ngons(self):
        bm = samples.new_bmesh()
        bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=8,
                              radius1=0.5, radius2=0.5, depth=1.0, calc_uvs=True)
        samples.add_object("Cylinder", bm)
        rep, _, _ = run()
        entry = [r for r in rep.results if r["check"] == "ngons"][0]
        self.assertEqual((entry["status"], entry["value"]), (ac.WARN, 2))
        rep, _, _ = run(rules(ngons={"max": 2}))
        self.assertClean(rep, "ngons")


class Normals(Base):
    def test_default_cube_is_outward(self):
        samples.clean_cube()
        self.assertClean(run()[0], "flipped_normals")

    def test_one_flipped_face(self):
        bm = samples.cube_bmesh()
        bm.faces.ensure_lookup_table()
        bm.faces[0].normal_flip()
        samples.add_object("OneFlipped", bm)
        rep, _, _ = run()
        entry = [r for r in rep.results if r["check"] == "flipped_normals"][0]
        self.assertEqual(entry["status"], ac.FAIL)
        self.assertEqual(len(entry["elements"]["winding_conflict_edges"]), 4)

    def test_whole_mesh_inside_out(self):
        bm = samples.cube_bmesh()
        for f in bm.faces:
            f.normal_flip()
        samples.add_object("InsideOut", bm)
        rep, _, _ = run()
        entry = [r for r in rep.results if r["check"] == "flipped_normals"][0]
        self.assertEqual(entry["status"], ac.FAIL)
        self.assertEqual(len(entry["elements"]["inside_out_faces"]), 6)

    def test_only_the_flipped_island_is_reported(self):
        bm = samples.cube_bmesh()
        made = bmesh.ops.create_cube(bm, size=1.0, calc_uvs=True)
        second = set(made["verts"])
        bmesh.ops.translate(bm, verts=list(second), vec=(5, 0, 0.5))
        for f in bm.faces:
            if all(v in second for v in f.verts):
                f.normal_flip()
        samples.add_object("TwoParts", bm)
        rep, _, _ = run()
        entry = [r for r in rep.results if r["check"] == "flipped_normals"][0]
        self.assertEqual(len(entry["elements"]["inside_out_faces"]), 6)

    def test_inside_out_away_from_origin(self):
        # the volume test must not depend on where the mesh sits
        bm = samples.cube_bmesh()
        bmesh.ops.translate(bm, verts=bm.verts, vec=(40, -30, 20))
        samples.add_object("FarOk", bm)
        self.assertClean(run(rules(origin={"level": "off"}, ground_contact={"level": "off"}))[0],
                         "flipped_normals")


class UVs(Base):
    def test_no_uv_map(self):
        bm = bmesh.new()
        bmesh.ops.create_cube(bm, size=1.0, calc_uvs=False)
        samples.add_object("NoUV", bm)
        rep, _, _ = run()
        self.assertProblem(rep, "uv_missing")
        self.assertEqual(statuses(rep, "uv_overlap"), [])

    def test_collapsed_uv_map(self):
        obj = samples.clean_cube()
        for d in obj.data.uv_layers.active.data:
            d.uv = (0.0, 0.0)
        self.assertProblem(run()[0], "uv_missing")

    def test_zero_area_uv_faces_are_info_only(self):
        # palette-style texturing: each face collapsed to its own point
        obj = samples.clean_cube()
        for poly in obj.data.polygons:
            for li in poly.loop_indices:
                obj.data.uv_layers.active.data[li].uv = (poly.index / 10.0, 0.5)
        rep, _, _ = run()
        self.assertEqual(sorted(statuses(rep, "uv_missing")), [ac.INFO, ac.PASS])

    def test_cube_uvs_do_not_overlap(self):
        samples.clean_cube()
        self.assertClean(run()[0], "uv_overlap")

    def test_grid_with_shared_edges_does_not_overlap(self):
        bm = samples.new_bmesh()
        bmesh.ops.create_grid(bm, x_segments=12, y_segments=12, size=1.0, calc_uvs=True)
        samples.add_object("Grid", bm)
        rep, _, _ = run()
        entry = [r for r in rep.results if r["check"] == "uv_overlap"][0]
        self.assertEqual((entry["status"], entry["value"]), (ac.PASS, 0.0))

    def test_stacked_uvs_overlap(self):
        bm = samples.cube_bmesh()
        made = bmesh.ops.create_cube(bm, size=1.0, calc_uvs=True)  # same UVs as the first cube
        bmesh.ops.translate(bm, verts=made["verts"], vec=(3, 0, 0.5))
        samples.add_object("Stacked", bm)
        rep, _, _ = run()
        entry = [r for r in rep.results if r["check"] == "uv_overlap"][0]
        self.assertEqual(entry["status"], ac.WARN)
        self.assertEqual(entry["value"], 100.0)
        self.assertEqual(len(entry["elements"]["faces"]), 12)

    def test_partial_overlap_and_max_percent(self):
        bm = samples.new_bmesh()
        bmesh.ops.create_grid(bm, x_segments=4, y_segments=4, size=1.0, calc_uvs=True)
        bm.faces.ensure_lookup_table()
        uv = bm.loops.layers.uv.verify()
        # move one face of sixteen on top of its neighbour's UVs
        src, dst = bm.faces[0], bm.faces[5]
        offset = dst.loops[0][uv].uv - src.loops[0][uv].uv
        for loop in src.loops:
            loop[uv].uv += offset * 0.5
        samples.add_object("Partial", bm)
        rep, _, _ = run()
        entry = [r for r in rep.results if r["check"] == "uv_overlap"][0]
        self.assertEqual(entry["status"], ac.WARN)
        self.assertIn(0, entry["elements"]["faces"])
        self.assertLess(entry["value"], 50.0)
        rep, _, _ = run(rules(uv_overlap={"max_percent": 60.0}))
        self.assertClean(rep, "uv_overlap")

    def test_large_triangle_over_small_ones(self):
        # one face stretched across the whole layout overlaps most of the others
        bm = samples.new_bmesh()
        bmesh.ops.create_grid(bm, x_segments=40, y_segments=40, size=1.0, calc_uvs=True)
        bm.faces.ensure_lookup_table()
        uv = bm.loops.layers.uv.verify()
        for loop, co in zip(bm.faces[0].loops, ((0, 0), (1, 0), (1, 1), (0, 1))):
            loop[uv].uv = co
        samples.add_object("Stretched", bm)
        rep, _, _ = run()
        entry = [r for r in rep.results if r["check"] == "uv_overlap"][0]
        self.assertEqual(entry["status"], ac.WARN)
        self.assertGreater(entry["value"], 90.0)

    def test_overlap_search_reports_when_it_stops_early(self):
        bm = samples.cube_bmesh()
        made = bmesh.ops.create_cube(bm, size=1.0, calc_uvs=True)
        bmesh.ops.translate(bm, verts=made["verts"], vec=(3, 0, 0.5))
        obj = samples.add_object("Stacked", bm)
        faces, complete = ac.uv_overlapping_faces(obj.data)
        self.assertEqual((len(faces), complete), (12, True))
        faces, complete = ac.uv_overlapping_faces(obj.data, budget=0)
        self.assertFalse(complete)

    def test_agrees_with_blender_select_overlap(self):
        # same faces as Blender's own UV > Select > Select Overlap
        bm = samples.new_bmesh()
        bmesh.ops.create_grid(bm, x_segments=10, y_segments=10, size=1.0, calc_uvs=True)
        bm.faces.ensure_lookup_table()
        uv = bm.loops.layers.uv.verify()
        for index, shift in ((3, (0.13, 0.07)), (40, (-0.21, 0.3)), (77, (0.05, -0.33))):
            for loop in bm.faces[index].loops:
                loop[uv].uv.x += shift[0]
                loop[uv].uv.y += shift[1]
        obj = samples.add_object("Shifted", bm)
        mine, complete = ac.uv_overlapping_faces(obj.data)
        self.assertTrue(complete)
        self.assertTrue(mine)
        obj.select_set(True)
        bpy.context.view_layer.objects.active = obj
        bpy.context.scene.tool_settings.use_uv_select_sync = True
        bpy.ops.object.mode_set(mode="EDIT")
        bpy.ops.mesh.select_mode(type="FACE")
        bpy.ops.mesh.select_all(action="DESELECT")
        bpy.ops.uv.select_overlap()
        edit = bmesh.from_edit_mesh(obj.data)
        theirs = sorted(f.index for f in edit.faces if f.select)
        bpy.ops.object.mode_set(mode="OBJECT")
        self.assertEqual(mine, theirs)

    def test_mallet_uvs_do_not_overlap(self):
        samples.make_mallet_clean()
        self.assertClean(run(rules(origin={"level": "off"}, ground_contact={"level": "off"}))[0],
                         "uv_overlap")


class Budgets(Base):
    def test_tri_count(self):
        samples.clean_cube()
        rep, _, _ = run(rules(tri_count={"max": 10}))
        self.assertProblem(rep, "tri_count")
        rep, _, _ = run(rules(tri_count={"max": 100, "warn_above": 10}))
        self.assertEqual(statuses(rep, "tri_count"), [ac.WARN])

    def test_tri_count_scope(self):
        samples.clean_cube("A")
        samples.clean_cube("B")
        rep, _, _ = run(rules(tri_count={"max": 20, "scope": "scene"}))
        self.assertEqual(statuses(rep, "tri_count"), [ac.FAIL])  # 24 in total
        rep, _, _ = run(rules(tri_count={"max": 20, "scope": "object"}))
        self.assertEqual(statuses(rep, "tri_count"), [ac.PASS, ac.PASS])

    def test_modifiers_are_counted(self):
        obj = samples.clean_cube()
        mod = obj.modifiers.new("Subdivision", "SUBSURF")
        mod.levels = 1
        _, _, summary = run()
        self.assertEqual(summary["triangles"], 48)

    def test_material_count(self):
        obj = samples.clean_cube()
        obj.data.materials.append(samples.make_material("M_2"))
        obj.data.materials.append(samples.make_material("M_3"))
        rep, _, _ = run()
        self.assertProblem(rep, "material_count")
        rep, _, _ = run(rules(material_count={"max": 3}))
        self.assertClean(rep, "material_count")

    def test_material_scope_scene_counts_unique(self):
        a = samples.clean_cube("A")
        b = samples.add_object("B", samples.cube_bmesh())
        b.data.materials.append(a.data.materials[0])
        rep, _, _ = run(rules(material_count={"max": 1, "scope": "scene"}))
        self.assertClean(rep, "material_count")

    def test_missing_material_and_empty_slot(self):
        samples.add_object("Bare", samples.cube_bmesh())
        rep, _, _ = run()
        self.assertProblem(rep, "material_count")
        rep, _, _ = run(rules(material_count={"require_material": False}))
        self.assertClean(rep, "material_count")
        obj = samples.clean_cube("Slots")
        obj.data.materials.append(None)
        rep, _, _ = run(rules(material_count={"require_material": False}))
        self.assertIn(ac.FAIL, statuses(rep, "material_count", "Slots"))

    def test_texture_too_large(self):
        obj = samples.clean_cube()
        obj.data.materials[0] = samples.make_material("M_Big", samples.make_image("T_Big", 4096, 4096))
        rep, _, _ = run()
        self.assertProblem(rep, "texture_size")
        rep, _, _ = run(rules(texture_size={"max_px": 4096}))
        self.assertClean(rep, "texture_size")

    def test_texture_not_power_of_two(self):
        obj = samples.clean_cube()
        obj.data.materials[0] = samples.make_material("M_Odd", samples.make_image("T_Odd", 1000, 600))
        rep, _, _ = run()
        self.assertEqual(statuses(rep, "texture_size"), [ac.WARN])
        rep, _, _ = run(rules(texture_size={"power_of_two": "off"}))
        self.assertClean(rep, "texture_size")

    def test_texture_file_missing(self):
        obj = samples.clean_cube()
        img = bpy.data.images.new("T_Gone", 8, 8)
        img.source = "FILE"
        img.filepath = "//does_not_exist.png"
        obj.data.materials[0] = samples.make_material("M_Gone", img)
        self.assertProblem(run()[0], "texture_size")

    def test_texture_inside_node_group(self):
        obj = samples.clean_cube()
        group = bpy.data.node_groups.new("G_Tex", "ShaderNodeTree")
        tex = group.nodes.new("ShaderNodeTexImage")
        tex.image = samples.make_image("T_InGroup", 4096, 4096)
        mat = samples.make_material("M_Group")
        node = mat.node_tree.nodes.new("ShaderNodeGroup")
        node.node_tree = group
        obj.data.materials[0] = mat
        self.assertProblem(run()[0], "texture_size")


class Placement(Base):
    def test_origin_bottom_center(self):
        samples.add_object("Centered", samples.cube_bmesh(lift=False))  # origin in the middle
        rep, _, _ = run()
        self.assertProblem(rep, "origin", ac.WARN)
        rep, _, _ = run(rules(origin={"mode": "inside_bounds"}))
        self.assertClean(rep, "origin")

    def test_origin_outside_bounds(self):
        bm = samples.cube_bmesh()
        bmesh.ops.translate(bm, verts=bm.verts, vec=(5, 0, 0))
        samples.add_object("Away", bm)
        rep, _, _ = run(rules(origin={"mode": "inside_bounds"}))
        self.assertProblem(rep, "origin", ac.WARN)

    def test_origin_world_origin(self):
        obj = samples.clean_cube()
        rep, _, _ = run(rules(origin={"mode": "world_origin"}))
        self.assertClean(rep, "origin")
        obj.location = (1, 0, 0)
        rep, _, _ = run(rules(origin={"mode": "world_origin"}))
        self.assertProblem(rep, "origin", ac.WARN)

    def test_floating_and_sunk(self):
        obj = samples.clean_cube()
        obj.location = (0, 0, 0.25)
        rep, _, _ = run()
        entry = [r for r in rep.results if r["check"] == "ground_contact"][0]
        self.assertEqual(entry["status"], ac.WARN)
        self.assertAlmostEqual(entry["value"], 0.25, places=4)
        self.assertIn("above", entry["message"])
        obj.location = (0, 0, -0.1)
        rep, _, _ = run()
        entry = [r for r in rep.results if r["check"] == "ground_contact"][0]
        self.assertIn("below", entry["message"])

    def test_ground_uses_lowest_object(self):
        samples.clean_cube("OnGround")
        samples.clean_cube("Stacked").location = (0, 0, 1.0)
        self.assertClean(run()[0], "ground_contact")


class Rules(Base):
    def test_presets_load(self):
        names = [f[:-5] for f in os.listdir(ac.preset_dir()) if f.endswith(".json")]
        self.assertIn("vrchat_prop_pc", names)
        for name in names:
            ac.load_rules(preset=name)

    def test_game_prop_preset_matches_defaults(self):
        loaded = ac.load_rules(preset="game_prop")
        loaded["name"] = "default"
        self.assertEqual(loaded, ac.DEFAULT_RULES)

    def test_bad_rules_are_rejected(self):
        for bad in ({"checks": {"tri_cuont": {"max": 1}}},
                    {"checks": {"tri_count": {"maxx": 1}}},
                    {"checks": {"tri_count": {"level": "error"}}},
                    {"checks": {"origin": {"mode": "middle"}}},
                    {"cheks": {}}):
            with self.assertRaises(ac.RulesError, msg=str(bad)):
                ac.merge_rules(copy.deepcopy(ac.DEFAULT_RULES), bad)

    def test_user_rules_merge_over_defaults(self):
        merged = ac.merge_rules(copy.deepcopy(ac.DEFAULT_RULES),
                                {"_comment": "x", "checks": {"tri_count": {"max": 500}}})
        self.assertEqual(merged["checks"]["tri_count"]["max"], 500)
        self.assertEqual(merged["checks"]["tri_count"]["scope"], "scene")
        self.assertEqual(merged["checks"]["ngons"], ac.DEFAULT_RULES["checks"]["ngons"])


class Outputs(Base):
    def test_markdown_and_json_have_no_absolute_paths(self):
        samples.make_mallet_broken()
        rep, _, summary = run()
        data = ac.build_result(rep, summary, {})
        text = ac.to_markdown(data) + repr(data)
        self.assertNotIn(os.path.expanduser("~"), text)
        self.assertIn("## Problems", ac.to_markdown(data))
        self.assertFalse(data["pass"])

    def test_fbx_export_roundtrip(self):
        obj = samples.make_mallet_clean()
        _, objects, summary = run(ac.load_rules(preset="vrchat_prop_pc"))
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "mallet.fbx")
            ac.export_fbx(objects, path, ac.DEFAULT_RULES["fbx"])
            self.assertGreater(os.path.getsize(path), 1000)
            samples.reset_scene()
            bpy.ops.import_scene.fbx(filepath=path)
        meshes = [o for o in bpy.context.scene.objects if o.type == "MESH"]
        self.assertEqual(len(meshes), 1)
        meshes[0].data.calc_loop_triangles()
        self.assertEqual(len(meshes[0].data.loop_triangles), summary["triangles"])
        self.assertTrue(meshes[0].data.uv_layers)

    def test_contact_sheet(self):
        samples.make_mallet_clean()
        _, objects, _ = run()
        scenes_before = len(bpy.data.scenes)
        objects_before = len(bpy.data.objects)
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "sheet.png")
            ac.render_contact_sheet(objects, path, tile=64, samples=1)
            img = bpy.data.images.load(path)
            self.assertEqual(tuple(img.size), (128, 128))
            px = list(img.pixels)
            bpy.data.images.remove(img)
        self.assertGreater(max(px[0::4]) - min(px[0::4]), 0.05, "sheet is a flat colour")
        # the temporary scene, camera and light are removed again
        self.assertEqual(len(bpy.data.scenes), scenes_before)
        self.assertEqual(len(bpy.data.objects), objects_before)


if __name__ == "__main__":
    argv = [sys.argv[0]] + (sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
    result = unittest.main(argv=argv, exit=False, verbosity=1).result
    sys.stdout.flush()
    sys.exit(0 if result.wasSuccessful() else 1)
