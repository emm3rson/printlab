---
name: prepare-print-plates
description: Prepare an existing 3D-print project as separate, print-oriented parts on color-grouped build plates. Use only when explicitly invoked.
---

# Prepare Print Plates

Run only when the user explicitly invokes `$prepare-print-plates` or names this skill. Follow the workspace's 3d-print skill.

1. **Derive a print variant.** Use the current assembly and printer profile.
   Prefer editable part geometry and apply the source scale once. Preserve
   quantities, mating dimensions, and connected color regions. Check intended
   part boundaries before cutting a fused mesh. If resizing is requested,
   reassess absolute clearances, wall thicknesses, and motion.
2. **Orient and pack.** Reuse suitable print orientations. Balance bed contact,
   layer strength, and support access. Seat parts on Z=0, leave room for brims
   or supports, and group by filament color when practical. Keep pieces
   individually selectable and split crowded plates as needed.
3. **Verify and hand off.** Compare geometry and quantities with the source,
   check bed fit and overlaps, and review the layout visually. Recheck assembly
   and motion if fit changed. Use the `plates` contract in `docs/workflow.md` for
   one 3MF per plate after user approval. Report plate contents and distinguish
   digital checks from slicing and physical fit.
