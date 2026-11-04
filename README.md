# Printlab

A local workspace for making printable 3D models with a coding agent. Each model keeps its requirements and editable source in its own folder. Shared tools build and validate the geometry, show a live preview, and export approved models as STL or 3MF.

## Get started

You need Windows, PowerShell, [uv](https://docs.astral.sh/uv/getting-started/installation/), and a coding agent that can work with local files. The setup script installs the project's Python version and dependencies into this workspace.

```powershell
.\setup.ps1
.\printlab.ps1 new bracket
.\printlab.ps1 dev projects/bracket
```

Open the URL returned by `dev`. Tell your agent what you want to make and point it to `AGENTS.md` if it does not read that file automatically. The agent can update `spec.json` and `model.py`; the viewer rebuilds and reloads as they change.

Inspect the model before choosing STL or 3MF and clicking **Approve & export**. Approval applies to the current source and is invalidated by changes. Choose your printer, material, and slicer settings separately.

## How it works

- Each project lives in `projects/<slug>/`. Its source and inputs can be tracked in Git; generated `work/` and `outputs/` are ignored.
- The default profile is a Bambu Lab A1 mini with a 0.4 mm nozzle. Change `profiles/settings.json` or set a profile in a model manifest for your printer.
- The local preview server can watch multiple projects. Run `.\printlab.ps1 dev --status` to see them or `.\printlab.ps1 dev --stop` to stop it.
- Run `.\setup.ps1 -Cad` for CadQuery or `.\setup.ps1 -Svg` for SVG support when needed.

See [the workflow reference](docs/workflow.md) for commands, the model manifest, validation, and troubleshooting. The included [agent skill](.agents/skills/3d-print/SKILL.md) describes the modeling and review workflow.

Validation checks geometry and declared constraints. It does not prove fit, strength, support requirements, or slicer behavior. Review and slice each model before printing.

## License

[MIT](LICENSE).
