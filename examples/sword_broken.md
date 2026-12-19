# asset-check: sword_broken.blend

**Result: FAIL** - 3 failed, 0 warnings, 11 passed

Rules: `game-prop` | Blender 5.0.1 | asset-check 0.1.0

![contact sheet](sword_broken_sheet.png)

Views: front, right (top row), back, three-quarter (bottom row).

## Problems

| Status | Check | Object | Detail | Fix |
|---|---|---|---|---|
| **FAIL** | tri_count | (scene) | 16792 triangles, budget is 10000 | Reduce geometry (Decimate modifier or manual cleanup). |
| **FAIL** | material_count | Sword | 3 material slots, limit is 2 | Merge materials into one atlas, remove unused slots. |
| **FAIL** | texture_size | (scene) | image 'T_Sword_Blade' is 4096x4096, limit is 2048 px | Resize the image, or pick a power-of-two size. |

## All checks

| Status | Check | Object | Detail |
|---|---|---|---|
| ok | unapplied_scale | Sword | scale is applied |
| ok | unapplied_rotation | Sword | rotation is applied |
| ok | non_manifold | Sword | no non-manifold edges |
| ok | loose_verts | Sword | no loose vertices |
| ok | zero_area_faces | Sword | no zero-area faces |
| ok | ngons | Sword | 0 n-gons |
| ok | flipped_normals | Sword | normals are consistent |
| ok | uv_missing | Sword | UV map 'UVMap' |
| ok | uv_overlap | Sword | 0.0% of faces overlap in UV space |
| FAIL | tri_count | (scene) | 16792 triangles, budget is 10000 |
| FAIL | material_count | Sword | 3 material slots, limit is 2 |
| FAIL | texture_size | (scene) | image 'T_Sword_Blade' is 4096x4096, limit is 2048 px |
| ok | origin | Sword | origin is 0.0000 m from the bottom centre of the mesh (mode: bottom_center) |
| ok | ground_contact | (scene) | lowest point is on the ground (z = 0.0000) |

## Stats

1 object(s), 16792 triangles, 3 material(s), 1 texture(s)

| Object | Triangles | Vertices | Material slots | Size (m) |
|---|---|---|---|---|
| Sword | 16792 | 8404 | 3 | 0.2 x 0.056 x 1 |
