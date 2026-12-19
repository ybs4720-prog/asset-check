# asset-check

Checks the meshes in a `.blend` file against a rules file before you export them to a game engine. It runs in headless Blender as a single Python script. There is no add-on to install.

```
blender -b mallet.blend --python asset_check.py -- --preset vrchat_prop_pc --report out/mallet.json --export-fbx out/mallet.fbx
```

```
asset-check: FAIL  mallet_broken.blend  (6 fail, 2 warn, 5 pass)
  [FAIL] unapplied_scale / Mallet: scale is (1.3, 1.3, 1.3), expected (1, 1, 1).
  [FAIL] unapplied_rotation / Mallet: object is rotated by 20.00 deg, expected 0
  [WARN] non_manifold / Mallet: 4 open boundary edges
  [FAIL] loose_verts / Mallet: 1 loose vertex (not connected to any edge)
  [WARN] ngons / Mallet: 2 faces have more than 4 sides (allowed: 0)
  [FAIL] flipped_normals / Mallet: 3 edges where neighbouring faces point opposite ways
  [FAIL] material_count: 3 materials, limit is 2
  [FAIL] texture_size: image 'T_Mallet' is 4096x4096, limit is 2048 px
  fbx: skipped, checks did not pass
```

- The limits live in one JSON file, so each project can have its own.
- If any check fails, the FBX is not written.
- The `.blend` file is opened and read. It is never saved.
- You get a JSON report for scripts, a Markdown report for people, and optionally a contact sheet with four views.

Sample output from the test assets: [failing report](docs/sample/broken.md), [passing report](docs/sample/clean.md), [JSON](docs/sample/broken.json).

![contact sheet of the passing sample](docs/sample/clean_sheet.png)

## Examples

`examples/` has six small `.blend` files, built by `examples/make_examples.py` from Blender primitives: three with mistakes put in on purpose, and the same three with only those mistakes fixed. All six were checked with the `game_prop` preset in Blender 5.0.1.

Most of these mistakes do not show in a normal render: an unapplied scale looks the same as an applied one, and a renderer that draws both sides of a face hides flipped normals. The picture below renders each pair from the same camera in Workbench and draws the problem on top: bounding box, object scale and loose vertices for the crate; face orientation (blue out, red in) and a UV checker texture for the lantern; every edge, one colour per material slot and the texture size for the sword. The line under each picture is the asset-check result for that file.

![before and after: crate, lantern, sword](docs/before_after_all.png)

| File | What is wrong | Result | Report |
|---|---|---|---|
| `crate_broken.blend` | Scale (1.0, 1.6, 0.8) set in Object mode and not applied. Three stray vertices. | FAIL: 2 fail, 1 warn | [md](examples/crate_broken.md) |
| `crate_fixed.blend` | Scale applied, stray vertices deleted. | PASS: 14 pass | [md](examples/crate_fixed.md) |
| `lantern_broken.blend` | Roof part inside out (36 faces), one glass face flipped (4 edges). No UV map. | FAIL: 2 fail | [md](examples/lantern_broken.md) |
| `lantern_fixed.blend` | Normals recalculated (Recalculate Outside), UVs unwrapped with Smart UV Project. | PASS: 13 pass | [md](examples/lantern_fixed.md) |
| `sword_broken.blend` | 16,792 triangles against a budget of 10,000 (blade subdivided 24 times, 96x48 sphere as pommel). 4096 px texture. Three material slots. | FAIL: 3 fail | [md](examples/sword_broken.md) |
| `sword_fixed.blend` | Same shapes rebuilt at game density: the blade as one box with no cuts, 16-sided grip, 16x8 pommel (312 triangles). Grip moved to the brass slot, texture 2048 px. | PASS: 14 pass | [md](examples/sword_fixed.md) |

The warning on the broken crate is a side effect: the stray vertices stretch the bounding box, so the origin is no longer at its bottom centre. Deleting them clears the warning too. The fixed lantern has 13 checks instead of 14 because it has no image texture to check.

The text output of all six runs:

![asset-check output for the six example files](docs/fail_pass_overview.png)

To build the files and run the checks again (about 15 seconds here):

```
python examples/make_examples.py       # .blend files, reports, contact sheets, examples/output.txt
python examples/make_overview.py       # docs/fail_pass_overview.png (needs Pillow)
python examples/make_before_after.py   # docs/before_after_*.png (needs Pillow)
```

## Use

You need Blender. Download `asset_check.py` and the `presets` folder, or clone the repository.

```
blender -b FILE.blend --python asset_check.py -- [options]
```

| Option | What it does |
|---|---|
| `--rules FILE.json` | Your rules file. Anything you leave out keeps its default value. |
| `--preset NAME` | A file from `presets/`, without `.json`. Use this or `--rules`, not both. |
| `--report FILE.json` | Write the JSON report. A Markdown report with the same name and `.md` is written next to it. |
| `--report-md FILE.md` | Put the Markdown report somewhere else. |
| `--no-md` | Do not write the Markdown report. |
| `--export-fbx FILE.fbx` | Export the checked objects as FBX, only when nothing failed. |
| `--contact-sheet FILE.png` | Render front, right, back and three-quarter views into one 1024x1024 image. |
| `--strict` | Treat warnings as failures. |

Exit code: `0` nothing failed, `1` at least one check failed, `2` bad options or bad rules file. Add Blender's own `--python-exit-code 1` if you also want a crash inside the script to end with a non-zero code.

With neither `--rules` nor `--preset`, the built-in defaults are used (the same values as `presets/game_prop.json`).

## Checks

All mesh objects in the active scene are checked, except those hidden from rendering. Geometry is checked after modifiers, the way it would be exported.

| Check | Reports | Default | Options |
|---|---|---|---|
| `unapplied_scale` | Object scale is not (1, 1, 1). Mentions negative scale. | fail | `tolerance` |
| `unapplied_rotation` | Object is rotated. Works in every rotation mode. | fail | `tolerance_deg` |
| `non_manifold` | Open boundary edges, wire edges, edges shared by three or more faces. | warn | `allow_boundary` |
| `loose_verts` | Vertices that belong to no edge. | fail | |
| `zero_area_faces` | Faces without area. | warn | `min_area` |
| `ngons` | Faces with more than four sides. | warn | `max` |
| `flipped_normals` | Neighbouring faces that point opposite ways, and closed parts that are inside out. | fail | |
| `uv_missing` | No UV map, or a UV map where every corner is on the same point. | fail | |
| `uv_overlap` | Faces that overlap another face in UV space. | warn | `tolerance`, `max_percent`, `max_tris` |
| `tri_count` | Triangle count above the budget. | fail | `max`, `warn_above`, `scope` |
| `material_count` | Too many materials, empty slots, objects without a material. | fail | `max`, `scope`, `require_material` |
| `texture_size` | Images above the size limit, images without pixel data, sizes that are not a power of two. | fail | `max_px`, `power_of_two` |
| `origin` | Object origin in the wrong place. | warn | `mode`, `tolerance` |
| `ground_contact` | Lowest point of the asset floats above or sinks below the ground plane. | warn | `ground_z`, `tolerance` |

Notes on single checks:

- `flipped_normals` can decide "inside out" only for closed parts. For an open part it checks that neighbouring faces agree, and adds an info line that says the direction was not judged.
- `uv_overlap` is a warning by default, because mirrored and stacked UVs are often on purpose. Set `max_percent` to allow some.
- `origin` modes: `bottom_center` (origin at the bottom centre of the bounding box, for props that stand on the ground), `inside_bounds` (origin anywhere inside the bounding box, for hand-held props where the origin is the grip), `world_origin` (object sits at 0, 0, 0).
- `scope` is `scene` (all checked objects together) or `object` (each one separately).

Problems come with element indices (first 20), so you can find them in Edit mode. If the object has modifiers, the indices refer to the mesh after modifiers.

## Rules file

A rules file only needs the values you want to change. `level` is `fail`, `warn` or `off`.

```json
{
  "name": "my-project",
  "objects": {"include_hidden": false, "name_regex": "^SM_"},
  "checks": {
    "tri_count": {"max": 3000, "warn_above": 1500},
    "material_count": {"max": 1},
    "texture_size": {"max_px": 1024},
    "uv_overlap": {"level": "off"},
    "origin": {"mode": "inside_bounds"},
    "ground_contact": {"level": "off"}
  },
  "fbx": {"axis_forward": "-Z", "axis_up": "Y"}
}
```

A misspelled check name or option is an error (exit code 2), not silently ignored. Keys that start with `_` are comments.

The `fbx` block is passed to Blender's FBX exporter (`bpy.ops.export_scene.fbx`), so any option of that exporter can go there. The defaults are the settings commonly used for Unity: FBX All scale, -Z forward, Y up, baked axis conversion, modifiers applied, no leaf bones.

## Presets

| Preset | For | Triangles | Materials | Textures | Origin | Ground |
|---|---|---|---|---|---|---|
| `game_prop` | static prop on the ground | 10,000 | 2 per object | 2048 px | bottom centre | checked |
| `vrchat_prop_pc` | hand-held prop on a VRChat avatar, PC | 7,000 (warn above 3,200) | 2 | 2048 px | inside bounds | off |
| `vrchat_prop_quest` | same, Quest/Android | 2,000 (warn above 750) | 1 | 1024 px, power of two required | inside bounds | off |

The VRChat numbers are a budget picked for these presets. They are not official per-prop limits. VRChat ranks the whole avatar: 32,000 triangles for Excellent and 70,000 for Good, Medium and Poor on PC, and 7,500 / 10,000 / 15,000 / 20,000 on mobile ([Avatar Performance Ranking System](https://creators.vrchat.com/avatars/avatar-performance-ranking-system/), read 2026-12-19). The presets give a prop 10% of those avatar-wide triangle numbers. Change them to fit your avatar.

## Reports

The JSON report:

```json
{
  "schema": 1,
  "tool": "asset-check 0.1.0",
  "blender": "5.0.1",
  "file": "mallet_broken.blend",
  "rules": "vrchat-prop-pc",
  "pass": false,
  "counts": {"fail": 6, "warn": 2, "pass": 5, "info": 1},
  "stats": {"objects": 1, "triangles": 70, "materials": 3, "textures": 1, "per_object": [...]},
  "results": [
    {
      "check": "loose_verts",
      "status": "FAIL",
      "object": "Mallet",
      "message": "1 loose vertex (not connected to any edge)",
      "value": 1,
      "elements": {"verts": [40]},
      "fix": "Edit mode: Mesh > Clean Up > Delete Loose."
    }
  ]
}
```

Reports hold file names only, no folders and no timestamps. The same input gives the same report, so reports can be compared with a diff.

## Tests

```
python tests/run_tests.py
```

This needs Python 3.8+ and Blender (on `PATH`, in a usual install folder, or set `BLENDER=/path/to/blender`). It runs:

- 55 unit tests inside Blender, with a passing case and a failing case for each check, built from generated meshes. One of them compares the UV overlap result with Blender's own UV > Select Overlap.
- An end-to-end run on two generated `.blend` files (a clean mallet and the same mallet with mistakes): exit codes, reports, the FBX is written for the clean one and not for the broken one, the contact sheet exists, and the `.blend` files are byte-identical afterwards.

Tested with Blender 5.0.1 on Windows, and with Blender 4.2.23, 4.5.18 and 5.0.1 on Linux through GitHub Actions (`.github/workflows/test.yml`).

## Limits

- Only mesh objects are checked. Armatures, bone weights, shape keys and animation are not.
- The contact sheet is rendered with Cycles on the CPU using the materials in the file, at 16 samples. It is for a quick look, not for presentation.
- `uv_overlap` is plain Python. It takes a few seconds on meshes with tens of thousands of triangles. Above `max_tris` (200,000) it is skipped, and on a very dense stacked layout it stops early and says so. Faces whose UVs are collapsed to a point are not counted as overlapping (Blender's Select Overlap counts them). They get their own info line.
- Texture checks look at Image Texture nodes in the materials of the checked objects, including node groups. Texture memory is not estimated.
- FBX is the only export format.

## Related tools

Things I looked at first, and what this tool does differently:

- [MeshLint](https://github.com/ryanjosephking/meshlint): an add-on that checks topology while you model. asset-check runs without the UI, and adds budgets, UVs, textures and export.
- Blender's 3D-Print Toolbox: manifold and thickness checks for printing, in the UI.
- [glTF-Validator](https://github.com/KhronosGroup/glTF-Validator): validates an exported glTF file against the format. Its JSON report with severities and stats was the model for the report here. asset-check looks at the source `.blend` before export.

## 한국어

게임 엔진으로 내보내기 전에 `.blend` 파일의 메시를 규칙 파일(JSON) 기준으로 검사하는 스크립트입니다. Blender를 창 없이 실행해서 돌리고, 애드온 설치는 필요 없습니다.

```
blender -b 파일.blend --python asset_check.py -- --preset vrchat_prop_pc --report out/결과.json --export-fbx out/결과.fbx
```

- 검사 항목: 적용 안 된 스케일·회전, 논매니폴드, 떨어진 정점, 면적 0 면, n-gon, 뒤집힌 노멀, UV 없음·겹침, 트라이 수, 머티리얼 수, 텍스처 크기, 원점 위치, 바닥 접촉.
- FAIL이 하나라도 있으면 FBX를 만들지 않습니다.
- `.blend` 파일은 읽기만 하고 저장하지 않습니다.
- `examples/`에 일부러 망가뜨린 파일 3개(크레이트·랜턴·검)와 통과하는 파일 1개, 그 검사 결과가 있습니다.
- 결과는 JSON과 Markdown으로 나오고, `--contact-sheet`를 주면 4방향 렌더 한 장도 만듭니다.
- 기준 숫자는 `presets/` 안의 JSON을 복사해서 프로젝트에 맞게 바꾸면 됩니다. VRChat 프리셋의 숫자는 공식 제한이 아니고, 아바타 전체 기준의 10%로 잡은 예산입니다.

## License

MIT
