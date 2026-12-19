# asset-check: mallet_broken.blend

**Result: FAIL** - 6 failed, 2 warnings, 5 passed

Rules: `vrchat-prop-pc` | Blender 5.0.1 | asset-check 0.1.0

FBX export: skipped, checks did not pass

![contact sheet](broken_sheet.png)

Views: front, right (top row), back, three-quarter (bottom row).

## Problems

| Status | Check | Object | Detail | Fix |
|---|---|---|---|---|
| **FAIL** | unapplied_scale | Mallet | scale is (1.3, 1.3, 1.3), expected (1, 1, 1). | Object mode: Ctrl+A > Scale. |
| **FAIL** | unapplied_rotation | Mallet | object is rotated by 20.00 deg, expected 0 | Object mode: Ctrl+A > Rotation. |
| **WARN** | non_manifold | Mallet | 4 open boundary edges | Edit mode: Select > Select All by Trait > Non Manifold, then fill or delete. |
| **FAIL** | loose_verts | Mallet | 1 loose vertex (not connected to any edge) | Edit mode: Mesh > Clean Up > Delete Loose. |
| **WARN** | ngons | Mallet | 2 faces have more than 4 sides (allowed: 0) | Edit mode: Select > Select All by Trait > Faces by Sides (> 4), then triangulate or cut. |
| **FAIL** | flipped_normals | Mallet | 3 edges where neighbouring faces point opposite ways | Edit mode: select all, Mesh > Normals > Recalculate Outside (Shift+N). |
| **FAIL** | material_count | (scene) | 3 materials, limit is 2 | Merge materials into one atlas, remove unused slots. |
| **FAIL** | texture_size | (scene) | image 'T_Mallet' is 4096x4096, limit is 2048 px | Resize the image, or pick a power-of-two size. |

### Where

Element indices (first 20) after modifiers. Without modifiers they match the indices shown in Edit mode.

- Mallet / non_manifold / boundary_edges: 11, 23, 35, 47
- Mallet / loose_verts / verts: 40
- Mallet / ngons / faces: 18, 22
- Mallet / flipped_normals / winding_conflict_edges: 19, 27, 31

## All checks

| Status | Check | Object | Detail |
|---|---|---|---|
| FAIL | unapplied_scale | Mallet | scale is (1.3, 1.3, 1.3), expected (1, 1, 1). |
| FAIL | unapplied_rotation | Mallet | object is rotated by 20.00 deg, expected 0 |
| WARN | non_manifold | Mallet | 4 open boundary edges |
| FAIL | loose_verts | Mallet | 1 loose vertex (not connected to any edge) |
| ok | zero_area_faces | Mallet | no zero-area faces |
| WARN | ngons | Mallet | 2 faces have more than 4 sides (allowed: 0) |
| FAIL | flipped_normals | Mallet | 3 edges where neighbouring faces point opposite ways |
| info | flipped_normals | Mallet | 1 open mesh part(s): direction cannot be judged automatically, check with the Face Orientation overlay |
| ok | uv_missing | Mallet | UV map 'UVMap' |
| ok | uv_overlap | Mallet | 0.0% of faces overlap in UV space |
| ok | tri_count | (scene) | 70 triangles (budget 7000) |
| FAIL | material_count | (scene) | 3 materials, limit is 2 |
| FAIL | texture_size | (scene) | image 'T_Mallet' is 4096x4096, limit is 2048 px |
| ok | origin | Mallet | origin is inside the mesh bounding box (mode: inside_bounds) |

## Stats

1 object(s), 70 triangles, 3 material(s), 1 texture(s)

| Object | Triangles | Vertices | Material slots | Size (m) |
|---|---|---|---|---|
| Mallet | 70 | 41 | 3 | 0.231 x 0.1689 x 0.4875 |
