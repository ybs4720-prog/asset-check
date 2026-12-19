# asset-check: crate_fixed.blend

**Result: PASS** - 0 failed, 0 warnings, 14 passed

Rules: `game-prop` | Blender 5.0.1 | asset-check 0.1.0

![contact sheet](crate_fixed_sheet.png)

Views: front, right (top row), back, three-quarter (bottom row).

## All checks

| Status | Check | Object | Detail |
|---|---|---|---|
| ok | unapplied_scale | Crate | scale is applied |
| ok | unapplied_rotation | Crate | rotation is applied |
| ok | non_manifold | Crate | no non-manifold edges |
| ok | loose_verts | Crate | no loose vertices |
| ok | zero_area_faces | Crate | no zero-area faces |
| ok | ngons | Crate | 0 n-gons |
| ok | flipped_normals | Crate | normals are consistent |
| ok | uv_missing | Crate | UV map 'UVMap' |
| info | uv_missing | Crate | 24 of 30 faces have no area in UV space (fine for palette textures, otherwise unwrap them) |
| ok | uv_overlap | Crate | 0.0% of faces overlap in UV space |
| ok | tri_count | (scene) | 60 triangles (budget 10000) |
| ok | material_count | Crate | 1 material slots (limit 2) |
| ok | texture_size | (scene) | image 'T_Crate' is 512x512 |
| ok | origin | Crate | origin is 0.0000 m from the bottom centre of the mesh (mode: bottom_center) |
| ok | ground_contact | (scene) | lowest point is on the ground (z = 0.0000) |

## Stats

1 object(s), 60 triangles, 1 material(s), 1 texture(s)

| Object | Triangles | Vertices | Material slots | Size (m) |
|---|---|---|---|---|
| Crate | 60 | 32 | 1 | 0.6 x 0.96 x 0.48 |
