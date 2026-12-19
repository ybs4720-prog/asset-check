# asset-check: mallet_clean.blend

**Result: PASS** - 0 failed, 0 warnings, 13 passed

Rules: `vrchat-prop-pc` | Blender 5.0.1 | asset-check 0.1.0

FBX export: written (clean.fbx)

![contact sheet](clean_sheet.png)

Views: front, right (top row), back, three-quarter (bottom row).

## All checks

| Status | Check | Object | Detail |
|---|---|---|---|
| ok | unapplied_scale | Mallet | scale is applied |
| ok | unapplied_rotation | Mallet | rotation is applied |
| ok | non_manifold | Mallet | no non-manifold edges |
| ok | loose_verts | Mallet | no loose vertices |
| ok | zero_area_faces | Mallet | no zero-area faces |
| ok | ngons | Mallet | 0 n-gons |
| ok | flipped_normals | Mallet | normals are consistent |
| ok | uv_missing | Mallet | UV map 'UVMap' |
| ok | uv_overlap | Mallet | 0.0% of faces overlap in UV space |
| ok | tri_count | (scene) | 76 triangles (budget 7000) |
| ok | material_count | (scene) | 1 materials (limit 2) |
| ok | texture_size | (scene) | image 'T_Mallet' is 512x512 |
| ok | origin | Mallet | origin is inside the mesh bounding box (mode: inside_bounds) |

## Stats

1 object(s), 76 triangles, 1 material(s), 1 texture(s)

| Object | Triangles | Vertices | Material slots | Size (m) |
|---|---|---|---|---|
| Mallet | 76 | 42 | 1 | 0.16 x 0.08 x 0.375 |
