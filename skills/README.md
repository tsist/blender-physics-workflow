# Blender Physics Workflow skill · 配套技能

[SKILL.md](blender-physics-workflow/SKILL.md) · [Rigid destruction / 刚体破坏](blender-physics-workflow/references/destruction.md)

Install the `blender-physics-workflow` folder from the matching skill ZIP, including its license, in your assistant's skills directory. For Codex, use `$CODEX_HOME/skills` or the default `.codex/skills` under your home directory. When installing from source, copy the repository license into the installed skill folder.

将同版本技能 ZIP 中的 `blender-physics-workflow` 目录连同许可证放入助手技能目录。从源码复制时，将仓库许可证一并放入该技能目录。技能只提供说明，不会自动安装依赖。

- **Rigid physics / 刚体**. Provide the extracted extension folder containing `blenderctl.ps1`. Use Windows x64 Blender 5.3.0 (`02f0899d78e3`) and PowerShell 7. 插件包内含 Physika 0.2.1，面板自动使用同包启动器。
- **Geometry Nodes / 几何节点**. Provide the source checkout or source ZIP root as `<REPO_ROOT>` and set `BLENDER_PATH` to the absolute Blender executable. 从源码目录运行 `tools/physics_workflow_cli_v1/cli.py`。文中的 `docs/` 相对于源码根目录。
- **Native cloth and fluids / 原生布料与流体**. Use the add-on panels. 随包原生 CLI 仅接收 `native_destruction`、`native_physika`、`native_bullet_cache`。
