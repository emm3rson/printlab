---
name: 3d-print-optimize
description: Review and optimize FFF/FDM model designs for filament use and print time while preserving their intended function, fit, and visual intent. Use alongside 3d-print for focused optimization.
---

# 3D Print Optimize

For focused optimization, use the shared [design guidelines](../../../docs/design-guidelines.md) to assess the target model's requirements, editable source, intended use, and printer profile. The [3d-print skill](../3d-print/SKILL.md) owns the modeling, validation, review, and export workflow.

Identify worthwhile changes and their tradeoffs for the actual part. Preserve critical dimensions, mating features, clearances, function, and visual intent. Internal and subtle visible changes are acceptable; discuss noticeable appearance changes before applying them. Ask about uncertain use or loading when it could materially change the recommendation. Leaving a suitable design unchanged is valid.

Compare useful before/after facts when available, such as section thicknesses, retained interfaces, or geometric volume. A volume reduction is not a filament-saving percentage. Numerical filament and time comparisons need comparable slices with differences in settings and orientation disclosed; label them as slicer estimates, not measured print results. Without slicing, describe expected benefits qualitatively.

Suggest relevant slicer settings in chat, including their purpose and tradeoffs. Do not edit profiles, slicer presets, or slicer project settings as part of this skill, or silently substitute a material or nozzle. Suggest a targeted fit or load test when it would resolve a consequential uncertainty more cheaply than a full print.

Briefly explain meaningful changes, why they suit the expected use, and relevant uncertainties. Use the main workflow to recheck affected geometry and complete review; a separate report or extra artifacts are not required.
