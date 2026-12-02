# Printlab

Printlab brings structure to the way you make printable 3D models with a coding agent. Describe what you need, work through the design with your agent, and review the model in a shared viewer before exporting it for your slicer.

![Printlab viewer showing the Mechanical Christmas Tree above its exposed gearbox](docs/images/mechanical-christmas-tree.png)

*The Mechanical Christmas Tree in Printlab. A hand-driven gearbox turns the four tiers.*

It gives each model a place for its requirements, reference files, and editable source. The same tools build and check models across projects, and the viewer reloads as the agent makes changes. This makes it easier to revisit a design, spot problems, and iterate without starting a new workflow for every model.

You can still use tools such as Blender or CadQuery when they suit the design. Printlab provides the surrounding workflow: project structure, validation, preview, and an explicit review before export. Its checks help catch geometry and declared size issues, but they do not replace your judgment or a slicer.

## Get started

You need Windows, PowerShell, [uv](https://docs.astral.sh/uv/getting-started/installation/), and a coding agent that can work with local files. Clone this repository, open a terminal in the folder, and run:

```powershell
.\setup.ps1
```

The setup script installs the project's Python version and dependencies into this workspace. For optional modeling tools, run `.\setup.ps1 -Cad` for CadQuery or `.\setup.ps1 -Svg` for SVG support.

## A typical session

1. Start a new session in a coding agent such as Codex or Claude Code, with the cloned repository as the working folder. The agent should read [AGENTS.md](AGENTS.md); point it there if it does not. For agents that support skills, invoke the included [3d-print skill](.agents/skills/3d-print/SKILL.md), or ask the agent to follow that file.
2. Describe the object and any dimensions or constraints you already know. For example:

   > Use the 3d-print skill to make a desk cable clip for a 6 mm cable. It should screw onto the underside of a desk and print on an A1 mini. Ask me about any dimensions you need before modeling.

3. Your agent can ask about details that affect the design, such as fit, load, and mounting dimensions. It then creates a project under `projects/`, builds the model, and opens the local preview. You can give feedback and refine it together; the viewer rebuilds and reloads when the source changes.
4. Inspect the model in the viewer, including its different views and exploded assembly view when applicable. Once you are satisfied, choose STL or 3MF and click **Approve & export**. Changes after approval require a fresh review.
5. Open the exported files in your slicer, choose your printer and material settings, and check the result before printing.

The design guidelines help your agent consider material, print time, and the part's intended use as you work through the design. If you want a closer look at filament use or print time, ask your agent to use the optimization skill. [Design guidelines](docs/design-guidelines.md) · [3d-print-optimize skill](.agents/skills/3d-print-optimize/SKILL.md)

For a moving assembly, ask your agent to use the motion skill. It can check how your mechanism moves at a series of positions and show those positions in the viewer. If you want your agent to arrange parts for printing, ask it to use the plate preparation skill. After reviewing the layout, choose 3MF to export a file for each plate. [3d-print-motion skill](.agents/skills/3d-print-motion/SKILL.md) · [prepare-print-plates skill](.agents/skills/prepare-print-plates/SKILL.md)

You can also create and preview a project yourself:

```powershell
.\printlab.ps1 new bracket
.\printlab.ps1 dev projects/bracket
```

Open the URL returned by `dev`. The local preview server can watch multiple projects; use `.\printlab.ps1 dev --status` to see them and `.\printlab.ps1 dev --stop` to stop it.

## More examples

| Sliding-lid toolbox | Custom grid bins |
| --- | --- |
| ![Toolbox in Printlab with the lid slid partway along its rails](docs/images/sliding-lid-toolbox.jpg) | ![Four storage bins in the Printlab viewer, spaced apart to show their individual shapes](docs/images/custom-grid-bins.jpg) |
| A 180 mm toolbox with thinner walls away from the lid tracks. The viewer shows how the lid slides out along the rails. | Four bins in three sizes, designed to fit a custom 60 mm grid. The viewer shows how the bins sit next to one another. |

## Projects and printer settings

Each project keeps its requirements in `spec.json`, references in `inputs/`, and editable geometry in `model.py`. These files can be tracked in Git; generated `work/` and `outputs/` are ignored.

The default profile is a Bambu Lab A1 mini with a 0.4 mm nozzle. Change `profiles/settings.json` or set a profile in a model manifest for your printer, and tell your agent which printer you use. The skill also lists its default printer and can be adjusted for your setup.

Validation checks geometry and declared constraints. It does not prove fit, strength, support requirements, or slicer behavior. Review and slice each model before printing.

See [the workflow reference](docs/workflow.md) for commands, the model manifest, validation, and troubleshooting.

## License

[MIT](LICENSE).
