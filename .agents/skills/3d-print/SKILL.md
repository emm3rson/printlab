---
name: 3d-print
description: Create or revise printable 3D models, including dimensioned parts, assemblies, reliefs, multicolor objects, and organic meshes. Use when invoked for modeling or printing tasks.
---

# 3D Print

Run commands from the repository root (`../../..` from this file). Command details and the manifest contract are in [workflow.md](../../../docs/workflow.md).

## 1. Clarify

Ask only about unknowns that change geometry or printing: critical dimensions, fit, loads, intended use. Defaults: mm, Bambu Lab A1 mini (180 mm cube), 0.4 mm nozzle, 0.2 mm layers.

## 2. Model

- Apply the [design guidelines](../../../docs/design-guidelines.md) during creation and revision. Use [3d-print-optimize](../3d-print-optimize/SKILL.md) for focused optimization when requested.
- `.\printlab.ps1 new <slug>`, then put requirements in `spec.json`, references in `inputs/`, and geometry in `model.py`.
- `build(spec, project_dir)` returns a manifest. `printlab.modeling` provides `polygons`, `extrude`, and `part`.
- Choose the engine per task: trimesh/shapely by default, CadQuery for dimensioned interfaces, Blender for organic forms, svgpathtools for SVG input. Keep the source editable.
- Use the fewest practical parts. Never scale a whole model to fix a joint tolerance.
- For assemblies, set `explode` to follow the intended removal direction and travel. Sliding parts should move along their guides; lift-off parts should lift clear. See workflow.md for preview limits and examples.
- Declare expected shells, size, and overlap checks in the manifest. Write any design-specific checks (clearance, minimum feature, support) to `work/design-checks.json`.
- For moving assemblies, design and check critical fits, travel, retention, and assembly paths as part of the initial model. Use [3d-print-motion](../3d-print-motion/SKILL.md) when the user requests the separate motion validation and playback pass.

## 3. Review

- `.\printlab.ps1 dev projects/<slug>` builds, validates, previews, and watches. It returns `url`, `ready`, `summary`, or `error`. Fix errors by editing source; the watcher rebuilds.
- When `ready` is true, open the URL in an available browser. Inspect Iso, Top, Side, and Bottom views. For assemblies, inspect the explode slider at closed, intermediate, and fully separated positions for sensible direction, clearance, and travel. Reuse the tab as it reloads after each rebuild.
- If the browser is unavailable, show `outputs/review.png` and say the browser check was not possible. After a browser permission denial, stop; do not try other ports or origins.
- Never claim a visual check you did not perform.

## 4. Hand off

- Tell the user to choose STL or 3MF and click **Approve & export** in the viewer. Never click it or call its endpoint yourself.
- Read `dev projects/<slug> --status`. `approved` and `export.files` report the validated deliverables in `outputs/`. Do not export again.
- Without a browser: get explicit chat approval, then run `approve` and `export --format stl|3mf`.
- Any source change invalidates approval and requires a fresh review.

## 5. Deliver

- Default to one STL per unique part. Use 3MF for multicolor or when the user asks. Give separate printable objects different `object` names; give color regions of one object the same name.
- Report orientation, quantity, assembly steps, checks run, and real limitations. Validation does not prove support-free printing, fit, strength, or slicer behavior, and no Bambu Studio slice was performed unless you did it.
- Do not add extra formats, renders, guides, or duplicate files.
