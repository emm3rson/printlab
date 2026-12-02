# 3D printing workspace

This workspace helps people make printable models with a coding agent. Follow `.agents/skills/3d-print/SKILL.md` for modeling tasks and use `docs/design-guidelines.md` when designing or revising models. Read `docs/workflow.md` for command details, the manifest contract, and troubleshooting.

- Run `.\setup.ps1` once, then use `.\printlab.ps1` for workspace commands. If dependencies are missing, run `.\printlab.ps1 doctor`, then `.\setup.ps1` with `-Cad` or `-Svg` if needed.
- Create each model with `.\printlab.ps1 new <slug>`. Keep its requirements, inputs, and editable source in `projects/<slug>/`.
- Keep printer settings in `profiles/`, not in geometry code.
- Never approve a model on the user's behalf. Do not commit, push, or publish without a request.
