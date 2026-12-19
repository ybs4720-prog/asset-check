"""asset-check: rule-based checks for game-ready meshes, run inside headless Blender.

Usage:
    blender -b model.blend --python asset_check.py -- --report out.json
    blender -b model.blend --python asset_check.py -- --preset vrchat_prop_pc \
        --report out.json --export-fbx out.fbx --contact-sheet sheet.png

The .blend file is never saved. Exit code: 0 = no FAIL, 1 = at least one FAIL
(or a WARN with --strict), 2 = bad arguments or rules file.
"""
import argparse
import copy
import json
import math
import os
import re
import sys
import tempfile

import bpy
import bmesh
from mathutils import Quaternion, Vector

__version__ = "0.1.0"
SCHEMA = 1
MAX_LISTED = 20  # element indices listed per finding
UV_PAIR_BUDGET = 5000000  # triangle pair tests before the UV overlap check gives up

FAIL, WARN, PASS, INFO = "FAIL", "WARN", "PASS", "INFO"
LEVELS = {"fail": FAIL, "warn": WARN, "off": None}

DEFAULT_RULES = {
    "name": "default",
    "objects": {"include_hidden": False, "name_regex": None},
    "checks": {
        "unapplied_scale": {"level": "fail", "tolerance": 1e-4},
        "unapplied_rotation": {"level": "fail", "tolerance_deg": 0.01},
        "non_manifold": {"level": "warn", "allow_boundary": False},
        "loose_verts": {"level": "fail"},
        "zero_area_faces": {"level": "warn", "min_area": 1e-10},
        "ngons": {"level": "warn", "max": 0},
        "flipped_normals": {"level": "fail"},
        "uv_missing": {"level": "fail"},
        "uv_overlap": {"level": "warn", "tolerance": 1e-5, "max_percent": 0.0,
                       "max_tris": 200000},
        "tri_count": {"level": "fail", "max": 10000, "warn_above": None,
                      "scope": "scene"},
        "material_count": {"level": "fail", "max": 2, "scope": "object",
                           "require_material": True},
        "texture_size": {"level": "fail", "max_px": 2048, "power_of_two": "warn"},
        "origin": {"level": "warn", "mode": "bottom_center", "tolerance": 0.001},
        "ground_contact": {"level": "warn", "ground_z": 0.0, "tolerance": 0.001},
    },
    "fbx": {
        "object_types": ["MESH"],
        "apply_scale_options": "FBX_SCALE_ALL",
        "axis_forward": "-Z",
        "axis_up": "Y",
        "bake_space_transform": True,
        "use_mesh_modifiers": True,
        "mesh_smooth_type": "FACE",
        "add_leaf_bones": False,
        "path_mode": "AUTO",
        "embed_textures": False,
    },
}

HINTS = {
    "unapplied_scale": "Object mode: Ctrl+A > Scale.",
    "unapplied_rotation": "Object mode: Ctrl+A > Rotation.",
    "non_manifold": "Edit mode: Select > Select All by Trait > Non Manifold, then fill or delete.",
    "loose_verts": "Edit mode: Mesh > Clean Up > Delete Loose.",
    "zero_area_faces": "Edit mode: Mesh > Clean Up > Merge by Distance / Degenerate Dissolve.",
    "ngons": "Edit mode: Select > Select All by Trait > Faces by Sides (> 4), then triangulate or cut.",
    "flipped_normals": "Edit mode: select all, Mesh > Normals > Recalculate Outside (Shift+N).",
    "uv_missing": "Edit mode: UV > Unwrap (or Smart UV Project).",
    "uv_overlap": "UV editor: Select > Select Overlap, then move or repack the islands.",
    "tri_count": "Reduce geometry (Decimate modifier or manual cleanup).",
    "material_count": "Merge materials into one atlas, remove unused slots.",
    "texture_size": "Resize the image, or pick a power-of-two size.",
    "origin": "Object > Set Origin, or move the mesh in Edit mode.",
    "ground_contact": "Move the object so its lowest point sits on the ground plane.",
}


class RulesError(Exception):
    pass


# --------------------------------------------------------------------------
# rules
# --------------------------------------------------------------------------

def preset_dir():
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "presets")


def load_rules(path=None, preset=None):
    """Return DEFAULT_RULES with the user's file merged on top."""
    rules = copy.deepcopy(DEFAULT_RULES)
    if preset:
        path = os.path.join(preset_dir(), preset + ".json")
        if not os.path.isfile(path):
            raise RulesError("unknown preset '%s' (looked in presets/)" % preset)
    if path:
        try:
            with open(path, encoding="utf-8") as fp:
                user = json.load(fp)
        except (OSError, ValueError) as exc:
            raise RulesError("cannot read rules file: %s" % exc)
        merge_rules(rules, user)
    return rules


def merge_rules(rules, user):
    if not isinstance(user, dict):
        raise RulesError("rules file must be a JSON object")
    for key, value in user.items():
        if key.startswith("_"):
            continue  # "_comment" style keys are ignored
        if key == "name":
            rules["name"] = str(value)
        elif key in ("objects", "fbx"):
            if not isinstance(value, dict):
                raise RulesError("'%s' must be an object" % key)
            if key == "objects":
                unknown = set(value) - set(rules["objects"])
                if unknown:
                    raise RulesError("unknown key in 'objects': %s" % sorted(unknown))
            rules[key].update(value)
        elif key == "checks":
            if not isinstance(value, dict):
                raise RulesError("'checks' must be an object")
            for name, cfg in value.items():
                if name.startswith("_"):
                    continue
                if name not in rules["checks"]:
                    raise RulesError("unknown check '%s'. Known checks: %s"
                                     % (name, ", ".join(sorted(rules["checks"]))))
                if not isinstance(cfg, dict):
                    raise RulesError("check '%s' must be an object" % name)
                unknown = set(k for k in cfg if not k.startswith("_")) - set(rules["checks"][name])
                if unknown:
                    raise RulesError("unknown key in check '%s': %s" % (name, sorted(unknown)))
                rules["checks"][name].update(
                    {k: v for k, v in cfg.items() if not k.startswith("_")})
        else:
            raise RulesError("unknown top-level key '%s'" % key)
    for name, cfg in rules["checks"].items():
        if cfg.get("level") not in LEVELS:
            raise RulesError("check '%s': level must be fail, warn or off" % name)
    pot = rules["checks"]["texture_size"].get("power_of_two")
    if pot not in LEVELS:
        raise RulesError("texture_size.power_of_two must be fail, warn or off")
    if rules["checks"]["origin"]["mode"] not in ("bottom_center", "inside_bounds", "world_origin"):
        raise RulesError("origin.mode must be bottom_center, inside_bounds or world_origin")
    for name in ("tri_count", "material_count"):
        if rules["checks"][name]["scope"] not in ("scene", "object"):
            raise RulesError("%s.scope must be scene or object" % name)
    return rules


# --------------------------------------------------------------------------
# report
# --------------------------------------------------------------------------

class Report:
    def __init__(self, rules):
        self.rules = rules
        self.results = []

    def add(self, check, status, message, obj=None, value=None, limit=None, elements=None):
        entry = {"check": check, "status": status, "object": obj, "message": message}
        if value is not None:
            entry["value"] = value
        if limit is not None:
            entry["limit"] = limit
        if elements:
            entry["elements"] = {k: v[:MAX_LISTED] for k, v in elements.items() if v}
        if status in (FAIL, WARN) and check in HINTS:
            entry["fix"] = HINTS[check]
        self.results.append(entry)

    def level(self, check):
        """Status a problem gets for this check, or None when the check is off."""
        return LEVELS[self.rules["checks"][check]["level"]]

    def count(self, status):
        return sum(1 for r in self.results if r["status"] == status)

    @property
    def passed(self):
        return self.count(FAIL) == 0


# --------------------------------------------------------------------------
# geometry helpers
# --------------------------------------------------------------------------

def target_objects(scene, rules):
    cfg = rules["objects"]
    pattern = re.compile(cfg["name_regex"]) if cfg.get("name_regex") else None
    out = []
    for obj in scene.objects:
        if obj.type != "MESH":
            continue
        if obj.hide_render and not cfg.get("include_hidden"):
            continue
        if pattern and not pattern.search(obj.name):
            continue
        out.append(obj)
    return sorted(out, key=lambda o: o.name)


def face_islands(bm):
    """Connected groups of faces (connected through shared edges)."""
    seen = set()
    islands = []
    for face in bm.faces:
        if face.index in seen:
            continue
        stack = [face]
        seen.add(face.index)
        island = []
        while stack:
            f = stack.pop()
            island.append(f)
            for edge in f.edges:
                for other in edge.link_faces:
                    if other.index not in seen:
                        seen.add(other.index)
                        stack.append(other)
        islands.append(island)
    return islands


def signed_volume(faces):
    """Signed volume of a closed face set. Positive when normals point outward."""
    total = 0.0
    for f in faces:
        verts = [v.co for v in f.verts]
        v0 = verts[0]
        for i in range(1, len(verts) - 1):
            total += v0.dot(verts[i].cross(verts[i + 1]))
    return total / 6.0


def find_flipped(bm):
    """Return (winding_conflict_edges, inside_out_faces, open_islands).

    winding conflict: two faces share an edge but disagree on direction.
    inside out: a closed, consistently wound island whose volume is negative.
    Open islands cannot be judged for direction, only for consistency.
    """
    conflict_edges = [e.index for e in bm.edges
                      if len(e.link_faces) == 2 and not e.is_contiguous]
    conflict_set = set(conflict_edges)
    inside_out = []
    open_islands = 0
    for island in face_islands(bm):
        closed = True
        consistent = True
        for f in island:
            for e in f.edges:
                if len(e.link_faces) != 2:
                    closed = False
                elif e.index in conflict_set:
                    consistent = False
        if not closed:
            open_islands += 1
            continue
        if consistent and signed_volume(island) < 0.0:
            inside_out.extend(f.index for f in island)
    return conflict_edges, inside_out, open_islands


def _tri_overlap(a, b, eps):
    """Separating-axis test for two 2D triangles. Touching does not count."""
    for t1, t2 in ((a, b), (b, a)):
        for i in range(3):
            x1, y1 = t1[i]
            x2, y2 = t1[(i + 1) % 3]
            nx, ny = y1 - y2, x2 - x1
            length = math.hypot(nx, ny)
            if length == 0.0:
                continue
            nx /= length
            ny /= length
            p1 = [nx * x + ny * y for x, y in t1]
            p2 = [nx * x + ny * y for x, y in t2]
            if min(max(p1), max(p2)) - max(min(p1), min(p2)) <= eps:
                return False
    return True


def uv_overlapping_faces(me, eps=1e-5, budget=UV_PAIR_BUDGET):
    """Polygon indices whose UV triangles overlap a triangle of another polygon.

    Returns (indices, complete). complete is False when the pair budget ran out;
    the indices found so far are still correct, there may be more.
    """
    layer = me.uv_layers.active
    if layer is None:
        return [], True
    uvs = [0.0] * (len(me.loops) * 2)
    layer.data.foreach_get("uv", uvs)
    me.calc_loop_triangles()
    tris = []  # (points, bbox, polygon index)
    for lt in me.loop_triangles:
        pts = tuple((uvs[l * 2], uvs[l * 2 + 1]) for l in lt.loops)
        area = abs((pts[1][0] - pts[0][0]) * (pts[2][1] - pts[0][1])
                   - (pts[2][0] - pts[0][0]) * (pts[1][1] - pts[0][1])) * 0.5
        if area < 1e-12:
            continue
        xs = (pts[0][0], pts[1][0], pts[2][0])
        ys = (pts[0][1], pts[1][1], pts[2][1])
        tris.append((pts, (min(xs), min(ys), max(xs), max(ys)), lt.polygon_index))
    if len(tris) < 2:
        return [], True

    # hash grid sized to the typical triangle; unusually large triangles are kept apart
    extents = sorted(max(bb[2] - bb[0], bb[3] - bb[1]) for _, bb, _ in tris)
    size = max(extents[len(extents) // 2], 1e-9)

    def cell(x, y):
        return (math.floor(x / size), math.floor(y / size))

    grid = {}
    large = []
    for i, (_, bb, _) in enumerate(tris):
        c0 = cell(bb[0], bb[1])
        c1 = cell(bb[2], bb[3])
        if (c1[0] - c0[0] + 1) * (c1[1] - c0[1] + 1) > 256:
            large.append(i)
            continue
        for cx in range(c0[0], c1[0] + 1):
            for cy in range(c0[1], c1[1] + 1):
                grid.setdefault((cx, cy), []).append(i)

    flagged = set()
    spent = 0

    # each triangle that is not flagged yet looks for one partner, then stops
    for key, members in grid.items():
        if len(members) < 2:
            continue
        scanned = set()
        for i in members:
            if i in flagged:
                continue
            pi, bi, fi = tris[i]
            hit = False
            for j in members:
                if j == i or j in scanned:
                    continue
                pj, bbj, fj = tris[j]
                if fi == fj:
                    continue
                ix = max(bi[0], bbj[0])
                iy = max(bi[1], bbj[1])
                if ix >= min(bi[2], bbj[2]) or iy >= min(bi[3], bbj[3]):
                    continue
                if cell(ix, iy) != key:
                    continue  # this pair is tested in the cell of its bbox corner
                spent += 1
                if _tri_overlap(pi, pj, eps):
                    flagged.add(i)
                    flagged.add(j)
                    hit = True
                    break
            if not hit:
                scanned.add(i)
        if spent > budget:
            return sorted({tris[i][2] for i in flagged}), False

    large_set = set(large)
    for n, i in enumerate(large):
        pi, bi, fi = tris[i]
        spent += len(tris) // 8  # walking the whole list costs time even without a test
        for j in range(len(tris)):
            if j == i or (j in large_set and j < i):
                continue
            if i in flagged and j in flagged:
                continue
            pj, bbj, fj = tris[j]
            if fi == fj:
                continue
            if max(bi[0], bbj[0]) >= min(bi[2], bbj[2]) or max(bi[1], bbj[1]) >= min(bi[3], bbj[3]):
                continue
            spent += 1
            if _tri_overlap(pi, pj, eps):
                flagged.add(i)
                flagged.add(j)
        if spent > budget and n + 1 < len(large):
            return sorted({tris[i][2] for i in flagged}), False
    return sorted({tris[i][2] for i in flagged}), True


def uv_is_collapsed(me):
    layer = me.uv_layers.active
    if layer is None or len(me.loops) == 0:
        return False
    uvs = [0.0] * (len(me.loops) * 2)
    layer.data.foreach_get("uv", uvs)
    us, vs = uvs[0::2], uvs[1::2]
    return (max(us) - min(us)) < 1e-9 and (max(vs) - min(vs)) < 1e-9


def uv_zero_area_faces(me):
    """Polygon indices whose UVs cover no area (all corners on one point or line)."""
    layer = me.uv_layers.active
    if layer is None:
        return []
    uvs = [0.0] * (len(me.loops) * 2)
    layer.data.foreach_get("uv", uvs)
    me.calc_loop_triangles()
    has_area = set()
    for lt in me.loop_triangles:
        a, b, c = lt.loops
        area = abs((uvs[b * 2] - uvs[a * 2]) * (uvs[c * 2 + 1] - uvs[a * 2 + 1])
                   - (uvs[c * 2] - uvs[a * 2]) * (uvs[b * 2 + 1] - uvs[a * 2 + 1])) * 0.5
        if area >= 1e-12:
            has_area.add(lt.polygon_index)
    return [p.index for p in me.polygons if p.index not in has_area]


def material_images(mat):
    """Images used by Image Texture nodes of a material, including node groups."""
    found = {}
    seen = set()

    def walk(tree):
        if tree is None or tree.name_full in seen:
            return
        seen.add(tree.name_full)
        for node in tree.nodes:
            if node.type == "TEX_IMAGE" and node.image is not None:
                found[node.image.name] = node.image
            elif node.type == "GROUP":
                walk(node.node_tree)

    walk(getattr(mat, "node_tree", None))
    return found


# --------------------------------------------------------------------------
# checks
# --------------------------------------------------------------------------

def check_object(rep, obj, depsgraph):
    """Run every per-object check. Returns stats used by the scene-level checks."""
    checks = rep.rules["checks"]
    name = obj.name

    # transforms -----------------------------------------------------------
    lvl = rep.level("unapplied_scale")
    if lvl:
        tol = checks["unapplied_scale"]["tolerance"]
        scale = [round(s, 6) for s in obj.scale]
        if any(abs(s - 1.0) > tol for s in obj.scale):
            extra = " Negative scale also flips normals on export." if any(s < 0 for s in obj.scale) else ""
            rep.add("unapplied_scale", lvl, "scale is %s, expected (1, 1, 1).%s" % (tuple(scale), extra),
                    name, value=scale)
        else:
            rep.add("unapplied_scale", PASS, "scale is applied", name)

    lvl = rep.level("unapplied_rotation")
    if lvl:
        quat = obj.matrix_basis.to_quaternion()
        angle = math.degrees(2.0 * math.acos(max(-1.0, min(1.0, abs(quat.w)))))
        if angle > checks["unapplied_rotation"]["tolerance_deg"]:
            rep.add("unapplied_rotation", lvl, "object is rotated by %.2f deg, expected 0" % angle,
                    name, value=round(angle, 4))
        else:
            rep.add("unapplied_rotation", PASS, "rotation is applied", name)

    # geometry (after modifiers, as it would be exported) ----------------------
    eval_obj = obj.evaluated_get(depsgraph)
    me = eval_obj.to_mesh()
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.verts.ensure_lookup_table()
    bm.edges.ensure_lookup_table()
    bm.faces.ensure_lookup_table()
    me.calc_loop_triangles()
    tris = len(me.loop_triangles)
    world = obj.matrix_world
    world_cos = [world @ v.co for v in bm.verts]

    lvl = rep.level("non_manifold")
    if lvl:
        boundary = [e.index for e in bm.edges if len(e.link_faces) == 1]
        wire = [e.index for e in bm.edges if len(e.link_faces) == 0]
        multi = [e.index for e in bm.edges if len(e.link_faces) > 2]
        allow = checks["non_manifold"]["allow_boundary"]
        bad = len(wire) + len(multi) + (0 if allow else len(boundary))
        if bad:
            parts = []
            if boundary and not allow:
                parts.append("%d open boundary edges" % len(boundary))
            if wire:
                parts.append("%d wire edges" % len(wire))
            if multi:
                parts.append("%d edges shared by 3+ faces" % len(multi))
            rep.add("non_manifold", lvl, ", ".join(parts), name, value=bad,
                    elements={"boundary_edges": [] if allow else boundary,
                              "wire_edges": wire, "multi_face_edges": multi})
        else:
            note = " (%d boundary edges allowed by rules)" % len(boundary) if allow and boundary else ""
            rep.add("non_manifold", PASS, "no non-manifold edges" + note, name)

    lvl = rep.level("loose_verts")
    if lvl:
        loose = [v.index for v in bm.verts if not v.link_edges]
        if loose:
            rep.add("loose_verts", lvl, "%d loose %s (not connected to any edge)"
                    % (len(loose), "vertex" if len(loose) == 1 else "vertices"),
                    name, value=len(loose), elements={"verts": loose})
        else:
            rep.add("loose_verts", PASS, "no loose vertices", name)

    lvl = rep.level("zero_area_faces")
    if lvl:
        min_area = checks["zero_area_faces"]["min_area"]
        zero = [f.index for f in bm.faces if f.calc_area() < min_area]
        if zero:
            rep.add("zero_area_faces", lvl, "%d faces have no area" % len(zero),
                    name, value=len(zero), elements={"faces": zero})
        else:
            rep.add("zero_area_faces", PASS, "no zero-area faces", name)

    lvl = rep.level("ngons")
    if lvl:
        limit = checks["ngons"]["max"]
        ngons = [f.index for f in bm.faces if len(f.verts) > 4]
        if len(ngons) > limit:
            rep.add("ngons", lvl, "%d faces have more than 4 sides (allowed: %d)" % (len(ngons), limit),
                    name, value=len(ngons), limit=limit, elements={"faces": ngons})
        else:
            rep.add("ngons", PASS, "%d n-gons" % len(ngons), name, value=len(ngons), limit=limit)

    lvl = rep.level("flipped_normals")
    if lvl:
        conflicts, inside_out, open_islands = find_flipped(bm)
        if conflicts or inside_out:
            parts = []
            if conflicts:
                parts.append("%d edges where neighbouring faces point opposite ways" % len(conflicts))
            if inside_out:
                parts.append("%d faces in closed parts that are inside out" % len(inside_out))
            rep.add("flipped_normals", lvl, ", ".join(parts), name,
                    value=len(conflicts) + len(inside_out),
                    elements={"winding_conflict_edges": conflicts, "inside_out_faces": inside_out})
        else:
            rep.add("flipped_normals", PASS, "normals are consistent", name)
        if open_islands:
            rep.add("flipped_normals", INFO,
                    "%d open mesh part(s): direction cannot be judged automatically, "
                    "check with the Face Orientation overlay" % open_islands, name)

    # UVs --------------------------------------------------------------------
    has_uv = me.uv_layers.active is not None and len(me.polygons) > 0
    lvl = rep.level("uv_missing")
    if lvl:
        if me.uv_layers.active is None:
            rep.add("uv_missing", lvl, "mesh has no UV map", name)
        elif uv_is_collapsed(me):
            rep.add("uv_missing", lvl, "UV map exists but every coordinate is the same point", name)
        else:
            rep.add("uv_missing", PASS, "UV map '%s'" % me.uv_layers.active.name, name)
            flat = uv_zero_area_faces(me)
            if flat:
                rep.add("uv_missing", INFO, "%d of %d faces have no area in UV space "
                        "(fine for palette textures, otherwise unwrap them)" % (len(flat), len(me.polygons)),
                        name, value=len(flat), elements={"faces": flat})

    lvl = rep.level("uv_overlap")
    if lvl and has_uv:
        cfg = checks["uv_overlap"]
        if tris > cfg["max_tris"]:
            rep.add("uv_overlap", INFO, "skipped: %d triangles is above max_tris %d" % (tris, cfg["max_tris"]), name)
        else:
            faces, complete = uv_overlapping_faces(me, cfg["tolerance"])
            percent = 100.0 * len(faces) / max(1, len(me.polygons))
            more = "" if complete else " or more; the check stopped early on this very dense UV layout"
            if percent > cfg["max_percent"]:
                rep.add("uv_overlap", lvl, "%d of %d faces overlap another face in UV space (%.1f%%%s)"
                        % (len(faces), len(me.polygons), percent, more), name,
                        value=round(percent, 2), limit=cfg["max_percent"], elements={"faces": faces})
            elif not complete:
                rep.add("uv_overlap", INFO, "check stopped early on a very dense UV layout; "
                        "%.1f%% of faces overlap so far" % percent, name, value=round(percent, 2))
            else:
                rep.add("uv_overlap", PASS, "%.1f%% of faces overlap in UV space" % percent, name,
                        value=round(percent, 2), limit=cfg["max_percent"])

    # materials ----------------------------------------------------------------
    slots = list(obj.material_slots)
    mats = [s.material for s in slots if s.material is not None]

    # bounds -------------------------------------------------------------------
    stats = {"name": name, "tris": tris, "verts": len(bm.verts), "faces": len(bm.faces),
             "slots": len(slots), "materials": mats, "empty_slots": len(slots) - len(mats),
             "bounds": None}
    if world_cos:
        lo = Vector((min(c.x for c in world_cos), min(c.y for c in world_cos), min(c.z for c in world_cos)))
        hi = Vector((max(c.x for c in world_cos), max(c.y for c in world_cos), max(c.z for c in world_cos)))
        stats["bounds"] = (lo, hi)

        lvl = rep.level("origin")
        if lvl:
            cfg = checks["origin"]
            tol = cfg["tolerance"]
            origin = world.translation
            mode = cfg["mode"]
            if mode == "bottom_center":
                target = Vector(((lo.x + hi.x) / 2, (lo.y + hi.y) / 2, lo.z))
                dist = (origin - target).length
                ok = dist <= tol
                msg = "origin is %.4f m from the bottom centre of the mesh" % dist
            elif mode == "inside_bounds":
                ok = all(lo[i] - tol <= origin[i] <= hi[i] + tol for i in range(3))
                dist = None
                msg = "origin is %s the mesh bounding box" % ("inside" if ok else "outside")
            else:  # world_origin
                dist = origin.length
                ok = dist <= tol
                msg = "origin is %.4f m from the world origin" % dist
            rep.add("origin", PASS if ok else lvl, msg + " (mode: %s)" % mode, name,
                    value=None if dist is None else round(dist, 5), limit=tol)

    bm.free()
    eval_obj.to_mesh_clear()
    return stats


def check_scene(rep, stats):
    checks = rep.rules["checks"]

    # triangle budget ----------------------------------------------------------
    lvl = rep.level("tri_count")
    if lvl:
        cfg = checks["tri_count"]
        if cfg["scope"] == "scene":
            items = [(None, sum(s["tris"] for s in stats))]
        else:
            items = [(s["name"], s["tris"]) for s in stats]
        for obj_name, tris in items:
            if tris > cfg["max"]:
                rep.add("tri_count", lvl, "%d triangles, budget is %d" % (tris, cfg["max"]),
                        obj_name, value=tris, limit=cfg["max"])
            elif cfg.get("warn_above") is not None and tris > cfg["warn_above"]:
                rep.add("tri_count", WARN, "%d triangles, above the target of %d (hard limit %d)"
                        % (tris, cfg["warn_above"], cfg["max"]), obj_name, value=tris, limit=cfg["max"])
            else:
                rep.add("tri_count", PASS, "%d triangles (budget %d)" % (tris, cfg["max"]),
                        obj_name, value=tris, limit=cfg["max"])

    # materials ----------------------------------------------------------------
    lvl = rep.level("material_count")
    if lvl:
        cfg = checks["material_count"]
        for s in stats:
            if s["empty_slots"]:
                rep.add("material_count", lvl, "%d empty material slot(s)" % s["empty_slots"], s["name"])
            if cfg["require_material"] and not s["materials"]:
                rep.add("material_count", lvl, "object has no material", s["name"], value=0)
        if cfg["scope"] == "scene":
            unique = sorted({m.name for s in stats for m in s["materials"]})
            items = [(None, len(unique))]
        else:
            items = [(s["name"], s["slots"]) for s in stats]
        for obj_name, count in items:
            what = "materials" if obj_name is None else "material slots"
            if count > cfg["max"]:
                rep.add("material_count", lvl, "%d %s, limit is %d" % (count, what, cfg["max"]),
                        obj_name, value=count, limit=cfg["max"])
            else:
                rep.add("material_count", PASS, "%d %s (limit %d)" % (count, what, cfg["max"]),
                        obj_name, value=count, limit=cfg["max"])

    # textures -----------------------------------------------------------------
    images = {}
    for s in stats:
        for mat in s["materials"]:
            images.update(material_images(mat))
    lvl = rep.level("texture_size")
    if lvl:
        cfg = checks["texture_size"]
        pot_lvl = LEVELS[cfg["power_of_two"]]
        if not images:
            rep.add("texture_size", INFO, "no image textures in the checked materials")
        for img_name in sorted(images):
            w, h = images[img_name].size
            if w == 0 or h == 0:
                rep.add("texture_size", lvl, "image '%s' has no pixel data (file missing?)" % img_name,
                        value=[w, h])
                continue
            ok = True
            if max(w, h) > cfg["max_px"]:
                rep.add("texture_size", lvl, "image '%s' is %dx%d, limit is %d px" % (img_name, w, h, cfg["max_px"]),
                        value=[w, h], limit=cfg["max_px"])
                ok = False
            if pot_lvl and ((w & (w - 1)) or (h & (h - 1))):
                rep.add("texture_size", pot_lvl, "image '%s' is %dx%d, not a power of two" % (img_name, w, h),
                        value=[w, h])
                ok = False
            if ok:
                rep.add("texture_size", PASS, "image '%s' is %dx%d" % (img_name, w, h),
                        value=[w, h], limit=cfg["max_px"])

    # ground contact -------------------------------------------------------------
    lvl = rep.level("ground_contact")
    bounds = [s["bounds"] for s in stats if s["bounds"]]
    if lvl and bounds:
        cfg = checks["ground_contact"]
        lowest = min(b[0].z for b in bounds)
        gap = lowest - cfg["ground_z"]
        if abs(gap) <= cfg["tolerance"]:
            rep.add("ground_contact", PASS, "lowest point is on the ground (z = %.4f)" % lowest,
                    value=round(gap, 5), limit=cfg["tolerance"])
        else:
            word = "above" if gap > 0 else "below"
            rep.add("ground_contact", lvl, "lowest point is %.4f m %s the ground plane (z = %g)"
                    % (abs(gap), word, cfg["ground_z"]), value=round(gap, 5), limit=cfg["tolerance"])
    return images


def run_checks(rules, scene=None):
    """Check the scene against the rules. Returns (Report, objects, stats dict)."""
    scene = scene or bpy.context.scene
    rep = Report(rules)
    objects = target_objects(scene, rules)
    if not objects:
        rep.add("objects", FAIL, "no mesh objects to check (hidden-from-render objects are skipped)")
        return rep, objects, {"objects": 0, "triangles": 0, "materials": 0, "textures": 0, "per_object": []}
    depsgraph = bpy.context.evaluated_depsgraph_get()
    stats = [check_object(rep, obj, depsgraph) for obj in objects]
    images = check_scene(rep, stats)
    order = ["objects"] + list(rules["checks"])
    rep.results.sort(key=lambda r: (order.index(r["check"]), r["object"] or ""))
    summary = {
        "objects": len(objects),
        "triangles": sum(s["tris"] for s in stats),
        "materials": len({m.name for s in stats for m in s["materials"]}),
        "textures": len(images),
        "per_object": [{"name": s["name"], "triangles": s["tris"], "vertices": s["verts"],
                        "faces": s["faces"], "material_slots": s["slots"],
                        "size_m": None if not s["bounds"] else
                        [round(s["bounds"][1][i] - s["bounds"][0][i], 4) for i in range(3)]}
                       for s in stats],
    }
    return rep, objects, summary


# --------------------------------------------------------------------------
# export and contact sheet
# --------------------------------------------------------------------------

def export_fbx(objects, path, fbx_rules):
    """Export the checked objects. Changes the selection in memory only."""
    opts = dict(fbx_rules)
    types = set(opts.pop("object_types", ["MESH"]))
    for obj in bpy.context.view_layer.objects:
        obj.select_set(False)
    selected = []
    for obj in objects:
        if obj.name not in bpy.context.view_layer.objects:
            continue
        obj.hide_set(False)
        obj.select_set(True)
        selected.append(obj)
        parent = obj.parent
        if "ARMATURE" in types and parent is not None and parent.type == "ARMATURE":
            parent.hide_set(False)
            parent.select_set(True)
    if not selected:
        raise RuntimeError("none of the checked objects is in the active view layer")
    bpy.context.view_layer.objects.active = selected[0]
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    bpy.ops.export_scene.fbx(filepath=path, use_selection=True, object_types=types, **opts)
    if not os.path.isfile(path) or os.path.getsize(path) == 0:
        raise RuntimeError("FBX exporter did not write a file")


SHEET_VIEWS = [("front", (0.0, -1.0, 0.0)), ("right", (1.0, 0.0, 0.0)),
               ("back", (0.0, 1.0, 0.0)), ("three-quarter", (1.0, -1.0, 0.8))]


def render_contact_sheet(objects, path, tile=512, samples=16):
    """Render front / right / back / three-quarter views into one 2x2 PNG.

    Uses a temporary scene, so the scene in the file is left alone.
    """
    import numpy as np

    depsgraph = bpy.context.evaluated_depsgraph_get()
    points = []
    for obj in objects:
        eval_obj = obj.evaluated_get(depsgraph)
        points.extend(obj.matrix_world @ Vector(c) for c in eval_obj.bound_box)
    lo = Vector([min(p[i] for p in points) for i in range(3)])
    hi = Vector([max(p[i] for p in points) for i in range(3)])
    center = (lo + hi) / 2
    radius = max((hi - lo).length / 2, 1e-4)

    scene = bpy.data.scenes.new("asset_check_sheet")
    created = [scene]
    try:
        for obj in objects:
            scene.collection.objects.link(obj)
        scene.render.engine = "CYCLES"
        scene.cycles.device = "CPU"
        scene.cycles.samples = samples
        scene.cycles.use_denoising = False
        scene.render.resolution_x = tile
        scene.render.resolution_y = tile
        scene.render.resolution_percentage = 100
        scene.render.image_settings.file_format = "PNG"
        scene.render.image_settings.color_mode = "RGB"
        scene.view_settings.view_transform = "Standard"

        world = bpy.data.worlds.new("asset_check_world")
        created.append(world)
        if world.node_tree is None:
            world.use_nodes = True
        nodes = world.node_tree.nodes
        nodes.clear()
        bg = nodes.new("ShaderNodeBackground")
        bg.inputs["Color"].default_value = (0.75, 0.75, 0.75, 1.0)
        bg.inputs["Strength"].default_value = 1.0
        out = nodes.new("ShaderNodeOutputWorld")
        world.node_tree.links.new(bg.outputs["Background"], out.inputs["Surface"])
        scene.world = world

        cam_data = bpy.data.cameras.new("asset_check_cam")
        cam_data.type = "ORTHO"
        cam_data.ortho_scale = radius * 2.2
        cam_data.clip_start = radius * 0.01
        cam_data.clip_end = radius * 10
        cam = bpy.data.objects.new("asset_check_cam", cam_data)
        sun_data = bpy.data.lights.new("asset_check_sun", "SUN")
        sun_data.energy = 2.5
        sun = bpy.data.objects.new("asset_check_sun", sun_data)
        created += [cam, cam_data, sun, sun_data]
        scene.collection.objects.link(cam)
        scene.collection.objects.link(sun)
        scene.camera = cam

        tiles = []
        tmp = tempfile.mkdtemp(prefix="asset_check_")
        for i, (_, direction) in enumerate(SHEET_VIEWS):
            d = Vector(direction).normalized()
            quat = d.to_track_quat("Z", "Y")
            cam.location = center + d * radius * 3
            cam.rotation_euler = quat.to_euler()
            # light comes from the upper left of each view
            sun.rotation_euler = (quat @ Quaternion((1, 0, 0), math.radians(-35))
                                  @ Quaternion((0, 1, 0), math.radians(-30))).to_euler()
            tile_path = os.path.join(tmp, "view_%d.png" % i)
            scene.render.filepath = tile_path
            bpy.ops.render.render(write_still=True, scene=scene.name)
            img = bpy.data.images.load(tile_path)
            px = np.empty(tile * tile * 4, dtype=np.float32)
            img.pixels.foreach_get(px)
            tiles.append(px.reshape(tile, tile, 4))
            bpy.data.images.remove(img)
            os.remove(tile_path)
        os.rmdir(tmp)

        # image rows are stored bottom-up: the bottom row of the sheet comes first
        sheet = np.concatenate([np.concatenate([tiles[2], tiles[3]], axis=1),
                                np.concatenate([tiles[0], tiles[1]], axis=1)], axis=0)
        out_img = bpy.data.images.new("asset_check_sheet", tile * 2, tile * 2, alpha=False)
        out_img.pixels.foreach_set(sheet.ravel())
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        out_img.filepath_raw = path
        out_img.file_format = "PNG"
        out_img.save()
        bpy.data.images.remove(out_img)
    finally:
        for block in created:
            try:
                if isinstance(block, bpy.types.Scene):
                    bpy.data.scenes.remove(block)
                elif isinstance(block, bpy.types.Object):
                    bpy.data.objects.remove(block)
                elif isinstance(block, bpy.types.World):
                    bpy.data.worlds.remove(block)
                elif isinstance(block, bpy.types.Camera):
                    bpy.data.cameras.remove(block)
                elif isinstance(block, bpy.types.Light):
                    bpy.data.lights.remove(block)
            except (ReferenceError, RuntimeError):
                pass


# --------------------------------------------------------------------------
# output
# --------------------------------------------------------------------------

def build_result(rep, summary, extra):
    data = {
        "schema": SCHEMA,
        "tool": "asset-check " + __version__,
        "blender": bpy.app.version_string,
        "file": os.path.basename(bpy.data.filepath) or "(unsaved)",
        "rules": rep.rules["name"],
        "pass": rep.passed,
        "counts": {"fail": rep.count(FAIL), "warn": rep.count(WARN),
                   "pass": rep.count(PASS), "info": rep.count(INFO)},
        "stats": summary,
        "results": rep.results,
    }
    data.update(extra)
    return data


def to_markdown(data, sheet_link=None):
    icon = {FAIL: "FAIL", WARN: "WARN", PASS: "ok", INFO: "info"}
    c = data["counts"]
    lines = [
        "# asset-check: %s" % data["file"],
        "",
        "**Result: %s** - %d failed, %d warnings, %d passed" % ("PASS" if data["pass"] else "FAIL",
                                                               c["fail"], c["warn"], c["pass"]),
        "",
        "Rules: `%s` | Blender %s | %s" % (data["rules"], data["blender"], data["tool"]),
        "",
    ]
    if "fbx" in data:
        lines += ["FBX export: %s" % data["fbx"], ""]
    if sheet_link:
        lines += ["![contact sheet](%s)" % sheet_link, "",
                  "Views: front, right (top row), back, three-quarter (bottom row).", ""]
    problems = [r for r in data["results"] if r["status"] in (FAIL, WARN)]
    if problems:
        lines += ["## Problems", "", "| Status | Check | Object | Detail | Fix |", "|---|---|---|---|---|"]
        for r in problems:
            lines.append("| **%s** | %s | %s | %s | %s |" % (
                r["status"], r["check"], r["object"] or "(scene)", r["message"], r.get("fix", "")))
        lines.append("")
        listed = [r for r in problems if r.get("elements")]
        if listed:
            lines += ["### Where", "",
                      "Element indices (first %d) after modifiers. Without modifiers they match the "
                      "indices shown in Edit mode." % MAX_LISTED, ""]
            for r in listed:
                for kind, idx in r["elements"].items():
                    lines.append("- %s / %s / %s: %s" % (r["object"] or "(scene)", r["check"], kind,
                                                         ", ".join(str(i) for i in idx)))
            lines.append("")
    lines += ["## All checks", "", "| Status | Check | Object | Detail |", "|---|---|---|---|"]
    for r in data["results"]:
        lines.append("| %s | %s | %s | %s |" % (icon[r["status"]], r["check"],
                                               r["object"] or "(scene)", r["message"]))
    s = data["stats"]
    lines += ["", "## Stats", "",
              "%d object(s), %d triangles, %d material(s), %d texture(s)" % (
                  s["objects"], s["triangles"], s["materials"], s["textures"]), ""]
    if s["per_object"]:
        lines += ["| Object | Triangles | Vertices | Material slots | Size (m) |", "|---|---|---|---|---|"]
        for o in s["per_object"]:
            size = "-" if not o["size_m"] else " x ".join("%g" % v for v in o["size_m"])
            lines.append("| %s | %d | %d | %d | %s |" % (o["name"], o["triangles"], o["vertices"],
                                                        o["material_slots"], size))
        lines.append("")
    return "\n".join(lines)


def write_text(path, text):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fp:
        fp.write(text)


def parse_args(argv):
    p = argparse.ArgumentParser(
        prog="blender -b FILE.blend --python asset_check.py --",
        description="Check the meshes in a .blend file against a rules file.")
    src = p.add_mutually_exclusive_group()
    src.add_argument("--rules", metavar="JSON", help="rules file (merged over the built-in defaults)")
    src.add_argument("--preset", metavar="NAME", help="name of a file in presets/, without .json")
    p.add_argument("--report", metavar="JSON", help="where to write the JSON report")
    p.add_argument("--report-md", metavar="MD",
                   help="where to write the Markdown report (default: next to --report)")
    p.add_argument("--no-md", action="store_true", help="do not write a Markdown report")
    p.add_argument("--export-fbx", metavar="FBX", help="export the checked objects, only if nothing failed")
    p.add_argument("--contact-sheet", metavar="PNG", help="render a 2x2 sheet of four views")
    p.add_argument("--strict", action="store_true", help="treat warnings as failures")
    return p.parse_args(argv)


def main(argv=None):
    if argv is None:
        argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    try:
        args = parse_args(argv)
    except SystemExit as exc:
        return 0 if exc.code == 0 else 2
    try:
        rules = load_rules(args.rules, args.preset)
    except RulesError as exc:
        print("asset-check: rules error: %s" % exc)
        return 2

    rep, objects, summary = run_checks(rules)
    ok = rep.passed and not (args.strict and rep.count(WARN))
    extra = {}
    if args.strict:
        extra["strict"] = True
        extra["pass"] = ok

    if args.export_fbx:
        if ok:
            try:
                export_fbx(objects, args.export_fbx, rules["fbx"])
                extra["fbx"] = "written (%s)" % os.path.basename(args.export_fbx)
            except Exception as exc:  # exporter errors should end up in the report
                rep.add("objects", FAIL, "FBX export failed: %s" % exc)
                extra["fbx"] = "failed"
                extra["pass"] = ok = False
        else:
            extra["fbx"] = "skipped, checks did not pass"

    sheet_link = None
    if args.contact_sheet and objects:
        try:
            render_contact_sheet(objects, args.contact_sheet)
            extra["contact_sheet"] = os.path.basename(args.contact_sheet)
        except Exception as exc:
            rep.add("objects", INFO, "contact sheet could not be rendered: %s" % exc)

    data = build_result(rep, summary, extra)
    if args.report:
        write_text(args.report, json.dumps(data, indent=2, ensure_ascii=False) + "\n")
    md_path = args.report_md
    if md_path is None and args.report and not args.no_md:
        md_path = os.path.splitext(args.report)[0] + ".md"
    if md_path and not args.no_md:
        if "contact_sheet" in extra:
            try:
                sheet_link = os.path.relpath(os.path.abspath(args.contact_sheet),
                                             os.path.dirname(os.path.abspath(md_path))).replace("\\", "/")
            except ValueError:  # different drive on Windows
                sheet_link = os.path.basename(args.contact_sheet)
        write_text(md_path, to_markdown(data, sheet_link))

    c = data["counts"]
    print("asset-check: %s  %s  (%d fail, %d warn, %d pass)"
          % ("PASS" if ok else "FAIL", data["file"], c["fail"], c["warn"], c["pass"]))
    for r in rep.results:
        if r["status"] in (FAIL, WARN):
            print("  [%s] %s%s: %s" % (r["status"], r["check"],
                                       " / " + r["object"] if r["object"] else "", r["message"]))
    if "fbx" in extra:
        print("  fbx: %s" % extra["fbx"])
    return 0 if ok else 1


if __name__ == "__main__":
    code = main()
    sys.stdout.flush()
    sys.exit(code)
