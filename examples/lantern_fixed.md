# asset-check: lantern_fixed.blend

**Result: PASS** - 0 failed, 0 warnings, 13 passed

Rules: `game-prop` | Blender 5.0.1 | asset-check 0.1.0

![contact sheet](lantern_fixed_sheet.png)

Views: front, right (top row), back, three-quarter (bottom row).

## All checks

| Status | Check | Object | Detail |
|---|---|---|---|
| ok | unapplied_scale | Lantern | scale is applied |
| ok | unapplied_rotation | Lantern | rotation is applied |
| ok | non_manifold | Lantern | no non-manifold edges |
| ok | loose_verts | Lantern | no loose vertices |
| ok | zero_area_faces | Lantern | no zero-area faces |
| ok | ngons | Lantern | 0 n-gons |
| ok | flipped_normals | Lantern | normals are consistent |
| ok | uv_missing | Lantern | UV map 'UVMap' |
| ok | uv_overlap | Lantern | 0.0% of faces overlap in UV space |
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
