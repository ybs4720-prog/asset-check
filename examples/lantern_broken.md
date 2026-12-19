# asset-check: lantern_broken.blend

**Result: FAIL** - 2 failed, 0 warnings, 10 passed

Rules: `game-prop` | Blender 5.0.1 | asset-check 0.1.0

![contact sheet](lantern_broken_sheet.png)

Views: front, right (top row), back, three-quarter (bottom row).

## Problems

| Status | Check | Object | Detail | Fix |
|---|---|---|---|---|
| **FAIL** | flipped_normals | Lantern | 4 edges where neighbouring faces point opposite ways, 36 faces in closed parts that are inside out | Edit mode: select all, Mesh > Normals > Recalculate Outside (Shift+N). |
| **FAIL** | uv_missing | Lantern | mesh has no UV map | Edit mode: UV > Unwrap (or Smart UV Project). |

### Where

Element indices (first 20) after modifiers. Without modifiers they match the indices shown in Edit mode.

- Lantern / flipped_normals / winding_conflict_edges: 72, 74, 76, 77
- Lantern / flipped_normals / inside_out_faces: 72, 105, 102, 99, 96, 93, 90, 87, 84, 81, 78, 80, 77, 76, 73, 106, 103, 100, 97, 94

## All checks

| Status | Check | Object | Detail |
|---|---|---|---|
| ok | unapplied_scale | Lantern | scale is applied |
| ok | unapplied_rotation | Lantern | rotation is applied |
| ok | non_manifold | Lantern | no non-manifold edges |
| ok | loose_verts | Lantern | no loose vertices |
| ok | zero_area_faces | Lantern | no zero-area faces |
| ok | ngons | Lantern | 0 n-gons |
| FAIL | flipped_normals | Lantern | 4 edges where neighbouring faces point opposite ways, 36 faces in closed parts that are inside out |
| FAIL | uv_missing | Lantern | mesh has no UV map |
| ok | tri_count | (scene) | 144 triangles (budget 10000) |
| ok | material_count | Lantern | 1 material slots (limit 2) |
| info | texture_size | (scene) | no image textures in the checked materials |
| ok | origin | Lantern | origin is 0.0000 m from the bottom centre of the mesh (mode: bottom_center) |
| ok | ground_contact | (scene) | lowest point is on the ground (z = 0.0000) |

## Stats

1 object(s), 144 triangles, 1 material(s), 0 texture(s)

| Object | Triangles | Vertices | Material slots | Size (m) |
|---|---|---|---|---|
| Lantern | 144 | 78 | 1 | 0.22 x 0.22 x 0.31 |
