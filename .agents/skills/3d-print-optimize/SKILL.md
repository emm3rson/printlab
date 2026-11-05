---
name: 3d-print-optimize
description: Reduce filament use and print time for FFF/FDM models while preserving function, fit, and visual intent. Use alongside 3d-print during model creation and revision, with deeper analysis for explicit optimization requests.
---

# 3D Print Optimize

Supplement [3d-print](../3d-print/SKILL.md) with a light economy pass during modeling, or a focused review when optimization is requested. The main skill owns building, validation, review, and export. This is guidance for judgment, without universal thicknesses, savings targets, or a required checklist. Leaving an already suitable design unchanged is a valid outcome.

## Understand the job

Read the target model's requirements and editable source, and use the selected printer profile as context. Preserve critical dimensions, mating features, clearances, function, and visual intent. Allow internal and subtle visible changes; discuss noticeable appearance changes before applying them.

Infer ordinary use when reasonable and state assumptions that affect the design. Ask only when missing information could change the recommendation, such as what a part supports, how it is attached, expected loading, repeated flexing, heat exposure, or the consequences of failure. Do not invent load ratings or material properties to justify reductions.

## Find worthwhile reductions

Choose the considerations relevant to the part:

- **Keep material where it serves the function.** Consider load paths, stiffness, bending, local bearing, and repeated use. Thin low-demand areas selectively while retaining justified material around fasteners, joints, rail engagement, snap roots, and other stressed features. Ribs, gussets, or smooth transitions can be alternatives to uniform bulk, when their direction and placement suit the load. Required weight, sealing, wear allowance, and rigidity also count as functions.
- **Consider what the slicer would actually print.** A solid CAD volume normally receives sparse infill rather than solid plastic throughout. Hollowing or adding cutouts can introduce inner perimeters, roofs, bridges, or supports. Compare the likely toolpaths before treating removed CAD volume as filament savings. Avoid intricate lattices or many holes merely because they look lightweight.
- **Choose printable sections.** Relate wall and floor thickness to the intended material, nozzle, extrusion width, layer height, and perimeter generation. Nozzle diameter alone does not determine an optimal wall thickness, and printable does not mean strong enough. Preserve useful top/bottom thickness and support for broad surfaces.
- **Consider orientation and supports together.** Balance layer direction under load, bed contact, fit, surface finish, and support demand. Local changes to undersides, overhangs, or bridging spans may help. Do not assume a universal support-free angle or sacrifice a critical interface just to avoid supports.
- **Judge the whole job.** Weigh filament, print time, reliability, cleanup, and assembly effort together. Include supports, brim, purge waste, or extra hardware when relevant. Splitting a part or adding reinforcement should earn its complexity. Skip marginal savings that create substantial hassle or failure risk.

Favor worthwhile overall savings. If material and time move in opposite directions, explain the tradeoff and choose a reasonable balance unless the user has set a priority. Do not chase minimum wall thickness as an end in itself.

## Keep slicer advice in chat

Suggest only settings relevant to the model, such as perimeter count, infill, top/bottom thickness, layer height, orientation, or local reinforcement. Explain their purpose and tradeoffs. Keep these suggestions in chat; this skill does not edit repository profiles, slicer presets, or slicer project settings. Use the current setup as the baseline and do not silently substitute a material or nozzle to make a reduction work.

## Check and explain proportionately

For an existing model, compare useful before/after facts when available, such as changed section thicknesses, retained interfaces, or geometric volume. Volume reduction is not a filament-saving percentage. Numerical filament and time comparisons need comparable slices with settings and orientation differences disclosed; label those as slicer estimates, not measured print results. Without slicing, describe expected benefits qualitatively.

Recheck the affected geometry and function through the main workflow. Suggest a small fit or load test when it would resolve a consequential uncertainty more cheaply than a full print. Geometry checks and visual inspection do not establish strength, durability, or fit in use.

Keep the handoff brief: explain meaningful changes, why the part should still do its job, and any relevant uncertainty or slicer advice. A light pass does not need a separate report or extra artifacts.

## Technical references

Consult these when a decision needs more detail, checking guidance against the actual slicer and material:

- [Prusa: Modeling with 3D printing in mind](https://help.prusa3d.com/article/modeling-with-3d-printing-in-mind_164135), for orientation, supports, tolerances, and feature size.
- [Prusa: Layers and perimeters](https://help.prusa3d.com/article/layers-and-perimeters_1748), for extrusion spacing, wall thickness, solid layers, and layer-height tradeoffs.
