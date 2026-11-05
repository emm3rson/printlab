# Workflow reference

Run `.\printlab.ps1 <command>` from the repository root. Every command prints JSON.

## Commands

| Command | Purpose |
| --- | --- |
| `new <slug>` | Create `projects/<slug>/` with `spec.json`, a starter `model.py`, and `inputs/`, `work/`, `outputs/`. |
| `dev projects/<slug>` | Start or reuse the server on `127.0.0.1:8766`, build, validate, preview, and watch. Waits up to 30 s. |
| `dev projects/<slug> --status` | Project state: `ready`, `status`, `error`, `summary`, `approved`, `export`. |
| `dev --status` / `dev --stop` | List watched projects / stop the server and any running build. |
| `build projects/<slug> [--manifest PATH]` | Build and validate without the server. `--manifest` adopts an external CAD/Blender manifest. |
| `preview projects/<slug> [--view V]` | Regenerate `outputs/viewer.html` and `outputs/review.png`. Views: `perspective`, `top`, `underside`, `front`, `right`. |
| `approve` / `export --format stl\|3mf` | Browser-less fallback, only after explicit chat approval. |
| `clean projects/<slug> [--apply]` | List, then delete with `--apply`, the `work/` folder. Only when the user asks. |
| `doctor` | Report the Python, dependency, profile, and Blender status. Run when something is missing. |
| `test [paths...]` | Run the workspace test suite or the specified test paths. |

## Manifest contract

`model.py` defines `build(spec, project_dir)` and returns:

```json
{
  "title": "Two-piece enclosure",
  "details": {"Width": "80 mm"},
  "profile": "profiles/bambu-a1-0.4.json",
  "checks": {"expected_size_mm": [80, 60, 30], "intersections": true},
  "parts": [
    {"name": "Base", "vertices": [], "faces": [], "object": "Base"},
    {"name": "Lid", "stl": "draft-lid.stl", "translation": [0, 0, 20], "explode": [0, 0, 25], "object": "Lid"}
  ]
}
```

Parts:

- `name`: unique. Each entry is one physical instance; repeat a mesh with different transforms for copies.
- Geometry: inline `vertices`/`faces` (use `printlab.modeling.part`) or `stl`, relative to `work/` (or to the manifest for `--manifest`). Never both.
- `rotation` (degrees, X then Y then Z), `translation` (mm, after rotation): assembled placement.
- `explode`: preview-only offset at full separation, in assembly XYZ coordinates. The slider appears only when some part has one. The viewer frames the assembled model and keeps the camera scale fixed while separating parts. Parts can move outside the viewport; zoom out or hold Shift and drag to pan.
- `object`: printable object name, defaulting to `title`. Assembly pieces get different names; color regions of one object share a name.
- `color` (`#RRGGBB`, used in 3MF), `shade` (0–1 viewer gray; the viewer stays monochrome).
- `shells`: expected connected shells, default 1. Set it for deliberate islands.

Top level:

- `details`: short label/value pairs for the viewer panel. Omit for automatic bounds, or use `{}` to hide.
- `checks.expected_size_mm`: overall XYZ, checked to 0.01 mm.
- `checks.intersections`: fail on positive-volume overlaps; touching faces are allowed.
- `checks.union_shells`: expected shell count of the union, for designs that must connect.
- `profile`: repository-relative profile path or inline object. Defaults to `profiles/settings.json` (A1 mini). Bed fit is checked per object, with twice `brim_allowance_mm` added in XY.

External CAD/Blender: write the manifest and meshes yourself, run `build --manifest PATH`, then `dev`. Repeat `build --manifest` after external changes; the watcher cannot rerun external tools. Keep the CAD source and tessellation settings.

### Explode motion

The viewer translates each part along its `explode` vector as the slider moves from assembled to fully separated. Choose the vector from the mechanism's removal path, with enough travel to disengage the mating features. Keep stationary parts at `[0, 0, 0]` or omit their offset.

For a sliding lid that exits along assembly +Y, use an offset such as `[0, 180, 0]`, with travel based on the actual rail engagement. Do not add upward motion through retaining lips. The `[0, 0, 25]` example above suits a lid that lifts straight off.

A single vector cannot show rotation or staged motion, such as a hinge, screw thread, or lift-then-slide mechanism. If an illustrative separation is useful, explain that it is not the physical opening sequence; otherwise omit the offset. The slider does not simulate joints or detect collisions. Check the actual insertion/removal path separately and record relevant design checks in `work/design-checks.json`.

## Approval and export

**Approve & export** in the hosted viewer records approval for the displayed snapshot, validates it, exports to `outputs/`, reads the files back, and offers downloads. The server rejects stale tabs and checks the source fingerprint and geometry hash before and after export. `work/export.json` keeps the result across restarts. Any source or input change invalidates approval and downloads. Export never reruns modeling code.

On Windows, **Open output folder** opens the approved project's `outputs/` folder in File Explorer. File links remain available for downloading individual exports. Restart the local dev server after updating the server code so it loads the new route.

STL export writes one file per unique local mesh named `<project-slug>-<part-name>.stl` and reports quantities. Distinct meshes with the same part name get a short hash suffix. 3MF exports use `<project-slug>.3mf` and keep objects, instances, transforms, colors, and Bambu part-to-extruder metadata, verified by `lib3mf` read-back. Existing exports retain their original names. A 3MF is not a slicer project: the user still selects printer, material, layers, and AMS mapping in Bambu Studio.

## Validation limits

Builds check finite geometry, watertight and consistently wound meshes, declared shells and size, bed fit, and Z ≥ 0, plus the overlap and union checks when requested. They do not prove support-free printing, minimum feature size, fit, strength, or a valid toolpath. A build that edits its own source or inputs fails.

## Troubleshooting

- `ready: false` with `status: building`: modeling is slow. Poll `dev projects/<slug> --status`.
- `status: error`: the last good preview stays visible and marked outdated. Fix the source; the watcher retries.
- Port conflict: another service holds 8766. Stop it deliberately or pass `--port`.
- Server log: `.runtime/dev.log`.
- Browser permission denial: ask the user to resolve browser access. Changing ports or origins does not help.
