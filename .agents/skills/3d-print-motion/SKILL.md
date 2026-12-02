---
name: 3d-print-motion
description: Run on-demand mechanical validation and show checked motion in the Printlab viewer. Use when explicitly invoked for a printable mechanism.
---

# 3D Print Motion

Run from the repository root. Target the assembled project.

1. Reuse `mechanism.py` when it covers the requested motion. To add or revise a checker, use the [motion contract](../../../docs/workflow.md#checked-motion). Check the full travel or repeat cycle on the built meshes. Sample more closely around tight clearances, contact transitions, or stops. Return the exact checked transforms and attach a pose to each failure when available.
2. Run `.\printlab.ps1 dev projects/<slug>` if the assembly preview needs to start or rebuild. Once ready, run `.\printlab.ps1 motion projects/<slug>`. Inspect representative checked poses and failures in **Motion**. Rerun against the rebuilt assembly after source edits.
3. Report the range, sampling, conditions, and results. Physical fit, strength, and clearance between samples need separate evidence. The checks are advisory and approval follows the normal Printlab workflow.
