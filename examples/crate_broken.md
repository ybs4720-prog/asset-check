# asset-check: crate_broken.blend

**Result: FAIL** - 2 failed, 1 warnings, 11 passed

Rules: `game-prop` | Blender 5.0.1 | asset-check 0.1.0

![contact sheet](crate_broken_sheet.png)

Views: front, right (top row), back, three-quarter (bottom row).

## Problems

| Status | Check | Object | Detail | Fix |
|---|---|---|---|---|
| **FAIL** | unapplied_scale | Crate | scale is (1.0, 1.6, 0.8), expected (1, 1, 1). | Object mode: Ctrl+A > Scale. |
| **FAIL** | loose_verts | Crate | 3 loose vertices (not connected to any edge) | Edit mode: Mesh > Clean Up > Delete Loose. |
| **WARN** | origin | Crate | origin is 0.0500 m from the bottom centre of the mesh (mode: bottom_center) | Object > Set Origin, or move the mesh in Edit mode. |

### Where

Element indices (first 20) after modifiers. Without modifiers they match the indices shown in Edit mode.

- Crate / loose_verts / verts: 32, 33, 34

## All checks

| Status | Check | Object | Detail |
|---|---|---|---|
| FAIL | unapplied_scale | Crate | scale is (1.0, 1.6, 0.8), expected (1, 1, 1). |
| ok | unapplied_rotation | Crate | rotation is applied |
| ok | non_manifold | Crate | no non-manifold edges |
| FAIL | loose_verts | Crate | 3 loose vertices (not connected to any edge) |
| ok | zero_area_faces | Crate | no zero-area faces |
| ok | ngons | Crate | 0 n-gons |
| ok | flipped_normals | Crate | normals are consistent |
| ok | uv_missing | Crate | UV map 'UVMap' |
| info | uv_missing | Crate | 24 of 30 faces have no area in UV space (fine for palette textures, otherwise unwrap them) |
| ok | uv_overlap | Crate | 0.0% of faces overlap in UV space |
| ok | tri_count | (scene) | 60 triangles (budget 10000) |
| ok | material_count | Crate | 1 material slots (limit 2) |
| ok | texture_size | (scene) | image 'T_Crate' is 512x512 |
| WARN | origin | Crate | origin is 0.0500 m from the bottom centre of the mesh (mode: bottom_center) |
| ok | ground_contact | (scene) | lowest point is on the ground (z = 0.0000) |

## Stats

1 object(s), 60 triangles, 1 material(s), 1 texture(s)

| Object | Triangles | Vertices | Material slots | Size (m) |
|---|---|---|---|---|
| Crate | 60 | 35 | 1 | 0.7 x 0.96 x 0.48 |
